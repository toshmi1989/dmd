import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { loc, t } from '../../i18n';
import { get } from '../../lib/api';
import type { BasisReport, Links, LinkNode } from '../../lib/constructor';
import type { Workplace } from '../../lib/types';
import { ErrorNote, Seg, Skeleton, Status, Tag } from '../../ui/kit';

/* Bogʻlanishlar paneli: platforma xaritasi tavsiflarning oʻzidan quriladi. Yashil — bogʻlangan, sariq — chiqishi iste’molchisiz, qizil — kirishi yetishmaydi (eʼlon bloklanadi). */

const KIND = { green: 'ok', yellow: 'warn', red: 'danger' } as const;
export function LinksScreen({ wp }: { wp: Workplace }) {
  void wp;
  const links = useQuery({ queryKey: ['cn', 'links'], queryFn: () => get<Links>('/api/constructor/links') });
  const basis = useQuery({ queryKey: ['cn', 'basis'], queryFn: () => get<BasisReport>('/api/constructor/basis') });
  const [status, setStatus] = useState('all');
  const [open, setOpen] = useState<string | null>(null);
  if (links.isPending) return <><h1>{t('screen.links')}</h1><Skeleton rows={6} /></>;
  if (links.isError) return <><h1>{t('screen.links')}</h1><ErrorNote error={links.error} retry={() => void links.refetch()} /></>;
  const s = links.data.summary;
  const nodes = links.data.nodes.filter(n => status === 'all' || n.status === status);
  const sel: LinkNode | undefined = links.data.nodes.find(n => n.code === open);
  return (
    <>
      <h1>{t('screen.links')}</h1>
      <p className="muted">{t('links.lead')}</p>
      <div className="row" id="links-summary"><Status kind="ok">{t('links.green')}: {s.green}</Status><Status kind="warn">{t('links.yellow')}: {s.yellow}</Status><Status kind="danger">{t('links.red')}: {s.red}</Status></div>
      <Seg name="links-status" label={t('links.filter')} value={status} onChange={setStatus} options={[{ v: 'all', l: t('links.all') }, { v: 'green', l: t('links.green') }, { v: 'yellow', l: t('links.yellow') }, { v: 'red', l: t('links.red') }]} />
      <div className="cols">
        <div className="scroll-x"><table className="table" id="links-table"><thead><tr><th>code</th><th>{t('links.takes')}</th><th>{t('links.usedBy')}</th></tr></thead>
          <tbody>{nodes.slice(0, 300).map(n => (
            <tr key={n.code} data-node={n.code} data-status={n.status} data-selected={n.code === open ? 'true' : undefined}>
              <td><button type="button" className="q-text" onClick={() => setOpen(n.code)}><Status kind={KIND[n.status]}>{n.kind}</Status> <code className="mono">{n.code}</code></button></td>
              <td className="n">{n.takes.length}</td><td className="n">{n.used_by.length}</td></tr>))}</tbody></table></div>
        <section className="card stack stack--tight" aria-label={t('links.title')}>
          {sel ? <><h2><code className="mono">{sel.code}</code></h2><p className="small muted">{loc(sel.title)} · v{sel.version}</p>
            <p className="label-caps">{t('links.takes')}</p><ul className="plain-list">{sel.takes.map((x, i) => <li key={i} className="small"><Tag kind={x.ok ? 'ok' : 'danger'}>{x.kind}</Tag> {x.target}</li>)}</ul>
            <p className="label-caps">{t('links.usedBy')}</p><ul className="plain-list">{sel.used_by.slice(0, 40).map(u => <li key={u} className="small"><button type="button" className="q-text" onClick={() => setOpen(u)}>{u}</button></li>)}</ul></> : null}
          {basis.data && <div className="stack stack--tight" data-basis><p className="label-caps">{t('links.basis')}</p>
            <p>{t('links.basis.total', { n: basis.data.total })}</p><p className="muted">{t('links.basis.none', { n: basis.data.undetermined.length })}</p></div>}
        </section>
      </div>
    </>
  );
}
