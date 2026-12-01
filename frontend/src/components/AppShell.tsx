import { useEffect, useMemo, useState } from 'react';
import {
  Link,
  NavLink,
  Outlet,
  useLocation,
  useNavigate,
} from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  BarChart3,
  Bell,
  CalendarClock,
  ChevronLeft,
  ChevronRight,
  Cpu,
  FileText,
  GitBranch,
  History,
  LayoutDashboard,
  Layers,
  LogOut,
  Menu,
  Moon,
  Plus,
  ScrollText,
  Settings,
  ShieldCheck,
  Sun,
  User,
  Users,
  Workflow,
  X,
} from 'lucide-react';
import { authApi, monitoringApi, workspacesApi } from '../api/endpoints';
import { ApiError } from '../api/client';
import { useActiveWorkspace } from '../hooks/useWorkspace';
import { useWebSocketStream } from '../hooks/useWebSocketStream';
import { isAdminRole } from '../lib/rbac';
import { useAuthStore } from '../stores/authStore';
import { useNotificationStore } from '../stores/notificationStore';
import { useUiStore } from '../stores/uiStore';
import { BrandLogo } from './BrandLogo';
import { useToastStore } from './ToastProvider';
import type { WsConnectionStatus } from '../lib/wsClient';

interface NavItem {
  to: string;
  label: string;
  icon: typeof LayoutDashboard;
  adminOnly?: boolean;
  requiresAudit?: boolean;
}

const NAV_ITEMS: NavItem[] = [
  { to: '/overview', label: 'Overview', icon: LayoutDashboard },
  { to: '/workflows', label: 'Workflows', icon: Workflow },
  { to: '/builder', label: 'Workflow Builder', icon: GitBranch },
  { to: '/executions', label: 'Executions', icon: History },
  { to: '/schedules', label: 'Schedules', icon: CalendarClock },
  { to: '/workers', label: 'Workers', icon: Cpu, adminOnly: true },
  { to: '/queues', label: 'Message Queues', icon: Layers, adminOnly: true },
  { to: '/analytics', label: 'Analytics', icon: BarChart3 },
  { to: '/logs', label: 'Execution Logs', icon: ScrollText },
  { to: '/monitoring', label: 'System Monitoring', icon: Activity },
  { to: '/audit', label: 'Audit Logs', icon: ShieldCheck, requiresAudit: true },
  { to: '/team', label: 'Team Management', icon: Users },
  { to: '/settings', label: 'Settings', icon: Settings },
];

function ConnectionPill({ status }: { status: WsConnectionStatus }) {
  const cfg =
    status === 'connected'
      ? {
          dot: 'bg-green-500',
          text: 'Connected',
          title: 'Live WebSocket stream active',
        }
      : status === 'reconnecting'
        ? {
            dot: 'bg-amber-500 animate-pulse',
            text: 'Reconnecting',
            title: 'Reconnecting to live stream',
          }
        : status === 'synchronizing'
          ? {
              dot: 'bg-indigo-500 animate-pulse',
              text: 'Synchronizing',
              title: 'Replaying missed events',
            }
          : {
              dot: 'bg-zinc-500',
              text: 'Disconnected',
              title: 'Live stream offline',
            };

  return (
    <div
      className="hidden items-center gap-2 rounded-full border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-2.5 py-1 text-xs text-[var(--tfx-text-secondary)] sm:inline-flex"
      title={cfg.title}
      aria-live="polite"
    >
      <span className={`h-2 w-2 rounded-full ${cfg.dot}`} aria-hidden="true" />
      <span>{cfg.text}</span>
    </div>
  );
}

