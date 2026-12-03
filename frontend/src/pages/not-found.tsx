import { Link } from 'react-router'
import { ArrowLeft, SearchX } from 'lucide-react'
import { Page } from '@/components/app/kit'
import { btnPrimary } from '@/lib/ui'
import { useI18n } from '@/i18n'

export default function NotFound() {
  const { t } = useI18n()
  return (
    <Page>
      <div className="sheet mx-auto mt-6 flex max-w-xl flex-col items-center gap-4 px-6 py-12 text-center">
        <span className="flex size-14 items-center justify-center rounded-2xl bg-gradient-to-br from-[#0a3fd0] to-[#14b8ff] text-white shadow-lg shadow-blue-500/25">
          <SearchX className="size-7" aria-hidden />
        </span>
        <p className="num bg-gradient-to-r from-[#0a3fd0] to-[#14b8ff] bg-clip-text text-5xl font-bold text-transparent">404</p>
        <h1 className="text-xl font-semibold">{t('state.page_not_found')}</h1>
        <p className="max-w-md text-sm text-muted-foreground">{t('state.page_not_found_hint')}</p>
        <Link to="/" className={btnPrimary}>
          <ArrowLeft className="size-4" aria-hidden />
          {t('state.to_overview')}
        </Link>
      </div>
    </Page>
  )
}
