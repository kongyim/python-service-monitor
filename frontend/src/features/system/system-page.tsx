import { useQuery } from '@tanstack/react-query';
import { Server, Database, Timer, Layers } from 'lucide-react';
import { queries } from '@/api/queries';
import { PageHeading, Status } from '@/components/ui/states';
import { Button } from '@/components/ui/button';
import { timestamp } from '@/lib/utils';
export function SystemPage() {
  const live = useQuery(queries.health('live'));
  const ready = useQuery(queries.health('ready'));
  return (
    <>
      <PageHeading
        eyebrow="PLATFORM"
        title="System status"
        description="Live API probes. Health checks refresh once per minute."
        action={
          <Button
            variant="outline"
            disabled={live.isFetching || ready.isFetching}
            onClick={() => {
              void live.refetch();
              void ready.refetch();
            }}
          >
            Refresh status
          </Button>
        }
      />
      <div className="system-grid">
        {[
          {
            title: 'API liveness',
            icon: Server,
            query: live,
            endpoint: '/health/live',
          },
          {
            title: 'Database readiness',
            icon: Database,
            query: ready,
            endpoint: '/health/ready',
          },
        ].map(({ title, icon: Icon, query, endpoint }) => (
          <section className="panel system-card" key={title}>
            <Icon />
            <h2>{title}</h2>
            <Status
              value={
                query.isPending
                  ? 'Checking'
                  : query.error
                    ? 'Unavailable'
                    : 'Ready'
              }
            />
            <code>{endpoint}</code>
            {query.error && (
              <p role="alert" className="form-error">
                {query.error.message}
              </p>
            )}
            <p>
              Last probe:{' '}
              {query.dataUpdatedAt || query.errorUpdatedAt
                ? timestamp(
                    new Date(
                      Math.max(query.dataUpdatedAt, query.errorUpdatedAt),
                    ).toISOString(),
                  )
                : 'Not available'}
            </p>
          </section>
        ))}
      </div>
      <section className="panel">
        <div className="panel-heading">
          <h2>Monitoring infrastructure</h2>
          <span>API CAPABILITIES</span>
        </div>
        <div className="system-row">
          <Timer />
          <div>
            <strong>Scheduler status</strong>
            <p>
              Not exposed by the API. Scheduling is configured on the backend.
            </p>
          </div>
          <Status value="Not available" />
        </div>
        <div className="system-row">
          <Layers />
          <div>
            <strong>Monitoring coordinator</strong>
            <p>
              Runtime state is not exposed. Concurrent requests are rejected
              with HTTP 409; shutdown rejects new runs with HTTP 503.
            </p>
          </div>
          <Status value="Not available" />
        </div>
      </section>
      <p className="text-sm text-muted-foreground">
        A successful health probe does not confirm that monitored services are
        reachable or that a monitoring run can start.
      </p>
    </>
  );
}
