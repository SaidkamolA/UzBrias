import { useMemo, useRef, useState, type DragEvent } from 'react'
import type { ColumnDef } from '@tanstack/react-table'
import Papa from 'papaparse'
import { FileSpreadsheet, FileUp, Loader2, X } from 'lucide-react'
import { useScore } from '@/api/hooks'
import type { ScoredTender } from '@/api/types'
import { DataTable } from '@/components/app/data-table'
import { Page, PageHeader, Panel } from '@/components/app/page'
import { ProtocolLink } from '@/components/app/links'
import { RiskBadge, RiskGlyph, ScoreMeter } from '@/components/app/risk'
import { EmptyState, ErrorState } from '@/components/app/states'
import { Button } from '@/components/ui/button'
import { useI18n, type DictKey } from '@/i18n'
import { downloadCsv } from '@/lib/download'
import { fmtInt, fmtNum } from '@/lib/format'
import { riskKey, riskVar } from '@/lib/risk'
import { cn } from '@/lib/utils'

/** Допустимые наборы колонок заявок: формат ядра или формат выгрузки tender.mc.uz. */
const REQUIRED_SETS = [
  ['tender_id', 'company_stir', 'bid_price_uzs'],
  ['tender_id', 'bidder_id', 'bid_amount'],
]
const LEVELS = ['urgent', 'high', 'medium', 'low', 'insufficient_data'] as const

interface Parsed {
  file: File
  rows: number
  cols: string[]
  sample: Record<string, string>[]
}

/** Шаблон — реальные заявки демо-лотов MC-293439 и MC-293433 (tender.mc.uz). */
const TEMPLATE = [
  { tender_id: 'MC-293439', company_stir: '310795589', bid_price_uzs: 7790000, is_winner: 1, is_reserve: 0, is_disqualified: 0 },
  { tender_id: 'MC-293439', company_stir: '306587809', bid_price_uzs: 8200000, is_winner: 0, is_reserve: 1, is_disqualified: 0 },
  { tender_id: 'MC-293433', company_stir: '310795589', bid_price_uzs: 5415000, is_winner: 1, is_reserve: 0, is_disqualified: 0 },
  { tender_id: 'MC-293433', company_stir: '306587809', bid_price_uzs: 5700000, is_winner: 0, is_reserve: 1, is_disqualified: 0 },
]

function parseCsv(file: File): Promise<Parsed> {
  return new Promise((resolve, reject) => {
    Papa.parse<Record<string, string>>(file, {
      header: true,
      skipEmptyLines: true,
      complete: (r) => resolve({ file, rows: r.data.length, cols: r.meta.fields ?? [], sample: r.data.slice(0, 5) }),
      error: reject,
    })
  })
}

