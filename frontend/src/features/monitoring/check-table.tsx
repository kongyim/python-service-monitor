import type { Check } from '@/api/queries';
import { Link } from 'react-router-dom';
import { Empty, Status } from '@/components/ui/states';
import { ms, timestamp } from '@/lib/utils';
export function CheckTable({ checks }: { checks: Check[] }) {
  if (!checks.length) return <Empty />;
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            <th>Service</th>
            <th>Status</th>
            <th>HTTP</th>
            <th>Response</th>
            <th>Checked at</th>
            <th>Error</th>
          </tr>
        </thead>
        <tbody>
          {checks.map((check) => (
            <tr key={check.id}>
              <td>
                <Link
                  className="table-link"
                  to={`/services/${check.service_id}`}
                >
                  {check.service_name}
                </Link>
              </td>
              <td>
                <Status value={check.status} />
              </td>
              <td className="mono">{check.status_code ?? '—'}</td>
              <td className="mono">{ms(check.response_time)}</td>
              <td>{timestamp(check.checked_at)}</td>
              <td className="error-cell">{check.error || '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
