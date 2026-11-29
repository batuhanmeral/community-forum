import { beforeEach, describe, expect, it, vi } from 'vitest';
import { act, render, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { Provider } from 'react-redux';
import { configureStore } from '@reduxjs/toolkit';
import authReducer, { logout, sessionChanged, setAccessToken } from '@/features/auth/authSlice';
import type { User } from '@/features/auth/types';
import * as authApi from '@/api/auth';
import { fakeJwt } from '@/test/fakeJwt';
import { AppLayout } from './AppLayout';

vi.mock('@/api/auth', () => ({ fetchMe: vi.fn() }));
vi.mock('./Navbar', () => ({
  Navbar: ({ onOpenMenu }: { onOpenMenu?: () => void }) => (
    <button type="button" onClick={onOpenMenu}>
      Open menu
    </button>
  ),
}));
vi.mock('./Sidebar', () => ({ Sidebar: () => null, SidebarNav: () => null }));
vi.mock('./HomeRightSidebar', () => ({ HomeRightSidebar: () => null }));

const fetchMe = vi.mocked(authApi.fetchMe);
const ALICE_ACCESS = fakeJwt({ user_id: 1 });

const alice: User = {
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

function renderLayout() {
  const store = configureStore({ reducer: { auth: authReducer } });
  store.dispatch(setAccessToken(ALICE_ACCESS));
  render(
    <Provider store={store}>
      <MemoryRouter>
        <AppLayout />
      </MemoryRouter>
    </Provider>,
  );
  return store;
}

describe('AppLayout session loading', () => {
  beforeEach(() => {
    localStorage.clear();
    fetchMe.mockReset();
  });

  it('drops a /users/me/ response that arrives after logout', async () => {
    let resolve!: (user: User) => void;
    fetchMe.mockReturnValue(new Promise((r) => (resolve = r)));
    const store = renderLayout();
    await waitFor(() => expect(fetchMe).toHaveBeenCalledTimes(1));
    act(() => {
      store.dispatch(logout());
    });
    await act(async () => resolve(alice));
    expect(store.getState().auth.user).toBeNull();
    expect(store.getState().auth.status).toBe('idle');
  });

  it("drops the previous account's /users/me/ response after a switch", async () => {
    const bob: User = { ...alice, id: 99, username: 'bob' };
    const pending: Array<(user: User) => void> = [];
    fetchMe.mockImplementation(() => new Promise((r) => pending.push(r)));
    const store = renderLayout();
    await waitFor(() => expect(fetchMe).toHaveBeenCalledTimes(1));
    act(() => {
      store.dispatch(sessionChanged('99'));
    });
    await waitFor(() => expect(fetchMe).toHaveBeenCalledTimes(2));
    await act(async () => pending[0](alice));
    expect(store.getState().auth.user).toBeNull();
    await act(async () => pending[1](bob));
    expect(store.getState().auth.user).toEqual(bob);
  });
});
