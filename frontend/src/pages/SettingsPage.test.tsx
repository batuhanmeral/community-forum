import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { Provider } from 'react-redux';
import { configureStore } from '@reduxjs/toolkit';
import authReducer, { setUser } from '@/features/auth/authSlice';
import { SettingsPage } from './SettingsPage';
import * as usersApi from '@/api/users';
import * as followApi from '@/api/follow';
import * as postsApi from '@/api/posts';

vi.mock('@/api/users', () => ({
  changePassword: vi.fn(),
  deleteAccount: vi.fn(),
  downloadAccountExport: vi.fn(),
  updatePreferences: vi.fn(),
  getMfaStatus: vi.fn().mockResolvedValue({ available: false, enabled: false, recovery_codes_remaining: 0 }),
  startMfaSetup: vi.fn(),
  confirmMfa: vi.fn(),
  disableMfa: vi.fn(),
  regenerateRecoveryCodes: vi.fn(),
}));

vi.mock('@/lib/push', () => ({
  getPushState: vi.fn().mockResolvedValue('unsupported'),
  enablePush: vi.fn(),
  disablePush: vi.fn(),
}));
vi.mock('@/api/push', () => ({
  getPushPreferences: vi.fn().mockRejectedValue(new Error('off')),
  updatePushPreferences: vi.fn(),
}));

vi.mock('@/api/posts', () => ({ listFeedExclusions: vi.fn(), setFeedExclusion: vi.fn() }));

vi.mock('@/api/follow', () => ({
  listBlocked: vi.fn(),
  unblockUser: vi.fn(),
}));

const changePassword = vi.mocked(usersApi.changePassword);
const listBlocked = vi.mocked(followApi.listBlocked);
const unblockUser = vi.mocked(followApi.unblockUser);

const testUser = {
  id: 1,
  username: 'alice',
  email: 'a@x.com',
  email_verified: true,
  avatar: null,
  bio: '',
  country: '',
  show_nsfw: false,
  post_karma: 0,
  comment_karma: 0,
};

function renderPage() {
  const store = configureStore({ reducer: { auth: authReducer } });
  store.dispatch(setUser(testUser));
  return {
    store,
    ...render(
      <Provider store={store}>
        <MemoryRouter>
          <SettingsPage />
        </MemoryRouter>
      </Provider>,
    ),
  };
}

describe('SettingsPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    listBlocked.mockResolvedValue({ count: 0, next: null, previous: null, results: [] });
    changePassword.mockResolvedValue({ access: 'new-access' });
    unblockUser.mockResolvedValue();
    vi.mocked(postsApi.listFeedExclusions).mockResolvedValue([]);
    vi.mocked(postsApi.setFeedExclusion).mockResolvedValue();
  });

  it('stores the new access token after a password change', async () => {
    const { store } = renderPage();
    await userEvent.type(screen.getByLabelText(/current password/i), 'old-pass');
    await userEvent.type(screen.getByLabelText(/^new password$/i), 'new-pass-1');
    await userEvent.type(screen.getByLabelText(/confirm new password/i), 'new-pass-1');
    await userEvent.click(screen.getByRole('button', { name: /update password/i }));

    await waitFor(() => expect(store.getState().auth.accessToken).toBe('new-access'));
  });

  it('deletes the account with the password and signs out', async () => {
    vi.mocked(usersApi.deleteAccount).mockResolvedValue();
    const { store } = renderPage();
    localStorage.setItem('nexus.session', '1');
    await userEvent.click(screen.getByRole('button', { name: /^delete account$/i }));
    await userEvent.type(screen.getByLabelText(/confirm with your password/i), 'pw-123');
    await userEvent.click(screen.getByRole('button', { name: /delete my account permanently/i }));
    await waitFor(() => expect(store.getState().auth.user).toBeNull());
    expect(vi.mocked(usersApi.deleteAccount)).toHaveBeenCalledWith('pw-123');
    expect(localStorage.getItem('nexus.session')).toBeNull();
  });

  it('sends the deletion outside the cross-tab lock so a refresh can still run', async () => {
    const order: string[] = [];
    vi.mocked(usersApi.deleteAccount).mockImplementation(async () => {
      order.push('delete');
    });
    const request = vi.fn(async (_name: string, fn: () => Promise<unknown>) => {
      order.push('lock');
      return fn();
    });
    Object.defineProperty(navigator, 'locks', { configurable: true, value: { request } });
    try {
      const { store } = renderPage();
      await userEvent.click(screen.getByRole('button', { name: /^delete account$/i }));
      await userEvent.type(screen.getByLabelText(/confirm with your password/i), 'pw-123');
      await userEvent.click(screen.getByRole('button', { name: /delete my account permanently/i }));
      await waitFor(() => expect(store.getState().auth.user).toBeNull());
      expect(order).toEqual(['delete', 'lock']);
    } finally {
      delete (navigator as { locks?: unknown }).locks;
    }
  });
});

