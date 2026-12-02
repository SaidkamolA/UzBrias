import type { ColumnDef } from '@tanstack/react-table'
import { Link } from 'react-router'
import type { TenderShort } from '@/api/types'
import type { useI18n } from '@/i18n'
import { fmtDate, fmtUzs, shortName } from '@/lib/format'
import { ProtocolLink } from './links'
import { RiskBadge, ScoreMeter } from './risk'

type I18n = ReturnType<typeof useI18n>

const scoreSort = (a?: number | null, b?: number | null) => (a ?? -1) - (b ?? -1)

/** Колонки таблицы лотов (общие для «Обзора» и «Лотов»). */
export function tenderColumns({ t, locale }: I18n, opts: { compact?: boolean } = {}): ColumnDef<TenderShort>[] {
  const lot: ColumnDef<TenderShort> = {
    accessorKey: 'tender_id',
    header: t('field.tender_id'),
    meta: { className: 'min-w-[16rem] max-w-[26rem]' },
    cell: ({ row }) => (
      <div className="flex min-w-0 flex-col gap-0.5">
        <Link
          to={`/tenders/${row.original.tender_id}`}
          className="w-fit font-medium text-foreground underline-offset-2 hover:text-primary hover:underline"
          onClick={(e) => e.stopPropagation()}
        >
          {row.original.tender_id}
        </Link>
        <span className="line-clamp-1 text-[0.8125rem] whitespace-normal text-muted-foreground" title={row.original.title ?? undefined}>
          {row.original.title ?? '—'}
        </span>
      </div>
    ),
  }
  const customer: ColumnDef<TenderShort> = {
    id: 'customer',
    accessorFn: (r) => r.customer_name ?? r.procuring_entity ?? '',
    header: t('field.customer'),
    meta: { className: 'max-w-[15rem]' },
    cell: ({ getValue }) => (
      <span className="line-clamp-2 text-[0.8125rem] whitespace-normal" title={getValue<string>()}>
        {shortName(getValue<string>())}
      </span>
    ),
  }
  const date: ColumnDef<TenderShort> = {
    id: 'date',
    accessorFn: (r) => r.published_date ?? r.announce_date ?? '',
    header: t('field.announce_date'),
    cell: ({ getValue }) => <span className="whitespace-nowrap">{fmtDate(getValue<string>(), locale)}</span>,
  }
  const price: ColumnDef<TenderShort> = {
    id: 'start',
    accessorFn: (r) => r.starting_price_uzs ?? r.estimated_price ?? null,
    header: t('field.start_price'),
    meta: { align: 'right' },
    cell: ({ getValue }) => <span className="whitespace-nowrap">{fmtUzs(getValue<number>(), t, locale)}</span>,
  }
  const winner: ColumnDef<TenderShort> = {
    id: 'winner',
    accessorFn: (r) => r.winner_name ?? r.winner_id ?? '',
    header: t('field.winner'),
    meta: { className: 'max-w-[13rem]' },
    cell: ({ row }) =>
      row.original.winner_id ? (
        <Link
          to={`/companies/${row.original.winner_id}`}
          onClick={(e) => e.stopPropagation()}
          className="line-clamp-1 text-[0.8125rem] whitespace-normal underline-offset-2 hover:text-primary hover:underline"
          title={row.original.winner_name ?? row.original.winner_id}
        >
          {shortName(row.original.winner_name ?? row.original.winner_id)}
        </Link>
      ) : (
        <span className="text-faint">—</span>
      ),
  }
  const bidders: ColumnDef<TenderShort> = {
    accessorKey: 'n_bidders',
    header: t('field.n_bidders'),
    meta: { align: 'right' },
    cell: ({ getValue }) => getValue<number>() ?? '—',
  }
  const score: ColumnDef<TenderShort> = {
    accessorKey: 'risk_score',
    header: t('risk.score'),
    meta: { align: 'right' },
    sortingFn: (a, b) => scoreSort(a.original.risk_score, b.original.risk_score),
    cell: ({ row }) => <ScoreMeter score={row.original.risk_score} level={row.original.risk_level} className="justify-end" />,
  }
  const level: ColumnDef<TenderShort> = {
    accessorKey: 'risk_level',
    header: t('risk.level'),
    sortingFn: (a, b) => scoreSort(a.original.risk_score, b.original.risk_score),
    cell: ({ row }) => <RiskBadge level={row.original.risk_level} />,
  }
  const protocol: ColumnDef<TenderShort> = {
    id: 'protocol',
    header: t('common.protocol'),
    enableSorting: false,
    cell: ({ row }) => <ProtocolLink url={row.original.protocol_url} />,
  }
  const reason: ColumnDef<TenderShort> = {
    id: 'reason',
    header: t('field.reason'),
    enableSorting: false,
    meta: { className: 'hidden min-w-64 max-w-[22rem] 2xl:table-cell' },
    cell: ({ row }) => (
      <span className="line-clamp-2 text-[0.8125rem] whitespace-normal text-muted-foreground">{row.original.top_reasons?.[0] ?? '—'}</span>
    ),
  }
  if (opts.compact) return [lot, customer, price, winner, score, level, reason, protocol]
  return [lot, date, customer, price, winner, bidders, score, level, protocol]
}
