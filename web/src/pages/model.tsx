import { Fragment, useMemo, useState } from 'react'
import { BarChart3, Check, Globe2, Layers, Target } from 'lucide-react'
import { useMetrics } from '@/api/hooks'
import type { CountryRow, Metrics } from '@/api/types'
import { BigNumber, KpiCard } from '@/components/app/kpi'
import { Page, PageHeader, Panel } from '@/components/app/page'
import { Segmented } from '@/components/app/segmented'
import { ChartSkeleton, EmptyState, ErrorState } from '@/components/app/states'
import { Legend, WeightBar } from '@/components/app/viz'
import { useI18n } from '@/i18n'
import { fmtInt, fmtNum, fmtPct, num } from '@/lib/format'
import { DEFAULT_THRESHOLDS } from '@/lib/risk'
import { cn } from '@/lib/utils'
import { LOT_WEIGHTS } from './tender'

const METRIC_COLS = ['roc_auc', 'pr_auc', 'f1', 'precision_at_50', 'precision_at_100'] as const

function byCountry(rows: CountryRow[] | undefined) {
  const m = new Map<string, CountryRow[]>()
  for (const r of rows ?? []) m.set(r.country, [...(m.get(r.country) ?? []), r])
  return [...m.entries()]
}

export default function Model() {
  const { t, tx, locale } = useI18n()
  const q = useMetrics()
  const m = q.data
  const deployed = m?.deployment_model ?? m?.best_model ?? 'gradient_boosting'
  const loco = useMemo(() => byCountry(m?.benchmark_by_country), [m])
  const gkf = useMemo(() => byCountry(m?.group_kfold_by_country), [m])
  const dep = m?.models?.[deployed]
  const nTest = loco.reduce((s, [, rows]) => s + (num(rows[0]?.n_test) ?? 0), 0)
  const method = (k: string | null | undefined) => (k ? tx(`method.${k}`, k) : '—')

  if (q.isError) {
    return (
      <Page>
        <PageHeader title={t('model.title')} tail={t('model.tail')} />
        <Panel>
          <ErrorState error={q.error} onRetry={() => q.refetch()} />
        </Panel>
      </Page>
    )
  }

  if (m && !m.benchmark_by_country?.length) {
    return (
      <Page>
        <PageHeader title={t('model.title')} tail={t('model.tail')} description={t('model.subtitle')} />
        <Panel>
          <EmptyState title={t('model.empty')} hint={t('model.empty_hint')} />
        </Panel>
      </Page>
    )
  }

  return (
    <Page>
      <PageHeader title={t('model.title')} tail={t('model.tail')} description={t('model.subtitle')} />

      <section className="grid grid-cols-2 gap-3 md:gap-5 xl:grid-cols-4">
        <KpiCard
          accent
          icon={Target}
          label={t('model.kpi_prauc')}
          value={dep ? fmtNum(dep.pr_auc, 2, locale) : '—'}
          tail="/1"
          badge={method(deployed)}
          foot={t('model.kpi_prauc_foot')}
          loading={!m}
        />
        <KpiCard icon={BarChart3} label={t('model.kpi_rocauc')} value={dep ? fmtNum(dep.roc_auc, 2, locale) : '—'} tail="/1" loading={!m} />
        <KpiCard
          icon={Globe2}
          label={t('model.kpi_countries')}
          value={fmtInt(loco.length || 3, locale)}
          foot={loco.map(([c]) => tx(`country.${c}`, c)).join(' · ')}
          loading={!m}
        />
        <KpiCard icon={Layers} label={t('model.kpi_coalitions')} value={fmtInt(nTest, locale)} foot={t('model.kpi_coalitions_foot')} loading={!m} />
      </section>

      <section className="grid grid-cols-1 gap-4 md:gap-5 xl:grid-cols-3">
        <Panel title={t('model.loco')} description={t('model.loco_desc')} className="xl:col-span-2">
          {m ? <CountryTable groups={loco} deployed={deployed} /> : <ChartSkeleton height={360} />}
        </Panel>
        <Panel title={t('model.chart')} description={t('model.chart_desc')}>
          {m ? <PrAucChart groups={loco} deployed={deployed} /> : <ChartSkeleton height={360} />}
        </Panel>
      </section>

      <Panel title={t('model.gkf')} description={m?.group_kfold_method ? `${t('model.gkf_desc')} ${m.group_kfold_method}` : t('model.gkf_desc')}>
        {m ? <CountryTable groups={gkf} deployed={deployed} /> : <ChartSkeleton height={300} />}
      </Panel>

      <section className="grid grid-cols-1 gap-4 md:gap-5 xl:grid-cols-2">
        <Panel
          title={t('model.uz_formula')}
          description={t('model.uz_formula_desc', {
            medium: fmtNum((m?.uzbekistan?.thresholds ?? DEFAULT_THRESHOLDS).medium, 2, locale),
            high: fmtNum((m?.uzbekistan?.thresholds ?? DEFAULT_THRESHOLDS).high, 2, locale),
          })}
        >
          <Weights weights={m?.uzbekistan?.weights ?? LOT_WEIGHTS} />
          <p className="mt-5 rounded-lg bg-tile p-4 text-[0.8125rem] leading-relaxed text-muted-foreground">{t('model.uz_group_formula')}</p>
        </Panel>
        <Panel title={t('model.why_ml')}>
          {m ? <WhyMl m={m} /> : <ChartSkeleton height={300} />}
        </Panel>
      </section>

      <section className="grid grid-cols-1 gap-6 rounded-xl bg-accent p-6 text-accent-foreground md:p-8 lg:grid-cols-[1.2fr_1fr]">
        <div className="flex flex-col gap-3">
          <h2 className="text-[1.5rem] leading-tight font-medium tracking-[-0.02em]">{t('model.need_cases')}</h2>
          <p className="max-w-[62ch] text-[0.9375rem] leading-relaxed text-foreground/80">{t('model.need_cases_body')}</p>
          {m?.uzbekistan?.note && <p className="text-[0.8125rem] text-foreground/60">{m.uzbekistan.note}</p>}
        </div>
        <ul className="flex flex-col gap-2.5 self-center">
          {(['model.need_1', 'model.need_2', 'model.need_3'] as const).map((k) => (
            <li key={k} className="flex items-center gap-3 rounded-lg bg-card px-4 py-3 text-[0.875rem] text-foreground">
              <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground">
                <Check className="size-3.5" />
              </span>
              {t(k)}
            </li>
          ))}
        </ul>
      </section>

      {m?.source && (
        <p className="px-1 text-xs text-muted-foreground">
          {t('model.source')}:{' '}
          <a href={m.source} target="_blank" rel="noreferrer" className="text-primary hover:underline">
            {m.source}
          </a>
        </p>
      )}
    </Page>
  )
}

