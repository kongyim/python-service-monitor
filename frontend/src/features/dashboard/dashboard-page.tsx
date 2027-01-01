import { useMemo } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ArrowUpRight, Radio } from 'lucide-react';
import { queries } from '@/api/queries';
import {
  PageHeading,
  Stat,
  Loading,
  ErrorState,
  Empty,
  Status,
} from '@/components/ui/states';
import { Button } from '@/components/ui/button';
import { MonitorButton } from '@/features/monitoring/monitor-button';
import { CheckTable } from '@/features/monitoring/check-table';
import { TrendChart } from '@/features/analytics/charts';
import { defaultRange, ms, percent, timestamp } from '@/lib/utils';
export function DashboardPage() {
  const services = useQuery(queries.services());
  const runs = useQuery(queries.runs(0, 1));
  const latest = runs.data?.items[0];
  const detail = useQuery(queries.run(latest?.id));
  const completedAt = latest?.completed_at;
  // Advance the reporting window when a newly persisted run is observed.
  const range = useMemo(() => {
    const current = defaultRange();
    if (completedAt && completedAt > current.end_at)
      current.end_at = completedAt;
    return current;
  }, [completedAt]);
  const metrics = useQuery(queries.metrics(range));
  const trends = useQuery(queries.trends(range));
  const error = services.error || runs.error;
  if (error)
    return (
      <ErrorState
        error={error}
        retry={() => {
          void services.refetch();
          void runs.refetch();
        }}
      />
    );
  const count =
    metrics.data?.reduce((sum, row) => sum + row.total_checks, 0) || 0;
  const up = metrics.data?.reduce((sum, row) => sum + row.up, 0) || 0;
  const avg = count
    ? metrics.data!.reduce(
        (sum, row) => sum + row.avg_response_time * row.total_checks,
        0,
      ) / count
    : null;
  return (
    <>
      <PageHeading
        eyebrow="WORKSPACE / OVERVIEW"
        title="Monitoring overview"
        description="A clear view of your services, from availability to response time."
        action={<MonitorButton />}
      />
      <div className="overview-banner">
        <div className="banner-icon">
          <Radio size={22} />
        </div>
        <div>
          <strong>
            {!latest
              ? 'Ready for your first check'
              : latest.down
                ? `${latest.down} service${latest.down === 1 ? '' : 's'} down in the latest run`
                : latest.total
                  ? 'All checked services operational'
                  : 'Latest run checked no services'}
          </strong>
          <p>
            {latest
              ? `Latest run #${latest.id} · ${timestamp(latest.completed_at)}`
              : 'Register a service, then run monitoring to collect results.'}
          </p>
        </div>
        <span className="hidden sm:block text-xs">60s refresh</span>
      </div>
      {services.isPending || runs.isPending ? (
        <Loading />
      ) : (
        <div className="stats-grid">
          <Stat
            label="Registered services"
            value={services.data.length}
            note={`${services.data.filter((s) => s.is_active).length} active services`}
          />
          <Stat
            label="Operational"
            value={latest?.up ?? '—'}
            note="In the latest completed run"
          />
          <Stat
            label="Down"
            value={latest?.down ?? '—'}
            note="In the latest completed run"
          />
          <Stat
            label="Overall availability"
            value={
              metrics.isPending
                ? '…'
                : percent(count ? (up / count) * 100 : null)
            }
            note="Last 7 days · check-weighted"
          />
        </div>
      )}
      {metrics.error && (
        <ErrorState
          error={metrics.error}
          retry={() => void metrics.refetch()}
        />
      )}
      <div className="section-label">
        <h2>Performance pulse</h2>
        <span>Last 7 days · Average response {ms(avg)}</span>
      </div>
      {trends.isPending ? (
        <Loading />
      ) : trends.error ? (
        <ErrorState error={trends.error} retry={() => void trends.refetch()} />
      ) : (
        <div className="chart-grid">
          <TrendChart
            data={trends.data}
            title="Availability"
            metric="availability"
          />
          <TrendChart
            data={trends.data}
            title="Response time"
            metric="avg_response_time"
          />
        </div>
      )}
      <section className="panel">
        <div className="panel-heading">
          <h2>Service status</h2>
          <Button asChild size="sm" variant="ghost">
            <Link to="/services">
              Manage services <ArrowUpRight />
            </Link>
          </Button>
        </div>
        {!services.data?.length ? (
          <Empty title="Your service directory is empty">
            <Link to="/services" className="table-link">
              Register your first service
            </Link>
          </Empty>
        ) : (
          <div className="service-grid">
            {services.data.map((service) => {
              const check = detail.data?.results.find(
                (c) => c.service_id === service.id,
              );
              return (
                <Link
                  key={service.id}
                  to={`/services/${service.id}`}
                  className="service-tile"
                >
                  <div className="flex items-center justify-between gap-3">
                    <strong>{service.name}</strong>
                    <ArrowUpRight size={15} />
                  </div>
                  <p className="truncate">{service.url}</p>
                  <div className="flex items-center justify-between gap-2">
                    <Status
                      value={!service.is_active ? 'Inactive' : check?.status}
                    />
                    <span className="mono text-xs">
                      {check ? ms(check.response_time) : '—'}
                    </span>
                  </div>
                </Link>
              );
            })}
          </div>
        )}
        <p className="panel-note">
          Statuses reflect the latest completed run. Services absent from that
          run are shown as not checked.
        </p>
      </section>
      <section className="panel">
        <div className="panel-heading">
          <h2>Latest monitoring results</h2>
          <Link to="/history" className="table-link text-sm">
            View history →
          </Link>
        </div>
        {latest && detail.isPending ? (
          <Loading />
        ) : detail.error ? (
          <ErrorState
            error={detail.error}
            retry={() => void detail.refetch()}
          />
        ) : (
          <CheckTable checks={detail.data?.results || []} />
        )}
      </section>
    </>
  );
}
