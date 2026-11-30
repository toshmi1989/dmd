import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { t } from '../i18n';
import { errorText, get, post, put } from '../lib/api';
import { fmtDateTime } from '../lib/format';
import type { Workplace } from '../lib/types';
import { Btn, ErrorNote, Note, Seg, Skeleton, Status } from '../ui/kit';

/* Integratsiyalar (ТЗ раздел 10): tashqi tizimlar adapter orqali; mavjud boʻlmasa qabul toʻxtamaydi — xabarlar navbatda turib, keyin yetkaziladi. */
type Adapter = { code: string; title: string; online: boolean; queued: number; sent: number; dead: number };
type Msg = { id: string; adapter: string; kind: string; obj: string; state: 'queued' | 'sent' | 'dead'; attempts: number; last_error: string; created_at: string; sent_at: string | null; next_at: string };

export function Integrations({ wp }: { wp: Workplace }) {
  void wp;
  const qc = useQueryClient();
  const [state, setState] = useState('');
  const st = useQuery({ queryKey: ['int', 'status'], queryFn: () => get<{ adapters: Adapter[] }>('/api/integrations'), refetchInterval: 15_000 });
  const q = useQuery({ queryKey: ['int', 'queue', state], queryFn: () => get<Msg[]>(`/api/integrations/queue${state ? `?state=${state}` : ''}`), refetchInterval: 15_000 });
  const refresh = () => { void qc.invalidateQueries({ queryKey: ['int'] }); };
  const toggle = useMutation({ mutationFn: (a: Adapter) => put(`/api/integrations/${a.code}/online`, { online: !a.online }), onSuccess: refresh });
  const drain = useMutation({ mutationFn: () => post('/api/integrations/drain'), onSuccess: refresh });
  const retry = useMutation({ mutationFn: (id: string) => post(`/api/integrations/queue/${id}/retry`), onSuccess: refresh });
  if (st.isPending) return <><h1>{t('screen.integrations')}</h1><Skeleton rows={4} /></>;
  if (st.isError) return <><h1>{t('screen.integrations')}</h1><ErrorNote error={st.error} retry={() => void st.refetch()} /></>;
  return (
    <>
      <h1>{t('screen.integrations')}</h1>
      <p className="muted">{t('int.lead')}</p>
      {st.data.adapters.map(a => (
        <section key={a.code} className="card stack stack--tight" data-adapter={a.code} data-online={a.online ? 'true' : 'false'}>
          <div className="row row--between"><span className="strong">{a.title}</span><Status kind={a.online ? 'ok' : 'danger'}>{a.online ? t('int.online') : t('int.offline')}</Status></div>
          <p className="small muted">{t('int.counts', { q: a.queued, s: a.sent, d: a.dead })}</p>
          <div className="row"><Btn level="secondary" data-toggle={a.code} busy={toggle.isPending} onClick={() => toggle.mutate(a)}>{a.online ? t('int.simulateOff') : t('int.simulateOn')}</Btn></div>
        </section>))}
      {(toggle.isError || drain.isError || retry.isError) && <Note kind="danger" title={errorText(toggle.error ?? drain.error ?? retry.error)} />}
      <div className="row"><Btn level="primary" id="int-drain" icon="refresh" busy={drain.isPending} onClick={() => drain.mutate()}>{t('int.drain')}</Btn></div>
      <Seg name="int-state" label={t('net.state')} value={state} onChange={setState} options={[{ v: '', l: t('links.all') }, { v: 'queued', l: t('int.queued') }, { v: 'sent', l: t('int.sent') }, { v: 'dead', l: t('int.dead') }]} />
      <div className="scroll-x"><table className="table" id="int-queue"><thead><tr><th>{t('int.when')}</th><th>{t('int.what')}</th><th>{t('net.state')}</th><th className="n">#</th><th /></tr></thead>
        <tbody>{(q.data ?? []).map(m => (
          <tr key={m.id} data-msg={m.obj} data-state={m.state}><td className="small">{fmtDateTime(m.created_at)}</td><td><code className="mono">{m.adapter}</code> {m.kind}<br /><span className="small muted">{m.obj}</span>{m.last_error && <><br /><span className="small">{m.last_error}</span></>}</td>
            <td><Status kind={m.state === 'sent' ? 'ok' : m.state === 'dead' ? 'danger' : 'warn'}>{t(m.state === 'sent' ? 'int.sent' : m.state === 'dead' ? 'int.dead' : 'int.queued')}</Status></td><td className="n">{m.attempts}</td>
            <td>{m.state !== 'sent' && <Btn level="text" onClick={() => retry.mutate(m.id)}>{t('int.retry')}</Btn>}</td></tr>))}</tbody></table></div>
    </>
  );
}
