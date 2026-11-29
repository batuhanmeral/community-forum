import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {



  createRealtimeClient,
  type RealtimeEvent,
} from './realtime';
import { FakeWebSocket, acceptLastSocket } from '@/test/fakeWebSocket';

const URL = 'ws://localhost/ws/v1/stream/';

function setup(fetchTicket = vi.fn<() => Promise<string | null>>().mockResolvedValue('tkt')) {
  const client = createRealtimeClient({
    fetchTicket,
    url: () => URL,
    createSocket: (url) => new FakeWebSocket(url) as unknown as WebSocket,
    // Upper end of the jitter range: delays equal the nominal backoff.
    random: () => 1,
  });
  const events: RealtimeEvent[] = [];
  client.subscribe((event) => events.push(event));
  return { client, fetchTicket, events };
}

const flush = () => vi.advanceTimersByTimeAsync(0);

let stopClient: (() => void) | null = null;

beforeEach(() => {
  vi.useFakeTimers();
  FakeWebSocket.reset();
  Object.defineProperty(document, 'hidden', { configurable: true, value: false });
});

afterEach(() => {
  stopClient?.();
  stopClient = null;
  vi.useRealTimers();
});

async function started(fetchTicket?: Parameters<typeof setup>[0]) {
  const ctx = setup(fetchTicket);
  ctx.client.start();
  stopClient = () => ctx.client.stop();
  await flush();
  return ctx;
}

describe('realtime client', () => {
  it('sends a fresh ticket as the first frame, never in the URL', async () => {
    const { client } = await started();
    expect(FakeWebSocket.instances).toHaveLength(1);
    expect(FakeWebSocket.last.url).toBe(URL);
    FakeWebSocket.last.open();
    expect(FakeWebSocket.last.sentJson()).toEqual([{ type: 'auth', ticket: 'tkt' }]);
    expect(client.isConnected()).toBe(false);
  });

  it('falls back on a drop and reconnects with a new ticket after a backoff', async () => {
    const { client, fetchTicket } = await started();
    acceptLastSocket();
    FakeWebSocket.last.drop();
    expect(client.isConnected()).toBe(false);
    await vi.advanceTimersByTimeAsync(999);
    expect(fetchTicket).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(fetchTicket).toHaveBeenCalledTimes(2);
    expect(FakeWebSocket.instances).toHaveLength(2);
  });

  it('ignores a ticket that arrives after stop', async () => {
    let resolve: (ticket: string) => void = () => undefined;
    const fetchTicket = vi.fn(() => new Promise<string | null>((r) => (resolve = r)));
    const { client } = setup(fetchTicket);
    client.start();
    client.stop();
    resolve('late');
    await flush();
    expect(FakeWebSocket.instances).toHaveLength(0);
  });
});
