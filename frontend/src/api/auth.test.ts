import { beforeEach, describe, expect, it, vi } from 'vitest';
import { AxiosError, type AxiosAdapter } from 'axios';
import { api } from './client';
import { logoutRequest, retryPendingLogout } from './auth';

describe('pending logout', () => {
  const okAdapter: AxiosAdapter = async (config) => ({ data: {}, status: 204, statusText: '', headers: {}, config });
  const failingAdapter: AxiosAdapter = async (config) => {
    throw new AxiosError('down', 'ERR_NETWORK', config);
  };

  beforeEach(() => localStorage.clear());

  it('remembers a failed logout and finishes it on the next load', async () => {
    api.defaults.adapter = failingAdapter;
    await logoutRequest();
    expect(localStorage.getItem('nexus.logoutPending')).toBe('1');
    const retried = vi.fn(okAdapter);
    api.defaults.adapter = retried;
    await retryPendingLogout();
    expect(retried).toHaveBeenCalledTimes(1);
    expect(localStorage.getItem('nexus.logoutPending')).toBeNull();
  });
});
