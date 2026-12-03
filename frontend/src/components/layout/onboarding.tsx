import { useState } from 'react'
import { Dialog, DialogContent, DialogDescription, DialogTitle } from '@/components/ui/dialog'

import { btnPrimary, btnSecondary } from '@/lib/ui'
import { useI18n, type DictKey } from '@/i18n'
import { cn } from '@/lib/utils'
import { ONBOARDED_KEY } from './onboarding-context'

const STEPS: { title: DictKey; body: DictKey }[] = [
  { title: 'onb.1.title', body: 'onb.1.body' },
  { title: 'onb.2.title', body: 'onb.2.body' },
  { title: 'onb.3.title', body: 'onb.3.body' },
]

/** Короткое обучение при первом входе: три экрана, можно пропустить; повторно — из «Помощи». */
export function Onboarding({ open, onOpenChange }: { open: boolean; onOpenChange: (v: boolean) => void }) {
  const { t } = useI18n()
  const [step, setStep] = useState(0)

  const close = () => {
    try {
      localStorage.setItem(ONBOARDED_KEY, '1')
    } catch {
      /* без хранилища обучение покажется снова — это допустимо */
    }
    onOpenChange(false)
    setStep(0)
  }
  const last = step === STEPS.length - 1
  const s = STEPS[step]

  return (
    <Dialog open={open} onOpenChange={(v) => (v ? onOpenChange(true) : close())}>
      <DialogContent className="max-w-lg gap-0 rounded-sm p-0">
        <div className="border-b px-6 pt-5 pb-4">
          <p className="text-sm text-muted-foreground">{t('onb.progress', { n: step + 1, total: STEPS.length })}</p>
          <DialogTitle className="mt-1 text-xl font-semibold">{t(s.title)}</DialogTitle>
        </div>
        <DialogDescription asChild>
          <div className="px-6 py-5 text-[0.9375rem] leading-relaxed text-foreground">{t(s.body)}</div>
        </DialogDescription>
        <div className="flex items-center justify-between gap-2 border-t px-6 py-4">
          <div className="flex gap-1.5" aria-hidden>
            {STEPS.map((_, i) => (
              <span key={i} className={cn('h-1.5 w-6', i === step ? 'bg-primary' : 'bg-border')} />
            ))}
          </div>
          <div className="flex gap-2">
            {!last && (
              <button type="button" className={btnSecondary} onClick={close}>
                {t('onb.skip')}
              </button>
            )}
            {step > 0 && (
              <button type="button" className={btnSecondary} onClick={() => setStep(step - 1)}>
                {t('onb.back')}
              </button>
            )}
            <button type="button" className={btnPrimary} onClick={() => (last ? close() : setStep(step + 1))} autoFocus>
              {last ? t('onb.done') : t('onb.next')}
            </button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
