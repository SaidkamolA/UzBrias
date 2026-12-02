import { Link } from 'react-router'
import type { Bid } from '@/api/types'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { useI18n } from '@/i18n'
import { fmtDateTime, fmtPct, fmtUzs, fmtUzsFull } from '@/lib/format'
import { cn } from '@/lib/utils'
import { Legend } from './chart'

export const COVER_BAND = { min: 0.03, max: 0.15, tight: 0.02 }

export type BidRole = 'winner' | 'cover' | 'other'

/**
 * Роли заявок. «Возможная прикрывающая» — проигравшая заявка на 3–15% выше победителя,
 * если такие заявки кучные (разброс ≤ 2 п.п.) или подана участником той же группы, что и победитель.
 * Простая полоса 3–15% без этих условий даёт много ложных срабатываний на честных торгах.
 */
export function bidRoles(bids: Bid[], groupIdOf?: (companyId: string) => string | undefined) {
  const winner = bids.find((b) => b.is_winner === 1) ?? [...bids].sort((a, b) => a.bid_amount - b.bid_amount)[0]
  const delta = (b: Bid) => (winner ? b.bid_amount / winner.bid_amount - 1 : 0)
  const band = bids.filter((b) => b !== winner && delta(b) >= COVER_BAND.min && delta(b) <= COVER_BAND.max)
  const ds = band.map(delta)
  const tight = band.length >= 2 && Math.max(...ds) - Math.min(...ds) <= COVER_BAND.tight
  const winnerGroup = winner ? groupIdOf?.(winner.bidder_id) : undefined
  const out = new Map<Bid, { role: BidRole; delta: number }>()
  for (const b of bids) {
    let role: BidRole = 'other'
    if (b === winner) role = 'winner'
    else if (band.includes(b) && (tight || (winnerGroup && groupIdOf?.(b.bidder_id) === winnerGroup))) role = 'cover'
    out.set(b, { role, delta: delta(b) })
  }
  return out
}

function niceTicks(lo: number, hi: number, count = 5) {
  const span = hi - lo
  const step0 = span / count
  const mag = 10 ** Math.floor(Math.log10(step0))
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= step0) ?? step0
  const ticks: number[] = []
  for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) ticks.push(v)
  return ticks
}

const roleColor: Record<BidRole, string> = {
  winner: 'var(--primary)',
  cover: 'var(--risk-medium)',
  other: 'var(--muted-foreground)',
}

/**
 * «Лестница ставок»: точка на шкале сумм для каждого участника.
 * Шкала не от нуля — так виден разрыв в несколько процентов, характерный для прикрывающих заявок.
 */
