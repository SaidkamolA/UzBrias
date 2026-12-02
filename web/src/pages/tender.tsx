import { useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import type { ColumnDef } from '@tanstack/react-table'
import { ArrowLeft, ChevronDown } from 'lucide-react'
import { useTender } from '@/api/hooks'
import { ApiError, type Bid } from '@/api/types'
import { BidLadder, bidRoles } from '@/components/app/bid-ladder'
import { DataTable } from '@/components/app/data-table'
import { Field, Page, PageHeader, Panel } from '@/components/app/page'
import { RiskBadge } from '@/components/app/risk'
import { ReasonList, ShapBars, useFeatureLabel } from '@/components/app/shap-bars'
import { ChartSkeleton, EmptyState, ErrorState, TableSkeleton } from '@/components/app/states'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useI18n } from '@/i18n'
import { fmtDate, fmtDateTimeShort, fmtInt, fmtMinutes, fmtNum, fmtPct, fmtScore, fmtUzsFull, num } from '@/lib/format'
import { groupColor, useGroupIndex } from '@/lib/groups'
import { normLevel, riskVar } from '@/lib/risk'
import { cn } from '@/lib/utils'

/** Атрибуты тендера, которые не являются признаками-скринингами. */
const NON_FEATURES = new Set([
  'tender_id',
  'procuring_entity',
  'region',
  'category',
  'announce_date',
  'estimated_price',
  'winner_id',
  'winning_bid',
  'risk_score',
  'risk_level',
  'top_reasons',
  'explanation',
  'is_collusive',
  'cartel_id',
])

function ScoreBlock({ score, level }: { score: number; level: string }) {
  const { t } = useI18n()
  const l = normLevel(level, score)
  return (
    <div className="flex items-center gap-4 rounded-[calc(var(--radius)*1.4)] bg-card px-5 py-3 ring-1 ring-border">
      <div className="flex flex-col">
        <span className="text-xs text-muted-foreground">{t('risk.score')}</span>
        <span className="tabular text-[2rem] leading-none font-semibold tracking-[-0.02em]" style={{ color: riskVar[l] }}>
          {fmtScore(score)}
        </span>
      </div>
      <div className="flex flex-col items-start gap-2">
        <RiskBadge level={l} />
        <div className="relative h-1.5 w-28 rounded-full bg-muted" aria-hidden>
          <div className="absolute inset-y-0 left-0 rounded-full" style={{ width: `${score * 100}%`, background: riskVar[l] }} />
        </div>
      </div>
    </div>
  )
}

