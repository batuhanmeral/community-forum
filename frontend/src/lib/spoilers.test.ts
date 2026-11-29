import { describe, expect, it } from 'vitest';
import { maskInlineSpoilers } from './spoilers';

const M = '[spoiler]';

describe('maskInlineSpoilers', () => {
  it('stays linear on many unclosed openers', () => {
    const body = '>!a '.repeat(10_000);
    const start = performance.now();
    expect(maskInlineSpoilers(body, M)).toBe(body);
    expect(maskInlineSpoilers(`${body}>!x!<`, M)).toBe(M);
    expect(performance.now() - start).toBeLessThan(50);
  });
});
