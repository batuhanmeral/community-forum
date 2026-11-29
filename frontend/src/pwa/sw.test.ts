import { readFileSync } from 'node:fs';
import path from 'node:path';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const SOURCE = readFileSync(path.resolve(import.meta.dirname, '../../public/sw.js'), 'utf8');
const ORIGIN = 'https://nexus.test';

type Handler = (event: Record<string, unknown>) => void;

function load(language = 'en-US') {
  const handlers: Record<string, Handler> = {};
  const store = new Map<string, Response>();
  const cache = {
    match: vi.fn(async (req: Request) => store.get(req.url)),
    put: vi.fn(async (req: Request, res: Response) => void store.set(req.url, res)),
  };
  const shown: Array<{ title: string; options: Record<string, unknown> }> = [];
  const windows: Array<{ url: string; focus: () => Promise<unknown>; navigate: (u: string) => Promise<unknown> }> = [];
  const self = {
    location: { origin: ORIGIN },
    navigator: { language },
    addEventListener: (type: string, fn: Handler) => void (handlers[type] = fn),
    skipWaiting: vi.fn(),
    caches: {
      open: vi.fn(async () => cache),
      keys: vi.fn(async () => ['nexus-static-v1', 'nexus-static-v0', 'someone-elses']),
      delete: vi.fn(async () => true),
    },
    clients: {
      claim: vi.fn(async () => undefined),
      matchAll: vi.fn(async () => windows),
      openWindow: vi.fn(async () => null),
    },
    registration: {
      showNotification: vi.fn(async (title: string, options: Record<string, unknown>) => {
        shown.push({ title, options });
      }),
    },
  };
  new Function('self', SOURCE)(self);
  return { handlers, self, cache, shown, windows };
}

function pushEvent(data: unknown, raw = false) {
  const waits: Promise<unknown>[] = [];
  return {
    event: {
      data: { json: () => (raw ? JSON.parse(data as string) : data), text: () => String(data) },
      waitUntil: (p: Promise<unknown>) => void waits.push(p),
    },
    done: () => Promise.all(waits),
  };
}

describe('service worker: push', () => {
  let sw: ReturnType<typeof load>;
  beforeEach(() => {
    sw = load();
  });

  it('never displays server-supplied text, so a forged payload cannot show its own message', async () => {
    const { event, done } = pushEvent({ type: 'dm', title: 'Your bank', body: 'Call 555', url: '/messages' });
    sw.handlers.push(event);
    await done();
    expect(JSON.stringify(sw.shown)).not.toContain('bank');
    expect(JSON.stringify(sw.shown)).not.toContain('555');
  });
});

describe('service worker: notification click', () => {
  it('opens a new window on the own origin when none is open, even for a forged url', async () => {
    const sw = load();
    const waits: Promise<unknown>[] = [];
    sw.handlers.notificationclick({
      notification: { close: vi.fn(), data: { url: 'https://evil.com/steal' } },
      waitUntil: (p: Promise<unknown>) => waits.push(p),
    });
    await Promise.all(waits);
    expect(sw.self.clients.openWindow).toHaveBeenCalledWith(`${ORIGIN}/`);
  });
});

describe('service worker: caching', () => {
  function fetchEvent(url: string, init: { method?: string; headers?: Record<string, string> } = {}) {
    let responded: Promise<Response> | undefined;
    const request = new Request(url, init);
    return {
      event: { request, respondWith: (p: Promise<Response>) => void (responded = p) },
      responded: () => responded,
    };
  }

  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('body', { status: 200 })));
  });

  it('ignores non-GET requests and ones carrying credentials', () => {
    const sw = load();
    const post = fetchEvent(`${ORIGIN}/assets/a.js`, { method: 'POST' });
    sw.handlers.fetch(post.event);
    expect(post.responded()).toBeUndefined();
    const authed = fetchEvent(`${ORIGIN}/assets/a.js`, { headers: { Authorization: 'Bearer x' } });
    sw.handlers.fetch(authed.event);
    expect(authed.responded()).toBeUndefined();
  });
});