export default function TenderPage() {
  const { id } = useParams()
  const { t, locale } = useI18n()
  const navigate = useNavigate()
  const q = useTender(id)
  const groups = useGroupIndex()
  const featureLabel = useFeatureLabel()
  const [showScreens, setShowScreens] = useState(false)

  const d = q.data
  const tender = d?.tender
  const bids = useMemo(() => d?.bids ?? [], [d])
  const roles = useMemo(() => bidRoles(bids, (id) => groups.groupOf.get(id)?.group_id), [bids, groups.groupOf])
  const estimate = num(tender?.estimated_price)
  const winning = num(tender?.winning_bid) ?? bids.find((b) => b.is_winner === 1)?.bid_amount ?? null

  const span = useMemo(() => {
    const ts = bids.map((b) => (b.submit_time ? Date.parse(b.submit_time) : NaN)).filter(Number.isFinite)
    return ts.length > 1 ? (Math.max(...ts) - Math.min(...ts)) / 6e4 : null
  }, [bids])

  const screens = useMemo(
    () =>
      Object.entries(tender ?? {})
        .filter(([k, v]) => !NON_FEATURES.has(k) && num(v) !== null)
        .map(([k, v]) => [k, num(v)!] as const),
    [tender],
  )

  const columns = useMemo<ColumnDef<Bid>[]>(
    () => [
      {
        id: 'company',
        accessorFn: (b) => b.bidder_name ?? b.bidder_id,
        header: t('field.company'),
        cell: ({ row }) => (
          <div className="flex flex-col">
            <Link to={`/companies/${row.original.bidder_id}`} className="font-medium text-primary underline-offset-2 hover:underline">
              {row.original.bidder_name ?? row.original.bidder_id}
            </Link>
            <span className="text-xs text-muted-foreground">{row.original.bidder_id}</span>
          </div>
        ),
      },
      {
        id: 'group',
        header: t('field.group'),
        accessorFn: (b) => groups.groupOf.get(b.bidder_id)?.group_id ?? '',
        cell: ({ row }) => {
          const g = groups.groupOf.get(row.original.bidder_id)
          if (!g) return <span className="text-muted-foreground">—</span>
          return (
            <Link to={`/groups?g=${g.group_id}`} className="inline-flex items-center gap-1.5 hover:underline">
              <span className="size-2 rounded-full" style={{ background: groupColor(groups.indexOf.get(row.original.bidder_id)) }} />
              {g.group_id}
            </Link>
          )
        },
      },
      {
        accessorKey: 'bid_amount',
        header: t('field.bid'),
        meta: { align: 'right' },
        cell: ({ getValue }) => <span className="whitespace-nowrap">{fmtUzsFull(getValue<number>(), t, locale)}</span>,
      },
      {
        id: 'delta',
        header: t('field.vs_winner'),
        meta: { align: 'right' },
        accessorFn: (b) => roles.get(b)?.delta ?? 0,
        cell: ({ row }) => {
          const r = roles.get(row.original)
          if (!r) return <span className="text-muted-foreground">—</span>
          if (r.role === 'winner') return <span className="font-medium text-primary">{t('tender.legend_winner')}</span>
          return (
            <span
              className={cn('whitespace-nowrap', r.role === 'cover' && 'font-medium text-risk-medium')}
              title={r.role === 'cover' ? t('tender.legend_cover') : undefined}
            >
              {r.role === 'cover' && <span className="mr-1 text-[0.625rem]">●</span>}+{fmtPct(r.delta, 1, locale)}
            </span>
          )
        },
      },
      {
        accessorKey: 'submit_time',
        header: t('field.submit_time'),
        cell: ({ getValue }) => <span className="whitespace-nowrap">{fmtDateTimeShort(getValue<string>(), locale)}</span>,
      },
    ],
    [t, locale, groups.groupOf, groups.indexOf, roles],
  )

  if (q.isError) {
    const notFound = q.error instanceof ApiError && q.error.status === 404
    return (
      <Page>
        <Button variant="ghost" size="sm" className="w-fit" onClick={() => navigate(-1)}>
          <ArrowLeft /> {t('common.back')}
        </Button>
        <Panel>
          {notFound ? (
            <EmptyState title={t('err.not_found')} hint={(q.error as Error).message} />
          ) : (
            <ErrorState error={q.error} onRetry={() => q.refetch()} />
          )}
        </Panel>
      </Page>
    )
  }

  return (
    <Page>
      <PageHeader
        title={t('tender.title', { id: id ?? '' })}
        meta={
          tender ? (
            <dl className="mt-3 grid grid-cols-2 gap-x-8 gap-y-3 sm:grid-cols-4">
              <Field label={t('field.procuring_entity')}>{String(tender.procuring_entity ?? '—')}</Field>
              <Field label={t('field.region')}>{String(tender.region ?? '—')}</Field>
              <Field label={t('field.category')}>{String(tender.category ?? '—')}</Field>
              <Field label={t('field.announce_date')}>{fmtDate(tender.announce_date as string, locale)}</Field>
            </dl>
          ) : (
            <Skeleton className="mt-3 h-10 w-[28rem] max-w-full" />
          )
        }
        actions={d ? <ScoreBlock score={d.risk_score} level={d.risk_level} /> : <Skeleton className="h-16 w-56" />}
      />

      <section className="grid grid-cols-2 gap-px overflow-hidden rounded-[calc(var(--radius)*1.4)] bg-border ring-1 ring-border md:grid-cols-5">
        {[
          [t('field.estimated_price'), estimate !== null ? fmtUzsFull(estimate, t, locale) : '—'],
          [t('field.winning_bid'), winning !== null ? fmtUzsFull(winning, t, locale) : '—'],
          [t('field.price_drop'), estimate && winning ? fmtPct(1 - winning / estimate, 1, locale) : '—'],
          [t('field.n_bidders'), fmtInt(num(tender?.n_bidders) ?? (bids.length || null), locale)],
          [t('tender.span'), span !== null ? fmtMinutes(span, t, locale) : '—'],
        ].map(([label, value], i) => (
          <div key={i} className={cn('flex flex-col gap-0.5 bg-card px-4 py-3', i === 4 && 'col-span-2 md:col-span-1')}>
            <span className="text-xs text-muted-foreground">{label}</span>
            {d ? <span className="tabular truncate text-[0.9375rem] font-semibold">{value}</span> : <Skeleton className="mt-1 h-5 w-24" />}
          </div>
        ))}
      </section>

      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
        <div className="flex min-w-0 flex-col gap-6">
        <Panel title={t('tender.bids')} description={t('tender.bids_desc')}>
          {q.isPending ? (
            <ChartSkeleton height={220} />
          ) : bids.length ? (
            <BidLadder
              bids={bids}
              estimate={estimate}
              groupOf={(cid) => {
                const g = groups.groupOf.get(cid)
                return g ? { id: g.group_id, color: groupColor(groups.indexOf.get(cid)) } : undefined
              }}
            />
          ) : (
            <EmptyState title={t('tender.no_bids')} />
          )}
        </Panel>

        <Panel title={t('tender.participants')}>
          {q.isPending ? (
            <TableSkeleton rows={5} cols={6} />
          ) : (
            <DataTable
              data={bids}
              columns={columns}
              pageSize={null}
              initialSorting={[{ id: 'bid_amount', desc: false }]}
              empty={<EmptyState title={t('tender.no_bids')} />}
            />
          )}
        </Panel>
        </div>

        <Panel title={t('tender.why')} description={t('tender.why_desc')}>
          {q.isPending ? (
            <ChartSkeleton height={220} />
          ) : d && d.explanation.length ? (
            <ShapBars items={d.explanation} />
          ) : (
            <EmptyState title={t('tender.no_explanation')} />
          )}
          {d && (
            <div className="mt-2 border-t pt-4">
              <h3 className="mb-2 text-sm font-semibold">{t('tender.reasons')}</h3>
              <ReasonList explanation={d.explanation} reasons={d.top_reasons} />
            </div>
          )}
        </Panel>
      </div>

      {screens.length > 0 && (
        <Panel
          title={t('tender.screens')}
          description={t('tender.screens_desc')}
          action={
            <Button variant="ghost" size="sm" onClick={() => setShowScreens((s) => !s)} aria-expanded={showScreens}>
              {showScreens ? t('common.collapse') : t('common.show_all')}
              <ChevronDown className={cn('transition-transform', showScreens && 'rotate-180')} />
            </Button>
          }
        >
          <dl className="grid grid-cols-2 gap-x-8 gap-y-3 sm:grid-cols-3 lg:grid-cols-4">
            {(showScreens ? screens : screens.slice(0, 8)).map(([k, v]) => (
              <Field key={k} label={featureLabel(k)}>
                <span className="tabular">{fmtNum(v, 3, locale)}</span>
              </Field>
            ))}
          </dl>
        </Panel>
      )}
    </Page>
  )
}
