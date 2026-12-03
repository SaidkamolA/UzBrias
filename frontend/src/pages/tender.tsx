import { Fragment, useState } from 'react'
import { Link, useParams } from 'react-router'
import { useChat } from '@/components/chat/chat-context'
import { ChevronDown, Download, FileText, MessagesSquare, Printer, Sparkles } from 'lucide-react'
import { apiDownload } from '@/api/client'
import { useCheckDetail, useTender, useTenderExplain } from '@/api/hooks'
import type { ApiCheck, DetailCell, L2, MlSignal, TenderDetail, TenderExplain } from '@/api/types'
import {
  ErrorState,
  ExtLink,
  HelpTip,
  LevelBadge,
  Loading,
  Page,
  PageHeader,
  Section,
} from '@/components/app/kit'
import { btnPrimary, btnSecondary } from '@/lib/ui'
import { useI18n } from '@/i18n'
import { fmtDate, fmtDateTime, fmtDec, fmtInt, fmtPct, fmtScore, fmtUzs } from '@/lib/format'
import { asLevel, levelVar } from '@/lib/risk'
import { LotStory } from '@/components/app/plain'
import { cn } from '@/lib/utils'

const PHASE_KEY = { during: 'phase.during', after: 'phase.after' } as const

/* ------------------------------------------------------------------ балл */

function ScorePanel({ d }: { d: TenderDetail }) {
  const { t } = useI18n()
  const f = d.final
  const level = asLevel(f.level)
  return (
    <section aria-labelledby="score-h" className="sheet grid gap-6 p-5 @3xl:grid-cols-[auto_minmax(0,1fr)] @3xl:p-6">
      <div className="flex flex-col gap-3 @3xl:min-w-60 @3xl:border-r @3xl:border-rule @3xl:pr-8">
        <h2 id="score-h" className="eyebrow flex items-center gap-1">
          {t('lot.score')}
          <HelpTip label={t('lot.score')} source={t('help.src_formula')}>{t('lot.score_help')}</HelpTip>
        </h2>
        <p className="num leading-none">
          <span className="text-[4.5rem] font-semibold tracking-tight" style={{ color: levelVar[level] }}>
            {fmtScore(f.score, t)}
          </span>
          <span className="ident ml-1 text-base text-muted-foreground">/ 100</span>
        </p>
        {/* шкала 0–100 с отметкой балла */}
        <div className="relative h-2 border border-rule bg-background" aria-hidden>
          <div className="absolute inset-y-0 left-0" style={{ width: `${Math.max(0, Math.min(100, f.score ?? 0))}%`, background: levelVar[level], opacity: 0.85 }} />
          {[25, 50, 75].map((x) => <span key={x} className="absolute inset-y-0 w-px bg-rule" style={{ left: `${x}%` }} />)}
        </div>
        <div className="ident -mt-1.5 flex justify-between text-[0.625rem] text-muted-foreground" aria-hidden><span>0</span><span>50</span><span>100</span></div>
        <LevelBadge level={level} className="self-start text-sm" />
      </div>
      <div className="flex flex-col gap-3 text-[0.9375rem]">
        <h3 className="text-[1.125rem] font-semibold">{t('lot.composition')}</h3>
        <dl className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-6 gap-y-1.5">
          <dt>
            {t('lot.rules_part', { d: fmtScore(d.score_during, t), a: fmtScore(d.score_after, t) })}
          </dt>
          <dd className="num text-right font-semibold">{fmtScore(f.rules_points ?? f.rules_score, t)}</dd>
          <dt className="flex items-center gap-1">
            {t('lot.ml_part', { max: f.ml_max })}
            <HelpTip label={t('lot.ml_part_short')} source={t('help.src_ml')}>{t('lot.ml_part_help')}</HelpTip>
          </dt>
          <dd className="num text-right font-semibold">{f.ml_points === null ? t('lot.ml_none') : fmtDec(f.ml_points, t, 1)}</dd>
          <dt className="border-t border-foreground pt-1.5 font-semibold">{t('lot.total')}</dt>
          <dd className="num border-t border-foreground pt-1.5 text-right font-semibold">{fmtScore(f.score, t)}</dd>
        </dl>
        <p className="text-sm text-muted-foreground">
          {t('lot.coverage', { n: d.coverage.computed, m: d.coverage.total })}
          {d.coverage.missing.length > 0 && <> — <a href="#missing" className="underline">{t('lot.coverage_missing', { n: d.coverage.missing.length })}</a></>}
        </p>
      </div>
    </section>
  )
}