function CountryTable({ groups, deployed }: { groups: [string, CountryRow[]][]; deployed: string }) {
  const { t, tx, locale } = useI18n()
  return (
    <div className="overflow-x-auto">
      <table className="tabular w-full min-w-[720px] border-separate border-spacing-0 text-sm">
        <thead>
          <tr className="text-xs text-muted-foreground">
            {[t('model.country'), t('model.method'), ...METRIC_COLS.map((c) => t(`metric.${c}`))].map((h, i) => (
              <th
                key={i}
                className={cn('h-10 bg-tile px-3 font-medium whitespace-nowrap first:rounded-l-xl first:pl-4 last:rounded-r-xl last:pr-4', i < 2 ? 'text-left' : 'text-right')}
              >
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {groups.map(([country, rows], gi) => {
            const evaluated = rows.filter((r) => r.method && r.status !== 'not_evaluated')
            const best = Object.fromEntries(
              METRIC_COLS.map((c) => [c, Math.max(...evaluated.map((r) => num(r[c]) ?? -1))]),
            ) as Record<(typeof METRIC_COLS)[number], number>
            const head = rows[0]
            return (
              <Fragment key={country}>
                {rows.map((r, i) => (
                  <tr key={`${country}-${r.method ?? i}`} className={cn(gi > 0 && i === 0 && '[&>td]:border-t')}>
                    {i === 0 && (
                      <td rowSpan={rows.length} className="py-3 pr-3 pl-4 align-top">
                        <div className="flex flex-col gap-0.5">
                          <span className="font-medium">{tx(`country.${country}`, head.country_ru ?? country)}</span>
                          <span className="text-xs whitespace-nowrap text-muted-foreground">
                            {t('model.n_test')} {fmtInt(head.n_test, locale)} · {t('model.positives')} {fmtInt(head.positives, locale)} ({fmtPct(head.prevalence, 0, locale)})
                          </span>
                        </div>
                      </td>
                    )}
                    {!r.method || r.status === 'not_evaluated' ? (
                      <td colSpan={1 + METRIC_COLS.length} className="px-3 py-3 text-[0.8125rem] text-muted-foreground">
                        {r.method ? `${tx(`method.${r.method}`, r.method)}: ` : ''}
                        {t('model.no_eval')}
                        {r.reason ? ` — ${r.reason}` : ''}
                      </td>
                    ) : (
                      <>
                        <td className="px-3 py-3 whitespace-nowrap">
                          {tx(`method.${r.method}`, r.method_ru ?? r.method)}
                          {r.method === deployed && (
                            <span className="ml-2 rounded-full bg-accent px-2 py-0.5 text-[0.6875rem] font-medium text-accent-foreground">{t('model.deployed')}</span>
                          )}
                        </td>
                        {METRIC_COLS.map((c) => {
                          const v = num(r[c])
                          const isBest = v !== null && v === best[c] && evaluated.length > 1
                          return (
                            <td key={c} className={cn('px-3 py-3 text-right last:pr-4', isBest ? 'font-semibold text-primary' : '')}>
                              {fmtNum(v, 2, locale)}
                            </td>
                          )
                        })}
                      </>
                    )}
                  </tr>
                ))}
              </Fragment>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

/** Сгруппированные столбцы PR-AUC: развёрнутая модель — синяя, остальные — серые; пунктир — доля картелей (уровень случайного угадывания). */
function PrAucChart({ groups, deployed }: { groups: [string, CountryRow[]][]; deployed: string }) {
  const { t, tx, locale } = useI18n()
  const methods = [...new Set(groups.flatMap(([, rows]) => rows.map((r) => r.method).filter(Boolean) as string[]))]
  methods.sort((a, b) => (a === deployed ? -1 : b === deployed ? 1 : a.localeCompare(b)))
  const H = 240
  const tone = (mth: string, i: number) => (mth === deployed ? 'bg-primary' : i === 1 ? 'bg-bar-strong' : 'bg-bar')
  return (
    <div className="flex flex-col gap-4">
      <div className="flex gap-3" style={{ height: H + 28 }}>
        <div className="relative w-7 shrink-0" style={{ height: H }} aria-hidden>
          {[0, 0.25, 0.5, 0.75, 1].map((v) => (
            <span key={v} className="tabular absolute right-0 -translate-y-1/2 text-[0.6875rem] text-faint" style={{ top: `${(1 - v) * 100}%` }}>
              {fmtNum(v, 2, locale)}
            </span>
          ))}
        </div>
        <div className="relative flex flex-1 gap-4">
          <div className="pointer-events-none absolute inset-x-0 top-0" style={{ height: H }} aria-hidden>
            {[0, 0.25, 0.5, 0.75, 1].map((v) => (
              <div key={v} className="absolute inset-x-0 border-t border-dashed border-border" style={{ top: `${(1 - v) * 100}%` }} />
            ))}
          </div>
          {groups.map(([country, rows]) => {
            const prev = num(rows[0]?.prevalence)
            return (
              <div key={country} className="relative flex flex-1 flex-col items-center">
                <div className="relative flex w-full items-end justify-center gap-1.5" style={{ height: H }}>
                  {methods.map((mth, i) => {
                    const r = rows.find((x) => x.method === mth)
                    const v = num(r?.pr_auc)
                    return (
                      <div
                        key={mth}
                        className={cn('w-full max-w-7 rounded-t-[8px] rounded-b-[3px]', tone(mth, i))}
                        style={{ height: v !== null ? Math.max(3, v * H) : 0 }}
                        title={`${tx(`country.${country}`, country)} · ${tx(`method.${mth}`, mth)}: ${fmtNum(v, 3, locale)}`}
                      />
                    )
                  })}
                  {prev !== null && (
                    <div className="absolute inset-x-0 border-t-2 border-dashed border-foreground/40" style={{ bottom: prev * H }} title={`${t('model.prevalence')}: ${fmtPct(prev, 1, locale)}`} />
                  )}
                </div>
                <span className="mt-2 text-[0.75rem] text-muted-foreground">{tx(`country.${country}`, country)}</span>
              </div>
            )
          })}
        </div>
      </div>
      <Legend
        items={[
          ...methods.map((mth, i) => ({
            label: tx(`method.${mth}`, mth),
            color: mth === deployed ? 'var(--primary)' : i === 1 ? 'var(--bar-strong)' : 'var(--bar)',
          })),
          { label: t('model.prevalence'), color: 'var(--muted-foreground)', shape: 'dash' as const },
        ]}
      />
    </div>
  )
}

function Weights({ weights }: { weights: Record<string, number> }) {
  const { tx, locale } = useI18n()
  const entries = Object.entries(weights).sort((a, b) => b[1] - a[1])
  const max = Math.max(...entries.map(([, w]) => w))
  return (
    <ul className="flex flex-col gap-3.5">
      {entries.map(([f, w]) => (
        <li key={f} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1.5 sm:grid-cols-[minmax(0,15rem)_1fr_auto]">
          <span className="text-[0.875rem]">{tx(`feat.${f}`, f)}</span>
          <WeightBar value={w} max={w} scaleMax={max} className="col-span-2 row-start-2 sm:col-span-1 sm:col-start-2 sm:row-start-1" />
          <span className="tabular text-right text-[0.875rem] font-semibold">{fmtNum(w, 2, locale)}</span>
        </li>
      ))}
    </ul>
  )
}

function WhyMl({ m }: { m: Metrics }) {
  const { t, tx, locale } = useI18n()
  const shift = m.distribution_shift ?? {}
  const countries = Object.keys(shift)
  const [country, setCountry] = useState(countries[0] ?? '')
  const rows = Object.entries(shift[country] ?? {}).slice(0, 6)
  const ksMedian = useMemo(() => {
    const all = Object.values(shift).flatMap((c) => Object.values(c).map((v) => num(v.ks)).filter((x): x is number => x !== null))
    all.sort((a, b) => a - b)
    return all.length ? all[Math.floor(all.length / 2)] : null
  }, [shift])
  return (
    <div className="flex flex-col gap-5">
      <p className="text-[0.875rem] leading-relaxed">{m.uzbekistan_ml_note}</p>
      {ksMedian !== null && (
        <div className="flex items-end gap-3">
          <BigNumber value={fmtNum(ksMedian, 3, locale)} tail=" KS" className="text-[2.5rem]" />
          <span className="mb-1 text-xs text-muted-foreground">{t('model.shift')}</span>
        </div>
      )}
      {countries.length > 0 && (
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs text-muted-foreground">{t('model.shift_desc')}</span>
            <Segmented
              label={t('model.country')}
              value={country}
              onChange={setCountry}
              options={countries.map((c) => ({ value: c, label: tx(`country.${c}`, c) }))}
            />
          </div>
          <div className="overflow-x-auto">
            <table className="tabular w-full min-w-[420px] border-separate border-spacing-0 text-[0.8125rem]">
              <thead>
                <tr className="text-xs text-muted-foreground">
                  {[t('model.feature'), t('model.ref_median', { country: tx(`country.${country}`, country) }), t('model.uz_median'), 'KS'].map((h, i) => (
                    <th key={i} className={cn('h-9 bg-tile px-3 font-medium first:rounded-l-xl first:pl-4 last:rounded-r-xl last:pr-4', i ? 'text-right' : 'text-left')}>
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map(([f, v]) => (
                  <tr key={f} className="[&:not(:last-child)>td]:border-b">
                    <td className="py-2.5 pr-3 pl-4 font-medium">{f}</td>
                    <td className="px-3 py-2.5 text-right">{fmtNum(v.reference_median, 3, locale)}</td>
                    <td className="px-3 py-2.5 text-right">{fmtNum(v.uz_median, 3, locale)}</td>
                    <td className="py-2.5 pr-4 pl-3 text-right font-semibold">{fmtNum(v.ks, 3, locale)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  )
}
