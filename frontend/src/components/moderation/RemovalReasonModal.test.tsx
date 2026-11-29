import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, expect, it, vi } from 'vitest';
import '@/i18n';
import { RemovalReasonModal } from './RemovalReasonModal';

const mocks = vi.hoisted(() => ({ list: vi.fn() }));
vi.mock('@/api/moderation', () => ({ listRemovalReasons: mocks.list }));

beforeEach(() => {
  vi.clearAllMocks();
  mocks.list.mockResolvedValue([{ id: 4, title: 'Spam', body: 'No spam', order: 0 }]);
});

it('blocks removal until a reason is chosen when one is required', async () => {
  const onConfirm = vi.fn().mockResolvedValue(undefined);
  render(<RemovalReasonModal open slug="py" required onClose={vi.fn()} onConfirm={onConfirm} />);
  await screen.findByRole('option', { name: 'Spam' });
  expect(screen.getByRole('button', { name: 'Remove' })).toBeDisabled();
  await userEvent.selectOptions(screen.getByLabelText('Reason'), '4');
  expect(screen.getByRole('button', { name: 'Remove' })).toBeEnabled();
});
