import { createContext, useContext } from 'react'

export const ONBOARDED_KEY = 'uzbrias.onboarded'
export const OnboardingCtx = createContext<() => void>(() => {})
/** Открыть обучение повторно (страница «Помощь»). */
export const useOpenOnboarding = () => useContext(OnboardingCtx)
