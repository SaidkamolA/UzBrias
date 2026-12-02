import type { ColumnDef } from '@tanstack/react-table'
import { Link } from 'react-router'
import type { TenderShort } from '@/api/types'
import type { useI18n } from '@/i18n'
import { fmtDate, fmtUzs } from '@/lib/format'
import { mainReason } from '@/lib/risk'
import { RiskBadge, ScoreMeter } from './risk'

type I18n = ReturnType<typeof useI18n>

/** Колонки таблицы тендеров (общие для «Обзора» и «Тендеров»). */
export function tenderColumns({ t, locale }: I18n, opts: { compact?: boolean } = {}): ColumnDef<TenderShort>[] {
  const cols: ColumnDef<TenderShort>[] = [
    {
      accessorKey: 'tender_id',
      header: t('field.tender_id'),
      cell: ({ row }) => (
        <Link
          to={`/tenders/${row.original.tender_id}`}
          className="font-medium text-primary underline-offset-2 hover:underline"
          onClick={(e) => e.stopPropagation()}
        >
          {row.original.tender_id}
        </Link>
      ),
    },
    {
      accessorKey: 'announce_date',
      header: t('field.announce_date'),
      cell: ({ getValue }) => <span className="whitespace-nowrap">{fmtDate(getValue<string>(), locale)}</span>,
    },
    {
      accessorKey: 'procuring_entity',
      header: t('field.procuring_entity'),
      cell: ({ getValue }) => <span className="whitespace-nowrap">{getValue<string>() ?? '—'}</span>,
    },
    {
      accessorKey: 'region',
      header: t('field.region'),
      cell: ({ getValue }) => <span className="whitespace-nowrap">{getValue<string>() ?? '—'}</span>,
    },
    { accessorKey: 'category', header: t('field.category') },
    {
      accessorKey: 'estimated_price',
      header: t('field.estimated_price'),
      meta: { align: 'right' },
      cell: ({ getValue }) => <span className="whitespace-nowrap">{fmtUzs(getValue<number>(), t, locale)}</span>,
    },
    {
      accessorKey: 'n_bidders',
      header: t('field.n_bidders'),
      meta: { align: 'right' },
    },
    {
      accessorKey: 'risk_score',
      header: t('risk.score'),
      meta: { align: 'right' },
      cell: ({ row }) => (
        <ScoreMeter score={row.original.risk_score} level={row.original.risk_level} className="justify-end" />
      ),
    },
    {
      accessorKey: 'risk_level',
      header: t('risk.level'),
      sortingFn: (a, b) => a.original.risk_score - b.original.risk_score,
      cell: ({ row }) => <RiskBadge level={row.original.risk_level} />,
    },
  ]
  if (opts.compact) {
    return [
      cols[0],
      cols[2],
      cols[3],
      cols[4],
      cols[5],
      cols[7],
      {
        id: 'reason',
        header: t('field.reason'),
        enableSorting: false,
        meta: { className: 'w-[34%] min-w-64' },
        cell: ({ row }) => (
          <span className="line-clamp-2 text-[0.8125rem] whitespace-normal text-muted-foreground">
            {mainReason(row.original.top_reasons) ?? '—'}
          </span>
        ),
      },
    ]
  }
  return cols
}
