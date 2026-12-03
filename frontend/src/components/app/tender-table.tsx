import { useMemo } from 'react'
import { Link } from 'react-router'
import type { TenderShort } from '@/api/types'
import { useMethodology } from '@/api/hooks'
import { useI18n } from '@/i18n'
import { fmtDate, fmtScore, fmtUzs, fmtUzsShort } from '@/lib/format'
import { asLevel, levelSoftVar, levelVar } from '@/lib/risk'
import { checkCodes } from '@/lib/ui'
import { LevelBadge } from './kit'

export type SortKey = 'score' | 'price' | 'date'

/** Кольцо балла 0–100 цветом уровня. */
function ScoreRing({ score, level }: { score: number | null | undefined; level: ReturnType<typeof asLevel> }) {
  const { t } = useI18n()
  const r = 17
  const c = 2 * Math.PI * r
  const v = Math.max(0, Math.min(100, score ?? 0))
  return (
    <span className="relative inline-flex size-11 shrink-0 items-center justify-center">
      <svg viewBox="0 0 42 42" className="absolute inset-0 -rotate-90" aria-hidden>
        <circle cx="21" cy="21" r={r} fill={levelSoftVar[level]} stroke="var(--rule)" strokeWidth="4" />
        <circle cx="21" cy="21" r={r} fill="none" stroke={levelVar[level]} strokeWidth="4" strokeLinecap="round" strokeDasharray={`${(v / 100) * c} ${c}`} />
      </svg>
      <span className="num relative text-[0.8125rem] font-bold" style={{ color: levelVar[level] }}>{fmtScore(score, t)}</span>
    </span>
  )
}

/** Таблица очереди: балл и уровень, лот, заказчик, регион, цена, дата, сработавшие проверки. */
export function TenderTable({
  rows,
  rankOffset = 0,
  sort,
  order,
  onSort,
  caption,
}: {
  rows: TenderShort[]
  rankOffset?: number
  sort?: SortKey
  order?: 'asc' | 'desc'
  onSort?: (k: SortKey) => void
  caption: string
}) {
  const { t, dt, l } = useI18n()
  const meth = useMethodology()
  const checks = useMemo(() => new Map((meth.data?.scale.checks ?? []).map((c) => [c.id, c])), [meth.data])
  const head = (k: SortKey, label: string, right = false) => {
    if (!onSort) return <th className={right ? 'r' : undefined}>{label}</th>
    const active = sort === k
    return (
      <th className={right ? 'r' : undefined} aria-sort={active ? (order === 'asc' ? 'ascending' : 'descending') : 'none'}>
        <button type="button" onClick={() => onSort(k)} className={`inline-flex items-center gap-1 hover:text-foreground ${active ? 'text-foreground' : ''}`}>
          {label}
          <span aria-hidden className="text-[0.7rem]">{active ? (order === 'asc' ? '▲' : '▼') : '↕'}</span>
        </button>
      </th>
    )
  }
  return (
    <div className="overflow-x-auto rounded-xl border bg-paper shadow-sm">
      <table className="data-table min-w-[880px]">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr>
            <th className="r w-10">#</th>
            {head('score', t('col.score'))}
            <th>{t('col.lot')}</th>
            <th>{t('col.customer')}</th>
            <th>{t('col.region')}</th>
            {head('price', t('col.start_price'), true)}
            {head('date', t('col.award_date'))}
            <th>{t('col.checks')}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => {
            const codes = checkCodes(r)
            const level = asLevel(r.risk_level)
            return (
              <tr key={r.tender_id} style={{ boxShadow: `inset 3px 0 0 ${levelVar[level]}` }}>
                <td className="r text-muted-foreground">{rankOffset + i + 1}</td>
                <td className="whitespace-nowrap">
                  <div className="flex items-center gap-2">
                    <ScoreRing score={r.risk_score} level={level} />
                    <LevelBadge level={level} />
                  </div>
                </td>
                <td className="max-w-[280px]">
                  <Link to={`/tenders/${encodeURIComponent(r.tender_id)}`} className="font-semibold text-primary underline-offset-2 hover:underline">
                    {r.lot_number || r.tender_id}
                  </Link>
                  <div className="line-clamp-2 text-[0.8125rem] text-muted-foreground">{dt(r.title)}</div>
                </td>
                <td className="max-w-[220px]">
                  <div className="line-clamp-2">{r.customer_name || t('common.no_data')}</div>
                  {r.customer_stir && <div className="num text-[0.8125rem] text-muted-foreground">{t('common.inn')} {r.customer_stir}</div>}
                </td>
                <td className="min-w-[7rem]">{dt(r.region) || t('common.no_data')}</td>
                <td className="r num whitespace-nowrap" title={fmtUzs(r.starting_price_uzs, t)}>
                  {fmtUzsShort(r.starting_price_uzs, t)}
                </td>
                <td className="num whitespace-nowrap">{fmtDate(r.award_date, t)}</td>
                <td className="max-w-[230px]">
                  {codes.length ? (
                    <ul className="flex flex-wrap gap-1" aria-label={t('col.checks')}>
                      {codes.map((code) => {
                        const c = checks.get(code)
                        const after = c?.phase === 'after'
                        return (
                          <li
                            key={code}
                            title={c ? `${code} — ${l(c.title)} (${c.points}; ${c.law})` : code}
                            className={`num rounded-md px-1.5 py-0.5 text-[11px] font-semibold ${after ? 'bg-[#14b8ff]/15 text-[#075985]' : 'bg-[#0a3fd0]/10 text-[#0a3fd0]'}`}
                          >
                            {code}
                          </li>
                        )
                      })}
                    </ul>
                  ) : (
                    <span className="text-[0.8125rem] text-muted-foreground">{t('tenders.no_checks_fired')}</span>
                  )}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
