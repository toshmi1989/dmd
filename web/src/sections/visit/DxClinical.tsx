import { useMutation, useQuery } from '@tanstack/react-query';
import { useEffect, useMemo, useState } from 'react';
import { t } from '../../i18n';
import { errorText, get, put } from '../../lib/api';
import type { Dx } from '../../lib/visits';
import { Btn, Field, Note, Skeleton } from '../../ui/kit';

type Bases = { bases: { id: number; uz: string; cyr: string; n: number }[]; axes: string[] };
type Rows = { rows: [number[], number][]; texts: Record<string, { uz: string; cyr: string }>; axis: Record<string, number | null>; fields: string[] };

const FIELD_LABEL: Record<string, string> = { '[№]': 'dx.cl.f.no', '[ҳафта]': 'dx.cl.f.week', '[кун]': 'dx.cl.f.day', '[ой]': 'dx.cl.f.month', '[ёш]': 'dx.cl.f.age', '[ўлчам]': 'dx.cl.f.size' };
const FIELD_LAT: Record<string, string> = { '[№]': '[№]', '[ҳафта]': '[hafta]', '[кун]': '[kun]', '[ой]': '[oy]', '[ёш]': '[yosh]', '[ўлчам]': '[oʻlcham]' };
const MANY = 24;

/** Klinik tashxis DMED reyestridan: asos → belgilar. Faqat reyestrda birga uchraydigan belgilar taklif qilinadi —
 *  mos kelmaydigani (yengil va ogʻir kechish birga) oʻzi yoʻqoladi. Saqlanadigan matn — reyestr satri. */
