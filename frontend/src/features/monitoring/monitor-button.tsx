import {
  useIsMutating,
  useMutation,
  useQueryClient,
} from '@tanstack/react-query';
import { Play, LoaderCircle } from 'lucide-react';
import { toast } from 'sonner';
import { api, keys } from '@/api/queries';
import { ApiError } from '@/api/client';
import { Button } from '@/components/ui/button';
export function MonitorButton() {
  const client = useQueryClient();
  const running = useIsMutating({ mutationKey: ['monitor'] }) > 0;
  const mutation = useMutation({
    mutationKey: ['monitor'],
    mutationFn: api.monitor,
    retry: false,
    onSuccess: (run) => {
      toast.success(
        `Run #${run.run_id} complete · ${run.up} up, ${run.down} down`,
      );
    },
    onError: (error) => {
      if (error instanceof ApiError && error.status === 409)
        toast.info(
          'Monitoring is already running. Results will refresh automatically.',
        );
      else toast.error(error.message);
    },
    onSettled: async () => {
      await Promise.all(
        [keys.checks, keys.analytics, keys.services].map((queryKey) =>
          client.invalidateQueries({ queryKey }),
        ),
      );
    },
  });
  return (
    <Button
      disabled={running}
      onClick={() => {
        if (!running) mutation.mutate();
      }}
    >
      {running ? <LoaderCircle className="animate-spin" /> : <Play />}{' '}
      {running ? 'Monitoring…' : 'Run monitoring'}
    </Button>
  );
}
