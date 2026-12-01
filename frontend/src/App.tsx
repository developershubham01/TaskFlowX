import { Component, lazy, Suspense, useEffect, type ReactNode } from 'react';
import {
  BrowserRouter,
  Navigate,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { refreshAccessToken, setOnSessionExpired } from './api/client';
import { authApi } from './api/endpoints';
import AppShell from './components/AppShell';
import { ToastViewport } from './components/ToastProvider';
import { useAuthStore } from './stores/authStore';

const LoginPage = lazy(() => import('./pages/LoginPage'));
const RegisterPage = lazy(() => import('./pages/RegisterPage'));
const SessionExpiredPage = lazy(() => import('./pages/SessionExpiredPage'));
const UnauthorizedPage = lazy(() => import('./pages/UnauthorizedPage'));
const ProfilePage = lazy(() => import('./pages/ProfilePage'));
const OverviewPage = lazy(() => import('./pages/OverviewPage'));
const WorkflowsPage = lazy(() => import('./pages/WorkflowsPage'));
const WorkflowBuilderPage = lazy(() => import('./pages/WorkflowBuilderPage'));
const ExecutionsPage = lazy(() => import('./pages/ExecutionsPage'));
const RunDetailPage = lazy(() => import('./pages/RunDetailPage'));
const SchedulesPage = lazy(() => import('./pages/SchedulesPage'));
const WorkersPage = lazy(() => import('./pages/WorkersPage'));
const QueuesPage = lazy(() => import('./pages/QueuesPage'));
const AnalyticsPage = lazy(() => import('./pages/AnalyticsPage'));
const LogsPage = lazy(() => import('./pages/LogsPage'));
const MonitoringPage = lazy(() => import('./pages/MonitoringPage'));
const AuditLogsPage = lazy(() => import('./pages/AuditLogsPage'));
const TeamPage = lazy(() => import('./pages/TeamPage'));
const SettingsPage = lazy(() => import('./pages/SettingsPage'));

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
      staleTime: 5_000,
    },
  },
});

class AppErrorBoundary extends Component<
  { children: ReactNode },
  { hasError: boolean; message: string }
> {
  constructor(props: { children: ReactNode }) {
    super(props);
    this.state = { hasError: false, message: '' };
  }

  static getDerivedStateFromError(error: Error) {
    return { hasError: true, message: error.message };
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="flex min-h-screen flex-col items-center justify-center bg-[var(--tfx-bg-base)] p-6 text-center">
          <h1 className="text-xl font-semibold">Something went wrong</h1>
          <p className="mt-2 text-sm text-[var(--tfx-text-secondary)]">
            {this.state.message}
          </p>
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="mt-4 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white"
          >
            Reload Application
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}

function PageFallback() {
  return (
    <div className="flex min-h-[40vh] items-center justify-center text-sm text-[var(--tfx-text-muted)]">
      Loading view...
    </div>
  );
}

function ProtectedRoute({ children }: { children: ReactNode }) {
  const { isAuthenticated, isInitializing } = useAuthStore();
  const location = useLocation();

  if (isInitializing) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[var(--tfx-bg-base)] text-sm text-[var(--tfx-text-secondary)]">
        Restoring session...
      </div>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return <>{children}</>;
}

function AuthBootstrap() {
  const navigate = useNavigate();
  const { setSession, setInitializing, markSessionExpired } = useAuthStore();

  useEffect(() => {
    setOnSessionExpired(() => {
      markSessionExpired();
      queryClient.clear();
      navigate('/session-expired', { replace: true });
    });
    return () => setOnSessionExpired(null);
  }, [markSessionExpired, navigate]);

  useEffect(() => {
    let active = true;
    const init = async () => {
      try {
        const token = await refreshAccessToken();
        if (!active) return;
        if (token) {
          const user = await authApi.me();
          if (active) setSession(user, token);
        }
      } catch {
        // Not signed in
      } finally {
        if (active) setInitializing(false);
      }
    };
    void init();
    return () => {
      active = false;
    };
  }, [setSession, setInitializing]);

  return null;
}

export function AppRoutes() {
  return (
    <>
      <AuthBootstrap />
      <Suspense fallback={<PageFallback />}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/session-expired" element={<SessionExpiredPage />} />

          <Route
            element={
              <ProtectedRoute>
                <AppShell />
              </ProtectedRoute>
            }
          >
            <Route path="/" element={<Navigate to="/overview" replace />} />
            <Route path="/overview" element={<OverviewPage />} />
            <Route path="/workflows" element={<WorkflowsPage />} />
            <Route path="/builder" element={<WorkflowBuilderPage />} />
            <Route
              path="/builder/:workflowId"
              element={<WorkflowBuilderPage />}
            />
            <Route path="/executions" element={<ExecutionsPage />} />
            <Route path="/runs/:runId" element={<RunDetailPage />} />
            <Route path="/schedules" element={<SchedulesPage />} />
            <Route path="/workers" element={<WorkersPage />} />
            <Route path="/queues" element={<QueuesPage />} />
            <Route path="/analytics" element={<AnalyticsPage />} />
            <Route path="/logs" element={<LogsPage />} />
            <Route path="/monitoring" element={<MonitoringPage />} />
            <Route path="/audit" element={<AuditLogsPage />} />
            <Route path="/team" element={<TeamPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route path="/unauthorized" element={<UnauthorizedPage />} />
          </Route>

          <Route path="*" element={<Navigate to="/overview" replace />} />
        </Routes>
      </Suspense>
    </>
  );
}

export default function App() {
  return (
    <AppErrorBoundary>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <AppRoutes />
          <ToastViewport />
        </BrowserRouter>
      </QueryClientProvider>
    </AppErrorBoundary>
  );
}
