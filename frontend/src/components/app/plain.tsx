/**
 * Пояснения «простыми словами» для человека, который видит тендеры впервые:
 * блок «Как это работает» на обзоре, короткая подсказка в начале страницы и рассказ о ходе закупки в карточке лота.
 * Все тексты — из i18n, все числа — из API.
 */
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router'
import {
  AlertTriangle,
  ArrowDown,
  ArrowRight,
  CalendarCheck,
  Check,
  ChevronDown,
  FileSignature,
  Gavel,
  Lightbulb,
  Megaphone,
  ScanSearch,
  Send,
  Trophy,
  Users,
  type LucideIcon,
} from 'lucide-react'
import type { Level, TenderDetail } from '@/api/types'
import { useI18n, type DictKey } from '@/i18n'
import { fmtDate, fmtInt, fmtPct, fmtUzs, fmtUzsShort } from '@/lib/format'
import { LEVELS, levelKey, levelSoftVar, levelVar } from '@/lib/risk'
import { cn } from '@/lib/utils'

/** Смысл уровня одной фразой — для легенды и подсказки на метке уровня. */
export const LEVEL_PLAIN: Record<Level, DictKey> = {
  low: 'plain.level.low',
  medium: 'plain.level.medium',
  high: 'plain.level.high',
  urgent: 'plain.level.urgent',
}

/* ------------------------------------------------------------------ подсказка в начале страницы */

/** Светлая плашка «Простыми словами: …» под заголовком страницы. */
export function PlainNote({ children, className }: { children: ReactNode; className?: string }) {
  const { t } = useI18n()
  return (
    <aside className={cn('no-print mb-6 flex gap-3 rounded-xl border border-notice-border/30 bg-notice px-4 py-3 text-[0.9375rem] leading-relaxed', className)}>
      <Lightbulb className="mt-0.5 size-5 shrink-0 text-primary" aria-hidden />
      <p>
        <span className="font-semibold">{t('plain.title')}: </span>
        {children}
      </p>
    </aside>
  )
}

/* ------------------------------------------------------------------ обзор: как это работает */

const HIDE_KEY = 'uzbrias.basics.hidden'

const STEPS: { icon: LucideIcon; title: DictKey; body: DictKey }[] = [
  { icon: Megaphone, title: 'basics.s1.t', body: 'basics.s1.b' },
  { icon: Send, title: 'basics.s2.t', body: 'basics.s2.b' },
  { icon: Trophy, title: 'basics.s3.t', body: 'basics.s3.b' },
  { icon: ScanSearch, title: 'basics.s4.t', body: 'basics.s4.b' },
]

const SIGNS: DictKey[] = ['basics.ex1', 'basics.ex2', 'basics.ex3', 'basics.ex4']

