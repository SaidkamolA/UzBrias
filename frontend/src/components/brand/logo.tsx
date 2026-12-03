import { useId } from 'react'
import { cn } from '@/lib/utils'

/**
 * Знак UzBrias: щит, правая нижняя кромка и галочка — градиент от синего к голубому.
 * tone="dark" — тёмно-синий контур для светлого фона, tone="light" — белый контур для тёмного.
 */
export function LogoMark({ tone = 'dark', className }: { tone?: 'dark' | 'light'; className?: string }) {
  const id = useId()
  const g = `uzb-g-${id.replace(/:/g, '')}`
  const ink = tone === 'light' ? '#ffffff' : '#0a1f4f'
  return (
    <svg viewBox="0 0 64 64" className={cn('shrink-0', className)} aria-hidden fill="none">
      <defs>
        <linearGradient id={g} x1="14" y1="58" x2="58" y2="12" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#0a3fd0" />
          <stop offset="1" stopColor="#14b8ff" />
        </linearGradient>
      </defs>
      {/* контур щита: верх и левая сторона */}
      <path d="M45 10.2 31 5 8 13.6V30c0 13.6 9.6 23.8 23.4 29.2" stroke={ink} strokeWidth="5.2" strokeLinejoin="round" />
      {/* правая нижняя кромка */}
      <path d="M56 24.5c-.6 15.6-10.3 28.4-24.6 34.7l.4-11.6C42 42 49.6 33.4 56 24.5Z" fill={`url(#${g})`} />
      {/* галочка */}
      <path d="M16.5 30.6 28.4 40.2 56 14.5v7.6L28.4 47.4 16.5 33.8Z" fill={`url(#${g})`} />
    </svg>
  )
}

/** Надпись «UzBrias»: у «i» точка-штрих в цвете знака. */
export function LogoWord({ tone = 'dark', className }: { tone?: 'dark' | 'light'; className?: string }) {
  return (
    <span className={cn('font-bold tracking-tight', tone === 'light' ? 'text-white' : 'text-[#0a1f4f]', className)}>
      <span className="sr-only">UzBrias</span>
      <span aria-hidden>
      UzBr
      <span className="relative">
        ı
        <span
          aria-hidden
          className="absolute top-[0.08em] left-1/2 h-[0.15em] w-[0.34em] -translate-x-[40%] -skew-x-[18deg] rounded-[2px] bg-gradient-to-r from-[#0a3fd0] to-[#14b8ff]"
        />
      </span>
      as
      </span>
    </span>
  )
}
