import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { evaluate, pyRound1, type Cond, type Values } from './conditions';

// Server va mijoz ijrochilari bir xil vektorlar to‘plamidan o‘tadi (docs/01-stack.md, 2.1).
const file = fileURLToPath(new URL('../../../descriptions/vectors/conditions.json', import.meta.url));
const { vectors } = JSON.parse(readFileSync(file, 'utf8')) as { vectors: { cond: Cond; values: Values; patient?: Values; expect: boolean }[] };

describe('conditions: descriptions/vectors/conditions.json', () => {
  it('vektorlar bor', () => expect(vectors.length).toBeGreaterThan(0));
  vectors.forEach((v, i) => {
    it(`#${i + 1} ${JSON.stringify(v.cond)} ← ${JSON.stringify(v.values)}`, () => {
      expect(evaluate(v.cond, v.values, v.patient)).toBe(v.expect);
    });
  });
});

describe('conditions: Python semantikasi', () => {
  it('round(x, 1) — Python bilan bir xil', () => {
    expect(pyRound1(0.25)).toBe(0.2);
    expect(pyRound1(0.75)).toBe(0.8);
    expect(pyRound1(29.75)).toBe(29.8);
    expect(pyRound1(2.675)).toBe(2.7);
    expect(pyRound1(24.95)).toBe(24.9);
    expect(pyRound1(81 / 1.65 ** 2)).toBe(29.8);
  });
  it('True == 1; satr songa teng emas', () => {
    expect(evaluate({ field: 'a', eq: 1 }, { a: true })).toBe(true);
    expect(evaluate({ field: 'a', eq: 1 }, { a: '1' })).toBe(false);
    expect(evaluate({ field: 'a', ne: 1 }, { a: '1' })).toBe(true);
  });
  it('turi mos kelmagan taqqoslash — false', () => {
    expect(evaluate({ field: 'a', gt: 'x' }, { a: 5 })).toBe(false);
    expect(evaluate({ field: 'a', in: 5 }, { a: 5 })).toBe(false);
    expect(evaluate({ field: 'a', in: 'abc' }, { a: 'b' })).toBe(true);
  });
  it('hisoblangan qiymat borligicha olinadi; nomaʼlum formula — false', () => {
    expect(evaluate({ calc: 'bmi', gte: 25 }, { bmi: 31, height: 180, weight: 70 })).toBe(true);
    expect(evaluate({ calc: 'nope', eq: 1 }, {})).toBe(false);
  });
  it('birinchi uchragan operator ishlaydi', () => {
    expect(evaluate({ field: 'n', gte: 1, lte: 0 }, { n: 5 })).toBe(true);
  });
});