export default function AppShell() {
  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const pushToast = useToastStore((s) => s.push);

  const { user, clearSession, setActiveWorkspace } = useAuthStore();
  const { workspaces, activeWorkspaceId, activeRole, can } =
    useActiveWorkspace();
  const { theme, toggleTheme, sidebarCollapsed, toggleSidebar } = useUiStore();
  const {
    items: notifications,
    hydrateFromServer,
    markRead,
    markAllRead,
    clear: clearNotifications,
  } = useNotificationStore();
  const addNotification = useNotificationStore((s) => s.addFromEvent);

  const notificationsQuery = useQuery({
    queryKey: ['monitoring', 'notifications', user?.id],
    queryFn: () => monitoringApi.listNotifications({ limit: 50 }),
    enabled: Boolean(user?.id),
    staleTime: 15_000,
  });

  useEffect(() => {
    if (notificationsQuery.data) {
      hydrateFromServer(notificationsQuery.data);
    }
  }, [notificationsQuery.data, hydrateFromServer]);

  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [userMenuOpen, setUserMenuOpen] = useState(false);
  const [createWsOpen, setCreateWsOpen] = useState(false);
  const [newWsName, setNewWsName] = useState('');
  const [newWsSlug, setNewWsSlug] = useState('');

  const isAdmin = Boolean(user?.is_superuser) || isAdminRole(activeRole);
  const visibleNav = useMemo(
    () =>
      NAV_ITEMS.filter((item) => {
        if (item.adminOnly && !isAdmin) return false;
        if (item.requiresAudit && !can('audit:read')) return false;
        return true;
      }),
    [isAdmin, can],
  );

  const wsStatus = useWebSocketStream({
    enabled: Boolean(activeWorkspaceId),
    scope: 'workspace',
    resourceId: activeWorkspaceId,
    onEvent: (frame) => {
      addNotification(frame);
      if (
        frame.event_type?.startsWith('workflow.') ||
        frame.event_type?.startsWith('task.')
      ) {
        void queryClient.invalidateQueries({ queryKey: ['runs'] });
        void queryClient.invalidateQueries({ queryKey: ['monitoring'] });
      }
    },
    onResync: () => {
      void queryClient.invalidateQueries({ queryKey: ['runs'] });
      void queryClient.invalidateQueries({ queryKey: ['monitoring'] });
    },
  });

  const createWsMutation = useMutation({
    mutationFn: () =>
      workspacesApi.create({
        name: newWsName.trim(),
        slug: newWsSlug.trim().toLowerCase(),
      }),
    onSuccess: (ws) => {
      void queryClient.invalidateQueries({ queryKey: ['workspaces'] });
      setActiveWorkspace(ws.id, 'owner');
      setCreateWsOpen(false);
      setNewWsName('');
      setNewWsSlug('');
      pushToast({
        variant: 'success',
        title: 'Workspace created',
        description: ws.name,
      });
    },
    onError: (err) => {
      pushToast({
        variant: 'error',
        title: 'Could not create workspace',
        description: err instanceof ApiError ? err.message : 'Unexpected error',
      });
    },
  });

  const handleLogout = async () => {
    try {
      await authApi.logout();
    } catch {
      // Clear local session regardless
    }
    clearSession();
    clearNotifications();
    queryClient.clear();
    navigate('/login', { replace: true });
  };

  const unreadCount = notifications.filter((n) => !n.read).length;

  const breadcrumbs = useMemo(() => {
    const segs = location.pathname.split('/').filter(Boolean);
    return segs.map((seg, idx) => ({
      label: seg.length > 20 ? `${seg.slice(0, 8)}…` : seg.replace(/-/g, ' '),
      to: `/${segs.slice(0, idx + 1).join('/')}`,
    }));
  }, [location.pathname]);

  const renderNavLinks = (onNavigate?: () => void) => (
    <nav
      className="flex-1 space-y-1 overflow-y-auto px-2.5 py-3"
      aria-label="Main navigation"
    >
      {visibleNav.map((item) => {
        const Icon = item.icon;
        return (
          <NavLink
            key={item.to}
            to={item.to}
            onClick={onNavigate}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition ${
                isActive
                  ? 'bg-indigo-600/15 text-indigo-400'
                  : 'text-[var(--tfx-text-secondary)] hover:bg-[var(--tfx-bg-elevated)] hover:text-[var(--tfx-text-primary)]'
              }`
            }
            title={sidebarCollapsed ? item.label : undefined}
          >
            <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
            {!sidebarCollapsed ? (
              <span className="truncate">{item.label}</span>
            ) : null}
          </NavLink>
        );
      })}
    </nav>
  );

  return (
    <div className="flex min-h-screen bg-[var(--tfx-bg-base)] text-[var(--tfx-text-primary)]">
      {/* Desktop Sidebar */}
      <aside
        className={`hidden border-r border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] transition-all duration-200 md:flex md:flex-col ${
          sidebarCollapsed ? 'md:w-16' : 'md:w-60'
        }`}
      >
        <div className="flex h-14 items-center justify-between border-b border-[var(--tfx-border-subtle)] px-3.5">
          <Link
            to="/overview"
            className="flex items-center gap-2.5 overflow-hidden"
          >
            <BrandLogo className="h-7 w-7 shrink-0" />
            {!sidebarCollapsed ? (
              <span className="truncate text-base font-semibold tracking-tight">
                TaskFlowX
              </span>
            ) : null}
          </Link>
          <button
            type="button"
            onClick={toggleSidebar}
            className="rounded-md p-1 text-[var(--tfx-text-muted)] hover:bg-[var(--tfx-bg-elevated)] hover:text-[var(--tfx-text-primary)]"
            aria-label={
              sidebarCollapsed ? 'Expand sidebar' : 'Collapse sidebar'
            }
          >
            {sidebarCollapsed ? (
              <ChevronRight className="h-4 w-4" />
            ) : (
              <ChevronLeft className="h-4 w-4" />
            )}
          </button>
        </div>

        {renderNavLinks()}
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen ? (
        <div
          className="fixed inset-0 z-50 flex md:hidden"
          role="dialog"
          aria-modal="true"
        >
          <div
            className="fixed inset-0 bg-black/60"
            onClick={() => setMobileOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 flex w-64 flex-col border-r border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)]">
            <div className="flex h-14 items-center justify-between border-b border-[var(--tfx-border-subtle)] px-4">
              <div className="flex items-center gap-2">
                <BrandLogo className="h-7 w-7" />
                <span className="font-semibold">TaskFlowX</span>
              </div>
              <button
                type="button"
                onClick={() => setMobileOpen(false)}
                className="rounded p-1 text-[var(--tfx-text-muted)]"
                aria-label="Close navigation menu"
              >
                <X className="h-5 w-5" />
              </button>
            </div>
            {renderNavLinks(() => setMobileOpen(false))}
          </aside>
        </div>
      ) : null}

      {/* Main Content Area */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)]/95 px-4 backdrop-blur">
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="rounded-md p-1.5 text-[var(--tfx-text-secondary)] hover:bg-[var(--tfx-bg-elevated)] md:hidden"
              aria-label="Open navigation menu"
            >
              <Menu className="h-5 w-5" />
            </button>

            {/* Workspace Switcher */}
            <div className="flex items-center gap-1.5">
              <select
                aria-label="Active workspace"
                value={activeWorkspaceId ?? ''}
                onChange={(e) => {
                  clearNotifications();
                  void queryClient.invalidateQueries();
                  setActiveWorkspace(e.target.value || null, null);
                }}
                className="max-w-[180px] rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-2.5 py-1.5 text-xs font-medium text-[var(--tfx-text-primary)] focus:border-indigo-500 focus:outline-none"
              >
                {workspaces.length === 0 ? (
                  <option value="">No workspace</option>
                ) : null}
                {workspaces.map((ws) => (
                  <option key={ws.id} value={ws.id}>
                    {ws.name}
                  </option>
                ))}
              </select>
              <button
                type="button"
                onClick={() => setCreateWsOpen(true)}
                className="rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] p-1.5 text-[var(--tfx-text-secondary)] hover:text-[var(--tfx-text-primary)]"
                title="Create workspace"
                aria-label="Create workspace"
              >
                <Plus className="h-3.5 w-3.5" />
              </button>
            </div>

            {/* Breadcrumbs */}
            <nav
              aria-label="Breadcrumb"
              className="hidden items-center gap-1.5 text-xs lg:flex"
            >
              <span className="text-[var(--tfx-text-muted)]">/</span>
              {breadcrumbs.map((b, i) => (
                <span key={b.to} className="flex items-center gap-1.5">
                  {i > 0 ? (
                    <span className="text-[var(--tfx-text-muted)]">/</span>
                  ) : null}
                  <Link
                    to={b.to}
                    className="capitalize text-[var(--tfx-text-secondary)] hover:text-[var(--tfx-text-primary)]"
                  >
                    {b.label}
                  </Link>
                </span>
              ))}
            </nav>
          </div>

          <div className="flex items-center gap-2">
            <ConnectionPill status={wsStatus} />

            {/* Theme Switcher */}
            <button
              type="button"
              onClick={toggleTheme}
              className="rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] p-2 text-[var(--tfx-text-secondary)] hover:text-[var(--tfx-text-primary)]"
              aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
              title={`Theme: ${theme}`}
            >
              {theme === 'dark' ? (
                <Sun className="h-4 w-4" />
              ) : (
                <Moon className="h-4 w-4" />
              )}
            </button>

            {/* Notifications */}
            <div className="relative">
              <button
                type="button"
                onClick={() => {
                  setNotifOpen((v) => !v);
                  setUserMenuOpen(false);
                }}
                className="relative rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] p-2 text-[var(--tfx-text-secondary)] hover:text-[var(--tfx-text-primary)]"
                aria-label="Notifications"
              >
                <Bell className="h-4 w-4" />
                {unreadCount > 0 ? (
                  <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-indigo-600 px-1 text-[10px] font-semibold text-white">
                    {unreadCount}
                  </span>
                ) : null}
              </button>

              {notifOpen ? (
                <div className="absolute right-0 mt-2 w-80 rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-3 shadow-xl">
                  <div className="flex items-center justify-between border-b border-[var(--tfx-border-subtle)] pb-2">
                    <span className="text-xs font-semibold">Live Activity</span>
                    <button
                      type="button"
                      onClick={() => {
                        markAllRead();
                        void monitoringApi
                          .markAllNotificationsRead()
                          .catch(() => {});
                      }}
                      className="text-xs text-indigo-400 hover:text-indigo-300"
                    >
                      Mark all read
                    </button>
                  </div>
                  <div className="mt-2 max-h-72 space-y-1.5 overflow-y-auto">
                    {notifications.length === 0 ? (
                      <p className="py-6 text-center text-xs text-[var(--tfx-text-muted)]">
                        No live events captured in this session yet.
                      </p>
                    ) : (
                      notifications.map((n) => (
                        <button
                          key={n.id}
                          type="button"
                          onClick={() => {
                            markRead(n.id);
                            void monitoringApi
                              .markNotificationRead(n.id)
                              .catch(() => {});
                            setNotifOpen(false);
                            if (n.runId) navigate(`/runs/${n.runId}`);
                          }}
                          className={`w-full rounded-lg p-2 text-left text-xs transition hover:bg-[var(--tfx-bg-elevated)] ${
                            n.read ? 'opacity-65' : 'bg-indigo-500/5'
                          }`}
                        >
                          <div className="font-medium text-[var(--tfx-text-primary)]">
                            {n.title}
                          </div>
                          <div className="mt-0.5 text-[var(--tfx-text-secondary)]">
                            {n.description}
                          </div>
                        </button>
                      ))
                    )}
                  </div>
                </div>
              ) : null}
            </div>

            {/* User Profile Dropdown */}
            <div className="relative">
              <button
                type="button"
                onClick={() => {
                  setUserMenuOpen((v) => !v);
                  setNotifOpen(false);
                }}
                className="flex items-center gap-2 rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-2.5 py-1.5 text-xs font-medium text-[var(--tfx-text-primary)]"
                aria-label="User menu"
              >
                <User className="h-3.5 w-3.5 text-indigo-400" />
                <span className="hidden sm:inline">
                  {user?.username ?? 'Account'}
                </span>
              </button>

              {userMenuOpen ? (
                <div className="absolute right-0 mt-2 w-52 rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-1.5 shadow-xl">
                  <div className="border-b border-[var(--tfx-border-subtle)] px-3 py-2 text-xs">
                    <div className="font-medium text-[var(--tfx-text-primary)]">
                      {user?.full_name}
                    </div>
                    <div className="truncate text-[var(--tfx-text-muted)]">
                      {user?.email}
                    </div>
                  </div>
                  <Link
                    to="/profile"
                    onClick={() => setUserMenuOpen(false)}
                    className="mt-1 flex items-center gap-2 rounded-lg px-3 py-2 text-xs text-[var(--tfx-text-secondary)] hover:bg-[var(--tfx-bg-elevated)] hover:text-[var(--tfx-text-primary)]"
                  >
                    <FileText className="h-3.5 w-3.5" />
                    Profile & Password
                  </Link>
                  <button
                    type="button"
                    onClick={() => void handleLogout()}
                    className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-xs text-red-400 hover:bg-red-500/10"
                  >
                    <LogOut className="h-3.5 w-3.5" />
                    Sign out
                  </button>
                </div>
              ) : null}
            </div>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6">
          <Outlet />
        </main>
      </div>

      {/* Create Workspace Modal */}
      {createWsOpen ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="create-ws-title"
        >
          <div className="w-full max-w-md rounded-xl border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-surface)] p-6 shadow-xl">
            <h2 id="create-ws-title" className="text-base font-semibold">
              Create Workspace
            </h2>
            <form
              className="mt-4 space-y-4"
              onSubmit={(e) => {
                e.preventDefault();
                createWsMutation.mutate();
              }}
            >
              <div>
                <label className="block text-xs font-medium text-[var(--tfx-text-secondary)]">
                  Workspace Name
                </label>
                <input
                  required
                  value={newWsName}
                  onChange={(e) => {
                    setNewWsName(e.target.value);
                    if (!newWsSlug) {
                      setNewWsSlug(
                        e.target.value
                          .toLowerCase()
                          .replace(/[^a-z0-9]+/g, '-')
                          .replace(/^-|-$/g, ''),
                      );
                    }
                  }}
                  placeholder="Production Analytics"
                  className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-2 text-sm focus:border-indigo-500 focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-[var(--tfx-text-secondary)]">
                  Slug
                </label>
                <input
                  required
                  pattern="^[a-z0-9]+(?:-[a-z0-9]+)*$"
                  value={newWsSlug}
                  onChange={(e) => setNewWsSlug(e.target.value)}
                  placeholder="prod-analytics"
                  className="mt-1 w-full rounded-lg border border-[var(--tfx-border-subtle)] bg-[var(--tfx-bg-base)] px-3 py-2 font-mono text-sm focus:border-indigo-500 focus:outline-none"
                />
              </div>
              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setCreateWsOpen(false)}
                  className="rounded-lg border border-[var(--tfx-border-subtle)] px-4 py-2 text-sm"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={createWsMutation.isPending}
                  className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-60"
                >
                  {createWsMutation.isPending ? 'Creating...' : 'Create'}
                </button>
              </div>
            </form>
          </div>
        </div>
      ) : null}
    </div>
  );
}
