import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { applies, calcValue, run, type Field, type FormDesc } from './forms';

// server/tests/test_registry_forms.py dagi test_form_dependent_questions_and_result va test_form_applies_by_sex_and_age ning aynan oʻzi —
// oʻsha tavsif (descriptions/forms/scr.angina.json) ustida.
const load = (code: string) => JSON.parse(readFileSync(fileURLToPath(new URL(`../../../descriptions/forms/${code}.json`, import.meta.url)), 'utf8')) as FormDesc;
const ANGINA = load('scr.angina');
const adult = { sex: 'f', age: 58 };

describe('forms.run — scr.angina (server testi bilan bir xil)', () => {
  it('boʻsh javob: ikki savol koʻrinadi va ikkalasi yetishmaydi', () => {
    const s = run(ANGINA, {}, adult);
    expect(s.visible).toEqual(['a1', 'a4']);
    expect(s.missing).toEqual(['a1', 'a4']);
    expect(s.complete).toBe(false);
  });
  it('hammasi meʼyorda: toʻliq, natija ok', () => {
    const s = run(ANGINA, { a1: 'no', a4: 'no' }, adult);
    expect(s.complete).toBe(true);
    expect(s.results.map(r => r.level)).toEqual(['ok']);
    expect(s.abnormal).toEqual([]);
  });
  it('bogʻliq savollar «ha» dan keyin paydo boʻladi', () => {
    const s = run(ANGINA, { a1: 'yes', a4: 'no' }, adult);
    expect(s.visible).toEqual(['a1', 'a4', 'a2', 'a3']);
    expect(s.missing).toEqual(['a2', 'a3']);
  });
  it('birinchi mos kelgan natija ishlaydi; rejaga taklif', () => {
    const s = run(ANGINA, { a1: 'yes', a4: 'no', a2: 'yes', a3: 'yes' }, adult);
    expect(s.results.map(r => r.level)).toEqual(['bad']);
    expect(s.suggest).toEqual([{ fd: 'ecg' }, { referral: 'card' }]);
    expect(s.abnormal).toEqual(['a1', 'a2', 'a3']);
    expect(run(ANGINA, { a1: 'no', a4: 'yes', a2: 'no', a3: 'no' }, adult).results[0]?.text.uz).toBe('Hansirash — baholash kerak');
    expect(run(ANGINA, { a1: 'yes', a4: 'no', a2: 'no', a3: 'no' }, adult).results).toHaveLength(1);
    expect(run(ANGINA, { a1: 'yes', a4: 'no', a2: 'no', a3: 'no' }, adult).results[0]?.level).toBe('warn');
  });
  it('yashiringan savol javobi natijaga taʼsir qilmaydi', () => {
    const s = run(ANGINA, { a1: 'no', a4: 'no', a2: 'yes', a3: 'yes' }, adult);
    expect(s.complete).toBe(true);
    expect(s.results.map(r => r.level)).toEqual(['ok']);
  });
  it('yaroqsiz qiymat', () => expect(run(ANGINA, { a1: 'maybe', a4: 'no' }, adult).invalid).toEqual(['a1']));
});

describe('forms.applies', () => {
  it('jins va yosh chegarasi', () => {
    expect(applies(ANGINA, { sex: 'm', age: 18 })).toBe(true);
    expect(applies(ANGINA, { sex: 'm', age: 17 })).toBe(false);
    const prostate = { applies: { sex: 'm', age_min: 45 } };
    expect([{ sex: 'm', age: 45 }, { sex: 'm', age: 44 }, { sex: 'f', age: 60 }].map(p => applies(prostate, p))).toEqual([true, false, false]);
  });
  it('ages, pregnant, yoshi nomaʼlum', () => {
    expect(applies({ applies: { ages: [3, 5] } }, { age: 3 })).toBe(true);
    expect(applies({ applies: { ages: [3, 5] } }, { age: 4 })).toBe(false);
    expect(applies({ applies: { pregnant: true } }, { sex: 'f', age: 30 })).toBe(false);
    expect(applies({ applies: { pregnant: true } }, { sex: 'f', age: 30, pregnant: true })).toBe(true);
    expect(applies({ applies: { age_min: 18 } }, {})).toBe(false);
    expect(applies({ applies: null }, {})).toBe(true);
  });
});

