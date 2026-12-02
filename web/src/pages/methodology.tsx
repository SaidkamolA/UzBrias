import { useMemo } from 'react'
import { CircleCheck, CircleDashed } from 'lucide-react'
import { useMetrics } from '@/api/hooks'
import { Page, PageHeader, Panel } from '@/components/app/page'
import { checkKey, groupOf, groupVar, phaseKey } from '@/components/app/uzscore'
import { CountUp } from '@/components/app/motion'
import type { DictKey } from '@/i18n'
import { useI18n } from '@/i18n'
import { fmtInt, fmtPct } from '@/lib/format'
import { CHECKS, type CheckId, type Phase, PHASES } from '@/lib/uzscore'

type CheckStat = { computed: number; fired: number; rate: number | null }
const STEPS: Partial<Record<CheckId, string>> = { D1: '4 / 8', D8: '4 / 8' }

/** Методика = слайды презентации «Tender davomida» и «Tenderdan keyin»: два балла по 0–100. */
export default function Methodology() {
  const { t, locale } = useI18n()
  const m = useMetrics()
  const stats = useMemo(() => {
    const raw = (m.data as { uzbekistan?: { checks?: Record<string, CheckStat> } } | undefined)?.uzbekistan?.checks
    if (!raw) return null
    return { by: raw, live: CHECKS.filter((c) => (raw[c.id]?.computed ?? 0) > 0).length }
  }, [m.data])
  const n = (v: number) => fmtInt(v, locale)

  const table = (phase: Phase) => (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[40rem] text-[0.8125rem]">
        <thead>
          <tr className="border-b text-left text-xs text-muted-foreground">
            <th className="w-12 py-2 pr-3 font-medium">ID</th>
            <th className="py-2 pr-4 font-medium">{t('method.col_check')}</th>
            <th className="py-2 pr-4 text-right font-medium">{t('method.col_points')}</th>
            <th className="py-2 pr-4 font-medium">{t('method.col_data')}</th>
            <th className="py-2 text-right font-medium">{t('method.col_hits')}</th>
          </tr>
        </thead>
        <tbody>
          {CHECKS.filter((c) => c.phase === phase).map((c) => {
            const s = stats?.by[c.id]
            const live = (s?.computed ?? 0) > 0
            return (
              <tr key={c.id} className="border-b last:border-0">
                <td className="tabular py-2.5 pr-3 align-top font-semibold" style={{ boxShadow: `inset 3px 0 0 ${groupVar[groupOf(c.id)]}`, paddingLeft: 8 }}>
                  {c.id}
                </td>
                <td className="py-2.5 pr-4 align-top">{t(checkKey(c.id))}</td>
                <td className="tabular py-2.5 pr-4 text-right align-top font-medium">{STEPS[c.id] ?? c.points}</td>
                <td className="py-2.5 pr-4 align-top">
                  {!stats ? (
                    <span className="text-faint">—</span>
                  ) : live ? (
                    <span className="inline-flex items-center gap-1.5 text-risk-low">
                      <CircleCheck className="size-3.5" />
                      <span className="text-foreground">{t('method.data_ok')}</span>
                    </span>
                  ) : (
                    <span className="inline-flex items-start gap-1.5 text-muted-foreground">
                      <CircleDashed className="mt-0.5 size-3.5 shrink-0 text-faint" />
                      {t('uz.needs', { src: t(`src.${c.source}` as DictKey) })}
                    </span>
                  )}
                </td>
                <td className="tabular py-2.5 text-right align-top whitespace-nowrap">
                  {s && live ? (
                    <>
                      {n(s.fired)}
                      <span className="text-muted-foreground"> / {n(s.computed)}</span>
                      {s.rate != null && <span className="ml-1.5 text-xs text-muted-foreground">({fmtPct(s.rate, 1, locale)})</span>}
                    </>
                  ) : (
                    <span className="text-faint">—</span>
                  )}
                </td>
              </tr>
            )
          })}
        </tbody>
        <tfoot>
          <tr className="border-t text-xs text-muted-foreground">
            <td colSpan={2} className="py-2">{t('method.total100')}</td>
            <td className="tabular py-2 pr-4 text-right font-semibold text-foreground">100</td>
            <td colSpan={2} />
          </tr>
        </tfoot>
      </table>
    </div>
  )

  return (
    <Page>
      <PageHeader title={t('method.title')} description={t('method.formula')} />

      <section className="grid grid-cols-1 gap-4 md:gap-5 xl:grid-cols-3">
        {PHASES.map((p) => (
          <Panel key={p.id} title={t(phaseKey(p.id))} description={t(`uz.phase_hint.${p.id}` as DictKey)} className={p.id === 'during' ? 'xl:col-span-2 xl:row-span-2' : ''}>
            {table(p.id)}
          </Panel>
        ))}
        <Panel title={t('method.coverage')}>
          <div className="flex flex-col gap-3">
            <div className="flex items-baseline gap-2">
              <span className="num-display text-[2.25rem]">{stats ? <CountUp value={stats.live} /> : '—'}</span>
              <span className="text-sm text-muted-foreground">/ {CHECKS.length}</span>
            </div>
            <p className="text-xs text-muted-foreground">{t('method.coverage_hint')}</p>
          </div>
        </Panel>
      </section>
    </Page>
  )
}