/* ------------------------------------------------------------------ проверки */

/** Полные данные одной проверки: факты, таблицы исходных записей, выделено то, что дало срабатывание. */
function CheckDetailPanel({ tid, cid }: { tid: string; cid: string }) {
  const { t, lang, dt } = useI18n()
  const q = useCheckDetail(tid, cid, true)
  if (q.isPending) return <Loading rows={3} />
  if (q.isError || !q.data) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const d = q.data
  const fired = d.status === 'fired'
  const pick = (v: L2 | string) => (typeof v === 'string' ? dt(v) : lang === 'uz' ? dt(v.uz) : v.ru)
  const cell = (c: DetailCell) => {
    if (typeof c === 'string' || !('v' in c)) return pick(c)
    const body = c.link ? <Link to={c.link} className="ident underline">{pick(c.v)}</Link> : pick(c.v)
    return c.hl && fired ? <mark className="rounded bg-mark px-1 font-semibold text-foreground">{body}</mark> : body
  }
  const anyHl = fired && (d.facts.some((f) => f.hl) || d.tables.some((tb) => tb.rows.some((r) => r.some((c) => typeof c === 'object' && 'hl' in c && c.hl))))
  return (
    <div className="flex flex-col gap-4 py-1">
      {d.facts.length > 0 && (
        <dl className="grid grid-cols-[repeat(auto-fill,minmax(12rem,1fr))] gap-2">
          {d.facts.map((f, i) => (
            <div key={i} className={cn('rounded-lg border px-3 py-2', f.hl && fired ? 'border-amber-300 bg-amber-50' : 'bg-subtle')}>
              <dt className="text-[0.75rem] text-muted-foreground">{pick(f.k)}</dt>
              <dd className="num font-semibold">{pick(f.v)}</dd>
            </div>
          ))}
        </dl>
      )}
      {d.tables.map((tb, i) => (
        <div key={i} className="flex flex-col gap-1.5">
          <p className="flex items-baseline gap-2 text-sm font-semibold">
            {pick(tb.title)}
            <span className="text-xs font-normal text-muted-foreground">{t('lot.check_rows', { n: tb.rows.length })}</span>
          </p>
          {tb.rows.length === 0 ? (
            <p className="text-sm text-muted-foreground">{t('lot.check_empty')}</p>
          ) : (
            <div className="overflow-x-auto rounded-lg border bg-paper">
              <table className="w-full text-[0.8125rem]">
                <thead>
                  <tr className="bg-subtle text-left text-[0.6875rem] tracking-wide text-muted-foreground uppercase">
                    {tb.cols.map((c, j) => <th key={j} className="px-2.5 py-1.5 font-semibold">{pick(c)}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {tb.rows.map((r, j) => (
                    <tr key={j} className="border-t border-rule align-top">
                      {r.map((c, k) => <td key={k} className="px-2.5 py-1.5">{cell(c)}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ))}
      {d.text && (
        <details className="rounded-lg border bg-paper px-3 py-2 text-sm">
          <summary className="cursor-pointer font-semibold">{pick(d.text.title)}</summary>
          <p className="mt-2 whitespace-pre-line text-muted-foreground">{d.text.body}</p>
        </details>
      )}
      <div className="flex flex-col gap-0.5 text-xs text-muted-foreground">
        {anyHl && <p><mark className="rounded bg-mark px-1">■</mark> {t('lot.check_hl')}</p>}
        {d.note && <p>{pick(d.note)}</p>}
        {d.source && <p>{t('lot.check_source')}: {pick(d.source)}</p>}
      </div>
    </div>
  )
}

function FiredChecks({ checks, url, tid }: { checks: ApiCheck[]; url?: string | null; tid: string }) {
  const { t, lang, dt } = useI18n()
  const chat = useChat()
  const [open, setOpen] = useState<Record<string, boolean>>({})
  const fired = checks.filter((c) => c.status === 'fired').sort((a, b) => b.points - a.points)
  if (!fired.length) return <p className="border-l-4 border-rule py-2 pl-4 text-[0.9375rem]">{t('lot.no_fired')}</p>
  return (
    <div className="overflow-x-auto rounded-xl border bg-paper shadow-sm">
      <table className="data-table min-w-[820px]">
        <caption className="sr-only">{t('lot.fired_title')}</caption>
        <thead>
          <tr>
            <th>ID</th>
            <th>{t('col.check')}</th>
            <th className="r">{t('col.points')}</th>
            <th>{t('col.phase')}</th>
            <th>{t('col.reason')}</th>
            <th>{t('col.law')}</th>
          </tr>
        </thead>
        <tbody>
          {fired.map((c) => {
            const isOpen = !!open[c.id]
            return (
              <Fragment key={c.id}>
                <tr className={cn(isOpen && 'bg-subtle')}>
                  <td className="ident font-semibold">{c.id}</td>
                  <td className="max-w-[220px]">{lang === 'uz' ? dt(c.title_uz) : c.title_ru}</td>
                  <td className="r num font-semibold whitespace-nowrap">
                    {c.points} <span className="font-normal text-muted-foreground">/ {c.max}</span>
                  </td>
                  <td className="whitespace-nowrap">{t(PHASE_KEY[c.phase])}</td>
                  <td className="max-w-[360px]">
                    <span lang="uz-Latn">{dt(c.reason)}</span>
                    <div className="no-print mt-1.5 flex flex-wrap items-center gap-1.5">
                      <button
                        type="button"
                        aria-expanded={isOpen}
                        aria-controls={`chk-${c.id}`}
                        onClick={() => setOpen((o) => ({ ...o, [c.id]: !o[c.id] }))}
                        className={cn(
                          'inline-flex h-7 items-center gap-1 rounded-lg border px-2.5 text-xs font-semibold transition-colors',
                          isOpen ? 'border-primary/40 bg-accent text-accent-foreground' : 'bg-paper hover:border-primary/40 hover:text-primary',
                        )}
                      >
                        <ChevronDown className={cn('size-3.5 transition-transform', isOpen && 'rotate-180')} aria-hidden />
                        {isOpen ? t('lot.check_less') : t('lot.check_more')}
                      </button>
                      <button
                        type="button"
                        onClick={() => chat.ask(t('lot.check_ask_q', { id: tid, check: c.id }), { kind: 'lot', id: tid })}
                        className="inline-flex h-7 items-center gap-1 rounded-lg bg-gradient-to-r from-[#0a3fd0] to-[#1a8cff] px-2.5 text-xs font-semibold text-white shadow-sm hover:brightness-110"
                      >
                        <Sparkles className="size-3.5" aria-hidden />
                        {t('lot.check_ask')}
                      </button>
                      {url && <span className="text-[0.8125rem]"><ExtLink href={url}>{t('lot.protocol')}</ExtLink></span>}
                    </div>
                  </td>
                  <td className="max-w-[180px] text-[0.8125rem]">{c.law}</td>
                </tr>
                {isOpen && (
                  <tr id={`chk-${c.id}`} className="detail-row bg-subtle hover:!bg-subtle">
                    <td colSpan={6} className="!px-4 !pb-4">
                      <CheckDetailPanel tid={tid} cid={c.id} />
                    </td>
                  </tr>
                )}
              </Fragment>
            )
          })}
        </tbody>
      </table>
      {lang === 'ru' && <p className="border-t px-3 py-2 text-[0.8125rem] text-muted-foreground">{t('lot.reason_lang')}</p>}
    </div>
  )
}

function AllChecks({ checks }: { checks: ApiCheck[] }) {
  const { t, lang, dt } = useI18n()
  const status = { fired: t('check.fired'), clear: t('check.clear'), na: t('check.na') }
  return (
    <details className="overflow-hidden rounded-xl border bg-paper shadow-sm">
      <summary className="cursor-pointer px-4 py-3 font-medium">{t('lot.all_checks', { n: checks.length })}</summary>
      <div className="overflow-x-auto border-t">
        <table className="data-table min-w-[640px]">
          <thead>
            <tr>
              <th>ID</th>
              <th>{t('col.check')}</th>
              <th>{t('col.phase')}</th>
              <th>{t('col.status')}</th>
              <th className="r">{t('col.points')}</th>
            </tr>
          </thead>
          <tbody>
            {checks.map((c) => (
              <tr key={c.id}>
                <td className="ident font-semibold">{c.id}</td>
                <td>{lang === 'uz' ? dt(c.title_uz) : c.title_ru}</td>
                <td>{t(PHASE_KEY[c.phase])}</td>
                <td className={c.status === 'fired' ? 'font-semibold' : c.status === 'na' ? 'text-muted-foreground' : ''}>{status[c.status]}</td>
                <td className="r num">{c.status === 'na' ? '—' : `${c.points} / ${c.max}`}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}

/* ------------------------------------------------------------------ ML и SHAP */

function MlBlock({ ml, d }: { ml: MlSignal | null; d: TenderDetail }) {
  const { t } = useI18n()
  if (!ml)
    return (
      <p className="border-l-4 border-rule py-2 pl-4 text-[0.9375rem]">
        {t('lot.ml_absent', { n: d.final.ml_min_lots })}
      </p>
    )
  return (
    <div>
      <dl className="sheet grid gap-x-6 gap-y-3 p-5 text-[0.9375rem] @lg:grid-cols-2 @4xl:grid-cols-4">
        <div>
          <dt className="eyebrow flex items-center gap-1">
            {t('lot.ml_score')}
            <HelpTip label={t('lot.ml_score')} source={t('help.src_ml')}>{t('lot.ml_score_help')}</HelpTip>
          </dt>
          <dd className="num text-[2rem] leading-tight font-semibold">{fmtDec(ml.score, t)}</dd>
        </div>
        <div>
          <dt className="eyebrow">{t('lot.ml_effect')}</dt>
          <dd className="num font-semibold">+{fmtDec(d.final.ml_points, t, 1)} {t('lot.points_of', { max: d.final.ml_max })}</dd>
        </div>
        <div>
          <dt className="eyebrow">{t('lot.ml_trio')}</dt>
          <dd>
            <ul className="mt-0.5">
              {ml.members.map((m, i) => (
                <li key={m}>
                  <Link to={`/companies/${m}`} className="text-primary underline">{ml.member_names[i] ?? m}</Link>
                </li>
              ))}
            </ul>
          </dd>
        </div>
        <div>
          <dt className="eyebrow">{t('lot.ml_lots')}</dt>
          <dd className="num font-semibold">{fmtInt(ml.n_lots, t)}</dd>
        </div>
      </dl>
      <MlCriteria ml={ml} />
    </div>
  )
}

/** Критерии модели ставок: значение, типичные значения у картелей и честных торгов, баллы и «почему». */
function MlCriteria({ ml }: { ml: MlSignal }) {
  const { t, l } = useI18n()
  const c = ml.criteria
  const pts = (v: number) => `${v >= 0 ? '+' : '−'}${fmtDec(Math.abs(v), t)}`
  return (
    <div className="mt-4 overflow-x-auto rounded-xl border bg-paper shadow-sm">
      <table className="data-table min-w-[980px]">
        <caption className="px-3 py-2 text-left">
          <span className="inline-flex items-center gap-1 font-semibold">
            {t('lot.ml_criteria_title')}
            <HelpTip label={t('lot.ml_criteria_title')} source={t('help.src_shap')}>{t('lot.shap_help')}</HelpTip>
          </span>
          <span className="block text-[0.8125rem] font-normal text-muted-foreground">{t('lot.ml_criteria_lead')}</span>
        </caption>
        <thead>
          <tr>
            <th>{t('col.ml_criterion')}</th>
            <th className="r">{t('col.ml_value')}</th>
            <th className="r">{t('col.ml_cartel')}</th>
            <th className="r">{t('col.ml_honest')}</th>
            <th className="r">{t('col.points')}</th>
            <th>{t('col.why')}</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td className="text-muted-foreground">{t('lot.ml_base')}</td>
            <td /><td /><td />
            <td className="r num">{fmtDec(c.base_points, t)}</td>
            <td className="text-[0.8125rem] text-muted-foreground">{t('lot.ml_base_why')}</td>
          </tr>
          {c.criteria.map((r) => (
            <tr key={r.feature}>
              <td className="max-w-[220px]">{l(r.name)}</td>
              <td className="r num">{fmtDec(r.value, t)}</td>
              <td className="r num">{fmtDec(r.cartel_median, t)}</td>
              <td className="r num">{fmtDec(r.competitive_median, t)}</td>
              <td className="r num font-semibold" style={{ color: r.points >= 0 ? 'var(--lvl-high)' : 'var(--primary)' }}>{pts(r.points)}</td>
              <td className="max-w-[380px] text-[0.8125rem]">{l(r.why)}</td>
            </tr>
          ))}
          <tr>
            <td className="text-muted-foreground">{t('lot.ml_other', { n: c.n_other_features })}</td>
            <td /><td /><td />
            <td className="r num">{pts(c.other_points)}</td>
            <td />
          </tr>
          <tr className="bg-subtle font-semibold">
            <td>{t('lot.total')}</td>
            <td /><td /><td />
            <td className="r num">{fmtDec(c.points, t)}</td>
            <td className="text-[0.8125rem] font-normal text-muted-foreground">{t('lot.ml_total_note', { max: c.points_max })}</td>
          </tr>
        </tbody>
      </table>
    </div>
  )
}

/* ------------------------------------------------------------------ объяснение и заключение */

function Explain({ e }: { e: TenderExplain }) {
  const { lang } = useI18n()
  const x = e[lang]
  return (
    <div className="sheet flex flex-col gap-4 border-l-2 border-l-primary px-5 py-4 text-[0.9375rem]">
      <div>
        <h3 className="text-[1.0625rem] font-semibold">{x.headings[0]}</h3>
        <p className="mt-1">{x.short}</p>
      </div>
      <div>
        <h3 className="text-[1.0625rem] font-semibold">{x.headings[1]}</h3>
        <ul className="mt-1 list-disc pl-5">
          {x.why.map((w) => (
            <li key={w.id}>
              <span className="num font-semibold">{w.id}</span> · {w.title} — {w.points}/{w.max}. {w.reason} <span className="text-muted-foreground">({w.law})</span>
            </li>
          ))}
          {x.ml && <li>{x.ml}</li>}
        </ul>
      </div>
      <div>
        <h3 className="text-[1.0625rem] font-semibold">{x.headings[2]}</h3>
        <ul className="mt-1 list-disc pl-5">{x.check.map((c) => <li key={c} className="break-words">{c}</li>)}</ul>
      </div>
      <div>
        <h3 className="text-[1.0625rem] font-semibold">{x.headings[3]}</h3>
        <ul className="mt-1 list-disc pl-5 text-muted-foreground">{x.limits.map((c) => <li key={c}>{c}</li>)}</ul>
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------ страница */

export default function TenderPage() {
  const { id } = useParams()
  const { t, dt, l, lang } = useI18n()
  const chat = useChat()
  const q = useTender(id)
  const [explainOn, setExplainOn] = useState(false)
  const ex = useTenderExplain(id, explainOn)
  const d = q.data
  const url = d?.protocol_url || d?.source_url || null

  const printConclusion = async () => {
    setExplainOn(true)
    if (!ex.data) await ex.refetch()
    // даём React дорисовать объяснение перед печатью
    setTimeout(() => window.print(), 150)
  }

  const [reportBusy, setReportBusy] = useState(false)
  const downloadReport = async () => {
    if (!id) return
    setReportBusy(true)
    try {
      const name = `UzBrias_${lang === 'uz' ? 'malumotnoma' : 'spravka'}_${d?.tender.lot_number || id}.html`
      await apiDownload(`/tenders/${encodeURIComponent(id)}/report.html`, { lang }, name)
    } finally {
      setReportBusy(false)
    }
  }

  if (q.isPending) return <Page><Loading rows={12} /></Page>
  if (q.isError || !d) return <Page><ErrorState error={q.error} onRetry={() => q.refetch()} /></Page>
  const tr = d.tender

  return (
    <Page>
      <PageHeader
        icon={FileText}
        crumbs={[{ to: '/tenders', label: t('nav.queue') }]}
        title={
          <>
            <span>{t('lot.title', { id: '' }).trim()} <span className="ident">{tr.lot_number || tr.tender_id}</span></span>
            <span className="mt-2 block font-sans text-lg font-normal tracking-normal text-white/75">{dt(d.title)}</span>
          </>
        }
        actions={
          <>
            <button
              type="button"
              className={btnPrimary}
              onClick={() => chat.ask(t('lot.explain_chat', { id: tr.tender_id }), { kind: 'lot', id: tr.tender_id })}
            >
              <MessagesSquare className="size-4" aria-hidden />
              {t('lot.explain')}
            </button>
            <button type="button" className={btnSecondary} onClick={() => setExplainOn((v) => !v)} aria-expanded={explainOn} aria-controls="explain">
              <FileText className="size-4" aria-hidden />
              {t('lot.explain_template')}
            </button>
            <button type="button" className={btnSecondary} onClick={downloadReport} disabled={reportBusy}>
              <Download className="size-4" aria-hidden />
              {reportBusy ? t('state.loading') : t('lot.report')}
            </button>
            <button type="button" className={btnSecondary} onClick={printConclusion}>
              <Printer className="size-4" aria-hidden />
              {t('lot.print')}
            </button>
          </>
        }
      />
      <div className="print-only mb-4 text-sm">
        <p className="font-semibold">{t('lot.conclusion_head')}</p>
        <p>{t('banner.disclaimer')}</p>
      </div>

      <LotStory d={d} />

      <dl className="mb-8 grid gap-x-10 gap-y-2 text-[0.9375rem] @3xl:grid-cols-2">
        {[
          [t('col.customer'), <Fragment key="v">{d.customer_name || t('common.no_data')}{tr.customer_stir && <span className="num block text-sm text-muted-foreground">{t('common.inn')} {tr.customer_stir}</span>}</Fragment>],
          [t('col.region'), dt(tr.region) || t('common.no_data')],
          [t('col.start_price'), <span key="v" className="num">{fmtUzs(d.starting_price_uzs, t)}</span>],
          [t('col.win_price'), <span key="v" className="num">{fmtUzs(tr.winning_price_uzs, t)}</span>],
          [t('col.category'), dt(tr.category) || t('common.no_data')],
          [t('col.published'), <span key="v" className="num">{fmtDate(tr.published_date, t)}</span>],
          [t('col.award_date'), <span key="v" className="num">{fmtDate(tr.award_date, t)}</span>],
          [t('col.source'), url ? <ExtLink href={url}>{t('lot.protocol')}</ExtLink> : t('common.no_data')],
        ].map(([k, v], i) => (
          <div key={i} className="leader">
            <dt className="shrink-0 text-muted-foreground">{k}</dt>
            <dd className="min-w-0 text-right">{v}</dd>
          </div>
        ))}
      </dl>

      <ScorePanel d={d} />

      {explainOn && (
        <section id="explain" className="mt-6" aria-live="polite">
          <h2 className="mb-3 text-[1.3125rem] font-semibold">{t('lot.explain_title')}</h2>
          {ex.isPending && <Loading rows={4} />}
          {ex.isError && <ErrorState error={ex.error} onRetry={() => ex.refetch()} />}
          {ex.data && <Explain e={ex.data} />}
        </section>
      )}

      <Section id="fired" title={t('lot.fired_title')} className="mt-8 scroll-mt-20">
        <FiredChecks checks={d.checks} url={url} tid={String(tr.tender_id)} />
      </Section>

      <Section
        title={t('lot.ml_title')}
        help={<HelpTip label={t('lot.ml_title')} source={t('help.src_ml')}>{t('lot.ml_help')}</HelpTip>}
        aside={<Link to="/how#models" className="no-print text-sm text-primary underline">{t('lot.ml_how')}</Link>}
      >
        <MlBlock ml={d.ml} d={d} />
      </Section>

      <Section title={t('lot.bids_title', { n: d.bids.length })}>
        {d.bids.length ? (
          <div className="overflow-x-auto rounded-xl border bg-paper shadow-sm">
            <table className="data-table min-w-[720px]">
              <thead>
                <tr>
                  <th>{t('col.bidder')}</th>
                  <th className="r">{t('col.bid')}</th>
                  <th className="r">{t('col.discount')}</th>
                  <th>{t('col.submitted')}</th>
                  <th>{t('col.result')}</th>
                </tr>
              </thead>
              <tbody>
                {d.bids.map((b) => (
                  <tr key={b.bidder_id}>
                    <td>
                      <Link to={`/companies/${b.bidder_id}`} className="text-primary underline-offset-2 hover:underline">{b.bidder_name || b.bidder_id}</Link>
                      <div className="num text-[0.8125rem] text-muted-foreground">{t('common.inn')} {b.bidder_id}</div>
                    </td>
                    <td className="r num whitespace-nowrap">{fmtUzs(b.bid_amount, t)}</td>
                    <td className="r num">{b.discount_from_start === null || b.discount_from_start === undefined ? t('common.no_data') : fmtPct(b.discount_from_start, t, 2)}</td>
                    <td className="num whitespace-nowrap">{fmtDateTime(b.submitted_at, t)}</td>
                    <td>
                      {b.is_winner ? <span className="font-semibold">{t('bid.winner')}</span> : b.is_disqualified ? t('bid.disqualified') : b.is_reserve ? t('bid.reserve') : t('bid.participant')}
                      {b.is_start_price && <span className="block text-[0.8125rem] text-muted-foreground">{t('bid.at_start')}</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-muted-foreground">{t('lot.no_bids')}</p>
        )}
      </Section>

      {d.coverage.missing.length > 0 && (
        <Section id="missing" title={t('lot.missing_title', { n: d.coverage.missing.length })}>
          <p className="mb-3 text-[0.9375rem] text-muted-foreground">{t('lot.missing_lead')}</p>
          <div className="overflow-x-auto rounded-xl border bg-paper shadow-sm">
            <table className="data-table min-w-[560px]">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>{t('col.check')}</th>
                  <th>{t('col.needs')}</th>
                </tr>
              </thead>
              <tbody>
                {d.coverage.missing.map((m) => (
                  <tr key={m.id}>
                    <td className="ident font-semibold">{m.id}</td>
                    <td>{l(m.title)}</td>
                    <td>{m.source_name ? l(m.source_name) : m.source || t('common.no_data')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>
      )}

      <Section title={t('lot.details')} className="no-print">
        <AllChecks checks={d.checks} />
        {d.group && (
          <p className="mt-4 text-[0.9375rem]">
            {t('lot.group', { n: d.group.members.length })}{' '}
            <Link to={`/groups?g=${d.group.group_id}`} className="text-primary underline">{d.group.group_id}</Link>
          </p>
        )}
      </Section>
    </Page>
  )
}
