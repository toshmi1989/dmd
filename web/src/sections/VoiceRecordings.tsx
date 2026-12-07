import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { t } from '../i18n';
import { del, errorText, get, put } from '../lib/api';
import { blobBase64, playBlob, recordTake, type Take } from '../lib/voice';
import { Btn, ErrorNote, Note, Seg, Skeleton, Status } from '../ui/kit';
import { useToast } from '../ui/toast';

/* Ovozlarni yozib olish: robotning har bir iborasi jonli ovozda. Yozilgan ibora sintez oʻrniga hamma joyda yangraydi
   (qoʻngʻiroq, Telegram ovozi) — urgʻu va toʻxtamlar odamnikidek, xizmat kerak emas. Ibora matni soʻrovnoma oʻzgarsa —
   eski yozuv «eskirgan» roʻyxatiga tushadi. */

type Rec = { id: string; lang: string; text: string; seconds: number; at: string };
type Listing = { items: { lang: 'uz' | 'ru'; text: string; rec: Rec | null }[]; stale: Rec[]; done: Record<string, number>; total: Record<string, number> };

async function playSaved(id: string) {
  const r = await fetch(`/api/care/voice/recordings/${id}/audio`, { credentials: 'same-origin' });
  if (r.ok) await playBlob(await r.blob());
}