function DropZone({
  title,
  hint,
  required,
  value,
  onChange,
  missing,
}: {
  title: string
  hint: string
  required?: boolean
  value: Parsed | null
  onChange: (p: Parsed | null) => void
  missing?: string[]
}) {
  const { t, locale } = useI18n()
  const input = useRef<HTMLInputElement>(null)
  const [over, setOver] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const accept = async (f: File | undefined) => {
    if (!f) return
    if (!/\.csv$/i.test(f.name) && f.type !== 'text/csv') {
      setError(t('score.not_csv'))
      return
    }
    setError(null)
    onChange(await parseCsv(f))
  }
  const onDrop = (e: DragEvent) => {
    e.preventDefault()
    setOver(false)
    accept(e.dataTransfer.files?.[0])
  }

  return (
    <div className="flex min-w-0 flex-col gap-2">
      <div className="flex items-baseline gap-2">
        <span className="text-[0.9375rem] font-medium">{title}</span>
        {required && <span className="text-xs text-risk-high">*</span>}
      </div>
      <p className="min-h-8 text-xs leading-snug text-muted-foreground">{hint}</p>
      <input ref={input} type="file" accept=".csv,text/csv" className="hidden" onChange={(e) => accept(e.target.files?.[0])} />
      {value ? (
        <div className={cn('flex min-h-36 flex-col gap-2 rounded-lg bg-tile p-4', missing?.length && 'ring-2 ring-risk-high/60')}>
          <div className="flex items-center gap-2">
            <FileSpreadsheet className="size-4 shrink-0 text-primary" />
            <span className="truncate text-sm font-medium" title={value.file.name}>
              {value.file.name}
            </span>
            <Button variant="ghost" size="icon-xs" className="ml-auto" onClick={() => onChange(null)} aria-label={t('score.remove')}>
              <X />
            </Button>
          </div>
          <span className="tabular text-xs text-muted-foreground">
            {t('score.preview', { rows: fmtInt(value.rows, locale), cols: value.cols.length })}
          </span>
          <div className="flex flex-wrap gap-1">
            {value.cols.slice(0, 10).map((c) => (
              <span key={c} className="rounded-full bg-card px-2 py-0.5 text-[0.6875rem]">
                {c}
              </span>
            ))}
            {value.cols.length > 10 && <span className="text-[0.6875rem] text-muted-foreground">+{value.cols.length - 10}</span>}
          </div>
          {missing && missing.length > 0 && (
            <span className="text-xs font-medium text-risk-high">{t('score.missing_cols', { cols: missing.join(', ') })}</span>
          )}
          <Button variant="secondary" size="xs" className="w-fit bg-card" onClick={() => input.current?.click()}>
            {t('score.replace')}
          </Button>
        </div>
      ) : (
        <button
          type="button"
          onClick={() => input.current?.click()}
          onDragOver={(e) => {
            e.preventDefault()
            setOver(true)
          }}
          onDragLeave={() => setOver(false)}
          onDrop={onDrop}
          className={cn(
            'flex h-36 flex-col items-center justify-center gap-3 rounded-lg border-2 border-dashed border-bar-strong bg-tile px-4 text-center text-sm text-muted-foreground transition-colors outline-none hover:border-primary/50 hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/40',
            over && 'border-primary bg-accent text-accent-foreground',
          )}
        >
          <span className="flex size-10 items-center justify-center rounded-full bg-card text-foreground">
            <FileUp className="size-4.5" strokeWidth={1.75} />
          </span>
          {t('score.drop')}
        </button>
      )}
      {error && <span className="text-xs text-risk-high">{error}</span>}
    </div>
  )
}

