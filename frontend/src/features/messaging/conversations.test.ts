import { describe, expect, it } from 'vitest';
import type { Conversation } from './types';
import { appendPage } from './conversations';

const conv = (id: number, unread = 0) => ({ id, unread_count: unread }) as Conversation;

describe('conversation paging', () => {
  it('appends a page without duplicating rows that shifted down', () => {
    expect(appendPage([conv(1), conv(2)], [conv(2), conv(3)]).map((c) => c.id)).toEqual([1, 2, 3]);
  });
});
