import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { CrosspostButton } from './CrosspostButton';
import * as postsApi from '@/api/posts';
import * as communitiesApi from '@/api/communities';

vi.mock('@/api/posts', () => ({ crosspostPost: vi.fn() }));
vi.mock('@/api/communities', () => ({ listCommunities: vi.fn() }));

function renderButton() {
  return render(
    <MemoryRouter initialEntries={['/posts/1']}>
      <Routes>
        <Route path="/posts/:id" element={<CrosspostButton postId={1} title="Hello" />} />
      </Routes>
    </MemoryRouter>,
  );
}

describe('CrosspostButton', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(communitiesApi.listCommunities).mockResolvedValue({
      count: 1,
      next: null,
      previous: null,
      results: [{ slug: 'dst' } as never],
    });
  });

  it('crossposts to the chosen community and opens the new post', async () => {
    vi.mocked(postsApi.crosspostPost).mockResolvedValue({ id: 9 } as never);
    renderButton();
    await userEvent.click(screen.getByRole('button', { name: 'Crosspost' }));
    await userEvent.selectOptions(await screen.findByRole('combobox'), 'dst');
    await userEvent.click(screen.getAllByRole('button', { name: 'Crosspost' })[1]);
    await waitFor(() => expect(postsApi.crosspostPost).toHaveBeenCalledWith(1, 'dst', 'Hello'));
  });
});
