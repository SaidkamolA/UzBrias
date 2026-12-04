/**
 * «Анализ файла (ИИ)»: инспектор загружает Word / Excel / CSV с заявками → POST /analyze/file →
 * балл 0–100 по каждому лоту: 18 проверок по закону + ML-сигнал модели ставок, с причинами.
 * База и очередь проверки не меняются; результат можно скачать в CSV.
 */
import { Fragment, useState } from 'react'
import { AlertTriangle, BrainCircuit, CheckCircle2, Download, FileSpreadsheet, FileText, Loader2, Sparkles, XCircle } from 'lucide-react'
import { apiUpload } from '@/api/client'
import { ApiError, type Level } from '@/api/types'
import { LevelBadge, Page, PageHeader, Section, Stat } from '@/components/app/kit'
import { PlainNote } from '@/components/app/plain'
import { btnPrimary, btnSecondary } from '@/lib/ui'
import { LEVELS, levelKey } from '@/lib/risk'
import { fmtInt } from '@/lib/format'
import { useI18n, type DictKey, type Lang } from '@/i18n'

type Reason = { id: string; title_ru: string; title_uz: string; points: number; max: number; reason: string | null; law: string }
type Item = {
  tender_id: string
  title?: string | null
  customer_name?: string | null
  n_bidders: number
  risk_score: number
  risk_level: Level
  rules_score: number
  ml_score: number | null
  ml_points: number | null
  ml_in_score: boolean
  ml_lots: number
  ml_members: string[]
  ml_top: { name: { ru: string; uz: string }; contribution: number }[]
  checks_computed: number
  checks_total: number
  reasons: Reason[]
}
type Warning = { code: 'no_lot' | 'no_stir' | 'skipped_rows' | 'few_bidders'; n?: number }
type Result = {
  file: { name: string; kind: string; tables: { name: string; rows: number; role: 'bids' | 'skipped'; columns: Record<string, string> }[] }
  warnings: Warning[]
  n_lots: number
  n_bids: number
  n_companies: number
  by_level: Record<Level, number>
  ml: { available: boolean; note: string | null; lots_with_signal: number; lots_in_score: number; min_lots_in_score: number; points: number }
  seconds: number
  items: Item[]
}

const ACCEPT = '.docx,.xlsx,.xlsm,.csv'
const KINDS = [
  { icon: FileText, label: 'Word', ext: '.docx' },
  { icon: FileSpreadsheet, label: 'Excel', ext: '.xlsx' },
  { icon: FileSpreadsheet, label: 'CSV', ext: '.csv' },
]

const fmtScore = (x: number) => (Math.round(x * 10) / 10).toString()

/** Результат в CSV (UTF-8 с BOM, разделитель «;» — открывается в Excel). */
function toCsv(r: Result, lang: Lang): string {
  const head = ['tender_id', 'risk_score', 'risk_level', 'rules_score', 'ml_score', 'ml_in_score', 'n_bidders', 'reasons']
  const esc = (v: unknown) => `"${String(v ?? '').replace(/"/g, '""')}"`
  const rows = r.items.map((i) => [
    i.tender_id, i.risk_score, i.risk_level, i.rules_score, i.ml_score ?? '', i.ml_in_score, i.n_bidders,
    i.reasons.map((x) => `${x.id} ${lang === 'uz' ? x.title_uz : x.title_ru} (${x.points}/${x.max})`).join('; '),
  ])
  return '﻿' + [head, ...rows].map((row) => row.map(esc).join(';')).join('\r\n')
}