/** «Как это работает — за 1 минуту»: путь тендера в четыре шага, что такое сговор и что значат цвета. Можно свернуть. */
export function TenderBasics() {
  const { t } = useI18n()
  const [hidden, setHidden] = useState(() => {
    try {
      return localStorage.getItem(HIDE_KEY) === '1'
    } catch {
      return false
    }
  })
  const toggle = () => {
    const v = !hidden
    setHidden(v)
    try {
      localStorage.setItem(HIDE_KEY, v ? '1' : '0')
    } catch {
      /* без хранилища блок просто снова откроется */
    }
  }

  return (
    <section className="sheet no-print mt-5 p-5 md:p-6" aria-labelledby="basics-h">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="basics-h" className="flex items-center gap-2 text-[1.1875rem] font-semibold">
          <Lightbulb className="size-5 text-primary" aria-hidden />
          {t('basics.title')}
        </h2>
        <button
          type="button"
          onClick={toggle}
          aria-expanded={!hidden}
          aria-controls="basics-body"
          className="inline-flex items-center gap-1 text-sm font-semibold text-primary hover:underline"
        >
          {hidden ? t('basics.show') : t('basics.hide')}
          <ChevronDown className={cn('size-4 transition-transform', !hidden && 'rotate-180')} aria-hidden />
        </button>
      </div>

      {!hidden && (
        <div id="basics-body">
          {/* путь тендера: четыре шага слева направо */}
          <ol className="mt-5 grid gap-3 @3xl:grid-cols-2 @6xl:grid-cols-4">
            {STEPS.map((s, i) => (
              <li
                key={s.title}
                className={cn(
                  'relative flex gap-3 rounded-xl border p-4',
                  i === STEPS.length - 1 ? 'border-primary/40 bg-accent' : 'bg-subtle',
                )}
              >
                <span
                  className={cn(
                    'flex size-10 shrink-0 items-center justify-center rounded-lg text-white',
                    i === STEPS.length - 1 ? 'bg-gradient-to-br from-[#0a3fd0] to-[#14b8ff]' : 'bg-[#0b2e78]',
                  )}
                  aria-hidden
                >
                  <s.icon className="size-5" />
                </span>
                <div className="min-w-0">
                  <p className="text-xs font-semibold text-muted-foreground">{t('basics.step', { n: i + 1 })}</p>
                  <p className="font-semibold leading-snug">{t(s.title)}</p>
                  <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{t(s.body)}</p>
                </div>
                {i < STEPS.length - 1 && (
                  <ArrowRight
                    className="absolute top-1/2 -right-3 z-10 hidden size-5 -translate-y-1/2 rounded-full bg-paper text-primary @6xl:block"
                    aria-hidden
                  />
                )}
              </li>
            ))}
          </ol>

          <div className="mt-4 grid gap-3 @4xl:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
            {/* что такое сговор и как его видно */}
            <div className="rounded-xl border p-4">
              <p className="flex items-center gap-2 font-semibold">
                <Users className="size-4 text-lvl-high" aria-hidden />
                {t('basics.collusion_t')}
              </p>
              <p className="mt-1 text-sm leading-relaxed">{t('basics.collusion_b')}</p>
              <p className="mt-3 text-sm font-semibold">{t('basics.examples_t')}</p>
              <ul className="mt-1.5 grid gap-1.5 text-sm @xl:grid-cols-2">
                {SIGNS.map((k) => (
                  <li key={k} className="flex gap-2">
                    <span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-lvl-high" aria-hidden />
                    {t(k)}
                  </li>
                ))}
              </ul>
            </div>

            {/* светофор уровней */}
            <div className="rounded-xl border p-4">
              <p className="font-semibold">{t('basics.levels_t')}</p>
              <ul className="mt-2 grid gap-1.5 text-sm">
                {[...LEVELS].reverse().map((l) => (
                  <li key={l} className="flex items-center gap-2.5">
                    <span
                      className="inline-flex min-w-[6.5rem] items-center gap-1.5 rounded-full border px-2 py-0.5 text-xs font-semibold"
                      style={{ color: levelVar[l], background: levelSoftVar[l], borderColor: `color-mix(in oklab, ${levelVar[l]} 45%, transparent)` }}
                    >
                      <span className="size-1.5 rounded-full" style={{ background: levelVar[l] }} aria-hidden />
                      {t(levelKey[l])}
                    </span>
                    <span>{t(LEVEL_PLAIN[l])}</span>
                  </li>
                ))}
              </ul>
              <p className="mt-3 border-t pt-2 text-xs leading-relaxed text-muted-foreground">{t('basics.note')}</p>
            </div>
          </div>

          <div className="mt-4 flex flex-wrap gap-3">
            <Link
              to="/tenders"
              className="inline-flex h-10 items-center gap-2 rounded-lg bg-primary px-4 text-sm font-semibold text-primary-foreground hover:bg-primary/90"
            >
              {t('basics.cta_queue')}
              <ArrowRight className="size-4" aria-hidden />
            </Link>
            <Link to="/how" className="inline-flex h-10 items-center rounded-lg border px-4 text-sm font-semibold hover:bg-subtle">
              {t('basics.cta_how')}
            </Link>
          </div>
        </div>
      )}
    </section>
  )
}

/* ------------------------------------------------------------------ карточка лота: как прошла закупка */

const str = (v: unknown) => (typeof v === 'string' && v ? v : null)
const num = (v: unknown) => (typeof v === 'number' && Number.isFinite(v) ? v : null)
const day = (s: string | null) => (s ? Date.parse(s.slice(0, 10)) : NaN)
/** Целых дней между двумя датами ISO; null, если какой-то даты нет. */
const daysBetween = (a: string | null, b: string | null) => {
  const v = Math.round((day(b) - day(a)) / 86_400_000)
  return Number.isFinite(v) && v >= 0 ? v : null
}

