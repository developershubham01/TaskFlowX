import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { zodResolver } from '@hookform/resolvers/zod';
import { Eye, EyeOff } from 'lucide-react';
import { authApi } from '../api/endpoints';
import { ApiError } from '../api/client';
import { BrandLogo } from '../components/BrandLogo';
import { useAuthStore } from '../stores/authStore';

const registerSchema = z.object({
  full_name: z
    .string()
    .min(2, 'Full name must be at least 2 characters')
    .max(120),
  username: z
    .string()
    .min(3, 'Username must be at least 3 characters')
    .max(50)
    .regex(
      /^[a-zA-Z0-9_-]+$/,
      'Only letters, numbers, underscores, and hyphens',
    ),
  email: z.string().email('Enter a valid email address'),
  password: z
    .string()
    .min(10, 'Password must be at least 10 characters')
    .regex(/[A-Z]/, 'Include at least one uppercase letter')
    .regex(/[a-z]/, 'Include at least one lowercase letter')
    .regex(/[0-9]/, 'Include at least one number'),
});

type RegisterValues = z.infer<typeof registerSchema>;

function getPasswordStrength(pw: string): {
  label: string;
  score: number;
  color: string;
} {
  let score = 0;
  if (pw.length >= 10) score += 1;
  if (/[A-Z]/.test(pw) && /[a-z]/.test(pw)) score += 1;
  if (/[0-9]/.test(pw)) score += 1;
  if (/[^a-zA-Z0-9]/.test(pw) || pw.length >= 14) score += 1;

  if (score <= 1) return { label: 'Weak', score, color: 'bg-red-500' };
  if (score === 2) return { label: 'Fair', score, color: 'bg-amber-500' };
  if (score === 3) return { label: 'Good', score, color: 'bg-indigo-500' };
  return { label: 'Strong', score, color: 'bg-green-500' };
}

export default function RegisterPage() {
  const navigate = useNavigate();
  const { setSession } = useAuthStore();
  const [showPassword, setShowPassword] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);

  const {
    register,
    watch,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<RegisterValues>({
    resolver: zodResolver(registerSchema),
  });

  const pwValue = watch('password') ?? '';
  const strength = getPasswordStrength(pwValue);

  const onSubmit = async (values: RegisterValues) => {
    setServerError(null);
    try {
      const resp = await authApi.register(values);
      setSession(resp.user, resp.access_token);
      navigate('/overview', { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        setServerError(err.message);
      } else {
        setServerError('Registration failed. Please try again.');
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
              Create your TaskFlowX account
            </h1>
            <p className="text-xs text-[var(--tfx-text-secondary)]">
              Start orchestrating distributed DAG pipelines
            </p>
          </div>
        </div>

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
              htmlFor="reg-fullname"
              className="block text-sm font-medium text-[var(--tfx-text-secondary)]"
            >
              Full name
            </label>
            <input
              id="reg-fullname"
              type="text"
              autoComplete="name"
              {...register('full_name')}
              className="mt-1.5 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-2 text-sm text-[var(--tfx-text-primary)] focus:border-indigo-500 focus:outline-none"
            />
            {errors.full_name ? (
              <p className="mt-1 text-xs text-red-400">
                {errors.full_name.message}
              </p>
            ) : null}
          </div>

          <div>
            <label
              htmlFor="reg-username"
              className="block text-sm font-medium text-[var(--tfx-text-secondary)]"
            >
              Username
            </label>
            <input
              id="reg-username"
              type="text"
              autoComplete="username"
              {...register('username')}
              className="mt-1.5 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-2 text-sm text-[var(--tfx-text-primary)] focus:border-indigo-500 focus:outline-none"
            />
            {errors.username ? (
              <p className="mt-1 text-xs text-red-400">
                {errors.username.message}
              </p>
            ) : null}
          </div>

          <div>
            <label
              htmlFor="reg-email"
              className="block text-sm font-medium text-[var(--tfx-text-secondary)]"
            >
              Email
            </label>
            <input
              id="reg-email"
              type="email"
              autoComplete="email"
              {...register('email')}
              className="mt-1.5 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-2 text-sm text-[var(--tfx-text-primary)] focus:border-indigo-500 focus:outline-none"
            />
            {errors.email ? (
              <p className="mt-1 text-xs text-red-400">
                {errors.email.message}
              </p>
            ) : null}
          </div>

          <div>
            <label
              htmlFor="reg-password"
              className="block text-sm font-medium text-[var(--tfx-text-secondary)]"
            >
              Password
            </label>
            <div className="relative mt-1.5">
              <input
                id="reg-password"
                type={showPassword ? 'text' : 'password'}
                autoComplete="new-password"
                {...register('password')}
                className="w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] py-2 pl-3 pr-10 text-sm text-[var(--tfx-text-primary)] focus:border-indigo-500 focus:outline-none"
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
            {pwValue ? (
              <div className="mt-2">
                <div className="flex gap-1">
                  {[1, 2, 3, 4].map((step) => (
                    <span
                      key={step}
                      className={`h-1.5 flex-1 rounded-full ${
                        step <= strength.score
                          ? strength.color
                          : 'bg-[var(--tfx-bg-elevated)]'
                      }`}
                    />
                  ))}
                </div>
                <p className="mt-1 text-xs text-[var(--tfx-text-secondary)]">
                  Strength: {strength.label}
                </p>
              </div>
            ) : null}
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
            {isSubmitting ? 'Creating account...' : 'Create account'}
          </button>
        </form>

        <p className="mt-6 text-center text-sm text-[var(--tfx-text-secondary)]">
          Already have an account?{' '}
          <Link
            to="/login"
            className="font-medium text-indigo-400 hover:text-indigo-300"
          >
            Sign in
          </Link>
        </p>
      </div>
    </main>
  );
}
