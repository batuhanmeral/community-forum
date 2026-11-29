import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { Provider } from 'react-redux';
import { configureStore } from '@reduxjs/toolkit';
import { beforeEach, expect, it, vi } from 'vitest';
import '@/i18n';
import authReducer, { setUser } from '@/features/auth/authSlice';
import { ModmailThreadPage } from './ModmailThreadPage';
import * as api from '@/api/modmail';

vi.mock('@/api/modmail');

const messages = {
  count: 2,
  next: null,
  previous: null,
  results: [
    { id: 1, author_username: 'alice', from_moderator: false, body: 'Please help', created: '2026-11-01T10:00:00Z' },
    { id: 2, author_username: null, from_moderator: true, body: 'On it', created: '2026-11-01T11:00:00Z' },
  ],
};

function renderPage() {
  const store = configureStore({ reducer: { auth: authReducer } });
  store.dispatch(setUser({ id: 7, username: 'mod' } as never));
  return render(
    <Provider store={store}>
      <MemoryRouter initialEntries={['/modmail/3']}>
        <Routes>
          <Route path="/modmail/:id" element={<ModmailThreadPage />} />
        </Routes>
      </MemoryRouter>
    </Provider>,
  );
}

const creatorThread = {
  id: 3, community: 'py', subject: 'Help', status: 'open' as const,
  creator_username: 'alice', unread: false, created: '', updated: '',
};

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(api.listModmailMessages).mockResolvedValue(messages as never);
  vi.mocked(api.markModmailRead).mockResolvedValue(undefined);
});

it('shows the mod team instead of a moderator name to the creator and hides moderator controls', async () => {
  vi.mocked(api.getModmailThread).mockResolvedValue(creatorThread);
  renderPage();
  expect(await screen.findByText('On it')).toBeInTheDocument();
  expect(screen.getByText(/Moderators/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Archive' })).not.toBeInTheDocument();
  expect(screen.queryByLabelText('Internal note')).not.toBeInTheDocument();
  expect(api.markModmailRead).toHaveBeenCalledWith(3);
});
