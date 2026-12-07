import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { loc, t } from '../i18n';
import { get, put } from '../lib/api';
import type { CabinetMe } from '../lib/cabinet';
import type { Values } from '../lib/conditions';
import { run, type Field as FormField, type FormDesc } from '../lib/forms';
import { Btn, Empty, ErrorNote, Field, Note, Seg, Select, Skeleton, Status } from '../ui/kit';

/* Skrining soʻrovnomasi bemor kabinetida (Telegram WebView yoki brauzer): faqat uyda javob berish mumkin boʻlgan savollar.
   Javoblar va natija hamshira «Masofaviy skrining» ekranida koʻradigan joyga tushadi (bot va qoʻngʻiroq bilan bir xil). */

export type Screening = {
  due: { code: string; title: { uz?: string; ru?: string } }[];
  forms: FormDesc[];
  survey: { id: string; state: string; alarm: boolean; answers: Record<string, Values>; result: Record<string, { level: string | null; text: { uz?: string } | null }>; skipped: unknown[] } | null;
};

const ASKED = new Set(['yesno', 'choice', 'number']);
const asked = (f: FormField) => ASKED.has(f.type) && f.remote !== false;
const LEVEL: Record<string, 'ok' | 'warn' | 'danger'> = { ok: 'ok', warn: 'warn', bad: 'danger' };

export const useScreening = () => useQuery({ queryKey: ['m', 'screening'], queryFn: () => get<Screening>('/api/care/m/screening') });

function Question({ f, value, onChange }: { f: FormField; value: unknown; onChange: (v: string) => void }) {
  const label = loc(f.label);
  const v = value == null ? '' : String(value);
  if (f.type === 'yesno') return <div className="stack stack--tight"><p>{label}</p><Seg name={f.code} label={label} value={v} onChange={onChange} options={[{ v: 'yes', l: t('common.yes') }, { v: 'no', l: t('common.no') }]} /></div>;
  if (f.type === 'choice') {
    const opts = (f.options ?? []).map(o => ({ v: o.code, l: loc(o.label) }));
    return opts.length <= 3 ? <div className="stack stack--tight"><p>{label}</p><Seg name={f.code} label={label} value={v} onChange={onChange} options={opts} /></div>
      : <Select label={label} value={v} onChange={onChange} options={[{ v: '', l: '—' }, ...opts]} />;
  }
  return <Field label={label + (f.unit ? `, ${f.unit}` : '')} value={v} onChange={onChange} inputMode="decimal" hint={f.min != null && f.max != null ? `${f.min}–${f.max}` : undefined} />;
}

export function ScreeningTab({ me }: { me: CabinetMe }) {
  const qc = useQueryClient();
  const q = useScreening();
  const [ans, setAns] = useState<Record<string, Values>>({});
  useEffect(() => { if (q.data?.survey) setAns(q.data.survey.answers); }, [q.data?.survey]);
  const save = useMutation({
    mutationFn: (finish: boolean) => put<Screening>('/api/care/m/screening', { answers: ans, finish }),
    onSuccess: d => { qc.setQueryData(['m', 'screening'], d); void qc.invalidateQueries({ queryKey: ['m', 'me'] }); void qc.invalidateQueries({ queryKey: ['m', 'notices'] }); },
  });
  if (q.isPending) return <Skeleton rows={4} />;
  if (q.error) return <ErrorNote error={q.error} retry={() => void q.refetch()} />;
  const s = q.data.survey;
  const pat = { sex: me.patient.sex, age: me.patient.age };
  if (s?.state === 'done') {
    return (
      <div className="stack" data-m-screening="done">
        <h2>{t('m.tab.screening')}</h2>
        {s.alarm ? <Note kind="danger" title={t('m.scr.alarm')} /> : <Note kind="ok" title={t('m.scr.thanks')} />}
        {q.data.forms.map(f => { const r = s.result[f.code]; return r?.text ? <section key={f.code} className="m-card stack stack--tight"><p className="strong">{loc(f.title)}</p><Status kind={LEVEL[r.level ?? ''] ?? 'info'}>{loc(r.text)}</Status></section> : null; })}
      </div>
    );
  }
  if (!q.data.forms.length) return <div className="stack"><h2>{t('m.tab.screening')}</h2><Empty icon="check" title={t('m.scr.none')} text={t('m.scr.noneHint')} /></div>;
  const set = (form: string, code: string, v: string) => setAns(a => ({ ...a, [form]: { ...(a[form] ?? {}), [code]: v } }));
  let left = 0;
  return (
    <div className="stack" data-m-screening="open">
      <h2>{t('m.tab.screening')}</h2>
      <p className="muted">{t('m.scr.lead', { programs: q.data.due.map(d => loc(d.title)).join(', ') })}</p>
      {q.data.forms.map(f => {
        const visible = new Set(run(f, ans[f.code] ?? {}, pat).visible);
        const fields = f.fields.filter(x => asked(x) && visible.has(x.code));
        left += fields.filter(x => (ans[f.code] ?? {})[x.code] == null || (ans[f.code] ?? {})[x.code] === '').length;
        return (
          <section key={f.code} className="m-card stack" data-form={f.code}>
            <p className="strong">{loc(f.title)}</p>
            {fields.map(x => <Question key={x.code} f={x} value={(ans[f.code] ?? {})[x.code]} onChange={v => set(f.code, x.code, v)} />)}
          </section>
        );
      })}
      <p className="small muted">{t('m.scr.inPerson')}</p>
      {save.error && <ErrorNote error={save.error} />}
      <div className="row">
        <Btn level="secondary" icon="check" busy={save.isPending && !save.variables} onClick={() => save.mutate(false)}>{t('m.scr.save')}</Btn>
        <Btn level="primary" icon="right" busy={save.isPending && save.variables} onClick={() => save.mutate(true)}>{left ? t('m.scr.sendLeft', { n: left }) : t('m.scr.send')}</Btn>
      </div>
    </div>
  );
}
