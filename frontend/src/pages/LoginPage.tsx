import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { zodResolver } from '@hookform/resolvers/zod';
import { Eye, EyeOff, Lock, Mail } from 'lucide-react';
import { authApi } from '../api/endpoints';
import { ApiError } from '../api/client';
import { BrandLogo } from '../components/BrandLogo';
import { useAuthStore } from '../stores/authStore';

const loginSchema = z.object({
  email: z.string().email('Enter a valid email address'),
  password: z.string().min(1, 'Password is required'),
});

type LoginValues = z.infer<typeof loginSchema>;

export default function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { setSession, sessionExpired } = useAuthStore();
  const [showPassword, setShowPassword] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);

  const from =
    (location.state as { from?: { pathname?: string } } | null)?.from
      ?.pathname ?? '/overview';

  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
  });

  const onSubmit = async (values: LoginValues) => {
    setServerError(null);
    try {
      const resp = await authApi.login(values);
      setSession(resp.user, resp.access_token);
      navigate(from, { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        setServerError(err.message);
      } else {
        setServerError('Unable to sign in right now. Please try again.');
      }
    }
  };

  return (
    <main className="flex min-h-screen items-center justify-center bg-[var(--tfx-bg-base)] px-4 py-10">
      <div className="w-full max-w-md rounded-2xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-8 shadow-xl">
        <div className="flex items-center gap-3">
          <BrandLogo className="h-9 w-9" />
          <div>
            <h1 className="text-xl font-semibold tracking-tight text-[var(--tfx-text-primary)]">
              TaskFlowX
            </h1>
            <p className="text-xs text-[var(--tfx-text-secondary)]">
              Distributed DAG Workflow Orchestrator
            </p>
          </div>
        </div>

        <h2 className="mt-6 text-lg font-medium text-[var(--tfx-text-primary)]">
          Sign in to your workspace
        </h2>

        {sessionExpired ? (
          <div
            className="mt-4 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3.5 py-2.5 text-sm text-amber-400"
            role="alert"
          >
            Your session expired. Sign in again to continue.
          </div>
        ) : null}

        {serverError ? (
          <div
            className="mt-4 rounded-lg border border-red-500/40 bg-red-500/10 px-3.5 py-2.5 text-sm text-red-400"
            role="alert"
          >
            {serverError}
          </div>
        ) : null}

        <form
          onSubmit={handleSubmit(onSubmit)}
          className="mt-5 space-y-4"
          noValidate
        >
          <div>
            <label
              htmlFor="login-email"
              className="block text-sm font-medium text-[var(--tfx-text-secondary)]"
            >
              Email
            </label>
            <div className="relative mt-1.5">
              <Mail
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--tfx-text-muted)]"
                aria-hidden="true"
              />
              <input
                id="login-email"
                type="email"
                autoComplete="email"
                placeholder="you@company.com"
                {...register('email')}
                className="w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] py-2 pl-9 pr-3 text-sm text-[var(--tfx-text-primary)] placeholder:text-[var(--tfx-text-muted)] focus:border-indigo-500 focus:outline-none"
              />
            </div>
            {errors.email ? (
              <p className="mt-1 text-xs text-red-400">
                {errors.email.message}
              </p>
            ) : null}
          </div>

          <div>
            <label
              htmlFor="login-password"
              className="block text-sm font-medium text-[var(--tfx-text-secondary)]"
            >
              Password
            </label>
            <div className="relative mt-1.5">
              <Lock
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--tfx-text-muted)]"
                aria-hidden="true"
              />
              <input
                id="login-password"
                type={showPassword ? 'text' : 'password'}
                autoComplete="current-password"
                placeholder="••••••••••••"
                {...register('password')}
                className="w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] py-2 pl-9 pr-10 text-sm text-[var(--tfx-text-primary)] placeholder:text-[var(--tfx-text-muted)] focus:border-indigo-500 focus:outline-none"
              />
              <button
                type="button"
                onClick={() => setShowPassword((v) => !v)}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded p-1 text-[var(--tfx-text-muted)] hover:text-[var(--tfx-text-primary)]"
                aria-label={showPassword ? 'Hide password' : 'Show password'}
              >
                {showPassword ? (
                  <EyeOff className="h-4 w-4" />
                ) : (
                  <Eye className="h-4 w-4" />
                )}
              </button>
            </div>
            {errors.password ? (
              <p className="mt-1 text-xs text-red-400">
                {errors.password.message}
              </p>
            ) : null}
          </div>

          <button
            type="submit"
            disabled={isSubmitting}
            className="w-full rounded-lg bg-indigo-600 py-2.5 text-sm font-medium text-white transition hover:bg-indigo-500 disabled:opacity-60"
          >
            {isSubmitting ? 'Signing in...' : 'Sign in'}
          </button>
        </form>

        <p className="mt-6 text-center text-sm text-[var(--tfx-text-secondary)]">
          New to TaskFlowX?{' '}
          <Link
            to="/register"
            className="font-medium text-indigo-400 hover:text-indigo-300"
          >
            Create an account
          </Link>
        </p>
      </div>
    </main>
  );
}
