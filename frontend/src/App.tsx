import { useEffect, useState } from 'react';
import { fetchHealth, type Health } from './api/health';

type View = { health: Health | null; error: boolean; checking: boolean };
const labels = {
  ready: 'Services ready',
  degraded: 'Service degraded',
  not_ready: 'Services unavailable',
};

export default function App() {
  const [view, setView] = useState<View>({
    health: null,
    error: false,
    checking: true,
  });
  const [revision, setRevision] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    const timeout = window.setTimeout(() => controller.abort(), 5000);
    fetchHealth(controller.signal)
      .then((health) => {
        if (active) setView({ health, error: false, checking: false });
      })
      .catch(() => {
        if (active) setView({ health: null, error: true, checking: false });
      })
      .finally(() => window.clearTimeout(timeout));
    return () => {
      active = false;
      controller.abort();
      window.clearTimeout(timeout);
    };
  }, [revision]);

  function refresh() {
    setView({ health: null, error: false, checking: true });
    setRevision((previous) => previous + 1);
  }

  return (
    <main className="mx-auto max-w-4xl px-6 py-16">
      <header className="mb-12 flex items-center justify-between gap-4">
        <span className="text-xl font-bold tracking-tight">
          TaskFlow<span className="text-teal-300">X</span>
        </span>
        <span className="rounded-full border border-slate-700 px-3 py-1 text-sm text-slate-300">
          Local development
        </span>
      </header>
      <p className="mb-3 text-sm font-semibold uppercase tracking-widest text-teal-300">
        Service health
      </p>
      <h1 className="mb-4 text-4xl font-semibold tracking-tight">
        A foundation for reliable workflows.
      </h1>
      <p className="mb-10 max-w-2xl leading-relaxed text-slate-300">
        Check the services that will power TaskFlowX. Workflow creation and
        execution are not available yet.
      </p>
      <section
        aria-labelledby="health-heading"
        className="rounded-2xl border border-slate-700 bg-slate-900 p-6"
      >
        <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
          <h2 id="health-heading" className="text-xl font-medium">
            Infrastructure
          </h2>
          <button
            disabled={view.checking}
            onClick={refresh}
            className="rounded-lg bg-teal-300 px-4 py-2 font-semibold text-slate-950 hover:bg-teal-200 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-teal-300 disabled:opacity-50"
          >
            Refresh status
          </button>
        </div>
        <p role="status" aria-live="polite" className="mb-5 text-slate-200">
          {view.checking
            ? 'Checking services…'
            : view.error
              ? 'Unable to reach the API. Check that it is running, then try again.'
              : view.health
                ? labels[view.health.status]
                : ''}
        </p>
        {view.health && (
          <ul className="grid gap-3 sm:grid-cols-3">
            {Object.entries(view.health.dependencies).map(([name, status]) => (
              <li key={name} className="rounded-xl bg-slate-800 p-4">
                <span className="block font-medium">
                  {name === 'postgresql'
                    ? 'PostgreSQL'
                    : name === 'rabbitmq'
                      ? 'RabbitMQ'
                      : 'Redis'}
                </span>
                <span
                  className={`mt-2 block text-sm ${status === 'up' ? 'text-teal-300' : 'text-amber-300'}`}
                >
                  {status === 'up' ? 'Available' : 'Unavailable'}
                </span>
              </li>
            ))}
          </ul>
        )}
        {view.health?.status === 'degraded' && (
          <p className="mt-5 text-sm text-amber-200">
            Redis is unavailable. Durable dependencies are ready; caching and
            notifications are degraded.
          </p>
        )}
      </section>
      <p className="mt-6 text-sm text-slate-400">
        Status is checked on page load and when you refresh.
      </p>
    </main>
  );
}
