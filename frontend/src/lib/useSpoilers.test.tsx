import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useSpoilers } from './useSpoilers';

function Body({ html }: { html: string }) {
  const [ref, onClick, onKeyDown] = useSpoilers(html);
  return (
    <div
      data-testid="body"
      ref={ref}
      onClick={onClick}
      onKeyDown={onKeyDown}
      dangerouslySetInnerHTML={{ __html: html }}
    />
  );
}

const HTML = '<p>a <span class="spoiler">twist</span> b</p>';

describe('useSpoilers', () => {
  it('reveals on click and drops the button semantics', async () => {
    render(<Body html={HTML} />);
    await userEvent.click(screen.getByRole('button'));
    const el = screen.getByText('twist');
    expect(el).toHaveClass('spoiler-revealed');
    expect(el).toHaveAttribute('aria-expanded', 'true');
    expect(screen.queryByRole('button')).toBeNull();
  });
});
