"""Prints the seconds until a local TCP port accepts connections; exit 1 on timeout."""
import socket
import sys
import time

port = int(sys.argv[1])
deadline = time.time() + float(sys.argv[2])
start = time.time()
while True:
    try:
        socket.create_connection(("127.0.0.1", port), timeout=2).close()
        break
    except OSError:
        if time.time() > deadline:
            print("-1")
            sys.exit(1)
        time.sleep(0.05)
print("%.1f" % (time.time() - start))