function Phrase({ text, lang, rec, busyOther, onBusy }: { text: string; lang: string; rec: Rec | null; busyOther: boolean; onBusy: (b: boolean) => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const take = useRef<Take | null>(null);
  const [state, setState] = useState<'idle' | 'rec' | 'ready'>('idle');
  const [blob, setBlob] = useState<Blob | null>(null);
  const [err, setErr] = useState('');
  const [lvl, setLvl] = useState(0);
  useEffect(() => {
    if (state !== 'rec') return;
    const id = window.setInterval(() => setLvl(take.current?.level() ?? 0), 120);
    return () => window.clearInterval(id);
  }, [state]);
  const done = () => void qc.invalidateQueries({ queryKey: ['voice-recordings'] });
  const save = useMutation({
    mutationFn: async (b: Blob) => put<Rec>('/api/care/voice/recordings', { text, lang, audio: await blobBase64(b) }),
    onSuccess: () => { setBlob(null); setState('idle'); onBusy(false); done(); toast(t('rec.saved')); },
  });
  const remove = useMutation({ mutationFn: () => del<null>(`/api/care/voice/recordings/${rec?.id}`), onSuccess: done });

  const start = async () => {
    setErr('');
    try { take.current = await recordTake(); setState('rec'); onBusy(true); }
    catch { setErr(t('rec.noMic')); }
  };
  const stop = async () => {
    const b = await take.current?.stop();
    take.current = null;
    if (!b) { setState('idle'); onBusy(false); setErr(t('rec.silent')); return; }
    setBlob(b); setState('ready');
    playBlob(b).catch(() => undefined);
  };
  const cancel = () => { setBlob(null); setState('idle'); onBusy(false); };

  return (
    <li className="stack stack--tight" data-phrase={rec ? 'done' : 'todo'} data-text={text} style={{ padding: '8px 0', borderBottom: '1px solid var(--line, #e5e7eb)' }}>
      <span className="row" style={{ alignItems: 'baseline', gap: 8 }}>
        <Status kind={rec ? 'ok' : 'warn'}>{rec ? t('rec.done', { s: rec.seconds.toFixed(1) }) : t('rec.todo')}</Status>
        <span>{text}</span>
      </span>
      <span className="row">
        {state === 'idle' && <>
          <Btn level={rec ? 'text' : 'secondary'} icon="mic" why={busyOther ? [t('rec.oneAtATime')] : undefined} onClick={() => void start()}>{rec ? t('rec.again') : t('rec.record')}</Btn>
          {rec && <Btn level="text" icon="message" onClick={() => void playSaved(rec.id).catch(() => undefined)}>{t('rec.play')}</Btn>}
          {rec && <Btn level="text" icon="close" busy={remove.isPending} onClick={() => remove.mutate()}>{t('rec.delete')}</Btn>}
        </>}
        {state === 'rec' && <>
          <Btn level="primary" icon="check" onClick={() => void stop()}>{t('rec.stop')}</Btn>
          <span className="small muted" aria-live="polite">{t('rec.speakNow')}</span>
          <span aria-hidden style={{ display: 'inline-block', width: 80, height: 6, background: 'var(--line, #e5e7eb)', borderRadius: 3 }}>
            <span style={{ display: 'block', height: 6, borderRadius: 3, width: `${Math.min(100, lvl * 800)}%`, background: 'var(--ok, #16a34a)' }} />
          </span>
        </>}
        {state === 'ready' && blob && <>
          <Btn level="primary" icon="check" busy={save.isPending} onClick={() => save.mutate(blob)}>{t('rec.save')}</Btn>
          <Btn level="secondary" icon="message" onClick={() => void playBlob(blob).catch(() => undefined)}>{t('rec.listen')}</Btn>
          <Btn level="text" icon="undo" onClick={cancel}>{t('rec.cancel')}</Btn>
        </>}
      </span>
      {err && <span className="small" style={{ color: 'var(--danger, #b91c1c)' }}>{err}</span>}
      {save.isError && <Note kind="danger" title={errorText(save.error)} />}
      {remove.isError && <Note kind="danger" title={errorText(remove.error)} />}
    </li>
  );
}

export function VoiceRecordings() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ['voice-recordings'], queryFn: () => get<Listing>('/api/care/voice/recordings') });
  const [lang, setLang] = useState<'uz' | 'ru'>('uz');
  const [only, setOnly] = useState<'todo' | 'all'>('todo');
  const [busy, setBusy] = useState<string | null>(null);
  const drop = useMutation({ mutationFn: (id: string) => del<null>(`/api/care/voice/recordings/${id}`), onSuccess: () => void qc.invalidateQueries({ queryKey: ['voice-recordings'] }) });

  return (
    <section className="card stack" aria-label={t('rec.title')} id="voice-recordings">
      <h2>{t('rec.title')}</h2>
      <p className="muted small">{t('rec.lead')}</p>
      {q.isPending ? <Skeleton rows={4} /> : q.isError ? <ErrorNote error={q.error} retry={() => void q.refetch()} /> : <>
        <div className="row">
          <Seg name="rec-lang" label={t('voice.lang')} value={lang} onChange={x => setLang(x as 'uz' | 'ru')}
            options={(['uz', 'ru'] as const).map(l => ({ v: l, l: `${l === 'uz' ? 'Oʻzbekcha' : 'Ruscha'} · ${q.data.done[l] ?? 0}/${q.data.total[l] ?? 0}` }))} />
          <Seg name="rec-only" label={t('rec.filter')} value={only} onChange={x => setOnly(x as 'todo' | 'all')}
            options={[{ v: 'todo', l: t('rec.filter.todo') }, { v: 'all', l: t('rec.filter.all') }]} />
        </div>
        <p className="small" data-rec-progress>{t('rec.progress', { done: q.data.done[lang] ?? 0, total: q.data.total[lang] ?? 0 })}</p>
        {(() => {
          const list = q.data.items.filter(i => i.lang === lang && (only === 'all' || !i.rec || busy === i.text));
          return list.length ? <ul className="stack stack--tight" style={{ listStyle: 'none', padding: 0, margin: 0 }}>
            {list.map(i => <Phrase key={i.text} text={i.text} lang={i.lang} rec={i.rec} busyOther={busy !== null && busy !== i.text} onBusy={b => setBusy(b ? i.text : null)} />)}
          </ul> : <Note kind="ok" title={t('rec.allDone')} />;
        })()}
        {q.data.stale.length > 0 && <div className="stack stack--tight" data-rec-stale>
          <h3>{t('rec.stale')}</h3>
          <p className="small muted">{t('rec.staleHint')}</p>
          <ul className="stack stack--tight" style={{ listStyle: 'none', padding: 0, margin: 0 }}>
            {q.data.stale.map(r => <li key={r.id} className="row small"><span>{r.lang} · {r.text}</span>
              <Btn level="text" icon="close" busy={drop.isPending && drop.variables === r.id} onClick={() => drop.mutate(r.id)}>{t('rec.delete')}</Btn></li>)}
          </ul>
        </div>}
      </>}
    </section>
  );
}
