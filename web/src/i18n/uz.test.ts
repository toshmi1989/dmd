import { readdirSync, readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';
import { loc, t, typo } from './index';
import { UZ } from './uz';

const src = fileURLToPath(new URL('..', import.meta.url));
const walk = (d: string): string[] => readdirSync(d, { withFileTypes: true }).flatMap(e => (e.isDirectory() ? walk(join(d, e.name)) : [join(d, e.name)]));
const sources = walk(src).filter(f => /\.tsx?$/.test(f) && !/\.test\.ts$/.test(f) && !/i18n[\\/]uz\.ts$/.test(f));
const keys = new Set(Object.keys(UZ));

describe('i18n', () => {
  it('kodda ishlatilgan har bir kalit lugʻatda bor', () => {
    const missing: string[] = [];
    let used = 0;
    for (const f of sources) {
      const text = readFileSync(f, 'utf8');
      // t('kalit'), tMaybe('kalit') va kalitlar jadvallaridagi 'a.b.c' koʻrinishidagi satrlar
      for (const m of text.matchAll(/\bt(?:Maybe)?\(\s*'([\w.]+)'/g)) { used++; if (!keys.has(m[1]!)) missing.push(`${f}: ${m[1]}`); }
      for (const m of text.matchAll(/\?\s*'([a-z]+(?:\.[\w]+)+)'\s*:\s*'([a-z]+(?:\.[\w]+)+)'/g)) for (const k of [m[1]!, m[2]!]) { used++; if (!keys.has(k)) missing.push(`${f}: ${k}`); }
      for (const m of text.matchAll(/:\s*'((?:asg|node|staff|err)\.[\w.]+)'/g)) { used++; if (!keys.has(m[1]!)) missing.push(`${f}: ${m[1]}`); }
    }
    expect(missing).toEqual([]);
    expect(used).toBeGreaterThan(100);
  });

  it('lugʻatdagi har bir kalit ishlatiladi (dinamik kalitlar: err.*, norm.equipment.*)', () => {
    const all = sources.map(f => readFileSync(f, 'utf8')).join('\n');
    const unused = [...keys].filter(k => !k.startsWith('err.') && !k.startsWith('norm.equipment.') && !all.includes(`'${k}'`));
    expect(unused).toEqual([]);
  });

  it('server qaytaradigan har bir xato kodi uchun oʻzbekcha matn bor', () => {
    const server = fileURLToPath(new URL('../../../server/dmd', import.meta.url));
    const codes = new Set<string>();
    for (const f of walk(server).filter(x => x.endsWith('.py'))) {
      for (const m of readFileSync(f, 'utf8').matchAll(/\b(?:DomainError|NotFound|Forbidden|Unauthorized|Conflict|LoginFailed)\(\s*"([a-z0-9_.]+)"/g)) codes.add(m[1]!);
    }
    expect(codes.size).toBeGreaterThan(30);
    expect([...codes].filter(c => !keys.has(`err.${c}`))).toEqual([]);
  });

  it('matnlarda kirill harfi yoʻq, boʻsh matn yoʻq', () => {
    for (const [k, v] of Object.entries(UZ)) {
      expect(v.trim().length, k).toBeGreaterThan(0);
      expect(/[\u0400-\u04FF]/.test(v), k).toBe(false);
    }
  });

  it('oʻzbek harflari: oʻ, gʻ — U+02BB; tutuq belgisi — U+02BC', () => {
    expect(typo("bo'lim boshlig'i")).toBe('boʻlim boshligʻi');
    expect(typo("me'yor")).toBe('meʼyor');
    expect(t('nav.label')).toBe('Boʻlimlar');
    expect(t('staff.free', { n: 3 })).toBe('3 boʻsh');
    for (const k of Object.keys(UZ) as (keyof typeof UZ)[]) expect(/['`’‘]/.test(t(k)), k).toBe(false);
  });

  it('API dan kelgan {uz, ru} nomdan oʻzbekchasi olinadi', () => {
    expect(loc({ uz: "Sog'liqni saqlash bo'limi boshlig'i", ru: 'x' })).toBe('Sogʻliqni saqlash boʻlimi boshligʻi');
    expect(loc(null)).toBe('');
  });
});
