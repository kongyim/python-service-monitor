import { useState } from 'react';
import type { Range, Service } from '@/api/queries';
import { Button } from '@/components/ui/button';
function localInput(iso: string) {
  const date = new Date(iso);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000)
    .toISOString()
    .slice(0, 16);
}
export function RangeFilter({
  range,
  onChange,
  services,
}: {
  range: Range;
  onChange: (range: Range) => void;
  services?: Service[];
}) {
  const [start, setStart] = useState(localInput(range.start_at));
  const [end, setEnd] = useState(localInput(range.end_at));
  const [service, setService] = useState(String(range.service_id || ''));
  const [error, setError] = useState('');
  return (
    <form
      className="filter-bar"
      onSubmit={(event) => {
        event.preventDefault();
        const a = new Date(start),
          b = new Date(end);
        if (
          !Number.isFinite(a.valueOf()) ||
          !Number.isFinite(b.valueOf()) ||
          a >= b ||
          b.valueOf() - a.valueOf() > 90 * 86400000
        ) {
          setError(
            'Choose a valid range of up to 90 days, with the start before the end.',
          );
          return;
        }
        setError('');
        onChange({
          start_at: a.toISOString(),
          end_at: b.toISOString(),
          ...(service ? { service_id: Number(service) } : {}),
        });
      }}
    >
      <label>
        From (local time)
        <input
          type="datetime-local"
          value={start}
          onChange={(e) => setStart(e.target.value)}
          required
        />
      </label>
      <label>
        To (local time)
        <input
          type="datetime-local"
          value={end}
          onChange={(e) => setEnd(e.target.value)}
          required
        />
      </label>
      {services && (
        <label>
          Service
          <select value={service} onChange={(e) => setService(e.target.value)}>
            <option value="">All services</option>
            {services.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
      )}
      <Button type="submit" variant="outline">
        Apply filters
      </Button>
      {error && (
        <p role="alert" className="form-error basis-full">
          {error}
        </p>
      )}
    </form>
  );
}
