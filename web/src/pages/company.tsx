import { useMemo } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import type { ColumnDef } from '@tanstack/react-table'
import { AlertTriangle, ArrowLeft, ExternalLink, FileStack, Gauge, Network, Trophy } from 'lucide-react'
import { useCompany } from '@/api/hooks'
import type { HistoryRow } from '@/api/types'
import { DataTable } from '@/components/app/data-table'
import { KpiCard } from '@/components/app/kpi'
import { ProtocolLink } from '@/components/app/links'
import { ArrowLink, Field, Page, PageHeader, Panel } from '@/components/app/page'
import { companyRollup, useUzScores } from '@/api/use-uzscore'
import { UzPair, UzScoreCell } from '@/components/app/uzscore'
import { ChartSkeleton, EmptyState, ErrorState } from '@/components/app/states'
import { ColumnChart } from '@/components/app/viz'
import { Button } from '@/components/ui/button'
import { useI18n } from '@/i18n'
import { fmtDate, fmtInt, fmtMonth, fmtNum, fmtPct, fmtUzs, monthKey, num, shortName } from '@/lib/format'
import { Tag } from './tender'

function BackLink() {
  const { t } = useI18n()
  return (
    <Link to="/companies" className="inline-flex w-fit items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground">
      <ArrowLeft className="size-4" /> {t('company.back')}
    </Link>
  )
}

