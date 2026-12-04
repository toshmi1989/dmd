import { useMutation } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { loc, t } from '../../i18n';
import { post } from '../../lib/api';
import type { Signed } from '../../lib/visits';
import { Btn, Note } from '../../ui/kit';

/* Davlat tizimiga koʻchirish uchun tayyor matn (ТЗ 14.1): bir harakat bilan nusxa olinadi; «nusxa» dan «koʻchirdim» gacha vaqt oʻlchanadi. */
export function TransferBox({ signed }: { signed: Signed }) {
  const lang = loc({ uz: 'uz', ru: 'ru' }) === 'ru' ? 'ru' : 'uz';
  const sections = signed.text?.[lang] ?? signed.text?.uz ?? signed.text?.ru ?? [];
  const text = sections.map(s => `${s.title}\n${s.lines.join('\n')}`).join('\n\n');
  const started = useRef<number | null>(null);
  const [copied, setCopied] = useState(false);
  const [seconds, setSeconds] = useState<number | null>(null);
  const save = useMutation({ mutationFn: (s: number) => post('/api/pilot/transfer', { visit_id: signed.visit_id, seconds: s }) });
  if (!text || !signed.visit_id) return null;
  return (
    <section className="card stack stack--tight" id="transfer" aria-label={t('transfer.title')}>
      <p className="strong">{t('transfer.title')}</p>
      <pre className="mono small pre-wrap" id="transfer-text">{text}</pre>
      <div className="row">
        <Btn level="secondary" id="transfer-copy" icon="doc" onClick={() => { void navigator.clipboard?.writeText(text).catch(() => undefined); started.current = Date.now(); setCopied(true); }}>{t('transfer.copy')}</Btn>
        <Btn level="secondary" id="transfer-done" icon="check" busy={save.isPending} why={copied ? [] : [t('transfer.copy')]} whyLead={t('common.because')}
          onClick={() => { const s = Math.round((Date.now() - (started.current ?? Date.now())) / 1000); setSeconds(s); save.mutate(s); }}>{t('transfer.done')}</Btn>
      </div>
      {seconds !== null && <Note kind="ok" title={t('transfer.measured', { s: seconds })} />}
    </section>
  );
}
