import { beforeEach, describe, expect, it, vi } from 'vitest';
import { enablePush, removePushOnLogout } from './push';
import * as api from '@/api/push';

vi.mock('@/api/push');

function fakeBrowser(options: { permission?: NotificationPermission; subscribed?: boolean } = {}) {
  const subscription = {
    endpoint: 'https://fcm.googleapis.com/fcm/send/abc',
    toJSON: () => ({ endpoint: 'https://fcm.googleapis.com/fcm/send/abc', keys: { p256dh: 'p', auth: 'a' } }),
    unsubscribe: vi.fn(async () => true),
  };
  const pushManager = {
    getSubscription: vi.fn(async () => (options.subscribed ? subscription : null)),
    subscribe: vi.fn(async () => subscription),
  };
  const registration = { pushManager };
  vi.stubGlobal('PushManager', class {});
  vi.stubGlobal('Notification', {
    permission: options.permission ?? 'default',
    requestPermission: vi.fn(async () => options.permission ?? 'granted'),
  });
  Object.defineProperty(navigator, 'serviceWorker', {
    configurable: true,
    value: { ready: Promise.resolve(registration), getRegistration: vi.fn(async () => registration) },
  });
  return { subscription, pushManager };
}

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(api.getPushConfig).mockResolvedValue({ enabled: true, public_key: 'BEl6' });
});

describe('push helpers', () => {
  it('subscribes with the server key after permission is granted and saves it', async () => {
    const { pushManager } = fakeBrowser();
    expect(await enablePush()).toBe('on');
    expect(pushManager.subscribe).toHaveBeenCalledWith(
      expect.objectContaining({ userVisibleOnly: true }),
    );
    expect(api.savePushSubscription).toHaveBeenCalledWith(
      expect.objectContaining({ endpoint: 'https://fcm.googleapis.com/fcm/send/abc' }),
    );
  });

  it('never lets a push cleanup failure break logout', async () => {
    fakeBrowser({ subscribed: true });
    vi.mocked(api.deletePushSubscription).mockRejectedValue(new Error('offline'));
    await expect(removePushOnLogout()).resolves.toBeUndefined();
  });
});
