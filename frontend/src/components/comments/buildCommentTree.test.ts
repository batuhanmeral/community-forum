import { describe, it, expect } from 'vitest';
import { buildCommentTree } from './tree';
import type { Comment } from '@/features/comments/types';

function c(id: number, parent: number | null): Comment {
  return {
    id,
    post: 1,
    author: 1,
    author_username: 'alice',
    author_avatar: null,
    parent,
    body: `comment ${id}`,
    body_html: `<p>comment ${id}</p>`,
    is_deleted: false,
    is_accepted: false,
    score: 0,
    user_vote: null,
    is_saved: false,
    created_at: '2026-06-24T12:00:00Z',
    updated_at: '2026-06-24T12:00:00Z',
    edited_at: null,
  };
}

describe('buildCommentTree', () => {
  it('promotes orphaned replies (missing parent) to roots', () => {
    const tree = buildCommentTree([c(2, 99)]);
    expect(tree).toHaveLength(1);
    expect(tree[0].id).toBe(2);
  });
});
