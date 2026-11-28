import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { t } from '../i18n';
import { get } from '../lib/api';
import { fmtDateTime } from '../lib/format';
import type { DescriptionDetail, DescriptionRow, Workplace } from '../lib/types';
import { Empty, ErrorNote, Skeleton, Status, Tag } from '../ui/kit';

/* Tavsiflar reyestri: rollar, ish joylari, shakllar, qoidalar, yoʻnalishlar, maʼlumotnomalar — kod emas, maʼlumot.
   Bu bosqichda faqat koʻrish: tarkib (JSON) va versiyalar tarixi. */

function Detail({ code }: { code: string }) {
  const [version, setVersion] = useState<number | null>(null);
  const d = useQuery({ queryKey: ['descriptions', code, version], queryFn: () => get<DescriptionDetail>(`/api/descriptions/${encodeURIComponent(code)}${version ? `?version=${version}` : ''}`), placeholderData: prev => prev });
  if (d.isPending) return <Skeleton rows={4} />;
  if (d.isError) return <ErrorNote error={d.error} retry={() => void d.refetch()} />;
  return (
    <div className="stack screen-enter">
      <h2 id="description-code"><code className="mono">{code}</code></h2>
      <section className="stack stack--tight" aria-label={t('desc.history')}>
        <h3>{t('desc.history')}</h3>
        <ul className="plain-list card card--list">
          {d.data.history.map(h => {
            const shown = version ? h.version === version : h.status === 'published';
            return (
              <li key={h.version}>
                <button type="button" className="list-row" aria-current={shown ? 'true' : undefined} onClick={() => setVersion(h.version)}>
                  <span className="strong">{t('desc.version', { n: h.version })}</span>
                  <span className="grow muted small">{fmtDateTime(h.published_at)}</span>
                  {h.status === 'published' ? <Status kind="ok">{t('desc.status.published')}</Status> : <Tag>{h.status}</Tag>}
                </button>
              </li>
            );
          })}
        </ul>
      </section>
      <section className="stack stack--tight" aria-label={t('desc.content')}>
        <h3>{t('desc.content')}</h3>
        <pre className="card code" id="description-content" tabIndex={0}>{JSON.stringify(d.data.content, null, 2)}</pre>
      </section>
    </div>
  );
}

export function Descriptions(_: { wp: Workplace }) {
  const list = useQuery({ queryKey: ['descriptions'], queryFn: () => get<DescriptionRow[]>('/api/descriptions') });
  const [code, setCode] = useState<string | null>(null);
  const title = <h1>{t('screen.descriptions')}</h1>;
  if (list.isPending) return <>{title}<Skeleton rows={6} /></>;
  if (list.isError) return <>{title}<ErrorNote error={list.error} retry={() => void list.refetch()} /></>;
  if (!list.data.length) return <>{title}<Empty icon="doc" title={t('desc.empty.title')} text={t('desc.empty.text')} /></>;
  return (
    <>{title}
      <div className="cols cols--even">
        <div className="scroll-x"><table className="table" id="descriptions-table">
          <thead><tr><th>{t('desc.col.code')}</th><th>{t('desc.col.kind')}</th><th className="n">{t('desc.col.version')}</th><th>{t('desc.col.published')}</th></tr></thead>
          <tbody>{list.data.map(r => (
            <tr key={r.code} data-selected={r.code === code ? 'true' : undefined}>
              <td><button type="button" className="q-text" onClick={() => setCode(r.code)}><code className="mono">{r.code}</code></button></td>
              <td className="muted">{r.kind}</td><td className="n">{r.version}</td><td className="muted nowrap">{fmtDateTime(r.published_at)}</td>
            </tr>
          ))}</tbody>
        </table></div>
        {code ? <Detail key={code} code={code} /> : <Empty icon="doc" title={t('desc.pick.title')} text={t('desc.pick.text')} />}
      </div>
    </>
  );
}