export function DxClinical({ visitId, dx, onSaved, onClose }: { visitId: string; dx: Dx; onSaved: (d: Dx) => void; onClose: () => void }) {
  const url = `/api/visits/${visitId}/dx/${encodeURIComponent(dx.code)}`;
  const bases = useQuery({ queryKey: ['dx-variants', dx.code], queryFn: () => get<Bases>(`${url}/variants`), staleTime: Infinity });
  const [base, setBase] = useState<number | null>(dx.clinical?.base ?? null);
  const [sel, setSel] = useState<number[]>(dx.clinical?.segs ?? []);
  const [vals, setVals] = useState<Record<string, string>>(dx.clinical?.values ?? {});
  const [filter, setFilter] = useState('');
  useEffect(() => { if (base === null && bases.data?.bases.length === 1) setBase(bases.data.bases[0]!.id); }, [bases.data, base]);
  const rows = useQuery({ queryKey: ['dx-variants', dx.code, base], queryFn: () => get<Rows>(`${url}/variants?base=${base}`), enabled: base !== null, staleTime: Infinity });
  const save = useMutation({ mutationFn: () => put<Dx>(`${url}/clinical`, { base, segs: sel, values: vals }), onSuccess: d => { onSaved(d); onClose(); } });

  const r = rows.data;
  const view = useMemo(() => {
    if (!r) return null;
    const cand = r.rows.filter(([s]) => sel.every(x => s.includes(x)));
    const freq = new Map<number, number>();
    for (const [s] of cand) for (const x of s) if (!sel.includes(x)) freq.set(x, (freq.get(x) ?? 0) + 1);
    const exact = cand.find(([s]) => s.length === sel.length) ?? null;
    const groups = new Map<number, number[]>();
    for (const [x] of [...freq.entries()].sort((a, b) => b[1] - a[1])) {
      const g = r.axis[String(x)] ?? -1;
      groups.set(g, [...(groups.get(g) ?? []), x]);
    }
    return { n: cand.length, exact, groups: [...groups.entries()].sort((a, b) => (a[0] < 0 ? 99 : a[0]) - (b[0] < 0 ? 99 : b[0])) };
  }, [r, sel]);

  const baseText = bases.data?.bases.find(b => b.id === base);
  const order = view?.exact ? view.exact[0] : sel;
  const preview = baseText && r ? [baseText.uz, ...order.map(x => r.texts[String(x)]?.uz ?? '')].join(', ') : '';
  const cyrs = baseText && r ? [baseText.cyr, ...order.map(x => r.texts[String(x)]?.cyr ?? '')].join(' ') : '';
  const fields = Object.keys(FIELD_LABEL).filter(f => cyrs.includes(f));
  const filled = preview && fields.reduce((txt, f) => (vals[f] ? txt.split(FIELD_LAT[f]!).join(vals[f]!) : txt), preview);
  const q = filter.trim().toLowerCase();
  const why = [...(!view?.exact ? [t('dx.cl.why.incomplete')] : []), ...fields.filter(f => !vals[f]?.trim()).map(f => t(FIELD_LABEL[f] as never))];

  if (bases.isPending) return <Skeleton rows={2} />;
  if (bases.isError) return <Note kind="danger" title={errorText(bases.error)} />;
  if (!bases.data.bases.length) return <Note kind="info" title={t('dx.cl.none')} />;
  return (
    <div className="stack dx-cl card" data-dx-clinical={dx.code}>
      <p className="label-caps">{t('dx.cl.title')}</p>
      <div className="stack stack--tight">
        <p className="small strong">{t('dx.cl.base')}</p>
        <div className="row" data-cl-bases>
          {bases.data.bases.map(b => (
            <button key={b.id} type="button" className="chip" aria-pressed={b.id === base} data-cl-base={b.id}
              onClick={() => { setBase(b.id); setSel([]); setVals({}); setFilter(''); }}>{b.uz}</button>
          ))}
        </div>
      </div>
      {base !== null && (rows.isPending ? <Skeleton rows={3} /> : rows.isError ? <Note kind="danger" title={errorText(rows.error)} /> : view && r && (
        <>
          {sel.length > 0 && (
            <div className="row" data-cl-chosen>
              {sel.map(x => (
                <button key={x} type="button" className="chip" aria-pressed="true" data-cl-seg={x} title={t('dx.cl.unpick')}
                  onClick={() => setSel(sel.filter(y => y !== x))}>{r.texts[String(x)]?.uz} ×</button>
              ))}
            </div>
          )}
          {view.groups.length > 0 && (
            <>
              {view.groups.reduce((n, [, xs]) => n + xs.length, 0) > MANY && (
                <Field label={t('dx.cl.filter')} type="search" value={filter} onChange={setFilter} id={`cl-filter-${dx.code}`} />
              )}
              {view.groups.map(([g, xs]) => {
                const shown = xs.filter(x => !q || (r.texts[String(x)]?.uz ?? '').toLowerCase().includes(q) || (r.texts[String(x)]?.cyr ?? '').toLowerCase().includes(q));
                if (!shown.length) return null;
                return (
                  <div key={g} className="stack stack--tight" data-cl-axis={g}>
                    <p className="small muted">{g >= 0 ? bases.data.axes[g] : t('dx.cl.other')}</p>
                    <div className="row">
                      {shown.slice(0, q ? 200 : MANY).map(x => (
                        <button key={x} type="button" className="chip" aria-pressed="false" data-cl-seg={x} onClick={() => setSel([...sel, x])}>{r.texts[String(x)]?.uz}</button>
                      ))}
                      {!q && shown.length > MANY && <span className="small muted">{t('dx.cl.more', { n: shown.length - MANY })}</span>}
                    </div>
                  </div>
                );
              })}
            </>
          )}
          {fields.map(f => (
            <Field key={f} label={t(FIELD_LABEL[f] as never)} value={vals[f] ?? ''} onChange={v => setVals({ ...vals, [f]: v })} id={`cl-${dx.code}-${f}`}
              inputMode={f === '[ўлчам]' ? 'text' : 'numeric'} pattern={f === '[ўлчам]' ? /^.{0,20}$/ : /^\d{0,3}$/} />
          ))}
          <div className="stack stack--tight" data-cl-preview>
            <p className="small muted">{t('dx.cl.preview', { n: view.n })}</p>
            <p className="strong">{filled}</p>
          </div>
        </>
      ))}
      {save.error ? <Note kind="danger" title={errorText(save.error)} /> : null}
      <div className="row">
        <Btn level="primary" icon="check" busy={save.isPending} why={base === null ? [t('dx.cl.base')] : why} id={`cl-save-${dx.code}`} onClick={() => save.mutate()}>{t('dx.cl.save')}</Btn>
        <Btn level="text" icon="close" onClick={onClose}>{t('common.undo')}</Btn>
      </div>
    </div>
  );
}