function download(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/csv;charset=utf-8' }))
  const a = Object.assign(document.createElement('a'), { href: url, download: name })
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export default function Analyze() {
  const { t, lang, dt } = useI18n()
  const [file, setFile] = useState<File | null>(null)
  const [busy, setBusy] = useState(false)
  const [res, setRes] = useState<Result | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [open, setOpen] = useState<string | null>(null)

  const run = async () => {
    if (!file) return
    setBusy(true)
    setErr(null)
    setRes(null)
    try {
      const r = await apiUpload<Result>('/analyze/file', file)
      setRes(r)
      setOpen(r.items[0]?.tender_id ?? null)
    } catch (e) {
      setErr(e instanceof ApiError ? (e.status === 0 ? t('an.network') : e.message) : String(e))
    } finally {
      setBusy(false)
    }
  }

  const pick = (f: File | null) => {
    setFile(f)
    setRes(null)
    setErr(null)
  }

  return (
    <Page>
      <PageHeader icon={BrainCircuit} title={t('an.title')} lead={t('an.lead')} />
      <PlainNote>{t('an.plain')}</PlainNote>

      <Section title={t('an.upload')} card>
        <div className="flex flex-col gap-4">
          <label
            className="flex cursor-pointer flex-col items-start gap-2 rounded-xl border-2 border-dashed border-input bg-paper px-5 py-6 hover:border-primary"
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault()
              pick(e.dataTransfer.files?.[0] ?? null)
            }}
          >
            <div className="flex flex-wrap gap-2">
              {KINDS.map((k) => (
                <span key={k.label} className="inline-flex items-center gap-1 rounded-md border bg-muted/50 px-2 py-0.5 text-xs font-semibold">
                  <k.icon className="size-3.5 text-primary" aria-hidden />
                  {k.label} <span className="font-normal text-muted-foreground">{k.ext}</span>
                </span>
              ))}
            </div>
            <span className="font-semibold">{file ? file.name : t('an.pick')}</span>
            <span className="text-sm text-muted-foreground">
              {file ? `${(file.size / 2 ** 20).toFixed(2)} ${t('data.mb')}` : t('an.pick_hint')}
            </span>
            <input type="file" accept={ACCEPT} className="sr-only" onChange={(e) => pick(e.target.files?.[0] ?? null)} />
          </label>
          <p className="max-w-3xl text-sm text-muted-foreground">
            <span className="font-semibold text-foreground">{t('an.need')}: </span>
            {t('an.need_text')}
          </p>
          <div>
            <button type="button" className={btnPrimary} onClick={run} disabled={!file || busy}>
              {busy ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Sparkles className="size-4" aria-hidden />}
              {busy ? t('an.running') : t('an.run')}
            </button>
          </div>
          {err && (
            <p role="alert" className="flex items-start gap-2 text-sm font-medium text-destructive">
              <XCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
              {err}
            </p>
          )}
        </div>
      </Section>

      {res && (
        <>
          <Section
            title={t('an.summary')}
            aside={
              <button type="button" className={btnSecondary} onClick={() => download(`uzbrias_${res.file.name.replace(/\.\w+$/, '')}.csv`, toCsv(res, lang))}>
                <Download className="size-4" aria-hidden />
                {t('an.download')}
              </button>
            }
          >
            <div aria-live="polite" className="grid grid-cols-2 gap-3 md:grid-cols-4">
              <Stat label={t('an.lots')} value={fmtInt(res.n_lots, t)} sub={`${res.file.kind} · ${res.seconds} ${t('data.sec')}`} />
              <Stat label={t('an.bids')} value={fmtInt(res.n_bids, t)} sub={t('an.companies', { n: fmtInt(res.n_companies, t) })} />
              <Stat
                label={t('an.in_queue')}
                value={fmtInt(res.by_level.urgent + res.by_level.high + res.by_level.medium, t)}
                sub={LEVELS.filter((l) => res.by_level[l]).map((l) => `${t(levelKey[l])} ${res.by_level[l]}`).join(' · ')}
              />
              <Stat
                label={t('an.ml')}
                value={res.ml.available ? fmtInt(res.ml.lots_with_signal, t) : '—'}
                sub={res.ml.available ? t('an.ml_sub', { k: res.ml.lots_in_score, m: res.ml.min_lots_in_score }) : t('an.ml_off')}
              />
            </div>

            <div className="mt-4 flex flex-col gap-2 text-sm">
              <p className="flex flex-wrap items-center gap-x-2 gap-y-1">
                <CheckCircle2 className="size-4 text-emerald-600" aria-hidden />
                <span className="font-semibold">{t('an.found')}:</span>
                {res.file.tables.map((tb) => (
                  <span key={tb.name} className={tb.role === 'bids' ? '' : 'text-muted-foreground'}>
                    {tb.name} ({tb.role === 'bids' ? t('an.table_bids', { n: fmtInt(tb.rows, t), c: Object.keys(tb.columns).length }) : t('an.table_skip')})
                  </span>
                ))}
              </p>
              {res.warnings.map((w, i) => (
                <p key={i} className="flex items-start gap-2">
                  <AlertTriangle className="mt-0.5 size-4 shrink-0 text-amber-600" aria-hidden />
                  {t(`an.w_${w.code}` as DictKey, { n: w.n ?? 0 })}
                </p>
              ))}
              <p className="text-muted-foreground">{t('an.note')}</p>
            </div>
          </Section>

          <Section title={t('an.results')}>
            <div className="sheet overflow-x-auto">
              <table className="w-full min-w-[720px] text-sm">
                <thead>
                  <tr className="border-b text-left text-muted-foreground">
                    <th className="px-4 py-2.5 font-semibold">{t('an.col_lot')}</th>
                    <th className="px-2 py-2.5 text-right font-semibold">{t('an.col_score')}</th>
                    <th className="px-2 py-2.5 font-semibold">{t('an.col_level')}</th>
                    <th className="px-2 py-2.5 text-right font-semibold">{t('an.col_rules')}</th>
                    <th className="px-2 py-2.5 text-right font-semibold">{t('an.col_ml')}</th>
                    <th className="px-2 py-2.5 text-right font-semibold">{t('an.col_bidders')}</th>
                    <th className="px-4 py-2.5 font-semibold">{t('an.col_reasons')}</th>
                  </tr>
                </thead>
                <tbody>
                  {res.items.map((i) => {
                    const isOpen = open === i.tender_id
                    return (
                      <Fragment key={i.tender_id}>
                        <tr
                          className="cursor-pointer border-b align-top hover:bg-muted/40"
                          onClick={() => setOpen(isOpen ? null : i.tender_id)}
                          aria-expanded={isOpen}
                        >
                          <td className="px-4 py-2.5">
                            <div className="font-mono font-semibold">{i.tender_id}</div>
                            {i.title && <div className="max-w-[260px] truncate text-xs text-muted-foreground">{dt(i.title)}</div>}
                          </td>
                          <td className="num px-2 py-2.5 text-right text-base font-bold">{fmtScore(i.risk_score)}</td>
                          <td className="px-2 py-2.5"><LevelBadge level={i.risk_level} /></td>
                          <td className="num px-2 py-2.5 text-right">{i.rules_score}</td>
                          <td className="num px-2 py-2.5 text-right">
                            {i.ml_score === null ? (
                              <span className="text-muted-foreground">—</span>
                            ) : (
                              <span title={i.ml_in_score ? t('an.ml_in', { p: i.ml_points ?? 0 }) : t('an.ml_weak')}>
                                {Math.round(i.ml_score * 100)}%{i.ml_in_score ? '' : '*'}
                              </span>
                            )}
                          </td>
                          <td className="num px-2 py-2.5 text-right">{i.n_bidders}</td>
                          <td className="px-4 py-2.5">
                            {i.reasons.length ? (
                              <div className="flex flex-wrap gap-1">
                                {i.reasons.map((x) => (
                                  <span key={x.id} className="rounded-md border px-1.5 py-0.5 font-mono text-xs font-semibold" title={lang === 'uz' ? x.title_uz : x.title_ru}>
                                    {x.id}
                                  </span>
                                ))}
                              </div>
                            ) : (
                              <span className="text-muted-foreground">{t('an.no_reasons')}</span>
                            )}
                          </td>
                        </tr>
                        {isOpen && (
                          <tr className="border-b bg-muted/25">
                            <td colSpan={7} className="px-4 py-3">
                              <Details item={i} />
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    )
                  })}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-xs text-muted-foreground">{t('an.legend', { m: res.ml.min_lots_in_score })}</p>
          </Section>
        </>
      )}
    </Page>
  )
}

function Details({ item: i }: { item: Item }) {
  const { t, lang, dt } = useI18n()
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <div>
        <p className="mb-1.5 font-semibold">
          {t('an.d_rules')} · <span className="font-normal text-muted-foreground">{t('an.checks', { a: i.checks_computed, b: i.checks_total })}</span>
        </p>
        {i.reasons.length ? (
          <ul className="flex flex-col gap-1.5">
            {i.reasons.map((x) => (
              <li key={x.id}>
                <span className="font-mono font-semibold">{x.id}</span> · {lang === 'uz' ? x.title_uz : x.title_ru}{' '}
                <span className="num font-semibold">+{x.points}</span>
                <span className="text-muted-foreground">/{x.max}</span>
                {x.reason && <div className="text-muted-foreground">{dt(x.reason)}</div>}
                {x.law && x.law !== '—' && <div className="text-xs text-muted-foreground">{t('an.law')}: {x.law}</div>}
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted-foreground">{t('an.no_reasons')}</p>
        )}
      </div>
      <div>
        <p className="mb-1.5 font-semibold">{t('an.d_ml')}</p>
        {i.ml_score === null ? (
          <p className="text-muted-foreground">{t('an.d_ml_none')}</p>
        ) : (
          <div className="flex flex-col gap-1.5">
            <p>
              {t('an.d_ml_prob')}: <span className="num font-bold">{Math.round(i.ml_score * 100)}%</span>{' '}
              {i.ml_in_score ? (
                <span className="text-emerald-700">({t('an.ml_in', { p: i.ml_points ?? 0 })})</span>
              ) : (
                <span className="text-amber-700">({t('an.ml_weak')})</span>
              )}
            </p>
            <p className="text-muted-foreground">
              {t('an.d_ml_trio', { n: i.ml_lots })}: {i.ml_members.join(', ')}
            </p>
            {i.ml_top.length > 0 && (
              <>
                <p className="mt-1 font-semibold">{t('an.d_ml_why')}</p>
                <ul className="list-disc pl-5">
                  {i.ml_top.map((s, k) => (
                    <li key={k}>
                      {lang === 'uz' ? s.name.uz : s.name.ru}{' '}
                      <span className={s.contribution > 0 ? 'text-destructive' : 'text-emerald-700'}>
                        {s.contribution > 0 ? t('an.up') : t('an.down')}
                      </span>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
