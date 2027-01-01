import { useMemo, useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  useReactTable,
  getCoreRowModel,
  getSortedRowModel,
  getPaginationRowModel,
  flexRender,
  type ColumnDef,
  type SortingState,
} from '@tanstack/react-table';
import { Link } from 'react-router-dom';
import { Plus, Search, ArrowUpDown } from 'lucide-react';
import { toast } from 'sonner';
import { api, keys, queries, type Service } from '@/api/queries';
import { Button } from '@/components/ui/button';
import { Dialog } from '@/components/ui/dialog';
import {
  PageHeading,
  Status,
  Loading,
  ErrorState,
  Empty,
  Pagination,
} from '@/components/ui/states';
import { ServiceForm } from './service-form';
type ServiceTableMeta = {
  statuses: Map<number, string>;
  pending: boolean;
  edit: (service: Service) => void;
  toggle: (service: Service) => void;
  remove: (service: Service) => void;
};
// Stable cell component identities preserve focus and pointer interactions while
// background queries update the table. Dynamic values travel through table meta.
const columns: ColumnDef<Service>[] = [
  {
    accessorKey: 'name',
    header: 'Service',
    cell: ({ row }) => (
      <div>
        <Link
          className="table-link font-semibold"
          to={`/services/${row.original.id}`}
        >
          {row.original.name}
        </Link>
        <p className="service-url">{row.original.url}</p>
      </div>
    ),
  },
  {
    accessorKey: 'is_active',
    header: 'Monitoring',
    cell: ({ row }) => (
      <Status value={row.original.is_active ? 'Active' : 'Inactive'} />
    ),
  },
  {
    id: 'status',
    header: 'Latest run',
    cell: ({ row, table }) => (
      <Status
        value={(table.options.meta as ServiceTableMeta).statuses.get(
          row.original.id,
        )}
      />
    ),
  },
  {
    id: 'actions',
    header: 'Actions',
    cell: ({ row, table }) => {
      const meta = table.options.meta as ServiceTableMeta;
      return (
        <div className="flex flex-wrap gap-1">
          <Button
            size="sm"
            variant="ghost"
            onClick={() => meta.edit(row.original)}
          >
            Edit<span className="sr-only"> {row.original.name}</span>
          </Button>
          <Button
            size="sm"
            variant="ghost"
            disabled={meta.pending}
            onClick={() => meta.toggle(row.original)}
          >
            {row.original.is_active ? 'Deactivate' : 'Activate'}
            <span className="sr-only"> {row.original.name}</span>
          </Button>
          <Button
            size="sm"
            variant="ghost"
            className="text-destructive"
            disabled={meta.pending}
            onClick={() => meta.remove(row.original)}
          >
            Delete<span className="sr-only"> {row.original.name}</span>
          </Button>
        </div>
      );
    },
  },
];
export function ServicesPage() {
  const services = useQuery(queries.services());
  const runs = useQuery(queries.runs(0, 1));
  const detail = useQuery(queries.run(runs.data?.items[0]?.id));
  const client = useQueryClient();
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState('all');
  const [sorting, setSorting] = useState<SortingState>([
    { id: 'name', desc: false },
  ]);
  const [editor, setEditor] = useState<Service | 'new' | null>(null);
  const [deleting, setDeleting] = useState<Service | null>(null);
  const mutation = useMutation({
    mutationFn: async ({
      service,
      remove,
    }: {
      service: Service;
      remove?: boolean;
    }) => {
      if (remove) await api.deleteService(service.id);
      else
        await api.updateService(service.id, { is_active: !service.is_active });
    },
    onSuccess: async (_, variables) => {
      await Promise.all(
        [keys.services, keys.checks, keys.analytics].map((queryKey) =>
          client.invalidateQueries({ queryKey }),
        ),
      );
      toast.success(
        variables.remove
          ? 'Service deleted (deactivated); history retained'
          : 'Service status updated',
      );
      setDeleting(null);
    },
    onError: (error) => toast.error(error.message),
  });
  const data = useMemo(
    () =>
      (services.data || []).filter(
        (s) =>
          `${s.name} ${s.url}`.toLowerCase().includes(search.toLowerCase()) &&
          (filter === 'all' || s.is_active === (filter === 'active')),
      ),
    [services.data, search, filter],
  );

  // React Compiler is not enabled; TanStack Table manages its own mutable state.
  // eslint-disable-next-line react-hooks/incompatible-library
  const table = useReactTable({
    data,
    columns,
    meta: {
      statuses: new Map(
        detail.data?.results.map((check) => [check.service_id, check.status]),
      ),
      pending: mutation.isPending,
      edit: setEditor,
      toggle: (service: Service) => mutation.mutate({ service }),
      remove: (service: Service) => {
        mutation.reset();
        setDeleting(service);
      },
    } satisfies ServiceTableMeta,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    initialState: { pagination: { pageSize: 20 } },
  });
  return (
    <>
      <PageHeading
        eyebrow="DIRECTORY"
        title="Services"
        description="Manage the endpoints that keep your infrastructure connected."
        action={
          <Button onClick={() => setEditor('new')}>
            <Plus />
            Add service
          </Button>
        }
      />
      <div className="toolbar">
        <div className="search-field">
          <Search size={17} />
          <input
            aria-label="Search services"
            placeholder="Search by name or URL…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <select
          aria-label="Filter services"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        >
          <option value="all">All services</option>
          <option value="active">Active</option>
          <option value="inactive">Inactive</option>
        </select>
        <span className="text-sm text-muted-foreground">
          {data.length} services
        </span>
      </div>
      {runs.error && (
        <ErrorState error={runs.error} retry={() => void runs.refetch()} />
      )}
      {detail.error && (
        <ErrorState error={detail.error} retry={() => void detail.refetch()} />
      )}
      {services.isPending ? (
        <Loading />
      ) : services.error ? (
        <ErrorState
          error={services.error}
          retry={() => void services.refetch()}
        />
      ) : (
        <section className="panel">
          {!data.length ? (
            <Empty
              title={
                services.data.length
                  ? 'No matching services'
                  : 'No services registered'
              }
            >
              {services.data.length
                ? 'Try a different search or filter.'
                : 'Add your first HTTP endpoint to begin monitoring.'}
            </Empty>
          ) : (
            <>
              <div className="table-scroll">
                <table>
                  <thead>
                    {table.getHeaderGroups().map((group) => (
                      <tr key={group.id}>
                        {group.headers.map((header) => (
                          <th
                            key={header.id}
                            aria-sort={
                              header.column.getIsSorted() === 'asc'
                                ? 'ascending'
                                : header.column.getIsSorted() === 'desc'
                                  ? 'descending'
                                  : undefined
                            }
                          >
                            {header.column.getCanSort() ? (
                              <button
                                className="flex items-center gap-2"
                                onClick={header.column.getToggleSortingHandler()}
                              >
                                {flexRender(
                                  header.column.columnDef.header,
                                  header.getContext(),
                                )}
                                <ArrowUpDown size={12} />
                              </button>
                            ) : (
                              flexRender(
                                header.column.columnDef.header,
                                header.getContext(),
                              )
                            )}
                          </th>
                        ))}
                      </tr>
                    ))}
                  </thead>
                  <tbody>
                    {table.getRowModel().rows.map((row) => (
                      <tr key={row.id}>
                        {row.getVisibleCells().map((cell) => (
                          <td key={cell.id}>
                            {flexRender(
                              cell.column.columnDef.cell,
                              cell.getContext(),
                            )}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination
                offset={table.getState().pagination.pageIndex * 20}
                total={data.length}
                onChange={(offset) => table.setPageIndex(offset / 20)}
              />
            </>
          )}
        </section>
      )}
      <Dialog
        open={editor !== null}
        onOpenChange={(open) => {
          if (!open) setEditor(null);
        }}
        title={editor === 'new' ? 'Add service' : 'Edit service'}
        description="Monitor an HTTP or HTTPS endpoint. New services are active immediately."
      >
        {editor && (
          <ServiceForm
            key={editor === 'new' ? 'new' : editor.id}
            service={editor === 'new' ? undefined : editor}
            onSaved={() => setEditor(null)}
          />
        )}
      </Dialog>
      <Dialog
        open={deleting !== null}
        onOpenChange={(open) => {
          if (!open) setDeleting(null);
        }}
        title="Delete service?"
        description={`“${deleting?.name || ''}” will be deactivated. The backend retains its configuration and monitoring history; you can reactivate it later.`}
      >
        {mutation.error && (
          <p role="alert" className="form-error">
            {mutation.error.message}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button variant="outline" onClick={() => setDeleting(null)}>
            Cancel
          </Button>
          <Button
            variant="destructive"
            disabled={mutation.isPending}
            onClick={() =>
              deleting && mutation.mutate({ service: deleting, remove: true })
            }
          >
            {mutation.isPending ? 'Deleting…' : 'Confirm delete'}
          </Button>
        </div>
      </Dialog>
    </>
  );
}
