import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { loc, t } from '../../i18n';
import { errorText, get, post, put } from '../../lib/api';
import type { Target } from '../../lib/network';
import type { Workplace } from '../../lib/types';
import { Btn, ErrorNote, Note, Select, Skeleton, Status } from '../../ui/kit';

/* Muassasa sozlamalari (ТЗ 6.6): tarmoq ruxsat bergan kalitlarnigina muassasa oʻzgartiradi; tarmoq yangilasa — oʻzgarish saqlanadi, kelishmovchilik koʻrsatiladi. */
type Overridable = { code: string; title: { ru?: string; uz?: string }; keys: string[] };
type Row = { code: string; level: string; target: string; patch: Record<string, unknown>; conflict: boolean };

export function Overrides({ wp }: { wp: Workplace }) {
  const qc = useQueryClient();
  const targets = useQuery({ queryKey: ['net', 'targets'], queryFn: () => get<Target[]>('/api/network/targets'), enabled: !wp.node });
  const [pick, setPick] = useState('');
  const node = wp.node?.id ?? pick;
  const list = useQuery({ queryKey: ['ov', 'list'], queryFn: () => get<Overridable[]>('/api/overrides/overridable') });
  const mine = useQuery({ queryKey: ['ov', 'node', node], queryFn: () => get<Row[]>(`/api/overrides/node/${node}`), enabled: !!node });
  const [code, setCode] = useState('');
  const [key, setKey] = useState('');
  const [text, setText] = useState('');
  const eff = useQuery({ queryKey: ['ov', 'eff', code, node], queryFn: () => get<Record<string, unknown>>(`/api/overrides/effective?code=${code}&node_id=${node}`), enabled: !!node && !!code });
  const item = list.data?.find(x => x.code === code);
  useEffect(() => { if (item && !item.keys.includes(key)) setKey(item.keys[0] ?? ''); }, [item, key]);
  useEffect(() => { if (eff.data && key) setText(JSON.stringify(eff.data[key], null, 2)); }, [eff.data, key]);
  const refresh = () => { void qc.invalidateQueries({ queryKey: ['ov'] }); };
  const save = useMutation({ mutationFn: () => put('/api/overrides', { code, level: 'node', target: node, patch: { [key]: JSON.parse(text) as unknown } }), onSuccess: refresh });
  const reset = useMutation({ mutationFn: () => post('/api/overrides/delete', { code, level: 'node', target: node }), onSuccess: refresh });
  const ack = useMutation({ mutationFn: (c: string) => post('/api/overrides/acknowledge', { code: c, level: 'node', target: node }), onSuccess: refresh });
  let parseError = '';
  try { if (text) JSON.parse(text); } catch (e) { parseError = (e as Error).message; }
  if (list.isPending) return <><h1>{t('screen.overrides')}</h1><Skeleton rows={4} /></>;
  if (list.isError) return <><h1>{t('screen.overrides')}</h1><ErrorNote error={list.error} retry={() => void list.refetch()} /></>;
  return (
    <>
      <h1>{t('screen.overrides')}</h1>
      <p className="muted">{t('ov.lead')}</p>
      {!wp.node && <Select id="ov-node" label={t('ov.node')} value={pick} onChange={setPick} options={[{ v: '', l: '—' }, ...(targets.data ?? []).map(x => ({ v: x.id, l: x.name }))]} />}
      {node && <>
        {(mine.data ?? []).map(o => <div key={`${o.code}${o.level}`} className="row" data-override={o.code} data-conflict={o.conflict ? 'true' : 'false'}><code className="mono">{o.code}</code><span className="small muted">{Object.keys(o.patch).join(', ')}</span>
          {o.conflict && <><Status kind="warn">{t('ov.conflict')}</Status><Btn level="secondary" id="ov-ack" busy={ack.isPending} onClick={() => ack.mutate(o.code)}>{t('ov.ack')}</Btn></>}</div>)}
        <Select id="ov-code" label={t('ov.pick')} value={code} onChange={setCode} options={[{ v: '', l: '—' }, ...list.data.map(x => ({ v: x.code, l: `${x.code} · ${loc(x.title)}` }))]} />
        {item && <Select id="ov-key" label={t('ov.key')} value={key} onChange={setKey} options={item.keys.map(k => ({ v: k, l: k }))} />}
        {item && key && <label className="field" htmlFor="ov-json"><span className="field__label">{t('ov.value')}</span><textarea className="input code" id="ov-json" rows={14} spellCheck={false} value={text} onChange={e => setText(e.target.value)} /></label>}
        {parseError && <Note kind="danger" title={t('cn.json.bad', { msg: parseError })} />}
        {(save.isError || reset.isError) && <Note kind="danger" title={errorText(save.error ?? reset.error)} />}
        {item && key && <div className="row"><Btn level="primary" id="ov-save" icon="check" busy={save.isPending} why={parseError ? [parseError] : []} whyLead={t('common.because')} onClick={() => save.mutate()}>{t('ov.save')}</Btn>
          <Btn level="text" id="ov-reset" busy={reset.isPending} onClick={() => reset.mutate()}>{t('ov.reset')}</Btn></div>}
      </>}
    </>
  );
}
