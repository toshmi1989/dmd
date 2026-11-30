import { useMutation, useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { loc, t } from '../../i18n';
import { errorText, get, post } from '../../lib/api';
import { Btn, Field, Note, Select, Status } from '../../ui/kit';
import { ConditionNode } from './RuleEditor';

/* Bildirishnoma muharriri (ТЗ 6.2.7): hodisa → shart → kanallar → matn uz/ru; «oʻzimga sinov»: matn namunaviy maʼlumotlarda qanday koʻrinishi. */

type Json = Record<string, unknown>;
type Text = { ru?: string; uz?: string };
type Events = { content: { items: { code: string; title: Text; payload: string[] }[] } };
const clone = <T,>(x: T): T => JSON.parse(JSON.stringify(x)) as T;
const CHANNELS = [['cabinet', 'cn.ntf.cabinet'], ['telegram', 'cn.ntf.telegram']] as const;

export function NoticeEditor({ content, onChange, pkgId }: { content: Json; onChange: (c: Json) => void; pkgId: string }) {
  const events = useQuery({ queryKey: ['cn', 'events'], queryFn: () => get<Events>('/api/descriptions/dict.events'), staleTime: 600_000 });
  const items = events.data?.content.items ?? [];
  const event = content['event'] as string;
  const fields = items.find(i => i.code === event)?.payload ?? [];
  const text = (content['text'] as Text) ?? {};
  const channels = (content['channels'] as string[]) ?? [];
  const when = content['when'] as Json | undefined;
  const apply = (fn: (c: Json) => void) => { const c = clone(content); fn(c); onChange(c); };
  const [sample, setSample] = useState('');
  const preview = useMutation({ mutationFn: () => post<{ ru: string; uz: string; would_send: boolean }>(`/api/constructor/packages/${pkgId}/notices/preview`, { code: content['code'], payload: Object.fromEntries(sample.split('\n').filter(l => l.includes('=')).map(l => { const i = l.indexOf('='); return [l.slice(0, i).trim(), l.slice(i + 1).trim()]; })) }) });
  return (
    <div className="stack" data-notice-editor>
      <Select id="nt-event" label={t('cn.ntf.event')} value={event} onChange={v => apply(c => { c['event'] = v; })} options={items.map(i => ({ v: i.code, l: `${i.code} · ${loc(i.title)}` }))} />
      <p className="small muted" data-payload>{t('cn.ntf.payload')}: {fields.map(f => `{${f}}`).join(' ')}</p>
      <section className="stack stack--tight"><div className="row row--between"><h4>{t('cn.ntf.when')}</h4>
        {when ? <Btn level="text" onClick={() => apply(c => { delete c['when']; })}>{t('cn.remove')}</Btn> : <Btn level="secondary" icon="plus" id="nt-add-when" onClick={() => apply(c => { c['when'] = { all: [{ field: fields[0] ?? '', eq: '' }] }; })}>{t('cn.ntf.addWhen')}</Btn>}</div>
        {when && <ConditionNode c={('all' in when || 'any' in when) ? when : { all: [when] }} depth={0} onChange={n => apply(c => { c['when'] = n; })} />}</section>
      <fieldset className="stack stack--tight"><legend className="label-caps">{t('cn.ntf.channels')}</legend>
        <div className="row">{CHANNELS.map(([ch, key]) => <label key={ch} className="row" htmlFor={`nt-ch-${ch}`}><input type="checkbox" id={`nt-ch-${ch}`} checked={channels.includes(ch)} onChange={e => apply(c => { c['channels'] = e.target.checked ? [...channels, ch] : channels.filter(x => x !== ch); })} /><span>{t(key)}</span></label>)}</div></fieldset>
      <Field id="nt-ru" label={`${t('cn.ntf.text')} (ru)`} value={text.ru ?? ''} onChange={v => apply(c => { c['text'] = { ...text, ru: v }; })} />
      <Field id="nt-uz" label={`${t('cn.ntf.text')} (uz)`} value={text.uz ?? ''} onChange={v => apply(c => { c['text'] = { ...text, uz: v }; })} />
      <section className="card stack stack--tight" id="notice-test" aria-label={t('cn.ntf.test')}><h4>{t('cn.ntf.test')}</h4><p className="small muted">{t('cn.ntf.testHint')}</p>
        <label className="field" htmlFor="nt-sample"><span className="field__label">{t('cn.rule.facts')}</span><textarea className="input code" id="nt-sample" rows={4} value={sample} onChange={e => setSample(e.target.value)} /></label>
        {preview.isError && <Note kind="danger" title={errorText(preview.error)} />}
        <div className="row"><Btn level="secondary" id="nt-run" icon="right" busy={preview.isPending} onClick={() => preview.mutate()}>{t('cn.ntf.run')}</Btn></div>
        {preview.data && <div className="stack stack--tight" data-preview><p data-ru>{preview.data.ru}</p><p data-uz>{preview.data.uz}</p><Status kind={preview.data.would_send ? 'ok' : 'warn'}>{preview.data.would_send ? t('cn.ntf.sent') : t('cn.ntf.notSent')}</Status></div>}
      </section>
    </div>
  );
}