describe('forms.run — qoidalar', () => {
  const f = (x: Partial<Field> & { code: string; type: Field['type'] }): Field => ({ label: { uz: x.code }, ...x });
  const form = (fields: Field[]): FormDesc => ({ code: 'form.t', version: 1, title: { uz: 't' }, fields });
  it('required koʻrsatilmasa: ha/yoʻq va tanlov majburiy, qolgani yoʻq; boʻlim, izoh, hisob sanalmaydi', () => {
    const s = run(form([f({ code: 'y', type: 'yesno' }), f({ code: 'c', type: 'choice', options: [{ code: 'a', label: {} }] }), f({ code: 't', type: 'text' }),
      f({ code: 'o', type: 'yesno', required: false }), f({ code: 's', type: 'section' }), f({ code: 'k', type: 'calc' })]), {});
    expect(s.missing).toEqual(['y', 'c']);
  });
  it('require_if va rol («asks»)', () => {
    const fm = form([f({ code: 'g', type: 'choice', options: [{ code: 'done', label: {} }, { code: 'no', label: {} }] }),
      f({ code: 'v', type: 'number', required: false, min: 1, max: 9, show_if: { field: 'g', eq: 'done' }, require_if: { field: 'g', eq: 'done' } }),
      f({ code: 'd', type: 'text', required: true, asks: ['role.doctor'] })]);
    expect(run(fm, { g: 'done' }, null, 'role.nurse').missing).toEqual(['v']);
    expect(run(fm, { g: 'no' }, null, 'role.nurse').complete).toBe(true);
    expect(run(fm, { g: 'no' }).missing).toEqual(['d']);
  });
  it('son chegarasi, bir nechta javob, boʻsh satr — javob emas', () => {
    const fm = form([f({ code: 'n', type: 'number', min: 40, max: 300 }), f({ code: 'm', type: 'multi', options: [{ code: 'a', label: {} }, { code: 'b', label: {} }] }), f({ code: 't', type: 'text', required: true })]);
    expect(run(fm, { n: 999, m: ['a', 'x'], t: '' }).invalid).toEqual(['n', 'm']);
    expect(run(fm, { n: 39, t: '' }).invalid).toEqual(['n']);
    expect(run(fm, { n: '120', t: 'x' }).invalid).toEqual(['n']);
    expect(run(fm, { n: 120, m: ['b'], t: '' }).missing).toEqual(['t']);
  });
  it('meʼyordan tashqari javoblar', () => {
    const fm = form([f({ code: 'a', type: 'choice', normal: 'no', options: [{ code: 'no', label: {} }, { code: 'yes', label: {}, level: 'danger' }] })]);
    expect(run(fm, { a: 'yes' }).abnormal).toEqual(['a']);
    expect(run(fm, { a: 'no' }).abnormal).toEqual([]);
  });
});

describe('forms: haqiqiy tavsiflar', () => {
  it('shikoyatlar shakli: 384 maydon; «ha» javobi aniqlashtiruvchi savollarni ochadi', () => {
    const c = load('form.doctor.complaints');
    expect(c.fields).toHaveLength(384);
    const before = run(c, {}, adult, 'role.family_doctor');
    const after = run(c, { weak: 'yes' }, adult, 'role.family_doctor');
    expect(before.visible).not.toContain('weak_onset');
    expect(after.visible).toContain('weak_onset');
    expect(after.abnormal).toEqual(['weak']);
    expect(before.complete).toBe(true);
  });
  it('hisoblanadigan maydonlar', () => {
    const a = load('form.nurse.anthropometry');
    const field = (code: string) => a.fields.find(x => x.code === code)!;
    expect(calcValue(field('bmi'), { height: 165, weight: 81 })).toBe(29.8);
    expect(calcValue(field('whr'), { waist: 85, hips: 100 })).toBe(0.85);
    expect(calcValue(field('whr'), { waist: 85 })).toBeNull();
    expect(calcValue(field('whr'), { waist: 85, hips: 0 })).toBeNull();
  });
});

// Ballik soʻrovnoma — server/tests/test_registry_forms.py dagi test_findrisc_points_match_on_both_sides bilan bir xil holatlar.
describe('ballar — scr.findrisc (server bilan bir xil)', () => {
  const F = load('scr.findrisc');
  const full = { height: 170, weight: 92, waist_m: 104, act: 'no', veg: 'no', bpmed: 'yes', glu: 'no', family: 'first' };
  it('toʻliq javob: 20 ball, yuqori xavf', () => {
    const r = run(F, full, { sex: 'm', age: 58 });
    expect(r.calc).toEqual({ bmi: 31.8, score: 20 });
    expect(r.results[0]?.level).toBe('bad');
  });
  it('bel aylanasisiz: pastki chegara 16, natija kutilmaydi (yuzma-yuz savol qoldi)', () => {
    const { waist_m: _, ...rest } = full;
    const r = run(F, rest, { sex: 'm', age: 58 });
    expect(r.calc?.score).toBe(16);
    expect(r.missing).toEqual(['waist_m']);
    expect(r.results).toEqual([]);
  });
  it('yosh 41, hammasi yaxshi: 0 ball, past xavf', () => {
    const r = run(F, { height: 170, weight: 60, waist_m: 90, act: 'yes', veg: 'yes', bpmed: 'no', glu: 'no', family: 'no' }, { sex: 'm', age: 41 });
    expect(r.calc?.score).toBe(0);
    expect(r.results[0]?.level).toBe('ok');
  });
});

// Kiritish tekshiruvlari: descriptions/vectors/checks.json — server ham aynan shu natijani beradi (test_check_vectors).
type CheckVector = { form: string; answers: Record<string, never>; patient: Record<string, never>; context: Record<string, never>; expect: { invalid: string[]; checks: string[]; unconfirmed: string[]; fix: { field: string; value: number }[] } };
const checkVectors = (JSON.parse(readFileSync(fileURLToPath(new URL('../../../descriptions/vectors/checks.json', import.meta.url)), 'utf8')) as { vectors: CheckVector[] }).vectors;
describe('forms.run — kiritish tekshiruvlari (descriptions/vectors/checks.json)', () => {
  it('vektorlar bor', () => expect(checkVectors.length).toBeGreaterThan(0));
  checkVectors.forEach((v, i) => {
    it(`#${i + 1} ${v.form} ← ${JSON.stringify(v.answers)}`, () => {
      const r = run(load(v.form), v.answers, v.patient, null, v.context);
      expect({ invalid: r.invalid, checks: (r.checks ?? []).map(c => c.code), unconfirmed: r.unconfirmed, fix: (r.checks ?? []).flatMap(c => (c.fix ? [c.fix] : [])) }).toEqual(v.expect);
    });
  });
});
