import { useQuery } from '@tanstack/react-query';
import { t, type Key } from '../../i18n';
import { get } from '../../lib/api';
import type { Dx } from '../../lib/visits';
import { Tag } from '../../ui/kit';

type Route = { basis: 'code' | 'formulation'; always: string[]; sometimes: string[]; variants: number; rows: number; by_suspicion: boolean; approved: boolean };

/* Reyestr ustunlari guruhlari (F–X): kim tashxis qoʻyadi, kim davolaydi, statsionar, muassasa, keyingi nazorat. */
const GROUPS: [Key, string[]][] = [
  ['dx.rt.g.dx', ['dx_family', 'dx_district', 'dx_region']],
  ['dx.rt.g.tx', ['tx_family', 'tx_district', 'tx_region']],
  ['dx.rt.g.103', ['103']],
  ['dx.rt.g.inpatient', ['er_therapy', 'er_surgery', 'plan_therapy', 'plan_surgery']],
  ['dx.rt.g.inst', ['inst_district', 'inst_region', 'inst_university', 'inst_center']],
  ['dx.rt.g.follow', ['follow_family', 'follow_district', 'follow_region', 'follow_center']],
];

const COL: Record<string, Key> = {
  '103': 'dx.rt.c.103', dx_family: 'dx.rt.c.family', dx_district: 'dx.rt.c.district', dx_region: 'dx.rt.c.region',
  tx_family: 'dx.rt.c.family', tx_district: 'dx.rt.c.district', tx_region: 'dx.rt.c.region',
  er_therapy: 'dx.rt.c.erTherapy', er_surgery: 'dx.rt.c.erSurgery', plan_therapy: 'dx.rt.c.planTherapy', plan_surgery: 'dx.rt.c.planSurgery',
  inst_district: 'dx.rt.c.instDistrict', inst_region: 'dx.rt.c.instRegion', inst_university: 'dx.rt.c.instUniversity', inst_center: 'dx.rt.c.instCenter',
  follow_family: 'dx.rt.c.family', follow_district: 'dx.rt.c.district', follow_region: 'dx.rt.c.region', follow_center: 'dx.rt.c.center',
};

/** DMED reyestri boʻyicha yoʻnaltirish — LOYIHA, SSV tasdiqlamagan: faqat maslahat, hech narsani oʻzi hal qilmaydi.
 *  Formulirovka tanlanmagan boʻlsa — kodning barcha satrlari: hammasida bor (oddiy) va faqat bir qismida (formulirovkaga bogʻliq). */
export function DxRoute({ visitId, dx }: { visitId: string; dx: Dx }) {
  const q = useQuery({
    queryKey: ['dx-route', visitId, dx.code, !!dx.suspected, dx.clinical?.cyr ?? null],
    queryFn: () => get<{ route: Route | null }>(`/api/visits/${visitId}/dx/${encodeURIComponent(dx.code)}/route`),
    staleTime: Infinity,
  });
  const r = q.data?.route;
  if (!r) return null;
  const always = new Set(r.always), some = new Set(r.sometimes);
  const groups = GROUPS.map(([g, cols]) => [g, cols.filter(c => always.has(c) || some.has(c))] as const).filter(([, cols]) => cols.length);
  if (!groups.length) return null;
  return (
    <details className="dx-route" data-dx-route={r.basis}>
      <summary className="small">
        <span>{t('dx.rt.title')}</span> <Tag kind="warn" icon="alert">{t('dx.rt.draft')}</Tag>
      </summary>
      <div className="stack stack--tight">
        <dl className="dx-route__list">
          {groups.map(([g, cols]) => (
            <div key={g} className="dx-route__row">
              <dt className="small muted">{t(g)}</dt>
              <dd>{cols.map(c => (
                <span key={c} className={`dx-route__item${some.has(c) ? ' dx-route__item--maybe' : ''}`} data-rt={c} data-rt-maybe={some.has(c) || undefined}>
                  {t(COL[c]!)}{some.has(c) && <span className="muted"> ({t('dx.rt.maybe')})</span>}
                </span>
              ))}</dd>
            </div>
          ))}
        </dl>
        <p className="small muted">
          {r.basis === 'formulation' ? t('dx.rt.byFormulation') : r.variants > 1 ? t('dx.rt.depends', { n: r.variants }) : t('dx.rt.byCode')}
          {r.by_suspicion && r.basis === 'code' ? ` ${t('dx.rt.bySuspicion')}` : ''} {t('dx.rt.source')}
        </p>
      </div>
    </details>
  );
}
