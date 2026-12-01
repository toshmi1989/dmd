import { describe, expect, it } from 'vitest';
import type { Cond } from '../../lib/conditions';
import type { Field } from '../../lib/forms';
import { buildCond, condText, fieldSources, parseCond, patientSources } from './CondEdit';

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
    expect(buildCond(parseCond({ field: 'ctx.dx', prefix: ['I10', 'I11'] }))).toEqual({ field: 'ctx.dx', prefix: ['I10', 'I11'] });
  });
  it('murakkab shart ham soʻzlar bilan oʻqiladi', () => {
    expect(condText({ count: [{ field: 'weak', eq: 'yes' }, { field: 'smoke', eq: 'current' }], gte: 2 }, fieldSources(fields))).toBe('quyidagilardan ≥ 2 tasi: «Holsizlik» = Ha; «Chekish» = Chekadi');
    expect(condText({ not: { field: 'weak', eq: 'yes' } }, fieldSources(fields))).toBe('quyidagisi emas: («Holsizlik» = Ha)');
  });
  it('shart oddiy soʻzlar bilan oʻqiladi', () => {
    expect(condText({ field: 'ctx.dx', prefix: ['I10', 'I11'] }, [{ src: 'field', key: 'ctx.dx', label: 'Tashxislar', type: 'codes' }])).toBe('«Tashxislar» kodi bilan boshlanadi: I10 yoki I11');
    expect(condText({ all: [{ field: 'weak', eq: 'yes' }, { patient: 'age', gte: 18 }] }, [...fieldSources(fields), ...patientSources()])).toBe('«Holsizlik» = Ha va yoshi ≥ 18');
    expect(condText({ field: 'smoke', in: ['current', 'former'] }, fieldSources(fields))).toBe('«Chekish» quyidagilardan biri: Chekadi yoki Tashlagan');
  });
});
