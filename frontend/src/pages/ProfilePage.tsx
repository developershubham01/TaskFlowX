import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { z } from 'zod';
import { zodResolver } from '@hookform/resolvers/zod';
import { Eye, EyeOff, KeyRound, User as UserIcon } from 'lucide-react';
import { authApi } from '../api/endpoints';
import { ApiError } from '../api/client';
import { useToastStore } from '../components/ToastProvider';
import { useAuthStore } from '../stores/authStore';

const pwSchema = z
  .object({
    current_password: z.string().min(1, 'Current password is required'),
    new_password: z
      .string()
      .min(10, 'New password must be at least 10 characters')
      .regex(/[A-Z]/, 'Include an uppercase letter')
      .regex(/[a-z]/, 'Include a lowercase letter')
      .regex(/[0-9]/, 'Include a number'),
    confirm_password: z.string(),
  })
  .refine((v) => v.new_password === v.confirm_password, {
    message: 'Passwords do not match',
    path: ['confirm_password'],
  });

type PwValues = z.infer<typeof pwSchema>;

export default function ProfilePage() {
  const navigate = useNavigate();
  const { user, activeRole, clearSession } = useAuthStore();
  const pushToast = useToastStore((s) => s.push);
  const [showPw, setShowPw] = useState(false);

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<PwValues>({
    resolver: zodResolver(pwSchema),
  });

  const onSubmit = async (values: PwValues) => {
    try {
      await authApi.changePassword({
        current_password: values.current_password,
        new_password: values.new_password,
      });
      reset();
      pushToast({
        variant: 'success',
        title: 'Password updated',
        description:
          'All active sessions were revoked. Please sign in with your new password.',
      });
      clearSession();
      navigate('/login', { replace: true });
    } catch (err) {
      pushToast({
        variant: 'error',
        title: 'Failed to change password',
        description: err instanceof ApiError ? err.message : 'Unexpected error',
      });
    }
  };

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <section className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-6">
        <div className="flex items-center gap-3">
          <div className="rounded-lg bg-indigo-500/15 p-2.5 text-indigo-400">
            <UserIcon className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h1 className="text-lg font-semibold text-[var(--tfx-text-primary)]">
              Account Profile
            </h1>
            <p className="text-sm text-[var(--tfx-text-secondary)]">
              Authenticated identity and workspace role details
            </p>
          </div>
        </div>

        <dl className="mt-6 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] p-3.5">
            <dt className="text-xs text-[var(--tfx-text-muted)]">Full Name</dt>
            <dd className="mt-1 text-sm font-medium text-[var(--tfx-text-primary)]">
              {user?.full_name ?? '—'}
            </dd>
          </div>
          <div className="rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] p-3.5">
            <dt className="text-xs text-[var(--tfx-text-muted)]">Username</dt>
            <dd className="mt-1 font-mono text-sm text-[var(--tfx-text-primary)]">
              {user?.username ?? '—'}
            </dd>
          </div>
          <div className="rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] p-3.5">
            <dt className="text-xs text-[var(--tfx-text-muted)]">Email</dt>
            <dd className="mt-1 text-sm text-[var(--tfx-text-primary)]">
              {user?.email ?? '—'}
            </dd>
          </div>
          <div className="rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] p-3.5">
            <dt className="text-xs text-[var(--tfx-text-muted)]">
              Workspace Role
            </dt>
            <dd className="mt-1 text-sm font-medium capitalize text-indigo-400">
              {user?.is_superuser ? 'Superuser' : (activeRole ?? 'None')}
            </dd>
          </div>
        </dl>
      </section>

      <section className="rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-6">
        <div className="flex items-center gap-3">
          <div className="rounded-lg bg-violet-500/15 p-2.5 text-violet-400">
            <KeyRound className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <h2 className="text-base font-semibold text-[var(--tfx-text-primary)]">
              Change Password
            </h2>
            <p className="text-sm text-[var(--tfx-text-secondary)]">
              Updating your password revokes all existing refresh sessions.
            </p>
          </div>
        </div>

        <form
          onSubmit={handleSubmit(onSubmit)}
          className="mt-5 max-w-md space-y-4"
          noValidate
        >
          <div>
            <label
              htmlFor="cp-current"
              className="block text-sm font-medium text-[var(--tfx-text-secondary)]"
            >
              Current Password
            </label>
            <input
              id="cp-current"
              type={showPw ? 'text' : 'password'}
              {...register('current_password')}
              className="mt-1.5 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-2 text-sm text-[var(--tfx-text-primary)] focus:border-indigo-500 focus:outline-none"
            />
            {errors.current_password ? (
              <p className="mt-1 text-xs text-red-400">
                {errors.current_password.message}
              </p>
            ) : null}
          </div>

          <div>
            <label
              htmlFor="cp-new"
              className="block text-sm font-medium text-[var(--tfx-text-secondary)]"
            >
              New Password
            </label>
            <div className="relative mt-1.5">
              <input
                id="cp-new"
                type={showPw ? 'text' : 'password'}
                {...register('new_password')}
                className="w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] py-2 pl-3 pr-10 text-sm text-[var(--tfx-text-primary)] focus:border-indigo-500 focus:outline-none"
              />
              <button
                type="button"
                onClick={() => setShowPw((v) => !v)}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[var(--tfx-text-muted)]"
                aria-label={showPw ? 'Hide passwords' : 'Show passwords'}
              >
                {showPw ? (
                  <EyeOff className="h-4 w-4" />
                ) : (
                  <Eye className="h-4 w-4" />
                )}
              </button>
            </div>
            {errors.new_password ? (
              <p className="mt-1 text-xs text-red-400">
                {errors.new_password.message}
              </p>
            ) : null}
          </div>

          <div>
            <label
              htmlFor="cp-confirm"
              className="block text-sm font-medium text-[var(--tfx-text-secondary)]"
            >
              Confirm New Password
            </label>
            <input
              id="cp-confirm"
              type={showPw ? 'text' : 'password'}
              {...register('confirm_password')}
              className="mt-1.5 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-2 text-sm text-[var(--tfx-text-primary)] focus:border-indigo-500 focus:outline-none"
            />
            {errors.confirm_password ? (
              <p className="mt-1 text-xs text-red-400">
                {errors.confirm_password.message}
              </p>
            ) : null}
          </div>

          <button
            type="submit"
            disabled={isSubmitting}
            className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-60"
          >
            {isSubmitting ? 'Updating...' : 'Update Password'}
          </button>
        </form>
      </section>
    </div>
  );
}
