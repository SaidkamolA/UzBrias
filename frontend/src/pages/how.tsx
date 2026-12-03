import { useState } from 'react'
import { Link } from 'react-router'
import { Download, ListChecks } from 'lucide-react'
import { apiDownload } from '@/api/client'
import { useMethodology } from '@/api/hooks'
import type { Methodology, MetricRow, ModelCard } from '@/api/types'
import { ErrorState, ExtLink, HelpTip, LevelBadge, Loading, Page, PageHeader, Section } from '@/components/app/kit'
import { btnSecondary } from '@/lib/ui'
import { useI18n, type DictKey } from '@/i18n'
import { fmtDate, fmtDateTime, fmtDec, fmtInt, fmtPct } from '@/lib/format'
import { cn } from '@/lib/utils'

const STEPS = ['data', 'rules', 'ml', 'score', 'queue', 'decision'] as const
type Step = (typeof STEPS)[number]

/* ------------------------------------------------------------------ 1. схема конвейера */

function Pipeline({ m }: { m: Methodology }) {
  const { t, l } = useI18n()
  const [open, setOpen] = useState<Step>('rules')
  const model = m.models[0]
  const lv = m.scale.levels
  const vars: Record<Step, Record<string, string | number>> = {
    data: { lots: fmtInt(m.coverage.n_lots, t), bids: fmtInt(m.coverage.n_bids, t), firms: fmtInt(m.coverage.n_companies, t) },
    rules: { n: m.scale.checks.filter((c) => c.status !== 'off').length, during: m.scale.phases.during.n_checks, after: m.scale.phases.after.n_checks },
    ml: { name: model?.algorithm.name ?? t('common.no_data'), pts: m.scale.ml_points },
    score: {},
    queue: { levels: lv.map((x) => `${t(`level.${x.id}` as DictKey)} ≥ ${x.min}`).join(', ') },
    decision: {},
  }
  return (
    <div>
      <ol className="grid grid-cols-2 gap-2 @2xl:grid-cols-3 @5xl:grid-cols-6">
        {STEPS.map((s, i) => (
          <li key={s} className="relative">
            <button
              type="button"
              aria-expanded={open === s}
              aria-controls="pipeline-detail"
              onClick={() => setOpen(s)}
              className={cn(
                'flex h-full w-full flex-col items-start gap-1 border px-3 py-3 text-left',
                open === s ? 'border-primary bg-accent' : 'border-input bg-background hover:border-foreground/40',
              )}
            >
              <span className="num text-xs text-muted-foreground">{i + 1}</span>
              <span className="font-semibold">{t(`how.step.${s}` as DictKey, vars[s])}</span>
            </button>
          </li>
        ))}
      </ol>
      <div id="pipeline-detail" role="region" aria-live="polite" className="mt-3 border-l-4 border-primary bg-subtle px-5 py-4 text-[0.9375rem]">
        <p className="font-semibold">{t(`how.step.${open}` as DictKey, vars[open])}</p>
        <p className="mt-1 max-w-4xl">{t(`how.detail.${open}` as DictKey, vars[open])}</p>
        {open === 'score' && <p className="mt-1 max-w-4xl font-medium">{l(m.scale.formula)}</p>}
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------ 2. карточка модели */

const METRIC_KEYS: (keyof MetricRow)[] = ['roc_auc', 'pr_auc', 'precision_at_50', 'precision_at_100']

function MetricHead({ k }: { k: keyof MetricRow }) {
  const { t } = useI18n()
  return (
    <th className="r">
      <span className="inline-flex items-center gap-1">
        {t(`metric.${k}` as DictKey)}
        <HelpTip label={t(`metric.${k}` as DictKey)} source={t('help.src_metrics')}>{t(`metric.${k}_help` as DictKey)}</HelpTip>
      </span>
    </th>
  )
}

function ModelSection({ model }: { model: ModelCard }) {
  const { t, l } = useI18n()
  const gb = model.deployment_model ?? 'gradient_boosting'
  const methods = Object.keys(model.macro)
  const best = model.countries.map((c) => ({ c, p: c.methods[gb]?.precision_at_50 }))
  const params = Object.entries(model.algorithm.params)
    .filter(([, v]) => v !== null)
    .map(([k, v]) => `${k} = ${typeof v === 'number' ? fmtDec(v, t, Number.isInteger(v) ? 0 : 2) : v}`)
    .join(', ')
  const facts: [string, React.ReactNode][] = [
    [t('model.does'), l(model.task)],
    [t('model.algorithm'), <>{model.algorithm.name}; {params}. {t('model.features', { n: model.algorithm.features })} {t('model.explain', { m: model.algorithm.explain })}</>],
    [
      t('model.data'),
      <>
        {model.data.source ? <ExtLink href={model.data.source}>{t('model.data_source')}</ExtLink> : t('common.no_data')}
        {' — '}
        {t('model.data_rows', { n: fmtInt(model.data.n_rows, t), pos: fmtInt(model.data.positives, t) })}{' '}
        {t('model.data_countries', { list: model.countries.map((c) => l(c.name)).join(', ') })}{' '}
        {t('model.data_period', { p: model.data.period ?? t('common.no_data') })}
      </>,
    ],
    [t('model.validation'), t('model.validation_text')],
    [
      t('model.effect'),
      t('model.effect_text', {
        pts: model.effect.points,
        k: model.effect.min_joint_lots,
        n: fmtInt(model.effect.lots_with_signal, t),
        total: fmtInt(model.effect.n_lots, t),
      }),
    ],
    [t('model.limits'), t('model.limits_text')],
  ]
  return (
    <article className="border">
      <header className="border-b bg-subtle px-5 py-3">
        <h3 className="text-lg font-semibold">{l(model.name)}</h3>
      </header>
      <dl className="grid gap-x-6 gap-y-3 px-5 py-4 text-[0.9375rem] @2xl:grid-cols-[12rem_minmax(0,1fr)]">
        {facts.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="font-semibold">{k}</dt>
            <dd className="max-w-4xl">{v}</dd>
          </div>
        ))}
      </dl>

      <div className="border-t px-5 py-4">
        <h4 className="font-semibold">{t('model.metrics_title')}</h4>
        <p className="mt-1 max-w-4xl text-sm text-muted-foreground">{t('model.metrics_lead')}</p>
        <ul className="mt-3 flex flex-col gap-1 text-[0.9375rem]">
          {best.map(({ c, p }) => (
            <li key={c.country}>
              {p === null || p === undefined
                ? t('model.p50_none', { country: l(c.name) })
                : t('model.p50_plain', { n: Math.round(p * 50), country: l(c.name) })}
            </li>
          ))}
        </ul>
        <div className="mt-4 overflow-x-auto rounded-xl border bg-paper shadow-sm">
          <table className="data-table min-w-[760px]">
            <caption className="sr-only">{t('model.metrics_title')}</caption>
            <thead>
              <tr>
                <th>{t('model.test_country')}</th>
                <th>{t('model.method')}</th>
                {METRIC_KEYS.map((k) => <MetricHead key={k} k={k} />)}
              </tr>
            </thead>
            <tbody>
              {model.countries.flatMap((c) =>
                methods.map((meth, i) => {
                  const row = c.methods[meth]
                  return (
                    <tr key={`${c.country}-${meth}`} className={cn(meth === gb && 'font-semibold')}>
                      <td>{i === 0 ? <>{l(c.name)}<span className="num block text-[0.8125rem] font-normal text-muted-foreground">{t('model.test_rows', { n: fmtInt(c.n_rows, t), share: fmtPct(c.prevalence, t) })}</span></> : ''}</td>
                      <td>{l(model.methods[meth]) || meth}</td>
                      {METRIC_KEYS.map((k) => <td key={k} className="r num">{fmtDec(row?.[k], t)}</td>)}
                    </tr>
                  )
                }),
              )}
              {methods.map((meth, i) => (
                <tr key={`macro-${meth}`} className={cn('bg-subtle', meth === gb && 'font-semibold')}>
                  <td>{i === 0 ? t('model.macro') : ''}</td>
                  <td>{l(model.methods[meth]) || meth}</td>
                  {METRIC_KEYS.map((k) => <td key={k} className="r num">{fmtDec(model.macro[meth]?.[k], t)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-2 text-[0.8125rem] text-muted-foreground">{t('model.metrics_note')}</p>
      </div>
    </article>
  )
}

/* ------------------------------------------------------------------ 3. ограничения */

function Limits({ m }: { m: Methodology }) {
  const { t, l } = useI18n()
  const lim = m.limitations
  const countries = m.models[0]?.countries.filter((c) => lim.training_countries.includes(c.country)).map((c) => l(c.name)) ?? []
  const shift = lim.distribution_shift
  const items = [
    t('limits.labels'),
    t('limits.training', { list: countries.join(', ') || t('common.no_data') }),
    shift
      ? t('limits.shift', {
          list: Object.entries(shift)
            .map(([k, v]) => `${l(m.models[0]?.countries.find((c) => c.country === k)?.name) || k}: KS ${fmtDec(v.median_ks, t)}`)
            .join('; '),
        })
      : t('limits.shift_none'),
    t('limits.ties', { n: fmtInt(lim.lots_with_ml, t), total: fmtInt(lim.n_lots, t) }),
    t('limits.base'),
    t('limits.retrain'),
  ]
  return (
    <ul className="flex max-w-4xl flex-col gap-2 text-[0.9375rem]">
      {items.map((x) => (
        <li key={x} className="border-l-2 border-lvl-medium pl-3">{x}</li>
      ))}
    </ul>
  )
}

/* ------------------------------------------------------------------ 4. шкала */

function Scale({ m }: { m: Methodology }) {
  const { t, l } = useI18n()
  const synthetic = m.scale.dataset === 'synthetic'
  return (
    <>
      {m.scale.customized && <p className="mb-4 border-l-4 border-lvl-high bg-subtle px-4 py-3 text-[0.9375rem]">{t('scale.customized')}</p>}
      <div className="mb-4 grid gap-4 @2xl:grid-cols-2">
        <div className="border px-4 py-3">
          <p className="font-semibold">{t('scale.formula')}</p>
          <p className="mt-1 text-[0.9375rem]">{l(m.scale.formula)}</p>
        </div>
        <div className="border px-4 py-3">
          <p className="font-semibold">{t('scale.levels')}</p>
          <ul className="mt-1.5 flex flex-wrap gap-x-4 gap-y-1.5">
            {m.scale.levels.map((x) => (
              <li key={x.id} className="flex items-center gap-1.5 text-sm">
                <LevelBadge level={x.id} />
                <span className="num">{t('scale.from', { n: x.min })}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
      <div className="overflow-x-auto rounded-xl border bg-paper shadow-sm">
        <table className="data-table min-w-[960px]">
          <caption className="sr-only">{t('scale.title')}</caption>
          <thead>
            <tr>
              <th>ID</th>
              <th>{t('col.check')}</th>
              <th className="r">{t('scale.weight')}</th>
              <th>{t('col.phase')}</th>
              <th>{t('scale.source')}</th>
              <th>{t('col.status')}</th>
              <th className="r">
                <span className="inline-flex items-center gap-1">
                  {t('scale.rate')}
                  <HelpTip label={t('scale.rate')} source={t('help.src_checks')}>
                    {synthetic ? t('scale.rate_help_synth') : t('scale.rate_help')}
                  </HelpTip>
                </span>
              </th>
            </tr>
          </thead>
          <tbody>
            {m.scale.checks.map((c) => (
              <tr key={c.id} className={cn(c.status === 'off' && 'text-muted-foreground')}>
                <td className="ident font-semibold">{c.id}</td>
                <td>
                  {l(c.title)}
                  <div className="text-[0.8125rem] text-muted-foreground">{l(m.scale.groups[c.group])} · {c.law}</div>
                </td>
                <td className={cn('r num font-semibold', c.status === 'off' && 'line-through')}>{c.points}</td>
                <td className="whitespace-nowrap">{l(m.scale.phases[c.phase])}</td>
                <td className="text-[0.8125rem]">{l(c.source_name)}</td>
                <td className="whitespace-nowrap">
                  {c.status === 'off' ? <span className="font-semibold text-muted-foreground">{t('scale.off')}</span> : c.status === 'works' ? t('scale.works') : c.status === 'waits_for_data' ? <span className="text-muted-foreground">{t('scale.waits')}</span> : t('common.no_data')}
                </td>
                <td className="r num">
                  {fmtPct(c.rate, t)}
                  {c.computed ? <span className="block text-[0.75rem] text-muted-foreground">{t('scale.of_lots', { f: fmtInt(c.fired, t), n: fmtInt(c.computed, t) })}</span> : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-[0.8125rem] text-muted-foreground">
        {synthetic ? t('scale.rate_note_synth') : t('scale.rate_note_real')}
      </p>
    </>
  )
}

/* ------------------------------------------------------------------ страница */

export default function How() {
  const { t } = useI18n()
  const q = useMethodology()
  const m = q.data
  const [busy, setBusy] = useState(false)
  const download = async () => {
    setBusy(true)
    try {
      await apiDownload('/methodology/model-card.md', undefined, 'UzBrias_model_card.md')
    } finally {
      setBusy(false)
    }
  }
  return (
    <Page>
      <PageHeader
        icon={ListChecks}
        title={t('how.title')}
        lead={t('how.lead')}
        actions={
          <button type="button" className={btnSecondary} onClick={download} disabled={busy || !m}>
            <Download className="size-4" aria-hidden />
            {t('how.model_card')}
          </button>
        }
      />
      {q.isPending && <Loading rows={12} />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {m && (
        <>
          <p className="num mb-6 text-sm text-muted-foreground">
            {t('how.data_line', {
              lots: fmtInt(m.coverage.n_lots, t),
              bids: fmtInt(m.coverage.n_bids, t),
              firms: fmtInt(m.coverage.n_companies, t),
              from: fmtDate(m.coverage.period?.[0], t),
              to: fmtDate(m.coverage.period?.[1], t),
              date: fmtDateTime(m.coverage.generated_at, t),
            })}
          </p>
          <Section id="pipeline" title={t('how.pipeline')}>
            <Pipeline m={m} />
          </Section>
          <Section id="models" title={t('how.models')} className="mt-10">
            {m.models.length ? (
              <div className="flex flex-col gap-6">
                {m.models.map((x) => <ModelSection key={x.id} model={x} />)}
              </div>
            ) : (
              <p className="border-l-4 border-rule py-2 pl-4">{t('how.no_models')}</p>
            )}
          </Section>
          <Section id="limits" title={t('how.limits')} className="mt-10" card>
            <Limits m={m} />
          </Section>
          <Section
            id="scale"
            title={t('scale.title')}
            className="mt-10"
            aside={<Link to="/criteria" className="text-sm font-semibold text-primary underline">{t('scale.edit')}</Link>}
          >
            <Scale m={m} />
          </Section>
          <p className="mt-8 text-sm">
            <Link to="/help#glossary" className="text-primary underline">{t('how.glossary_link')}</Link>
          </p>
        </>
      )}
    </Page>
  )
}
