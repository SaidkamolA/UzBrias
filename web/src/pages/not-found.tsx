import { Link } from 'react-router'
import { Compass } from 'lucide-react'
import { Page } from '@/components/app/page'
import { EmptyState } from '@/components/app/states'
import { Button } from '@/components/ui/button'
import { useI18n } from '@/i18n'

export default function NotFound() {
  const { t } = useI18n()
  return (
    <Page>
      <section className="rounded-lg border bg-card">
      <EmptyState
        className="py-24"
        icon={<Compass className="size-7" strokeWidth={1.5} />}
        title={t('common.not_found')}
        hint={t('common.not_found_hint')}
        action={
          <Button asChild variant="secondary">
            <Link to="/">{t('common.to_overview')}</Link>
          </Button>
        }
      />
      </section>
    </Page>
  )
}
