import { describe, expect, it } from 'vitest';
import type { Cond } from '../../lib/conditions';
import type { Field } from '../../lib/forms';
import { buildCond, condText, parseCond } from './CondEdit';

const fields: Field[] = [
  { code: 'weak', type: 'yesno', label: { uz: 'Holsizlik' } },
  { code: 'smoke', type: 'choice', label: { uz: 'Chekish' }, options: [{ code: 'current', label: { uz: 'Chekadi' } }, { code: 'former', label: { uz: 'Tashlagan' } }] },
];

describe('koʻrsatish sharti', () => {
  it('oddiy shartlar oʻzgarmasdan qayta yigʻiladi', () => {
    const cases: Cond[] = [
      { field: 'weak', eq: 'yes' },
      { field: 'smoke', in: ['current', 'former'] },
      { patient: 'sex', eq: 'f' },
      { all: [{ field: 'weak', eq: 'yes' }, { patient: 'age', gte: 18 }] },
      { any: [{ field: 'smoke', eq: 'current' }, { patient: 'pregnant', eq: true }] },
    ];
    for (const c of cases) expect(buildCond(parseCond(c))).toEqual(c);
  });
  it('murakkab shart tegilmaydi', () => {
    const c: Cond = { not: { field: 'weak', eq: 'yes' } };
    expect(parseCond(c).mode).toBe('complex');
    expect(buildCond(parseCond(c))).toEqual(c);
  });
  it('shart yoʻq — «doim»; boʻsh qiymatli shart saqlanmaydi', () => {
    expect(parseCond(undefined).mode).toBe('always');
    expect(buildCond({ mode: 'if', join: 'all', leaves: [{ src: 'field', key: 'smoke', op: 'in', value: [] }] })).toBeUndefined();
  });
  it('shart oddiy soʻzlar bilan oʻqiladi', () => {
    expect(condText({ all: [{ field: 'weak', eq: 'yes' }, { patient: 'age', gte: 18 }] }, fields)).toBe('«Holsizlik» = Ha va yoshi ≥ 18');
    expect(condText({ field: 'smoke', in: ['current', 'former'] }, fields)).toBe('«Chekish» quyidagilardan biri: Chekadi yoki Tashlagan');
  });
});
