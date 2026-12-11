package epp.launcher;

import java.util.Hashtable;
import java.util.concurrent.Callable;
import java.util.concurrent.CountDownLatch;

import org.eclipse.osgi.service.runnable.ApplicationLauncher;
import org.eclipse.osgi.service.runnable.ParameterizedRunnable;
import org.osgi.framework.BundleActivator;
import org.osgi.framework.BundleContext;

/**
 * Connects the Eclipse application model to bnd's launcher.
 *
 * <p>
 * org.eclipse.equinox.app hands the default application (the workbench) to an
 * {@link ApplicationLauncher} service, which normally is provided by
 * EclipseStarter. bnd's launcher does not provide it, so nothing ever runs the
 * application and the JVM just waits. This activator (run by bnd through the
 * {@code Embedded-Activator} header on the runpath) provides that service and
 * a {@code main.thread} callable, which bnd's launcher runs on the JVM main
 * thread.
 */
public class MainThreadBridge implements BundleActivator {

	private final CountDownLatch	launched	= new CountDownLatch(1);
	private volatile ParameterizedRunnable	runnable;
	private volatile Object			context;

	@Override
	public void start(BundleContext bc) {
		ApplicationLauncher launcher = new ApplicationLauncher() {
			@Override
			public void launch(ParameterizedRunnable r, Object c) {
				runnable = r;
				context = c;
				launched.countDown();
			}

			@Override
			public void shutdown() {
				// the application stops itself through the main thread callable
			}
		};
		bc.registerService(ApplicationLauncher.class, launcher, null);

		Hashtable<String, Object> props = new Hashtable<>();
		props.put("main.thread", Boolean.TRUE);
		bc.registerService(Callable.class, new Main(), props);
	}

	// bnd inspects the generic type, which a lambda would erase
	private class Main implements Callable<Integer> {
		@Override
		public Integer call() throws Exception {
			launched.await();
			runnable.run(context);
			return 0;
		}
	}

	@Override
	public void stop(BundleContext bc) {
		// services are unregistered by the framework
	}
}
