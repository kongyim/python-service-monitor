import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Download } from 'lucide-react';
import { toast } from 'sonner';
import { queries, type Range } from '@/api/queries';
import { requestBlob, search } from '@/api/client';
import { Button } from '@/components/ui/button';
import {
  PageHeading,
  Loading,
  ErrorState,
  Empty,
} from '@/components/ui/states';
import { defaultRange, ms, percent } from '@/lib/utils';
import { RangeFilter } from './range-filter';
import { ComparisonChart, TrendChart } from './charts';
export function AnalyticsPage() {
  const [range, setRange] = useState<Range>(defaultRange);
  const [exporting, setExporting] = useState(false);
  const metrics = useQuery(queries.metrics(range));
  const trends = useQuery(queries.trends(range));
  const services = useQuery(queries.services());
  async function download() {
    setExporting(true);
    try {
      const blob = await requestBlob(
        `/analytics/export${search({ ...range, report: 'metrics' })}`,
      );
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'service_metrics.csv';
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      toast.success('CSV report downloaded');
    } catch (error) {
      toast.error(error instanceof Error ? error.message : 'CSV export failed');
    } finally {
      setExporting(false);
    }
  }
  return (
    <>
      <PageHeading
        eyebrow="INSIGHTS"
        title="Analytics"
        description="Availability and latency, calculated by the Python analytics engine."
        action={
          <Button
            variant="outline"
            disabled={exporting || !metrics.data?.length}
            onClick={() => void download()}
          >
            <Download />
            {exporting ? 'Exporting…' : 'Export CSV'}
          </Button>
        }
      />
      <RangeFilter range={range} onChange={setRange} services={services.data} />
      {services.error && (
        <ErrorState
          error={services.error}
          retry={() => void services.refetch()}
        />
      )}
      {metrics.isPending ? (
        <Loading />
      ) : metrics.error ? (
        <ErrorState
          error={metrics.error}
          retry={() => void metrics.refetch()}
        />
      ) : (
        <>
          <ComparisonChart data={metrics.data} />
          <section className="panel">
            <div className="panel-heading">
              <h2>Service metrics</h2>
              <span>SELECTED PERIOD</span>
            </div>
            {metrics.data.length === 0 ? (
              <Empty title="No checks in this period">
                Choose another date range or run monitoring.
              </Empty>
            ) : (
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Service</th>
                      <th>Checks</th>
                      <th>Availability</th>
                      <th>Average</th>
                      <th>P95</th>
                      <th>Min / Max</th>
                    </tr>
                  </thead>
                  <tbody>
                    {metrics.data.map((row) => (
                      <tr key={row.service_id}>
                        <td className="font-medium">{row.service_name}</td>
                        <td>{row.total_checks}</td>
                        <td>
                          <div className="availability">
                            <span>{percent(row.availability)}</span>
                            <meter
                              min={0}
                              max={100}
                              value={row.availability}
                              aria-label={`${row.service_name} availability`}
                            />
                          </div>
                        </td>
                        <td>{ms(row.avg_response_time)}</td>
                        <td>{ms(row.p95_response_time)}</td>
                        <td>
                          {ms(row.min_response_time)} /{' '}
                          {ms(row.max_response_time)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
      {trends.isPending ? (
        <Loading />
      ) : trends.error ? (
        <ErrorState error={trends.error} retry={() => void trends.refetch()} />
      ) : (
        <div className="chart-grid">
          <TrendChart
            data={trends.data}
            title="Availability over time"
            metric="availability"
          />
          <TrendChart
            data={trends.data}
            title="Response time over time"
            metric="avg_response_time"
          />
        </div>
      )}
    </>
  );
}
