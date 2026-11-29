import { beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { Provider } from 'react-redux';
import { configureStore } from '@reduxjs/toolkit';
import authReducer from '@/features/auth/authSlice';
import type { Comment } from '@/features/comments/types';
import { CommentSection } from './CommentSection';
import * as commentsApi from '@/api/comments';

vi.mock('@/api/comments', () => ({
  listComments: vi.fn(),
  createComment: vi.fn(),
  updateComment: vi.fn(),
  deleteComment: vi.fn(),
  listCommentRevisions: vi.fn(),
}));

const listComments = vi.mocked(commentsApi.listComments);

function comment(id: number, parent: number | null = null): Comment {
  return {
    id,
    post: 1,
    author: 2,
    author_username: 'bob',
    author_avatar: null,
    parent,
    body: `body ${id}`,
    body_html: `<p>body ${id}</p>`,
    is_deleted: false,
    is_accepted: false,
    score: 0,
    user_vote: null,
    is_saved: false,
    created_at: '2026-10-01T00:00:00Z',
    updated_at: '2026-10-01T00:00:00Z',
    edited_at: null,
  };
}

function renderSection(path = '/posts/1', isModerator = false) {
  const store = configureStore({ reducer: { auth: authReducer } });
  return render(
    <Provider store={store}>
      <MemoryRouter initialEntries={[path]}>
        <CommentSection postId={1} isModerator={isModerator} />
      </MemoryRouter>
    </Provider>,
  );
}

beforeAll(() => {
  Element.prototype.scrollIntoView = vi.fn();
});

describe('CommentSection', () => {
  beforeEach(() => vi.clearAllMocks());

  it('drops a load-more page that resolves after the sort changed', async () => {
    let resolveStale: (v: Awaited<ReturnType<typeof commentsApi.listComments>>) => void = () => {};
    listComments
      .mockResolvedValueOnce({ count: 2, next: 'p2', previous: null, results: [comment(1)] })
      .mockReturnValueOnce(new Promise((resolve) => (resolveStale = resolve)))
      .mockResolvedValueOnce({ count: 1, next: null, previous: null, results: [comment(3)] });
    renderSection();
    await userEvent.click(await screen.findByRole('button', { name: 'Load more comments' }));
    await userEvent.selectOptions(screen.getByRole('combobox'), 'new');
    expect(await screen.findByText('body 3')).toBeInTheDocument();
    resolveStale({ count: 2, next: 'p3', previous: 'p1', results: [comment(2)] });
    await waitFor(() => expect(screen.queryByText('body 2')).not.toBeInTheDocument());
    expect(screen.queryByRole('button', { name: 'Load more comments' })).not.toBeInTheDocument();
  });
});

