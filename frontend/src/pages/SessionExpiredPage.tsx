import { Link } from 'react-router-dom';
import { Clock } from 'lucide-react';

export default function SessionExpiredPage() {
  return (
    <main className="flex min-h-screen flex-col items-center justify-center bg-[var(--tfx-bg-base)] px-4 text-center">
      <div className="rounded-2xl border border-amber-500/30 bg-amber-500/10 p-4 text-amber-400">
        <Clock className="h-8 w-8" aria-hidden="true" />
      </div>
      <h1 className="mt-4 text-2xl font-semibold text-[var(--tfx-text-primary)]">
        Session Expired
      </h1>
      <p className="mt-2 max-w-md text-sm text-[var(--tfx-text-secondary)]">
        For your security, your authentication session has ended. Please sign in
        again to resume.
      </p>
      <Link
        to="/login"
        className="mt-6 rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-medium text-white hover:bg-indigo-500"
      >
        Sign in again
      </Link>
    </main>
  );
}
