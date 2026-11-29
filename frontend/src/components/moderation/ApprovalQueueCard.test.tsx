import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { AxiosError, type AxiosResponse } from 'axios';
import type { Post } from '@/features/posts/types';
import { ApprovalQueueCard } from './ApprovalQueueCard';
import * as postsApi from '@/api/posts';

vi.mock('@/api/posts', () => ({
  listApprovalQueue: vi.fn(),
  approvePost: vi.fn(),
  rejectPost: vi.fn(),
}));

const api = vi.mocked(postsApi);

function held(id: number): Post {
  return {
    id,
    title: `held ${id}`,
    author_username: 'bob',
    created_at: '2026-10-01T00:00:00Z',
    edited_at: null,
  } as unknown as Post;
}

function page(results: Post[], next: string | null = null) {
  return { count: results.length, next, previous: null, results };
}

function renderCard() {
  return render(
    <MemoryRouter>
      <ApprovalQueueCard slug="py" />
    </MemoryRouter>,
  );
}

describe('ApprovalQueueCard', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    api.listApprovalQueue.mockResolvedValue(page([held(1)]));
  });

  it('reloads and explains when the post changed since it loaded', async () => {
    api.approvePost.mockRejectedValue(new AxiosError('conflict', '409', undefined, undefined, {
      status: 409,
    } as AxiosResponse));
    renderCard();
    await userEvent.click(await screen.findByRole('button', { name: 'Approve' }));
    expect(await screen.findByText(/edited after you loaded it/)).toBeInTheDocument();
    await waitFor(() => expect(api.listApprovalQueue).toHaveBeenCalledTimes(2));
    expect(screen.getByText('held 1')).toBeInTheDocument();
  });
});