type Stage = {
  icon: LucideIcon
  label: string
  date: string | null
  lines: ReactNode[]
  /** факт, на который стоит обратить внимание (мало заявок, договор меняли) — жёлтым */
  flag?: string
}

/** Этапы закупки, как на порталах госзакупок: номер, дата, что произошло, дни между этапами; внизу — итог в цифрах. */
export function LotStory({ d }: { d: TenderDetail }) {
  const { t } = useI18n()
  const tr = d.tender
  const start = num(d.starting_price_uzs) ?? num(tr.starting_price_uzs)
  const win = num(tr.winning_price_uzs)
  const nBids = d.bids.length || num(tr.n_bidders) || 0
  const amend = num(tr.n_agreements) ?? 0
  const fired = d.checks.filter((c) => c.status === 'fired').length
  const saved = start !== null && win !== null && start > 0 && win <= start ? start - win : null
  const pub = str(tr.published_date)
  const dl = str(tr.bid_deadline)
  const award = str(tr.award_date)

  const stages: Stage[] = [
    {
      icon: Megaphone,
      label: t('lot.stage_published'),
      date: pub,
      lines: [t('lot.stage_published_d'), start !== null && t('lot.stage_start', { v: fmtUzsShort(start, t) })],
    },
    {
      icon: Gavel,
      label: t('lot.stage_deadline'),
      date: dl,
      lines: [t('lot.stage_deadline_d', { n: fmtInt(nBids, t) })],
      flag: nBids > 0 && nBids <= 2 ? t('lot.flag_few', { n: fmtInt(nBids, t) }) : undefined,
    },
    {
      icon: Trophy,
      label: t('lot.stage_award'),
      date: award,
      lines: [
        d.winner_name && <span className="font-medium text-foreground">{d.winner_name}</span>,
        win !== null && t('lot.stage_win', { v: fmtUzsShort(win, t) }),
      ],
    },
    {
      icon: FileSignature,
      label: t('lot.stage_contract'),
      date: null,
      lines: [award ? t('lot.stage_contract_d') : t('common.no_data')],
      flag: amend > 0 ? t('lot.flag_amend', { n: fmtInt(amend, t) }) : undefined,
    },
  ]
  // сколько дней прошло до следующего этапа (подпись на линии)
  const gaps = [daysBetween(pub, dl), daysBetween(dl, award), null]
  const doneCount = award ? 4 : dl ? 2 : pub ? 1 : 0

  return (
    <section aria-labelledby="story-h" className="sheet mb-6 p-5 md:p-6">
      <h2 id="story-h" className="flex items-center gap-2 text-[1.0625rem] font-semibold">
        <CalendarCheck className="size-5 text-primary" aria-hidden />
        {t('lot.story_title')}
      </h2>

      <ol className="mt-5 grid gap-0 @3xl:grid-cols-4 @3xl:gap-4">
        {stages.map((s, i) => {
          const done = i < doneCount
          const gap = gaps[i]
          const last = i === stages.length - 1
          return (
            <li key={s.label} className="relative flex gap-4 pb-6 @3xl:flex-col @3xl:gap-3 @3xl:pb-0">
              {/* линия к следующему этапу: вертикальная на узком экране, горизонтальная на широком */}
              {!last && (
                <>
                  <span
                    aria-hidden
                    className={cn('absolute top-12 bottom-1 left-[1.375rem] w-0.5 @3xl:hidden', done ? 'bg-primary' : 'bg-border')}
                  />
                  <span
                    aria-hidden
                    className={cn(
                      'absolute top-[1.3125rem] left-14 hidden h-0.5 w-[calc(100%-3.5rem+1rem)] @3xl:block',
                      done ? 'bg-gradient-to-r from-primary to-[#14b8ff]' : 'bg-border',
                    )}
                  />
                  {gap !== null && (
                    <span className="absolute top-2.5 left-[calc(50%+1.25rem)] z-10 hidden -translate-x-1/2 rounded-full border bg-paper px-2 py-0.5 text-[0.6875rem] font-semibold whitespace-nowrap text-muted-foreground shadow-sm @3xl:inline-block">
                      {t('lot.days', { n: gap })}
                    </span>
                  )}
                </>
              )}

              {/* кружок этапа: номер внутри, иконка-отметка снизу */}
              <span className="relative z-10 size-11 shrink-0 self-start" aria-hidden>
                <span
                  className={cn(
                    'flex size-11 items-center justify-center rounded-full text-white shadow-md',
                    done ? 'bg-gradient-to-br from-[#0a3fd0] to-[#14b8ff] shadow-blue-900/20' : 'border-2 border-dashed border-border bg-paper text-muted-foreground shadow-none',
                  )}
                >
                  <s.icon className="size-5" />
                </span>
                <span
                  className={cn(
                    'absolute -right-1 -bottom-1 flex size-5 items-center justify-center rounded-full border-2 border-paper text-[0.625rem] font-bold',
                    done ? 'bg-lvl-low text-white' : 'bg-border text-muted-foreground',
                  )}
                >
                  {done ? <Check className="size-3" strokeWidth={3} /> : i + 1}
                </span>
              </span>

              <div className="min-w-0 text-sm">
                <p className="text-[0.6875rem] font-semibold tracking-[0.06em] text-muted-foreground uppercase">
                  {t('basics.step', { n: i + 1 })}
                </p>
                <p className="font-semibold leading-snug">{s.label}</p>
                {s.date && <p className="num mt-0.5 text-[1.0625rem] font-semibold text-primary">{fmtDate(s.date, t)}</p>}
                <div className="mt-1 space-y-0.5 text-muted-foreground">
                  {s.lines.filter(Boolean).map((x, k) => (
                    <p key={k} className="break-words">{x}</p>
                  ))}
                  {/* дни до следующего этапа на узком экране */}
                  {!last && gap !== null && <p className="text-xs @3xl:hidden">→ {t('lot.days', { n: gap })}</p>}
                </div>
                {s.flag && (
                  <p className="mt-2 inline-flex items-start gap-1.5 rounded-lg bg-lvl-medium-soft px-2 py-1 text-xs font-medium text-lvl-medium">
                    <AlertTriangle className="mt-px size-3.5 shrink-0" aria-hidden />
                    {s.flag}
                  </p>
                )}
              </div>
            </li>
          )
        })}
      </ol>

      {/* итог в цифрах */}
      <div className="mt-5 rounded-xl bg-subtle p-4">
        <p className="flex items-center gap-2 text-sm font-semibold">
          <Lightbulb className="size-4 text-primary" aria-hidden />
          {t('plain.title')}
        </p>
        <dl className="mt-3 grid grid-cols-2 gap-3 @3xl:grid-cols-4">
          {[
            [t('lot.sum_start'), fmtUzs(start, t)],
            [t('lot.sum_bids'), fmtInt(nBids, t)],
            [t('lot.sum_win'), fmtUzs(win, t)],
            [t('lot.sum_saved'), saved !== null && start ? `${fmtUzsShort(saved, t)} · ${fmtPct(saved / start, t)}` : t('common.no_data')],
          ].map(([k, v]) => (
            <div key={k} className="rounded-lg border bg-paper px-3 py-2">
              <dt className="text-xs text-muted-foreground">{k}</dt>
              <dd className="num mt-0.5 font-semibold">{v}</dd>
            </div>
          ))}
        </dl>
        <div className="mt-3 flex items-start gap-3 text-[0.9375rem]">
          <span
            className={cn('mt-0.5 inline-flex size-7 shrink-0 items-center justify-center rounded-full text-sm font-bold text-white', fired > 0 ? 'bg-lvl-high' : 'bg-lvl-low')}
            aria-hidden
          >
            {fired}
          </span>
          <p>
            {fired > 0 ? t('lot.plain_fired', { k: fired, m: d.coverage.total }) : t('lot.plain_none', { m: d.coverage.total })}{' '}
            {fired > 0 && (
              <a href="#fired" className="inline-flex items-center gap-1 font-semibold whitespace-nowrap text-primary hover:underline">
                {t('lot.see_checks')}
                <ArrowDown className="size-3.5" aria-hidden />
              </a>
            )}
          </p>
        </div>
      </div>
    </section>
  )
}
