const session = location.hash.slice(1);
const headers = { 'X-Session': session, 'Content-Type': 'application/json' };

let pending = Promise.resolve();

export function command(op, id, value) {
  const request = pending.then(async () => {
    const response = await fetch('/command', {
      method: 'POST',
      headers,
      body: JSON.stringify({ op, id, value })
    });
    if (!response.ok) throw new Error('Command failed');
  });
  pending = request.catch(() => {});
  return request;
}

export function pollState(onState, onConnection) {
  let stopped = false;

  async function poll() {
    try {
      const response = await fetch('/state', { headers, cache: 'no-store' });
      if (!response.ok) throw new Error('State unavailable');
      onState(await response.json());
      onConnection(true);
    } catch {
      onConnection(false);
    }
    if (!stopped) setTimeout(poll, 400);
  }

  poll();
  return () => { stopped = true; };
}
