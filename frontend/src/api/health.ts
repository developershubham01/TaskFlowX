export type Health = {
  status: 'ready' | 'degraded' | 'not_ready';
  dependencies: Record<'postgresql' | 'rabbitmq' | 'redis', 'up' | 'down'>;
};

export async function fetchHealth(signal: AbortSignal): Promise<Health> {
  const response = await fetch('/health/ready', { signal, cache: 'no-store' });
  if (!response.ok && response.status !== 503)
    throw new Error('Health request failed');
  const data: unknown = await response.json();
  if (
    !data ||
    typeof data !== 'object' ||
    !('status' in data) ||
    !('dependencies' in data)
  ) {
    throw new Error('Invalid health response');
  }
  const { status, dependencies } = data;
  if (
    !['ready', 'degraded', 'not_ready'].includes(String(status)) ||
    !dependencies ||
    typeof dependencies !== 'object'
  ) {
    throw new Error('Invalid health response');
  }
  for (const key of ['postgresql', 'rabbitmq', 'redis']) {
    if (
      !(key in dependencies) ||
      !['up', 'down'].includes(String(Reflect.get(dependencies, key)))
    ) {
      throw new Error('Invalid dependency response');
    }
  }
  return data as Health;
}