export default function CompanyPage() {
  const { id } = useParams()
  const { t, locale, dt } = useI18n()
  const navigate = useNavigate()
  const q = useCompany(id, 5000)
  const d = q.data
  const c = d?.company

  const months = useMemo(() => {
    const m = new Map<string, { bids: number; wins: number }>()
    for (const h of d?.history ?? []) {
      const k = monthKey(h.published_date ?? h.announce_date)
      if (!k) continue
      const r = m.get(k) ?? { bids: 0, wins: 0 }
      r.bids++
      if (h.is_winner === 1) r.wins++
      m.set(k, r)
    }
    return [...m.entries()].sort((a, b) => a[0].localeCompare(b[0]))
  }, [d])

  const uz = useUzScores()
  const mine = useMemo(() => (id ? companyRollup(uz.data).get(id) : undefined), [uz.data, id])
  const columns = useMemo<ColumnDef<HistoryRow>[]>(
    () => [
      {
        accessorKey: 'tender_id',
        header: t('field.tender_id'),
        meta: { className: 'min-w-[15rem] max-w-[24rem]' },
        cell: ({ row }) => (
          <div className="flex min-w-0 flex-col gap-0.5">
            <Link to={`/tenders/${row.original.tender_id}`} onClick={(e) => e.stopPropagation()} className="w-fit font-medium hover:text-primary hover:underline">
              {row.original.tender_id}
            </Link>
            <span className="line-clamp-1 text-[0.8125rem] whitespace-normal text-muted-foreground">{dt(row.original.title) ?? '—'}</span>
          </div>
        ),
      },
      {
        id: 'date',
        accessorFn: (r) => r.published_date ?? r.announce_date ?? '',
        header: t('field.date'),
        cell: ({ getValue }) => <span className="whitespace-nowrap">{fmtDate(getValue<string>(), locale)}</span>,
      },
      {
        id: 'start',
        accessorFn: (r) => num(r.starting_price_uzs) ?? num(r.estimated_price),
        header: t('field.start_price'),
        meta: { align: 'right' },
        cell: ({ getValue }) => <span className="whitespace-nowrap">{fmtUzs(getValue<number>(), t, locale)}</span>,
      },
      {
        accessorKey: 'bid_amount',
        header: t('field.bid'),
        meta: { align: 'right' },
        cell: ({ row }) => {
          const start = num(row.original.starting_price_uzs) ?? num(row.original.estimated_price)
          const disc = start ? 1 - row.original.bid_amount / start : null
          return (
            <div className="flex flex-col items-end">
              <span className="whitespace-nowrap">{fmtUzs(row.original.bid_amount, t, locale)}</span>
              {disc !== null && <span className="text-xs text-muted-foreground">{disc > 0.0001 ? `−${fmtPct(disc, 1, locale)}` : t('field.at_start')}</span>}
            </div>
          )
        },
      },
      {
        id: 'result',
        accessorFn: (r) => (r.is_winner === 1 ? 0 : r.is_reserve === 1 ? 1 : r.is_disqualified === 1 ? 3 : 2),
        header: t('field.result'),
        cell: ({ row }) => {
          const h = row.original
          return h.is_winner === 1 ? (
            <Tag tone="primary">{t('field.won')}</Tag>
          ) : h.is_disqualified === 1 ? (
            <Tag tone="warn">{t('field.disqualified')}</Tag>
          ) : h.is_reserve === 1 ? (
            <Tag>{t('field.reserve')}</Tag>
          ) : (
            <Tag>{t('field.participant')}</Tag>
          )
        },
      },
      {
        id: 'uz_score',
        accessorFn: (r) => uz.data?.scores.get(String(r.tender_id))?.total ?? -1,
        header: t('uz.phase.during'),
        meta: { align: 'right' },
        cell: ({ row }) => <UzScoreCell score={uz.data?.scores.get(String(row.original.tender_id))} className="justify-end" />,
      },
      {
        id: 'uz_after',
        accessorFn: (r) => uz.data?.scores.get(String(r.tender_id))?.after ?? -1,
        header: t('uz.phase.after'),
        meta: { align: 'right' },
        cell: ({ row }) => (
          <UzScoreCell score={uz.data?.scores.get(String(row.original.tender_id))} phase="after" className="justify-end" />
        ),
      },
      {
        id: 'protocol',
        header: t('common.protocol'),
        enableSorting: false,
        cell: ({ row }) => <ProtocolLink url={row.original.protocol_url} />,
      },
    ],
    [t, locale, dt, uz.data],
  )

  if (q.isError) {
    return (
      <Page>
        <PageHeader back={<BackLink />} title={id ?? ''} />
        <Panel>
          <ErrorState error={q.error} onRetry={() => q.refetch()} />
        </Panel>
      </Page>
    )
  }

  const groups = d?.groups ?? []
  const peak = months.reduce<string | undefined>((a, [k, v]) => (!a || v.bids > (months.find(([x]) => x === a)?.[1].bids ?? 0) ? k : a), undefined)

  return (
    <Page>
      <PageHeader
        back={<BackLink />}
        title={c ? (c.name ?? c.company_id) : <span className="inline-block h-10 w-80 animate-pulse rounded-lg bg-card" />}
        description={c && `${t('field.stir')} ${c.company_id}${c.region ? ` · ${dt(c.region)}` : ''}`}
        actions={
          c?.source_url && (
            <Button asChild variant="secondary" className="h-11 bg-card px-5 hover:bg-tile">
              <a href={c.source_url} target="_blank" rel="noreferrer">
                <ExternalLink /> {t('common.portal_card')}
              </a>
            </Button>
          )
        }
      />

      <section className="grid grid-cols-2 gap-3 md:gap-5 xl:grid-cols-4">
        <KpiCard
          accent
          icon={Gauge}
          label={t('tenders.scope_action')}
          value={mine ? fmtInt(mine.action, locale) : '—'}
          foot={mine && t('ov.lots_n', { n: fmtInt(mine.lots, locale) })}
          loading={uz.isPending}
        >
          {mine?.top && <UzPair score={mine.top} className="w-fit" />}
        </KpiCard>
        <KpiCard icon={FileStack} label={t('field.n_bids')} value={c ? fmtInt(c.n_bids, locale) : '—'} loading={!c} />
        <KpiCard
          icon={Trophy}
          label={t('field.n_wins')}
          value={c ? fmtInt(c.n_wins, locale) : '—'}
          badge={c && fmtPct(c.win_rate, 0, locale)}
          foot={c && t('company.wins_foot', { pct: fmtPct(c.win_rate, 0, locale) })}
          loading={!c}
        />
        <KpiCard icon={Network} label={t('field.groups_positive')} value={d ? fmtInt(groups.length, locale) : '—'} loading={!d} />
      </section>

      <section className="grid grid-cols-1 gap-4 md:gap-5 lg:grid-cols-2 xl:grid-cols-3">
        <Panel title={t('company.requisites')}>
          {c ? (
            <div className="flex flex-col gap-5">
              <dl className="grid grid-cols-1 gap-4">
                <Field label={t('field.address')}>{c.address ?? '—'}</Field>
                <Field label={t('field.region')}>{dt(c.region) ?? '—'}</Field>
                {c.location_source_url && (
                  <Field label={t('company.address_source')}>
                    <a href={c.location_source_url} target="_blank" rel="noreferrer" className="text-primary hover:underline">
                      {new URL(c.location_source_url).hostname} ↗
                    </a>
                  </Field>
                )}
              </dl>
              {c.registry_verified === false && (
                <div className="flex gap-3 rounded-lg bg-risk-medium-soft p-4 text-[0.8125rem] leading-relaxed text-risk-medium">
                  <AlertTriangle className="mt-0.5 size-4 shrink-0" />
                  <span>
                    {t('company.registry_warning')}
                    {c.location_notes ? <span className="block text-foreground/70">{c.location_notes}</span> : null}
                  </span>
                </div>
              )}
            </div>
          ) : (
            <ChartSkeleton height={180} />
          )}
        </Panel>

        <Panel title={t('company.groups')}>
          {!d ? (
            <ChartSkeleton height={180} />
          ) : groups.length ? (
            <ul className="flex flex-col gap-2">
              {groups.map((g) => (
                <li key={g.group_id} className="flex items-center gap-3 rounded-lg bg-tile p-3.5">
                  <div className="flex min-w-0 flex-1 flex-col gap-1">
                    <span className="text-sm font-semibold">
                      {g.group_id}{' '}
                      <span className="font-normal text-muted-foreground">
                        · {g.type === 'triple' ? t('groups.triple') : t('groups.pair')} · {fmtNum(g.score, 2, locale)}
                      </span>
                    </span>
                    <span className="line-clamp-1 text-[0.8125rem] text-muted-foreground">
                      {(g.member_names ?? g.members)
                        .filter((_, i) => g.members[i] !== c?.company_id)
                        .map(shortName)
                        .join(' · ')}
                    </span>
                  </div>
                  <ArrowLink to={`/groups?g=${g.group_id}`} label={g.group_id} className="bg-card" />
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted-foreground">{t('company.no_groups')}</p>
          )}
        </Panel>

        <Panel title={t('company.activity')} className="lg:col-span-2 xl:col-span-1">
          {!d ? (
            <ChartSkeleton height={260} />
          ) : months.length ? (
            <ColumnChart
              ariaLabel={t('company.activity')}
              height={260}
              highlight={peak}
              format={(v) => fmtInt(v, locale)}
              data={months.map(([k, v]) => ({
                key: k,
                label: fmtMonth(k, locale),
                value: v.bids,
                title: fmtMonth(k, locale),
                rows: [
                  { label: t('company.bids_series'), value: fmtInt(v.bids, locale) },
                  { label: t('company.wins_series'), value: fmtInt(v.wins, locale), color: 'var(--primary)' },
                ],
              }))}
            />
          ) : (
            <EmptyState title={t('company.history_empty')} />
          )}
        </Panel>
      </section>

      <Panel
        title={
          <span className="flex items-baseline gap-2">
            {t('company.history')}
            {d && <span className="tabular rounded border bg-tile px-2 py-0.5 text-xs font-medium text-muted-foreground">{fmtInt(d.history.length, locale)}</span>}
          </span>
        }
      >
        {d ? (
          <DataTable
            data={[...d.history].reverse()}
            columns={columns}
            pageSize={20}
            onRowClick={(r) => navigate(`/tenders/${r.tender_id}`)}
            empty={<EmptyState title={t('company.history_empty')} />}
          />
        ) : (
          <ChartSkeleton height={300} />
        )}
      </Panel>
    </Page>
  )
}
