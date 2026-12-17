"""Launches a standalone EPP .bndrun and verifies that the Eclipse workbench UI window appears."""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

MIN_WIDTH = 400
MIN_HEIGHT = 300
TITLE_SUBSTRING = "Eclipse IDE"

MACOS_SWIFT_PROBE = r"""
import CoreGraphics
import Foundation

let targetPids = Set(CommandLine.arguments.dropFirst().compactMap { Int32($0) })
let opts: CGWindowListOption = [.optionOnScreenOnly, .excludeDesktopElements]
guard let list = CGWindowListCopyWindowInfo(opts, kCGNullWindowID) as? [[String: Any]] else {
    exit(0)
}
for w in list {
    let layer = (w[kCGWindowLayer as String] as? Int) ?? -1
    if layer != 0 { continue }
    let pid = (w[kCGWindowOwnerPID as String] as? Int32) ?? -1
    let name = (w[kCGWindowName as String] as? String) ?? ""
    guard let bounds = w[kCGWindowBounds as String] as? [String: Any],
          let width = (bounds["Width"] as? NSNumber)?.intValue,
          let height = (bounds["Height"] as? NSNumber)?.intValue else { continue }
    if width < 400 || height < 300 { continue }
    let titleMatch = name.localizedCaseInsensitiveContains("Eclipse IDE")
    let pidMatch = targetPids.contains(pid)
    if pidMatch || titleMatch {
        let out: [String: Any] = ["pid": pid, "width": width, "height": height, "title": name]
        if let data = try? JSONSerialization.data(withJSONObject: out),
           let text = String(data: data, encoding: .utf8) {
            print(text)
            exit(0)
        }
    }
}
"""


