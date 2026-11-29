import type { ComponentProps } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, render } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { Provider } from 'react-redux';
import { configureStore } from '@reduxjs/toolkit';
import authReducer, { logout, setUser } from '@/features/auth/authSlice';
import messagingReducer from '@/features/messaging/messagingSlice';
import notificationReducer from '@/features/notifications/notificationSlice';
import { Navbar } from './Navbar';
import * as usersApi from '@/api/users';

vi.mock('@/api/users', () => ({ getUnreadCounts: vi.fn() }));
vi.mock('@/api/messaging', () => ({ listConversations: vi.fn() }));
vi.mock('@/api/notifications', () => ({ listNotifications: vi.fn() }));
vi.mock('@/api/auth', () => ({ logoutRequest: vi.fn() }));
vi.mock('@/api/realtime', () => ({ requestRealtimeTicket: vi.fn().mockResolvedValue('tkt') }));

const users = vi.mocked(usersApi);

function LocationProbe() {
  const { pathname, search } = useLocation();
  return <output data-testid="location">{pathname + search}</output>;
}

function renderNavbar(props: ComponentProps<typeof Navbar> = {}) {
  const store = configureStore({
    reducer: { auth: authReducer, messaging: messagingReducer, notifications: notificationReducer },
  });
  store.dispatch(
    setUser({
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
    }),
  );
  render(
    <Provider store={store}>
      <MemoryRouter>
        <Navbar {...props} />
        <LocationProbe />
      </MemoryRouter>
    </Provider>,
  );
  return store;
}

function setHidden(hidden: boolean) {
  Object.defineProperty(document, 'hidden', { configurable: true, value: hidden });
}

describe('Navbar unread badges', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers();
    users.getUnreadCounts.mockResolvedValue({ notifications: 5, messages: 3 });
  });

  afterEach(() => {
    setHidden(false);
    vi.useRealTimers();
  });

  it('ignores unread counts that arrive after logout', async () => {
    let resolve!: (counts: { notifications: number; messages: number }) => void;
    users.getUnreadCounts.mockReturnValue(
      new Promise((r) => {
        resolve = r;
      }),
    );
    const store = renderNavbar();
    expect(users.getUnreadCounts).toHaveBeenCalledTimes(1);
    act(() => {
      store.dispatch(logout());
    });
    await act(async () => {
      resolve({ notifications: 5, messages: 3 });
    });
    expect(store.getState().messaging.dmUnreadCount).toBe(0);
    expect(store.getState().notifications.unreadCount).toBe(0);
  });
});