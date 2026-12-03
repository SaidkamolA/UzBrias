import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { Building2, Download } from 'lucide-react'
import { apiDownload } from '@/api/client'
import { useCompany } from '@/api/hooks'
import type { HistoryRow } from '@/api/types'
import { PlainNote } from '@/components/app/plain'
import { ErrorState, LevelBadge, Loading, Page, PageHeader, Section } from '@/components/app/kit'
import { useI18n } from '@/i18n'
import { fmtDate, fmtDec, fmtInt, fmtPct, fmtScore, fmtUzs } from '@/lib/format'
import { asLevel } from '@/lib/risk'
import { btnSecondary } from '@/lib/ui'
import { cn } from '@/lib/utils'

/** «A1:8;C7:6» -> ["A1", "C7"] — коды сработавших проверок лота. */
function codes(h: HistoryRow): string[] {
  const out: string[] = []
  for (const s of [h.checks_during, h.checks_after]) {
    if (typeof s !== 'string') continue
    for (const part of s.split(';')) {
      const id = part.split(':')[0].trim()
      if (id && !out.includes(id)) out.push(id)
    }
  }
  return out
}

type Filter = 'all' | 'wins' | 'flagged'

export default function CompanyPage() {
  const { id } = useParams()
  const { t, dt, lang } = useI18n()
  const q = useCompany(id)
  const [filter, setFilter] = useState<Filter>('all')
  const [busy, setBusy] = useState(false)
  if (q.isPending) return <Page><Loading rows={10} /></Page>
  if (q.isError || !q.data) return <Page><ErrorState error={q.error} onRetry={() => q.refetch()} /></Page>
  const { company: c, groups, history } = q.data

  const downloadReport = async () => {
    setBusy(true)
    try {
      const name = `UzBrias_kompaniya_${lang === 'uz' ? 'malumotnoma' : 'spravka'}_${c.company_id}.docx`
      await apiDownload(`/companies/${encodeURIComponent(c.company_id)}/report.docx`, { lang }, name)
    } finally {
      setBusy(false)
    }
  }

  const facts: [string, React.ReactNode][] = [
    [t('common.inn'), <span key="v" className="num">{c.company_id}</span>],
    [t('col.region'), dt(c.region) || t('common.no_data')],
    [t('company.registered'), <span key="v" className="num">{fmtDate(c.registration_date, t)}</span>],
    [t('company.capital'), <span key="v" className="num">{fmtUzs(c.charter_capital_uzs, t)}</span>],
    [t('col.bids'), <span key="v" className="num">{fmtInt(c.n_bids, t)}</span>],
    [t('col.wins'), <span key="v" className="num">{fmtInt(c.n_wins, t)} ({fmtPct(c.win_rate, t)})</span>],
    [t('col.avg_score'), <span key="v" className="num">{fmtScore(c.risk_score, t)}</span>],
    [t('company.max_score'), <span key="v" className="num">{fmtScore(c.max_score ?? null, t)}</span>],
  ]

  const rows = [...history].reverse().map((h) => ({ h, ids: codes(h) }))
  const wins = rows.filter((r) => r.h.is_winner)
  const flagged = rows.filter((r) => r.ids.length)
  const shown = filter === 'wins' ? wins : filter === 'flagged' ? flagged : rows
  const tabs: [Filter, string][] = [
    ['all', t('company.f_all', { n: rows.length })],
    ['wins', t('company.f_wins', { n: wins.length })],
    ['flagged', t('company.f_flagged', { n: flagged.length })],
  ]

  return (
    <Page>
      <PageHeader
        icon={Building2}
        crumbs={[{ to: '/companies', label: t('nav.companies') }]}
        title={c.name || c.company_id}
        lead={c.address ? String(c.address) : undefined}
        actions={
          <button type="button" className={btnSecondary} onClick={downloadReport} disabled={busy}>
            <Download className="size-4" aria-hidden />
            {busy ? t('state.loading') : t('lot.report')}
          </button>
        }
      />
      <PlainNote>{t('plain.company')}</PlainNote>
      <dl className="grid grid-cols-2 gap-3 @2xl:grid-cols-4">
        {facts.map(([k, v]) => (
          <div key={k} className="sheet px-4 py-3">
            <dt className="text-[0.8125rem] text-muted-foreground">{k}</dt>
            <dd className="mt-1 text-[1.0625rem] font-semibold">{v}</dd>
          </div>
        ))}
      </dl>

      <Section title={t('company.groups', { n: groups.length })} className="mt-8" card>
        {groups.length ? (
          <ul className="flex flex-col gap-2">
            {groups.map((g) => (
              <li key={g.group_id} className="rounded-lg border-l-[3px] border-[#1a8cff] bg-subtle px-3 py-2">
                <Link to={`/groups?g=${g.group_id}`} className="num font-medium text-primary underline">{g.group_id}</Link>
                <span className="ml-2 text-sm text-muted-foreground">
                  {t('company.group_line', { n: fmtInt(g.n_shared_tenders ?? null, t), s: fmtDec(g.score, t) })}
                </span>
                <div className="text-[0.8125rem]">{(g.member_names ?? g.members).join(' · ')}</div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted-foreground">{t('company.no_groups')}</p>
        )}
      </Section>

      <Section title={t('company.history', { n: history.length })}>
        <div className="mb-3 flex flex-wrap gap-2" role="group">
          {tabs.map(([k, label]) => (
            <button
              key={k}
              type="button"
              aria-pressed={filter === k}
              onClick={() => setFilter(k)}
              className={cn(
                'inline-flex h-9 items-center rounded-full border px-3.5 text-sm',
                filter === k ? 'border-primary bg-primary text-primary-foreground' : 'bg-paper hover:bg-subtle',
              )}
            >
              {label}
            </button>
          ))}
        </div>
        <div className="overflow-x-auto rounded-xl border bg-paper shadow-sm">
          <table className="data-table min-w-[980px]">
            <thead>
              <tr>
                <th>{t('col.lot')}</th>
                <th>{t('col.customer')}</th>
                <th>{t('col.award_date')}</th>
                <th className="r">{t('col.bid')}</th>
                <th>{t('col.result')}</th>
                <th>{t('col.score')}</th>
                <th>{t('col.checks')}</th>
              </tr>
            </thead>
            <tbody>
              {shown.map(({ h, ids }) => (
                <tr key={h.tender_id}>
                  <td className="max-w-[300px]">
                    <Link to={`/tenders/${h.tender_id}`} className="num text-primary underline-offset-2 hover:underline">
                      {h.lot_number || h.tender_id}
                    </Link>
                    <div className="line-clamp-1 text-[0.8125rem] text-muted-foreground">{dt(h.title)}</div>
                  </td>
                  <td className="max-w-[220px]">
                    <div className="line-clamp-2 text-[0.8125rem]">{dt(h.customer_name || h.procuring_entity) || t('common.no_data')}</div>
                  </td>
                  <td className="num whitespace-nowrap">{fmtDate(h.award_date || h.published_date || h.submitted_at, t)}</td>
                  <td className="r num whitespace-nowrap">{fmtUzs(h.bid_amount, t)}</td>
                  <td>{h.is_winner ? <span className="font-semibold">{t('bid.winner')}</span> : h.is_disqualified ? t('bid.disqualified') : t('bid.participant')}</td>
                  <td className="whitespace-nowrap">
                    <span className="num mr-2 font-semibold">{fmtScore(h.risk_score, t)}</span>
                    <LevelBadge level={asLevel(h.risk_level)} />
                  </td>
                  <td>
                    <div className="flex flex-wrap gap-1">
                      {ids.length
                        ? ids.map((x) => <span key={x} className="num rounded border px-1.5 text-[0.75rem]">{x}</span>)
                        : <span className="text-muted-foreground">—</span>}
                    </div>
                  </td>
                </tr>
              ))}
              {!shown.length && (
                <tr><td colSpan={7} className="text-muted-foreground">{t('company.empty_filter')}</td></tr>
              )}
            </tbody>
          </table>
        </div>
      </Section>
    </Page>
  )
}
