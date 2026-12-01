import { Link } from 'react-router-dom';
import { ShieldAlert } from 'lucide-react';

export default function UnauthorizedPage() {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center px-4 text-center">
      <div className="rounded-2xl border border-red-500/30 bg-red-500/10 p-4 text-red-400">
        <ShieldAlert className="h-8 w-8" aria-hidden="true" />
      </div>
      <h1 className="mt-4 text-2xl font-semibold text-[var(--tfx-text-primary)]">
        Access Restricted
      </h1>
      <p className="mt-2 max-w-md text-sm text-[var(--tfx-text-secondary)]">
        Your current workspace role does not include permission to view or
        modify this resource.
      </p>
      <Link
        to="/overview"
        className="mt-6 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500"
      >
        Return to Overview
      </Link>
    </div>
  );
}
