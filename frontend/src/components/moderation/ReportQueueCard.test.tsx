import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { ReportQueueCard } from './ReportQueueCard';
import * as moderationApi from '@/api/moderation';
import type { Report } from '@/api/moderation';

vi.mock('@/api/moderation', () => ({
  listModReports: vi.fn(),
  resolveReport: vi.fn(),
  dismissReport: vi.fn(),
}));

const api = vi.mocked(moderationApi);

function report(id: number, overrides: Partial<Report> = {}): Report {
  return {
    id,
    target_type: 'comment',
    object_id: 5,
    target_preview: { text: `comment ${id}`, link: `/posts/1#comment-${id}`, is_deleted: false },
    reason: 'Spam',
    status: 'open',
    created_at: '2026-10-01T00:00:00Z',
    ...overrides,
  };
}

function page(results: Report[], next: string | null = null) {
  return { count: results.length, next, previous: null, results };
}

function renderCard() {
  return render(
    <MemoryRouter>
      <ReportQueueCard slug="py" />
    </MemoryRouter>,
  );
}

describe('ReportQueueCard', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    api.listModReports.mockResolvedValue(page([report(1)]));
  });

  it('links the reported content and never shows a reporter', async () => {
    renderCard();
    expect(await screen.findByRole('link', { name: 'comment 1' })).toHaveAttribute(
      'href',
      '/posts/1#comment-1',
    );
    expect(screen.queryByText(/by u\//)).not.toBeInTheDocument();
  });
});
