import { z } from 'zod';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { toast } from 'sonner';
import { api, keys, type Service } from '@/api/queries';
import { Button } from '@/components/ui/button';
export const serviceSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, 'Enter a service name')
    .max(100, 'Use 100 characters or fewer'),
  url: z
    .string()
    .trim()
    .min(1, 'Enter a URL')
    .max(2083, 'Use a URL of 2083 characters or fewer')
    .refine((value) => {
      try {
        const url = new URL(value);
        return (
          ['http:', 'https:'].includes(url.protocol) && Boolean(url.hostname)
        );
      } catch {
        return false;
      }
    }, 'Enter a valid HTTP or HTTPS URL'),
});
type Values = z.infer<typeof serviceSchema>;
export function ServiceForm({
  service,
  onSaved,
}: {
  service?: Service;
  onSaved: () => void;
}) {
  const client = useQueryClient();
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<Values>({
    resolver: zodResolver(serviceSchema),
    defaultValues: { name: service?.name || '', url: service?.url || '' },
  });
  const save = useMutation({
    mutationFn: (data: Values) =>
      service ? api.updateService(service.id, data) : api.createService(data),
    onSuccess: async () => {
      await Promise.all(
        [keys.services, keys.checks, keys.analytics].map((queryKey) =>
          client.invalidateQueries({ queryKey }),
        ),
      );
      toast.success(service ? 'Service updated' : 'Service created');
      onSaved();
    },
  });
  return (
    <form
      onSubmit={handleSubmit((data) => save.mutate(data))}
      className="space-y-5"
      noValidate
    >
      <div>
        <label htmlFor="service-name">Service name</label>
        <input
          id="service-name"
          autoFocus
          {...register('name')}
          aria-invalid={!!errors.name}
          aria-describedby={errors.name ? 'name-error' : undefined}
          placeholder="e.g. Payments API"
        />
        {errors.name && (
          <p id="name-error" role="alert" className="form-error">
            {errors.name.message}
          </p>
        )}
      </div>
      <div>
        <label htmlFor="service-url">URL</label>
        <input
          id="service-url"
          type="url"
          {...register('url')}
          aria-invalid={!!errors.url}
          aria-describedby={errors.url ? 'url-error' : undefined}
          placeholder="https://api.example.com/health"
        />
        {errors.url && (
          <p id="url-error" role="alert" className="form-error">
            {errors.url.message}
          </p>
        )}
      </div>
      {save.error && (
        <p role="alert" className="form-error">
          {save.error.message}
        </p>
      )}
      <Button type="submit" disabled={save.isPending}>
        {save.isPending
          ? 'Saving…'
          : service
            ? 'Save changes'
            : 'Create service'}
      </Button>
    </form>
  );
}
