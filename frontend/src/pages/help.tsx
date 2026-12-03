import { Link } from 'react-router'
import { LifeBuoy } from 'lucide-react'
import { Page, PageHeader, Section } from '@/components/app/kit'
import { useOpenOnboarding } from '@/components/layout/onboarding-context'
import { btnSecondary } from '@/lib/ui'
import { useI18n, type DictKey } from '@/i18n'

const GLOSSARY = ['score', 'level', 'check', 'coverage', 'ml', 'shap', 'roc_auc', 'pr_auc', 'precision_k', 'loco'] as const

export default function Help() {
  const { t } = useI18n()
  const openOnboarding = useOpenOnboarding()
  return (
    <Page>
      <PageHeader
        icon={LifeBuoy}
        title={t('help.title')}
        lead={t('help.lead')}
        actions={
          <button type="button" className={btnSecondary} onClick={openOnboarding}>
            {t('help.restart')}
          </button>
        }
      />
      <Section title={t('help.howto')} card>
        <ol className="flex max-w-3xl list-decimal flex-col gap-2 pl-5 text-[0.9375rem]">
          <li><Link to="/tenders" className="font-semibold text-primary underline">{t('overview.step1')}</Link> — {t('overview.step1_hint')}</li>
          <li><span className="font-semibold">{t('overview.step2')}</span> — {t('overview.step2_hint')}</li>
          <li><span className="font-semibold">{t('overview.step3')}</span> — {t('overview.step3_hint')}</li>
        </ol>
      </Section>
      <Section id="glossary" title={t('help.glossary')} className="mt-10" card>
        <dl className="grid max-w-4xl gap-x-8 gap-y-4 @2xl:grid-cols-[14rem_minmax(0,1fr)]">
          {GLOSSARY.map((g) => (
            <div key={g} className="contents">
              <dt className="font-semibold">{t(`gloss.${g}` as DictKey)}</dt>
              <dd className="text-[0.9375rem]">{t(`gloss.${g}_def` as DictKey)}</dd>
            </div>
          ))}
        </dl>
      </Section>
      <Section title={t('help.more')} className="mt-10" card>
        <ul className="flex flex-col gap-1.5 text-[0.9375rem]">
          <li><Link to="/how" className="text-primary underline">{t('nav.how')}</Link></li>
          <li><a href="/api/docs" className="text-primary underline">{t('footer.api')}</a></li>
        </ul>
      </Section>
    </Page>
  )
}
