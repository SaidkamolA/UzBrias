import { useMemo, useState } from 'react'
import type { ColumnDef } from '@tanstack/react-table'
import { Gauge } from 'lucide-react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useMetrics } from '@/api/hooks'
import { axisProps, gridProps, Legend, TipCard } from '@/components/app/chart'
import { DataTable } from '@/components/app/data-table'
import { Field, Page, PageHeader, Panel } from '@/components/app/page'
import { useFeatureLabel } from '@/components/app/shap-bars'
import { ChartSkeleton, EmptyState, ErrorState, TableSkeleton } from '@/components/app/states'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { useI18n } from '@/i18n'
import { fmtDate, fmtInt, fmtNum, fmtPct } from '@/lib/format'
import {
  featureImportance,
  metricSortKey,
  modelLabelKey,
  modelOrder,
  modelTable,
  scalarParams,
  splitParts,
  type SplitPart,
} from '@/lib/metrics'
import { cn } from '@/lib/utils'

/** Метрики, где «больше — лучше» и которые имеет смысл сравнивать на графике. */
const CHART_METRICS = ['roc_auc', 'pr_auc', 'precision_at_50', 'precision_at_100', 'f1']

export default function Model() {
  const { t, tx, locale } = useI18n()
  const q = useMetrics()
  const featureLabel = useFeatureLabel()
  const [section, setSection] = useState<'models' | 'validation'>('models')
  const m = q.data

  const table = useMemo(() => modelTable(m, section), [m, section])
  const hasValidation = useMemo(() => Object.keys(modelTable(m, 'validation')).length > 0, [m])
  const models = useMemo(() => Object.keys(table).sort((a, b) => modelOrder(a) - modelOrder(b)), [table])
  const metricKeys = useMemo(() => {
    const s = new Set<string>()
    models.forEach((k) => Object.keys(table[k]).forEach((x) => s.add(x)))
    return [...s].sort((a, b) => metricSortKey(a) - metricSortKey(b))
  }, [models, table])
  const best = typeof m?.best_model === 'string' ? m.best_model : null

  const modelName = (k: string) => {
    const key = modelLabelKey(k)
    return key ? t(key) : k
  }
  const metricName = (k: string) => {
    const at = k.match(/^(precision|recall)_at_(\d+)$/)
    if (at) return t(at[1] === 'precision' ? 'metric.precision_at' : 'metric.recall_at', { k: at[2] })
    return tx(`metric.${k}`, k)
  }

  const rows = models.map((name) => ({ name, ...table[name] }))
  type Row = (typeof rows)[number]
  const bestPerMetric = useMemo(() => {
    const out: Record<string, number> = {}
    for (const k of metricKeys) {
      if (k === 'threshold') continue
      out[k] = Math.max(...models.map((n) => table[n][k] ?? -Infinity))
    }
    return out
  }, [metricKeys, models, table])

  const columns = useMemo<ColumnDef<Row>[]>(
    () => [
      {
        accessorKey: 'name',
        header: t('model.approach'),
        cell: ({ row }) => (
          <span className="inline-flex items-center gap-2 whitespace-nowrap">
            <span className="size-2.5 rounded-[2px]" style={{ background: `var(--chart-${models.indexOf(row.original.name) + 1})` }} />
            <span className="font-medium">{modelName(row.original.name)}</span>
            {row.original.name === best && (
              <span className="rounded-sm bg-accent px-1.5 py-0.5 text-[0.6875rem] font-medium text-accent-foreground">{t('model.best')}</span>
            )}
          </span>
        ),
      },
      ...metricKeys.map<ColumnDef<Row>>((k) => ({
        id: k,
        accessorFn: (r) => (r as unknown as Record<string, number>)[k],
        header: metricName(k),
        meta: { align: 'right' },
        cell: ({ getValue }) => {
          const v = getValue<number | undefined>()
          const isBest = k !== 'threshold' && v !== undefined && v === bestPerMetric[k]
          return <span className={cn(isBest ? 'font-semibold' : 'text-muted-foreground')}>{v === undefined ? '—' : fmtNum(v, 3, locale)}</span>
        },
      })),
    ],
    [metricKeys, models, best, bestPerMetric, locale, t],
  )

  const chartData = CHART_METRICS.filter((k) => metricKeys.includes(k)).map((k) => ({
    metric: metricName(k),
    ...Object.fromEntries(models.map((n) => [n, table[n][k]])),
  }))

  const importance = useMemo(() => featureImportance(m).filter((r) => r.value > 0).slice(0, 15), [m])
  const parts = splitParts(m)
  const params = scalarParams(m)

  const splitCols = useMemo<ColumnDef<SplitPart>[]>(
    () => [
      { accessorKey: 'name', header: t('model.part'), cell: ({ getValue }) => <span className="font-medium">{tx(`split.${getValue<string>()}`, getValue<string>())}</span> },
      { accessorKey: 'n', header: t('model.n'), meta: { align: 'right' }, cell: ({ getValue }) => fmtInt(getValue<number>(), locale) },
      { accessorKey: 'positives', header: t('model.positives'), meta: { align: 'right' }, cell: ({ getValue }) => fmtInt(getValue<number>(), locale) },
      { accessorKey: 'prevalence', header: t('model.prevalence'), meta: { align: 'right' }, cell: ({ getValue }) => fmtPct(getValue<number>(), 1, locale) },
      {
        id: 'period',
        header: t('model.period'),
        enableSorting: false,
        cell: ({ row }) => (
          <span className="whitespace-nowrap">
            {fmtDate(row.original.start, locale)} — {fmtDate(row.original.end, locale)}
          </span>
        ),
      },
    ],
    [t, tx, locale],
  )

  if (q.isError) {
    return (
      <Page>
        <PageHeader title={t('model.title')} description={t('model.subtitle')} />
        <Panel>
          <ErrorState error={q.error} onRetry={() => q.refetch()} />
        </Panel>
      </Page>
    )
  }

  if (m && !models.length) {
    return (
      <Page>
        <PageHeader title={t('model.title')} description={t('model.subtitle')} />
        <Panel>
          <EmptyState icon={<Gauge className="size-6" strokeWidth={1.5} />} title={t('model.empty')} hint={t('model.empty_hint')} />
        </Panel>
      </Page>
    )
  }

  return (
    <Page>
      <PageHeader
        title={t('model.title')}
        description={t('model.subtitle')}
        actions={
          hasValidation && (
            <ToggleGroup type="single" variant="outline" size="sm" value={section} onValueChange={(v) => v && setSection(v as typeof section)}>
              <ToggleGroupItem value="models">{t('model.on_test')}</ToggleGroupItem>
              <ToggleGroupItem value="validation">{t('model.on_validation')}</ToggleGroupItem>
            </ToggleGroup>
          )
        }
      />

      <Panel title={t('model.compare')} description={t('model.compare_desc')}>
        {q.isPending ? <TableSkeleton rows={3} cols={7} /> : <DataTable data={rows} columns={columns} pageSize={null} />}
      </Panel>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Panel title={t('model.chart')}>
          {q.isPending ? (
            <ChartSkeleton height={280} />
          ) : (
            <>
              <div className="h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} barGap={2} barCategoryGap="22%">
                    <CartesianGrid {...gridProps} />
                    <XAxis dataKey="metric" {...axisProps} interval={0} />
                    <YAxis {...axisProps} domain={[0, 1]} ticks={[0, 0.25, 0.5, 0.75, 1]} width={44} />
                    <Tooltip
                      cursor={{ fill: 'var(--muted)', opacity: 0.6 }}
                      content={({ active, payload, label }) =>
                        active && payload?.length ? (
                          <TipCard
                            title={String(label)}
                            rows={payload.map((p) => ({
                              label: modelName(String(p.dataKey)),
                              value: fmtNum(Number(p.value), 3, locale),
                              color: String(p.color),
                              shape: 'square' as const,
                            }))}
                          />
                        ) : null
                      }
                    />
                    {models.map((n, i) => (
                      <Bar isAnimationActive={false} key={n} dataKey={n} fill={`var(--chart-${i + 1})`} radius={[3, 3, 0, 0]} maxBarSize={22} />
                    ))}
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <Legend items={models.map((n, i) => ({ label: modelName(n), color: `var(--chart-${i + 1})` }))} />
            </>
          )}
        </Panel>

        <Panel
          title={t('model.importance')}
          description={typeof m?.importance_method === 'string' ? `${t('model.importance_desc')} (${m.importance_method})` : t('model.importance_desc')}
        >
          {q.isPending ? (
            <ChartSkeleton height={280} />
          ) : importance.length ? (
            <ul className="flex flex-col gap-1.5">
              {importance.map((r) => (
                <li key={r.feature} className="grid grid-cols-[minmax(0,14rem)_1fr_3.5rem] items-center gap-3 text-[0.8125rem]">
                  <span className="truncate" title={r.feature}>
                    {featureLabel(r.feature)}
                  </span>
                  <div className="h-3 rounded-r-[3px] bg-muted">
                    <div className="h-full rounded-r-[3px]" style={{ width: `${(r.value / importance[0].value) * 100}%`, background: 'var(--seq-1)' }} />
                  </div>
                  <span className="tabular text-right text-muted-foreground">{fmtNum(r.value, 3, locale)}</span>
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState title={t('model.importance_empty')} />
          )}
        </Panel>
      </div>

      {(parts.length > 0 || params.length > 0) && (
        <Panel title={t('model.split')} description={parts.length ? t('model.split_desc') : undefined}>
          {parts.length > 0 && <DataTable data={parts} columns={splitCols} pageSize={null} dense />}
          {params.length > 0 && (
            <dl className="grid grid-cols-1 gap-x-8 gap-y-3 border-t pt-4 sm:grid-cols-2 lg:grid-cols-3">
              {params.map(([k, v]) => (
                <Field key={k} label={tx(`param.${k}`, k)}>
                  {k === 'best_model' ? modelName(v) : v}
                </Field>
              ))}
            </dl>
          )}
        </Panel>
      )}
    </Page>
  )
}