export function BidLadder({
  bids,
  estimate,
  groupOf,
}: {
  bids: Bid[]
  estimate?: number | null
  groupOf?: (companyId: string) => { id: string; color: string } | undefined
}) {
  const { t, locale } = useI18n()
  const sorted = [...bids].sort((a, b) => a.bid_amount - b.bid_amount)
  const roles = bidRoles(sorted, groupOf ? (id) => groupOf(id)?.id : undefined)
  const winner = sorted.find((b) => roles.get(b)?.role === 'winner')
  const values = sorted.map((b) => b.bid_amount)
  if (estimate) values.push(estimate)
  const min = Math.min(...values)
  const max = Math.max(...values)
  const pad = (max - min) * 0.06 || max * 0.02
  const lo = min - pad
  const hi = max + pad
  const x = (v: number) => ((v - lo) / (hi - lo)) * 100
  const ticks = niceTicks(lo, hi)
  const hasCover = sorted.some((b) => roles.get(b)?.role === 'cover')

  return (
    <div className="flex flex-col gap-3">
      <div className="relative">
        {/* сетка и ожидаемая цена */}
        <div className="pointer-events-none absolute inset-y-0 right-16 left-36 sm:left-52" aria-hidden>
          {ticks.map((v) => (
            <div key={v} className="absolute inset-y-0 border-l border-grid" style={{ left: `${x(v)}%` }} />
          ))}
          {estimate ? (
            <div
              className="absolute inset-y-0 border-l-2 border-dashed border-foreground/40"
              style={{ left: `${x(estimate)}%` }}
            />
          ) : null}
        </div>

        <ul className="relative flex flex-col">
          {sorted.map((b) => {
            const r = roles.get(b)!
            const g = groupOf?.(b.bidder_id)
            const wx = winner ? x(winner.bid_amount) : 0
            const bx = x(b.bid_amount)
            return (
              <li key={`${b.bidder_id}-${b.bid_amount}`} className="flex h-9 items-center">
                <div className="flex w-36 shrink-0 items-center gap-1.5 pr-3 sm:w-52">
                  {g && <span className="size-2 shrink-0 rounded-full" style={{ background: g.color }} title={g.id} />}
                  <Link
                    to={`/companies/${b.bidder_id}`}
                    className={cn(
                      'truncate text-[0.8125rem] underline-offset-2 hover:underline',
                      r.role === 'winner' ? 'font-semibold' : 'text-foreground/85',
                    )}
                    title={b.bidder_name ?? b.bidder_id}
                  >
                    {b.bidder_name ?? b.bidder_id}
                  </Link>
                </div>
                <div className="relative h-full flex-1">
                  {r.role !== 'winner' && winner && (
                    <div
                      className="absolute top-1/2 h-0.5 -translate-y-1/2 rounded-full"
                      style={{
                        left: `${Math.min(wx, bx)}%`,
                        width: `${Math.abs(bx - wx)}%`,
                        background: roleColor[r.role],
                        opacity: r.role === 'cover' ? 0.55 : 0.25,
                      }}
                    />
                  )}
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <button
                        type="button"
                        className="absolute top-1/2 size-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2 ring-card outline-none focus-visible:ring-ring"
                        style={{ left: `${bx}%`, background: roleColor[r.role] }}
                        aria-label={`${b.bidder_name ?? b.bidder_id}: ${fmtUzsFull(b.bid_amount, t, locale)}`}
                      />
                    </TooltipTrigger>
                    <TooltipContent className="flex flex-col gap-0.5">
                      <span className="font-medium">{b.bidder_name ?? b.bidder_id}</span>
                      <span className="tabular">{fmtUzsFull(b.bid_amount, t, locale)}</span>
                      {r.role !== 'winner' && <span className="tabular">+{fmtPct(r.delta, 1, locale)} {t('field.vs_winner').toLowerCase()}</span>}
                      {b.submit_time && <span className="tabular opacity-80">{fmtDateTime(b.submit_time, locale)}</span>}
                    </TooltipContent>
                  </Tooltip>
                </div>
                <div className="tabular w-16 shrink-0 pl-3 text-right text-xs">
                  {r.role === 'winner' ? (
                    <span className="font-semibold text-primary">{t('tender.legend_winner')}</span>
                  ) : (
                    <span className={r.role === 'cover' ? 'font-medium text-risk-medium' : 'text-muted-foreground'}>
                      +{fmtPct(r.delta, 1, locale)}
                    </span>
                  )}
                </div>
              </li>
            )
          })}
        </ul>
        {/* ось */}
        <div className="relative mt-1 ml-36 mr-16 h-5 border-t sm:ml-52">
          {ticks.map((v, i) => (
            <span
              key={v}
              className={cn(
                'tabular absolute top-1 -translate-x-1/2 text-[0.6875rem] whitespace-nowrap text-muted-foreground',
                i % 2 === 1 && 'max-sm:hidden',
              )}
              style={{ left: `${x(v)}%` }}
            >
              {fmtUzs(v, t, locale, false)}
            </span>
          ))}
        </div>
      </div>
      <Legend
        items={[
          { label: t('tender.legend_winner'), color: roleColor.winner, shape: 'dot' },
          ...(hasCover ? [{ label: t('tender.legend_cover'), color: roleColor.cover, shape: 'dot' as const }] : []),
          { label: t('tender.legend_other'), color: roleColor.other, shape: 'dot' },
          ...(estimate ? [{ label: t('field.estimated_price'), color: 'var(--muted-foreground)', shape: 'dash' as const }] : []),
        ]}
      />
    </div>
  )
}
