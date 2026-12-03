import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState } from 'react';
import { locAny, t } from '../../i18n';
import { errorText, post, put } from '../../lib/api';
import { fmtDateTime } from '../../lib/format';
import type { OrderDetail, ProtocolTool } from '../../lib/orders';
import { Note, Skeleton } from '../../ui/kit';

/* Tuzilmali bayonnoma (UTT, ExoKG, EKG, rentgen) — buyurtmachi ishlab chiqqan vosita (web/fd-tool/source.html) Platforma ichida.
   Koʻprik: vosita «loaded» → Platforma bemor va bayonnoma turini yuboradi («init»); vosita oʻzgarishda «draft» yuboradi — qoralama
   serverga yoziladi; «sign» — Platforma imzolaydi (hujjat, «bajarildi», shifokorga) va natijani vositaga qaytaradi.
   Xabarlar faqat oʻz domenidan va faqat shu iframe dan qabul qilinadi. */

type Msg = { src?: string; type?: string; state?: Record<string, unknown>; conclusion?: string; rec?: string; urgent?: boolean; text?: string };

export function FdTool({ order, base, doctor }: { order: OrderDetail; base: string; doctor: string }) {
  const qc = useQueryClient();
  const tool = order.protocol!.tool as ProtocolTool;
  const frame = useRef<HTMLIFrameElement>(null);
  const [ready, setReady] = useState(false);
  const [err, setErr] = useState('');
  const timer = useRef(0);
  const send = (m: Record<string, unknown>) => frame.current?.contentWindow?.postMessage({ ...m, src: 'platform' }, window.location.origin);
  useEffect(() => {
    const onMsg = (e: MessageEvent<Msg>) => {
      if (e.origin !== window.location.origin || e.source !== frame.current?.contentWindow || e.data?.src !== 'fd-tool') return;
      const m = e.data;
      if (m.type === 'loaded') {
        const p = tool.patient;
        send({ type: 'init', mod: tool.mod, proto: tool.proto, def: tool.def, lang: 'uz', state: tool.state, signed: tool.signed_at ? fmtDateTime(tool.signed_at) : null,
          patient: { name: p.name, dob: p.dob, sex: p.sex, org: p.org, dx: (order.context?.diagnosis ?? []).map(d => `${d.code} ${locAny(d.title)}`).join('; '), [`doc${tool.mod === 'uzi' ? '' : `_${tool.mod}`}`]: doctor } });
      }
      if (m.type === 'ready') setReady(true);
      if (m.type === 'draft' && m.state) {
        window.clearTimeout(timer.current);
        timer.current = window.setTimeout(() => { put(`${base}/orders/${order.id}/tool`, { state: m.state }).then(() => setErr('')).catch(x => setErr(errorText(x))); }, 300);
      }
      if (m.type === 'sign' && m.state) {
        window.clearTimeout(timer.current);
        post<OrderDetail>(`${base}/orders/${order.id}/tool/sign`, { state: m.state, conclusion: m.conclusion ?? '', rec: m.rec ?? '', urgent: !!m.urgent, text: m.text ?? '' })
          .then(d => {
            send({ type: 'signed', stamp: fmtDateTime(d.protocol?.tool?.signed_at ?? new Date().toISOString()) });
            qc.setQueryData([base, 'order', order.id], d);
            void qc.invalidateQueries({ queryKey: [base, 'worklist'] });
            setErr('');
          })
          .catch(x => { const text = errorText(x); setErr(text); send({ type: 'error', message: text }); });
      }
    };
    window.addEventListener('message', onMsg);
    return () => { window.removeEventListener('message', onMsg); window.clearTimeout(timer.current); };
  }, [order.id]);   // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="stack stack--tight" data-fd-tool={`${tool.mod}:${tool.proto}`}>
      {order.confirmed && <Note kind="ok" title={t('fd.signed')} text={t('fd.trial')} />}
      {err && <Note kind="danger" title={err} />}
      {!ready && <Skeleton rows={6} />}
      <iframe ref={frame} className="fd-tool" title={t('fd.tool')} src={`${import.meta.env.BASE_URL}fd-tool/index.html`} data-ready={ready ? 'yes' : 'no'} />
    </div>
  );
}
