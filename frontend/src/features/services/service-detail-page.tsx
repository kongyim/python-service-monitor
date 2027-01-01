import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { queries, type Range } from '@/api/queries';
import {
  PageHeading,
  Loading,
  ErrorState,
  Status,
  Stat,
  Pagination,
} from '@/components/ui/states';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import { CheckTable } from '@/features/monitoring/check-table';
import { RangeFilter } from '@/features/analytics/range-filter';
import { TrendChart } from '@/features/analytics/charts';
import { defaultRange, ms, percent, timestamp } from '@/lib/utils';
import { ServiceForm } from './service-form';
export function ServiceDetailPage() {
  const id = Number(useParams().id);
  if (!Number.isSafeInteger(id) || id < 1)
    return <ErrorState error={new Error('Invalid service ID')} />;
  return <ServiceDetail key={id} id={id} />;
}
function ServiceDetail({ id }: { id: number }) {
  const [range, setRange] = useState<Range>(defaultRange);
  const scopedRange = { ...range, service_id: id };
  const [offset, setOffset] = useState(0);
  const [editing, setEditing] = useState(false);
  const service = useQuery(queries.service(id));
  const history = useQuery(queries.history(id, offset, range));
  const latest = useQuery(queries.history(id));
  const metrics = useQuery(queries.metrics(scopedRange));
  const trends = useQuery(queries.trends(scopedRange));
  const metric = metrics.data?.[0];
  const check = latest.data?.items[0];
  if (service.isPending) return <Loading />;
  if (service.error)
    return (
      <ErrorState error={service.error} retry={() => void service.refetch()} />
    );
  return (
    <>
      <Link to="/services" className="back-link">
        ← All services
      </Link>
      <PageHeading
        eyebrow={`SERVICE / ${id}`}
        title={service.data.name}
        description={service.data.url}
        action={
          <Button variant="outline" onClick={() => setEditing(true)}>
            Edit service
          </Button>
        }
      />
      <section className="panel config-panel">
        <div>
          <span className="label">Monitoring</span>
          <Status value={service.data.is_active ? 'Active' : 'Inactive'} />
        </div>
        <div>
          <span className="label">Latest status</span>
          <Status value={check?.status} />
        </div>
        <div>
          <span className="label">Last checked</span>
          <span>{timestamp(check?.checked_at)}</span>
        </div>
        <div>
          <span className="label">HTTP / Response</span>
          <span>
            {check?.status_code ?? '—'} / {ms(check?.response_time)}
          </span>
        </div>
        <div>
          <span className="label">Registered</span>
          <span>{timestamp(service.data.created_at)}</span>
        </div>
        <div>
          <span className="label">Configuration updated</span>
          <span>{timestamp(service.data.updated_at)}</span>
        </div>
        {check?.error && (
          <p className="form-error">Latest error: {check.error}</p>
        )}
      </section>
      {latest.error && (
        <ErrorState error={latest.error} retry={() => void latest.refetch()} />
      )}
      <RangeFilter
        range={range}
        onChange={(value) => {
          setRange(value);
          setOffset(0);
        }}
      />
      {metrics.isPending ? (
        <Loading />
      ) : metrics.error ? (
        <ErrorState
          error={metrics.error}
          retry={() => void metrics.refetch()}
        />
      ) : (
        <div className="stats-grid">
          <Stat label="Checks in period" value={metric?.total_checks ?? 0} />
          <Stat label="Availability" value={percent(metric?.availability)} />
          <Stat
            label="Average response"
            value={ms(metric?.avg_response_time)}
          />
          <Stat label="P95 response" value={ms(metric?.p95_response_time)} />
        </div>
      )}
      {trends.isPending ? (
        <Loading />
      ) : trends.error ? (
        <ErrorState error={trends.error} retry={() => void trends.refetch()} />
      ) : (
        <div className="chart-grid">
          <TrendChart
            data={trends.data}
            metric="availability"
            title="Historical availability"
          />
          <TrendChart
            data={trends.data}
            metric="avg_response_time"
            title="Response-time trend"
          />
        </div>
      )}
      <section className="panel">
        <div className="panel-heading">
          <h2>Historical checks & errors</h2>
          <span>SELECTED PERIOD</span>
        </div>
        {history.isPending ? (
          <Loading />
        ) : history.error ? (
          <ErrorState
            error={history.error}
            retry={() => void history.refetch()}
          />
        ) : (
          <>
            <CheckTable checks={history.data.items} />
            <Pagination
              offset={offset}
              total={history.data.total}
              onChange={setOffset}
            />
          </>
        )}
      </section>
      <Dialog
        open={editing}
        onOpenChange={setEditing}
        title="Edit service"
        description="Update the service name and HTTP endpoint."
      >
        {editing && (
          <ServiceForm
            service={service.data}
            onSaved={() => setEditing(false)}
          />
        )}
      </Dialog>
    </>
  );
}
