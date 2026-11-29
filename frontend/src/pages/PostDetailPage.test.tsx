import { describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { Provider } from 'react-redux';
import { configureStore } from '@reduxjs/toolkit';
import authReducer, { setUser } from '@/features/auth/authSlice';
import type { Post } from '@/features/posts/types';
import { PostDetailPage } from './PostDetailPage';
import * as postsApi from '@/api/posts';
import * as communitiesApi from '@/api/communities';
import * as commentsApi from '@/api/comments';

vi.mock('@/api/posts', () => ({
  getPost: vi.fn(),
  deletePost: vi.fn(),
  setPostSticky: vi.fn(),
  setPostSpoiler: vi.fn(),
  updatePost: vi.fn(),
  listPostRevisions: vi.fn(),
  approvePost: vi.fn(),
  rejectPost: vi.fn(),
}));
vi.mock('@/api/communities', () => ({ getCommunity: vi.fn() }));
vi.mock('@/api/comments', () => ({
  listComments: vi.fn(),
  createComment: vi.fn(),
  listCommentRevisions: vi.fn(),
}));
vi.mock('@/api/moderation', () => ({ listRemovalReasons: vi.fn().mockResolvedValue([]) }));
vi.mock('@/api/search', () => ({ searchUsers: vi.fn() }));

const basePost = {
  id: 5,
  author: 9,
  author_username: 'bob',
  community: 'py',
  flair: null,
  flair_detail: null,
  kind: 'text',
  title: 'Title',
  body: 'body',
  body_html: '<p>body</p>',
  is_deleted: false,
  url: '',
  image: null,
  is_nsfw: false,
  is_pinned: false,
  is_approved: true,
  score: 0,
  comment_count: 0,
  user_vote: null,
  is_saved: false,
  poll: null,
  created_at: '2026-10-01T00:00:00Z',
  edited_at: null,
} as unknown as Post;

function renderPage() {
  const store = configureStore({ reducer: { auth: authReducer } });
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
  return render(
    <Provider store={store}>
      <MemoryRouter initialEntries={['/posts/5']}>
        <Routes>
          <Route path="/posts/:id" element={<PostDetailPage />} />
        </Routes>
      </MemoryRouter>
    </Provider>,
  );
}

describe('PostDetailPage pending banner', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(commentsApi.listComments).mockResolvedValue({
      count: 0,
      next: null,
      previous: null,
      results: [],
    });
    vi.mocked(communitiesApi.getCommunity).mockRejectedValue(new Error('skip'));
  });

  it('tells the author a held post awaits approval', async () => {
    vi.mocked(postsApi.getPost).mockResolvedValue({ ...basePost, is_approved: false });
    renderPage();
    expect(await screen.findByText(/awaiting moderator approval/i)).toBeInTheDocument();
  });
});

describe('PostDetailPage moderator approval', () => {
  const held = { ...basePost, is_approved: false, edited_at: '2026-10-02T10:00:00.123456Z' } as Post;

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(commentsApi.listComments).mockResolvedValue({
      count: 0,
      next: null,
      previous: null,
      results: [],
    });
    vi.mocked(communitiesApi.getCommunity).mockResolvedValue({ my_role: 'moderator' } as never);
  });

  it('approves the version on screen and shows the result', async () => {
    vi.mocked(postsApi.getPost).mockResolvedValueOnce(held).mockResolvedValueOnce(basePost);
    vi.mocked(postsApi.approvePost).mockResolvedValue();
    renderPage();
    await userEvent.click(await screen.findByRole('button', { name: 'Approve' }));
    expect(postsApi.approvePost).toHaveBeenCalledWith(5, '2026-10-02T10:00:00.123456Z');
    await waitFor(() =>
      expect(screen.queryByText(/awaiting moderator approval/i)).not.toBeInTheDocument(),
    );
  });

  it('hides moderator actions from the author', async () => {
    vi.mocked(communitiesApi.getCommunity).mockResolvedValue({ my_role: null } as never);
    vi.mocked(postsApi.getPost).mockResolvedValue(held);
    renderPage();
    await screen.findByText(/awaiting moderator approval/i);
    expect(screen.queryByRole('button', { name: 'Approve' })).not.toBeInTheDocument();
  });
});

