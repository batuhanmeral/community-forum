// @vitest-environment node
/// <reference types="node" />
import { describe, it, expect } from 'vitest';
import { ESLint } from 'eslint';
import { fileURLToPath } from 'node:url';

const SVG_MESSAGE = 'Use a lucide-react icon instead of an inline <svg>.';

const COLOUR_MESSAGE =
  'Use a design token (var(--color-*)) instead of a hard-coded colour, gradient or blur.';

const I18N_MESSAGE = 'Use t() with an i18n key instead of hard-coded UI text.';

const eslint = new ESLint({ cwd: fileURLToPath(new URL('../..', import.meta.url)) });

export async function lint(code: string, filePath = 'src/pages/__Probe.tsx'): Promise<string[]> {
  const [result] = await eslint.lintText(code, { filePath });
  return result.messages.filter((m) => m.ruleId === 'no-restricted-syntax').map((m) => m.message);
}

describe('icon lint rules', () => {
  it('inline <svg> is not allowed in components', async () => {
    expect(await lint('export const X = () => <svg viewBox="0 0 1 1" />;')).toContain(SVG_MESSAGE);
  });
});

describe('colour lint rules', () => {
  it.each([
    'export const X = () => <div className="bg-[#123456]" />;',
    "export const X = () => <div style={{ background: 'linear-gradient(1deg, red, blue)' }} />;",
    'export const X = () => <div className={`a ${b} bg-[#123456]`} />;',
  ])('hard-coded colours and effects are rejected: %s', async (code) => {
    expect(await lint(code)).toContain(COLOUR_MESSAGE);
  });
});

describe('i18n lint rules', () => {
  it.each([
    'export const X = () => <p>Hello world</p>;',
    'export const X = () => <input placeholder="Search" />;',
    "export const X = ({ a }) => <p>{a ? 'Loading…' : null}</p>;",
  ])('English UI text is rejected: %s', async (code) => {
    expect(await lint(code)).toContain(I18N_MESSAGE);
  });
});
