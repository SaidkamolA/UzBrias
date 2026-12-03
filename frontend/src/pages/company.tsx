import { Link, useParams } from 'react-router'
import { Building2 } from 'lucide-react'
import { useCompany } from '@/api/hooks'
import { PlainNote } from '@/components/app/plain'
import { ErrorState, LevelBadge, Loading, Page, PageHeader, Section } from '@/components/app/kit'
import { useI18n } from '@/i18n'
import { fmtDate, fmtDec, fmtInt, fmtPct, fmtScore, fmtUzs } from '@/lib/format'
import { asLevel } from '@/lib/risk'

export default function CompanyPage() {
  const { id } = useParams()
  const { t, dt } = useI18n()
  const q = useCompany(id)
  if (q.isPending) return <Page><Loading rows={10} /></Page>
  if (q.isError || !q.data) return <Page><ErrorState error={q.error} onRetry={() => q.refetch()} /></Page>
  const { company: c, groups, history } = q.data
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
  return (
    <Page>
      <PageHeader icon={Building2} crumbs={[{ to: '/companies', label: t('nav.companies') }]} title={c.name || c.company_id} lead={c.address ? String(c.address) : undefined} />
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
        <div className="overflow-x-auto rounded-xl border bg-paper shadow-sm">
          <table className="data-table min-w-[760px]">
            <thead>
              <tr>
                <th>{t('col.lot')}</th>
                <th className="r">{t('col.bid')}</th>
                <th>{t('col.submitted')}</th>
                <th>{t('col.result')}</th>
                <th>{t('col.score')}</th>
              </tr>
            </thead>
            <tbody>
              {[...history].reverse().map((h) => (
                <tr key={h.tender_id}>
                  <td className="max-w-[320px]">
                    <Link to={`/tenders/${h.tender_id}`} className="text-primary underline-offset-2 hover:underline">{h.tender_id}</Link>
                    <div className="line-clamp-1 text-[0.8125rem] text-muted-foreground">{dt(h.title)}</div>
                  </td>
                  <td className="r num whitespace-nowrap">{fmtUzs(h.bid_amount, t)}</td>
                  <td className="num whitespace-nowrap">{fmtDate(h.submitted_at, t)}</td>
                  <td>{h.is_winner ? <span className="font-semibold">{t('bid.winner')}</span> : h.is_disqualified ? t('bid.disqualified') : t('bid.participant')}</td>
                  <td className="whitespace-nowrap">
                    <span className="num mr-2 font-semibold">{fmtScore(h.risk_score, t)}</span>
                    <LevelBadge level={asLevel(h.risk_level)} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Section>
    </Page>
  )
}
