import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { queries } from '@/api/queries';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import {
  PageHeading,
  Loading,
  ErrorState,
  Empty,
  Pagination,
  Stat,
} from '@/components/ui/states';
import { timestamp, duration } from '@/lib/utils';
import { MonitorButton } from './monitor-button';
import { CheckTable } from './check-table';
export function HistoryPage() {
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<number>();
  const runs = useQuery(queries.runs(offset));
  const detail = useQuery(queries.run(selected));
  return (
    <>
      <PageHeading
        eyebrow="ACTIVITY"
        title="Monitoring history"
        description="Completed monitoring runs and their individual check results."
        action={<MonitorButton />}
      />
      <section className="panel">
        {runs.isPending ? (
          <Loading />
        ) : runs.error ? (
          <ErrorState error={runs.error} retry={() => void runs.refetch()} />
        ) : (
          <>
            {!runs.data.items.length ? (
              <Empty title="No completed runs" />
            ) : (
              <div className="table-scroll">
                <table>
                  <thead>
                    <tr>
                      <th>Run</th>
                      <th>Started</th>
                      <th>Completed</th>
                      <th>Duration</th>
                      <th>Services</th>
                      <th>Up</th>
                      <th>Down</th>
                      <th>Results</th>
                    </tr>
                  </thead>
                  <tbody>
                    {runs.data.items.map((run) => (
                      <tr key={run.id}>
                        <td className="mono font-semibold">#{run.id}</td>
                        <td>{timestamp(run.started_at)}</td>
                        <td>{timestamp(run.completed_at)}</td>
                        <td className="mono">
                          {duration(run.started_at, run.completed_at)}
                        </td>
                        <td>{run.total}</td>
                        <td className="text-primary">{run.up}</td>
                        <td className={run.down ? 'text-destructive' : ''}>
                          {run.down}
                        </td>
                        <td>
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => setSelected(run.id)}
                          >
                            View run #{run.id}
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <Pagination
              offset={offset}
              total={runs.data.total}
              onChange={setOffset}
            />
          </>
        )}
      </section>
      <p className="text-sm text-muted-foreground">
        Runs appear after completion. The API does not expose in-progress or
        failed-to-persist runs. Duration is calculated from the recorded start
        and completion timestamps.
      </p>
      <Dialog
        open={selected !== undefined}
        onOpenChange={(open) => {
          if (!open) setSelected(undefined);
        }}
        title={`Monitoring run #${selected || ''}`}
        description="Persisted results from this completed monitoring run."
      >
        {detail.isPending ? (
          <Loading />
        ) : detail.error ? (
          <ErrorState
            error={detail.error}
            retry={() => void detail.refetch()}
          />
        ) : (
          <>
            <div className="grid grid-cols-3 gap-3 mb-4">
              <Stat label="Total" value={detail.data.total} />
              <Stat label="Up" value={detail.data.up} />
              <Stat label="Down" value={detail.data.down} />
            </div>
            <CheckTable checks={detail.data.results} />
          </>
        )}
      </Dialog>
    </>
  );
}
