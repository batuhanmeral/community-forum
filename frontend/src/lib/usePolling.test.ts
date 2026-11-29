import { renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { usePolling } from './usePolling';

describe('usePolling', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('skips ticks while the tab is hidden', () => {
    const fn = vi.fn();
    const hidden = vi.spyOn(document, 'hidden', 'get').mockReturnValue(true);
    renderHook(() => usePolling(fn, 1000));
    vi.advanceTimersByTime(3000);
    expect(fn).not.toHaveBeenCalled();
    hidden.mockRestore();
  });
});