def get_descendant_pids_posix(root_pid: int) -> set[int]:
    try:
        res = subprocess.run(
            ["ps", "-eo", "pid=,ppid="],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except Exception:
        return {root_pid}

    children: dict[int, list[int]] = {}
    for line in res.stdout.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            pid, ppid = int(parts[0]), int(parts[1])
            children.setdefault(ppid, []).append(pid)

    result = set()
    stack = [root_pid]
    while stack:
        cur = stack.pop()
        if cur in result:
            continue
        result.add(cur)
        stack.extend(children.get(cur, []))
    return result


def find_window_linux() -> dict | None:
    try:
        res = subprocess.run(
            ["xdotool", "search", "--onlyvisible", "--name", TITLE_SUBSTRING],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except FileNotFoundError:
        return None
    except Exception:
        return None

    for wid in res.stdout.split():
        try:
            geom = subprocess.run(
                ["xdotool", "getwindowgeometry", "--shell", wid],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            vals = dict(
                line.split("=", 1) for line in geom.stdout.splitlines() if "=" in line
            )
            width = int(vals.get("WIDTH", "0"))
            height = int(vals.get("HEIGHT", "0"))
            if width < MIN_WIDTH or height < MIN_HEIGHT:
                continue
            name_res = subprocess.run(
                ["xdotool", "getwindowname", wid],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            title = name_res.stdout.strip()
            return {"width": width, "height": height, "title": title}
        except Exception:
            continue
    return None


def find_window_win32() -> dict | None:
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    found: dict | None = None

    class RECT(ctypes.Structure):
        _fields_ = [
            ("left", wintypes.LONG),
            ("top", wintypes.LONG),
            ("right", wintypes.LONG),
            ("bottom", wintypes.LONG),
        ]

    EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def callback(hwnd, _lparam):
        nonlocal found
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value
        if TITLE_SUBSTRING.lower() not in title.lower():
            return True
        rect = RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return True
        width = rect.right - rect.left
        height = rect.bottom - rect.top
        if width >= MIN_WIDTH and height >= MIN_HEIGHT:
            found = {"width": width, "height": height, "title": title}
            return False
        return True

    user32.EnumWindows(EnumWindowsProc(callback), 0)
    return found


def compile_macos_probe(tmpdir: pathlib.Path) -> pathlib.Path:
    src = tmpdir / "probe.swift"
    exe = tmpdir / "probe"
    src.write_text(MACOS_SWIFT_PROBE, encoding="utf-8")
    subprocess.run(
        ["swiftc", "-O", str(src), "-o", str(exe)],
        check=True,
        capture_output=True,
        text=True,
    )
    return exe


def find_window_macos(probe_bin: pathlib.Path, root_pid: int) -> dict | None:
    pids = get_descendant_pids_posix(root_pid)
    try:
        res = subprocess.run(
            [str(probe_bin), *[str(p) for p in sorted(pids)]],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except Exception:
        return None
    line = res.stdout.strip()
    if not line:
        return None
    try:
        return json.loads(line)
    except json.JSONDecodeError:
        return None


def capture_screenshot(target_os: str, dest: pathlib.Path) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        if target_os == "linux":
            res = subprocess.run(["scrot", str(dest)], timeout=10, check=False)
            return res.returncode == 0 and dest.is_file()
        if target_os == "macosx":
            res = subprocess.run(["screencapture", "-x", str(dest)], timeout=10, check=False)
            return res.returncode == 0 and dest.is_file()
        if target_os == "win32":
            ps_script = (
                "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
                "$b = [System.Windows.Forms.SystemInformation]::VirtualScreen; "
                "$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height; "
                "$g = [System.Drawing.Graphics]::FromImage($bmp); "
                "$g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size); "
                f"$bmp.Save('{str(dest)}', [System.Drawing.Imaging.ImageFormat]::Png); "
                "$g.Dispose(); $bmp.Dispose()"
            )
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                timeout=15,
                check=False,
            )
            return res.returncode == 0 and dest.is_file()
    except Exception:
        return False
    return False


def terminate_process_tree(proc: subprocess.Popen, target_os: str) -> None:
    if target_os == "win32":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return

    pids = get_descendant_pids_posix(proc.pid)
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except OSError:
        for pid in pids:
            try:
                os.kill(pid, signal.SIGTERM)
            except OSError:
                pass

    deadline = time.time() + 10
    while time.time() < deadline:
        if proc.poll() is not None:
            break
        time.sleep(0.2)

    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except OSError:
        for pid in get_descendant_pids_posix(proc.pid):
            try:
                os.kill(pid, signal.SIGKILL)
            except OSError:
                pass


def extract_workspace_log_errors(workspace_dir: pathlib.Path) -> list[str]:
    log_file = workspace_dir / ".metadata" / ".log"
    if not log_file.is_file():
        return []
    # Eclipse IStatus.ERROR entries start with: !ENTRY <pluginId> 4 <code> <timestamp>
    pattern = re.compile(r"^!ENTRY\s+\S+\s+4\s+.*$", re.M)
    return pattern.findall(log_file.read_text(encoding="utf-8", errors="replace"))


def build_launch_command(
    root: pathlib.Path, target_os: str, launch_arg: str
) -> tuple[list[str], dict[str, str]]:
    env = os.environ.copy()
    if target_os != "win32":
        return ["bash", str(root / "bnd.sh"), "run", launch_arg], env

    # On Windows, calling "bash" from Python can resolve to System32\bash.exe (WSL).
    # Invoke Java/bnd directly with the same XML entity limits that bnd.sh sets.
    xml_opts = "-Djdk.xml.maxGeneralEntitySizeLimit=0 -Djdk.xml.totalEntitySizeLimit=0"
    existing = env.get("JAVA_TOOL_OPTIONS", "").strip()
    env["JAVA_TOOL_OPTIONS"] = f"{existing} {xml_opts}".strip()

    bnd_jar = env.get("BND_JAR", "").strip()
    if bnd_jar:
        java_home = env.get("JAVA_HOME", "").strip()
        java_bin = (
            str(pathlib.Path(java_home) / "bin" / "java.exe")
            if java_home and (pathlib.Path(java_home) / "bin" / "java.exe").is_file()
            else "java"
        )
        return [java_bin, "-jar", bnd_jar, "run", launch_arg], env

    return ["bnd", "run", launch_arg], env


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", help="Release folder name, e.g. epp.2026-12")
    parser.add_argument("package", help="Product folder name, e.g. java")
    parser.add_argument("os", choices=["linux", "win32", "macosx"], help="Target OS")
    parser.add_argument("result_json", help="Output path for JSON result")
    parser.add_argument("--screenshot", default="", help="Optional PNG path for UI screenshot")
    parser.add_argument("--timeout", type=float, default=300.0, help="Launch timeout in seconds")
    args = parser.parse_args()

    root = pathlib.Path(__file__).resolve().parents[2]
    release_dir = root / args.release
    pkg_dir = release_dir / args.package
    bndrun = pkg_dir / f"{args.package}.{args.os}.bndrun"
    if not bndrun.is_file():
        print(f"Missing launch file: {bndrun}", file=sys.stderr)
        return 2

    # Start from a clean workspace and configuration area
    workspace_dir = pkg_dir / "workspace"
    generated_dir = pkg_dir / "generated"
    shutil.rmtree(workspace_dir, ignore_errors=True)
    shutil.rmtree(generated_dir, ignore_errors=True)

    log_path = release_dir / "launch-ui.log"
    tmpdir = pathlib.Path(tempfile.mkdtemp(prefix="ui-verify-"))
    probe_bin = None
    if args.os == "macosx":
        probe_bin = compile_macos_probe(tmpdir)

    cmd, env = build_launch_command(root, args.os, f"{args.package}/{bndrun.name}")
    popen_kwargs: dict = {
        "cwd": str(release_dir),
        "stdin": subprocess.DEVNULL,
        "env": env,
    }
    if args.os == "win32":
        popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        popen_kwargs["start_new_session"] = True

    start = time.time()
    deadline = start + args.timeout
    window_info: dict | None = None
    ui_rc = 1
    ui_s = -1.0
    early_exit_code: int | None = None

    with open(log_path, "wb") as log_fh:
        popen_kwargs["stdout"] = log_fh
        popen_kwargs["stderr"] = subprocess.STDOUT
        proc = subprocess.Popen(cmd, **popen_kwargs)
        try:
            while time.time() < deadline:
                rc = proc.poll()
                if rc is not None:
                    early_exit_code = rc
                    break

                if args.os == "linux":
                    window_info = find_window_linux()
                elif args.os == "win32":
                    window_info = find_window_win32()
                else:
                    assert probe_bin is not None
                    window_info = find_window_macos(probe_bin, proc.pid)

                if window_info is not None:
                    ui_s = round(time.time() - start, 1)
                    # Let the workbench settle briefly and confirm it stays alive
                    time.sleep(3.0)
                    if proc.poll() is not None:
                        early_exit_code = proc.returncode
                        window_info = None
                    else:
                        ui_rc = 0
                        if args.screenshot:
                            capture_screenshot(args.os, pathlib.Path(args.screenshot))
                    break

                time.sleep(1.0)
        finally:
            terminate_process_tree(proc, args.os)
            shutil.rmtree(tmpdir, ignore_errors=True)

    log_text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.is_file() else ""
    bundle_exceptions = len(re.findall(r"BundleException", log_text))
    workspace_initialized = (workspace_dir / ".metadata").is_dir()
    log_error_entries = extract_workspace_log_errors(workspace_dir)
    log_errors = len(log_error_entries)
    if log_error_entries:
        print("Workspace .metadata/.log severity-4 entries:", file=sys.stderr)
        for entry in log_error_entries:
            print(f"  {entry}", file=sys.stderr)

    result = {
        "release": args.release,
        "package": args.package,
        "os": args.os,
        "ui_rc": ui_rc,
        "ui_s": ui_s,
        "window_title": (window_info or {}).get("title", ""),
        "window_size": (
            f"{window_info['width']}x{window_info['height']}" if window_info else ""
        ),
        "workspace_initialized": workspace_initialized,
        "bundle_exceptions": bundle_exceptions,
        "log_errors": log_errors,
        "early_exit_code": early_exit_code,
    }

    out_path = pathlib.Path(args.result_json)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result) + "\n", encoding="utf-8")
    print(json.dumps(result))

    ok = ui_rc == 0 and workspace_initialized and bundle_exceptions == 0
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
