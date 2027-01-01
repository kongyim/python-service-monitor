import { useId } from 'react';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  BarChart,
  Bar,
  Legend,
} from 'recharts';
import type { Metric, Trend } from '@/api/queries';
import { Empty } from '@/components/ui/states';
import { ms, percent, timestamp } from '@/lib/utils';
const colors = [
  '#15806b',
  '#527fc3',
  '#b57731',
  '#ad5590',
  '#6e68c5',
  '#a44e3b',
];
export function TrendChart({
  data,
  metric,
  title,
}: {
  data: Trend[];
  metric: 'availability' | 'avg_response_time';
  title: string;
}) {
  const label = useId();
  const services = [
    ...new Map(data.map((row) => [row.service_id, row.service_name])).entries(),
  ];
  const buckets = new Map<string, Record<string, string | number>>();
  data.forEach((row) => {
    const bucket = buckets.get(row.checked_at) || { date: row.checked_at };
    bucket[`s${row.service_id}`] = row[metric];
    buckets.set(row.checked_at, bucket);
  });
  const chartData = [...buckets.values()].sort((a, b) =>
    String(a.date).localeCompare(String(b.date)),
  );
  return (
    <section className="panel chart-panel" aria-labelledby={label}>
      <div className="panel-heading">
        <h2 id={label}>{title}</h2>
        <span>DAILY · {metric === 'availability' ? '%' : 'MS'}</span>
      </div>
      {!data.length ? (
        <Empty />
      ) : (
        <>
          <div
            className="chart"
            role="img"
            aria-label={`${title}, daily per-service values. Exact values in the table below.`}
          >
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={chartData}
                margin={{ top: 12, right: 16, bottom: 4, left: 0 }}
              >
                <CartesianGrid
                  strokeDasharray="3 5"
                  vertical={false}
                  stroke="var(--border)"
                />
                <XAxis
                  dataKey="date"
                  tickFormatter={(value) =>
                    new Date(String(value)).toLocaleDateString(undefined, {
                      month: 'short',
                      day: 'numeric',
                    })
                  }
                  tick={{ fontSize: 11, fill: 'var(--muted-foreground)' }}
                  axisLine={false}
                  tickLine={false}
                  minTickGap={24}
                />
                <YAxis
                  domain={metric === 'availability' ? [0, 100] : [0, 'auto']}
                  tick={{ fontSize: 11, fill: 'var(--muted-foreground)' }}
                  axisLine={false}
                  tickLine={false}
                  width={44}
                />
                <Tooltip
                  contentStyle={{
                    background: 'var(--card)',
                    borderColor: 'var(--border)',
                    color: 'var(--foreground)',
                    borderRadius: 8,
                  }}
                  labelFormatter={(value) => timestamp(String(value))}
                  formatter={(value) =>
                    metric === 'availability'
                      ? percent(Number(value))
                      : ms(Number(value))
                  }
                />
                <Legend
                  wrapperStyle={{ fontSize: 11 }}
                  formatter={(value) => (
                    <span className="text-muted-foreground">{value}</span>
                  )}
                />
                {services.map(([id, name], index) => (
                  <Line
                    key={id}
                    name={`${name} (#${id})`}
                    dataKey={`s${id}`}
                    stroke={colors[index % colors.length]}
                    strokeWidth={2}
                    dot={{ r: 3 }}
                    connectNulls={false}
                    isAnimationActive={false}
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
          <details className="chart-data">
            <summary>View chart data</summary>
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Service</th>
                    <th>
                      {metric === 'availability'
                        ? 'Availability'
                        : 'Average response'}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {data.map((row) => (
                    <tr key={`${row.service_id}-${row.checked_at}`}>
                      <td>{timestamp(row.checked_at)}</td>
                      <td>{row.service_name}</td>
                      <td>
                        {metric === 'availability'
                          ? percent(row.availability)
                          : ms(row.avg_response_time)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </>
      )}
    </section>
  );
}
export function ComparisonChart({ data }: { data: Metric[] }) {
  return (
    <section className="panel chart-panel">
      <div className="panel-heading">
        <h2>Response-time comparison</h2>
        <span>MS</span>
      </div>
      {!data.length ? (
        <Empty />
      ) : (
        <div
          className="chart"
          role="img"
          aria-label="Average and P95 response time by service; exact values in the service metrics table"
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data}>
              <CartesianGrid vertical={false} stroke="var(--border)" />
              <XAxis
                dataKey="service_name"
                tick={{ fontSize: 11, fill: 'var(--muted-foreground)' }}
              />
              <YAxis tick={{ fontSize: 11, fill: 'var(--muted-foreground)' }} />
              <Tooltip
                contentStyle={{
                  background: 'var(--card)',
                  borderColor: 'var(--border)',
                  color: 'var(--foreground)',
                }}
                formatter={(value) => ms(Number(value))}
              />
              <Legend
                formatter={(value) => (
                  <span className="text-muted-foreground">{value}</span>
                )}
              />
              <Bar
                dataKey="avg_response_time"
                name="Average"
                fill="#15806b"
                radius={[3, 3, 0, 0]}
                isAnimationActive={false}
              />
              <Bar
                dataKey="p95_response_time"
                name="P95"
                fill="#83ada1"
                radius={[3, 3, 0, 0]}
                isAnimationActive={false}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}