export default function Score() {
  const { t, locale } = useI18n()
  const [bids, setBids] = useState<Parsed | null>(null)
  const [tenders, setTenders] = useState<Parsed | null>(null)
  const [companies, setCompanies] = useState<Parsed | null>(null)
  const [selected, setSelected] = useState<ScoredTender | null>(null)
  const score = useScore()

  const missing = bids
    ? REQUIRED_SETS.some((set) => set.every((c) => bids.cols.includes(c)))
      ? []
      : REQUIRED_SETS[0].filter((c) => !bids.cols.includes(c))
    : []
  const result = score.data

  const columns = useMemo<ColumnDef<ScoredTender>[]>(
    () => [
      { accessorKey: 'tender_id', header: t('field.tender_id'), cell: ({ getValue }) => <span className="font-medium">{getValue<string>()}</span> },
      {
        accessorKey: 'risk_score',
        header: t('risk.score'),
        meta: { align: 'right' },
        cell: ({ row }) => <ScoreMeter score={row.original.risk_score} level={row.original.risk_level} className="justify-end" />,
      },
      {
        accessorKey: 'risk_level',
        header: t('risk.level'),
        sortingFn: (a, b) => (a.original.risk_score ?? -1) - (b.original.risk_score ?? -1),
        cell: ({ row }) => <RiskBadge level={row.original.risk_level} />,
      },
      {
        id: 'reason',
        header: t('field.reason'),
        enableSorting: false,
        meta: { className: 'w-1/2 min-w-64' },
        cell: ({ row }) => (
          <span className="line-clamp-2 text-[0.8125rem] whitespace-normal text-muted-foreground">
            {row.original.top_reasons?.[0] ?? '—'}
          </span>
        ),
      },
    ],
    [t],
  )

  const run = () => {
    if (!bids || missing.length) return
    setSelected(null)
    score.mutate({ bids: bids.file, tenders: tenders?.file, companies: companies?.file })
  }

  const download = () => {
    if (!result) return
    downloadCsv(
      'uzbrias_scores.csv',
      result.items.map(({ explanation, ...rest }) => {
        void explanation
        return rest
      }),
    )
  }

  const current = selected ?? result?.items[0] ?? null

  return (
    <Page>
      <PageHeader
        title={t('score.title')}
        tail={t('score.tail')}
        description={t('score.subtitle')}
        actions={
          <Button variant="secondary" className="h-10 bg-card px-4 hover:bg-tile" onClick={() => downloadCsv('uzbrias_bids_template.csv', TEMPLATE)}>
            {t('score.template')}
          </Button>
        }
      />

      <Panel contentClassName="gap-5">
        <div className="grid gap-5 md:grid-cols-3">
          <DropZone title={t('score.bids')} hint={t('score.bids_hint')} required value={bids} onChange={setBids} missing={missing} />
          <DropZone title={t('score.tenders')} hint={t('score.tenders_hint')} value={tenders} onChange={setTenders} />
          <DropZone title={t('score.companies')} hint={t('score.companies_hint')} value={companies} onChange={setCompanies} />
        </div>
        <div className="flex flex-wrap items-center gap-3 border-t pt-5">
          <Button className="h-11 px-5" onClick={run} disabled={!bids || missing.length > 0 || score.isPending}>
            {score.isPending ? <Loader2 className="animate-spin" /> : <FileUp />}
            {score.isPending ? t('score.submitting') : t('score.submit')}
          </Button>
          {score.isError && <span className="text-sm text-risk-high">{(score.error as Error).message}</span>}
        </div>
      </Panel>

      {score.isError ? (
        <Panel>
          <ErrorState error={score.error} onRetry={run} />
        </Panel>
      ) : !result ? (
        <Panel>
          <EmptyState icon={<FileSpreadsheet className="size-6" strokeWidth={1.5} />} title={t('score.empty')} hint={t('score.empty_hint')} />
        </Panel>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:gap-5 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          <Panel
            title={t('score.result')}
            description={t('score.result_desc', { n: fmtInt(result.n_tenders, locale) })}
            action={
              <Button variant="secondary" className="h-10 px-4" onClick={download}>
                {t('common.download_csv')}
              </Button>
            }
          >
            <div className="mb-4 flex flex-wrap gap-x-6 gap-y-1 text-sm">
              {LEVELS.filter((l) => l !== 'insufficient_data' || result.by_level[l]).map((l) => (
                <span key={l} className="inline-flex items-center gap-1.5" style={{ color: riskVar[l] }}>
                  <RiskGlyph level={l} />
                  <span className="text-foreground">{t(riskKey[l] as DictKey)}</span>
                  <span className="tabular font-medium text-foreground">{fmtInt(result.by_level[l] ?? 0, locale)}</span>
                </span>
              ))}
            </div>
            <DataTable
              data={result.items}
              columns={columns}
              pageSize={15}
              dense
              onRowClick={setSelected}
              getRowClassName={(r) => (r === current ? 'bg-accent hover:bg-accent' : undefined)}
            />
          </Panel>
          <Panel title={current ? `${t('score.explanation')}: ${current.tender_id}` : t('score.explanation')}>
            {current?.explanation?.length ? (
              <ol className="flex flex-col gap-4">
                {current.explanation.map((e, i) => (
                  <li key={i} className="flex gap-3">
                    <span className="tabular flex h-6 min-w-12 shrink-0 items-center justify-center rounded-full bg-accent px-2 text-xs font-semibold text-accent-foreground">
                      +{fmtNum(e.contribution, 2, locale)}
                    </span>
                    <div className="flex min-w-0 flex-col items-start gap-2">
                      <p className="text-[0.875rem] leading-relaxed">{e.text_plain ?? e.text}</p>
                      {e.protocol_url && <ProtocolLink url={e.protocol_url} label={t('common.protocol')} />}
                    </div>
                  </li>
                ))}
              </ol>
            ) : current?.top_reasons?.length ? (
              <ul className="flex flex-col gap-2.5 text-[0.875rem]">
                {current.top_reasons.map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            ) : (
              <EmptyState title={t('tender.no_reasons')} />
            )}
          </Panel>
        </div>
      )}
    </Page>
  )
}
