import { Component, Suspense, lazy, type ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { BrowserRouter, Routes, Route, Link } from 'react-router-dom';
import { Toaster } from 'sonner';
import { Layout } from '@/components/layout/layout';
import { Empty, ErrorState, Loading } from '@/components/ui/states';
import { ApiError } from '@/api/client';
const Dashboard = lazy(() =>
  import('@/features/dashboard/dashboard-page').then((m) => ({
    default: m.DashboardPage,
  })),
);
const Services = lazy(() =>
  import('@/features/services/services-page').then((m) => ({
    default: m.ServicesPage,
  })),
);
const ServiceDetail = lazy(() =>
  import('@/features/services/service-detail-page').then((m) => ({
    default: m.ServiceDetailPage,
  })),
);
const History = lazy(() =>
  import('@/features/monitoring/history-page').then((m) => ({
    default: m.HistoryPage,
  })),
);
const Analytics = lazy(() =>
  import('@/features/analytics/analytics-page').then((m) => ({
    default: m.AnalyticsPage,
  })),
);
const System = lazy(() =>
  import('@/features/system/system-page').then((m) => ({
    default: m.SystemPage,
  })),
);
const client = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      refetchOnWindowFocus: false,
      retry: (count, error) =>
        count < 1 &&
        !(
          error instanceof ApiError &&
          error.status >= 400 &&
          error.status < 500
        ),
    },
    mutations: { retry: false },
  },
});
class ErrorBoundary extends Component<
  { children: ReactNode },
  { error: Error | null }
> {
  state: { error: Error | null } = { error: null };
  static getDerivedStateFromError(error: Error) {
    return { error };
  }
  render() {
    return this.state.error ? (
      <ErrorState
        error={this.state.error}
        retry={() => window.location.reload()}
      />
    ) : (
      this.props.children
    );
  }
}
export function AppRoutes() {
  return (
    <Suspense fallback={<Loading />}>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Dashboard />} />
          <Route path="services" element={<Services />} />
          <Route path="services/:id" element={<ServiceDetail />} />
          <Route path="history" element={<History />} />
          <Route path="analytics" element={<Analytics />} />
          <Route path="system" element={<System />} />
          <Route
            path="*"
            element={
              <Empty title="Page not found">
                <Link to="/" className="table-link">
                  Return to overview
                </Link>
              </Empty>
            }
          />
        </Route>
      </Routes>
    </Suspense>
  );
}
export function App() {
  return (
    <ErrorBoundary>
      <QueryClientProvider client={client}>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
        <Toaster richColors closeButton position="bottom-right" />
      </QueryClientProvider>
    </ErrorBoundary>
  );
}
