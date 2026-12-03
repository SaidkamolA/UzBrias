// Скриншоты ключевых экранов: 1366×768 и 1920×1080, ru и uz, светлая тема.
//   node scripts/screenshots.mjs [baseUrl] [outDir]
// Нужны запущенные API (uvicorn app.api:app) и веб (pnpm dev). Браузер — установленный Chrome (channel: chrome).
import { mkdirSync } from 'node:fs'
import { chromium } from 'playwright-core'

const BASE = process.argv[2] ?? 'http://localhost:5173'
const OUT = process.argv[3] ?? '../presentation/screenshots'
const SIZES = [
  [1366, 768],
  [1920, 1080],
]
const LANGS = ['ru', 'uz']

mkdirSync(OUT, { recursive: true })
const browser = await chromium.launch({ channel: process.env.PW_CHANNEL ?? 'chrome' })

// первый лот очереди и первая компания — из API, а не захардкожены
const api = async (p) => (await fetch(`${BASE}/api${p}`)).json()
const top = (await api('/tenders?limit=1')).items[0]?.tender_id
const firstGroup = (await api('/groups?limit=1'))[0]?.group_id

const PAGES = [
  ['01-overview', '/'],
  ['02-queue', '/tenders'],
  ['03-queue-filtered', '/tenders?level=high,urgent,medium&sort=score'],
  ['04-lot', `/tenders/${top}`],
  ['05-groups', `/groups${firstGroup ? `?g=${firstGroup}` : ''}`],
  ['06-companies', '/companies'],
  ['07-how', '/how'],
  ['08-help', '/help'],
  ['09-chat', '/chat'],
  ['10-chat-answer', '/chat?q='],
]
// ONLY=09-chat,10-chat-answer — снять только эти экраны
const ONLY = process.env.ONLY?.split(',')
// вопрос для экрана ответа чата (в шаблонном режиме ответ приходит за секунды)
const QUESTION = { ru: `Кто участвовал в ${top} и кто выиграл?`, uz: `${top} lotida kimlar qatnashgan va kim yutgan?` }

for (const [w, h] of SIZES) {
  for (const lang of LANGS) {
    const ctx = await browser.newContext({ viewport: { width: w, height: h }, colorScheme: 'light', locale: lang === 'uz' ? 'uz-Latn' : 'ru-RU' })
    await ctx.addInitScript((l) => {
      localStorage.setItem('uzbrias.lang', l)
      localStorage.setItem('uzbrias.onboarded', '1')
    }, lang)
    const page = await ctx.newPage()
    for (const [name, p] of PAGES) {
      if (ONLY && !ONLY.includes(name)) continue
      const path = name === '10-chat-answer' ? p + encodeURIComponent(QUESTION[lang]) : p
      await page.goto(BASE + path, { waitUntil: 'networkidle' })
      await page.waitForTimeout(400)
      if (name === '04-lot') {
        await page.getByRole('button', { name: lang === 'ru' ? 'Объяснение без ИИ' : 'SI’siz tushuntirish' }).click()
        await page.waitForLoadState('networkidle')
      }
      // ответ чата: ждём конец потока SSE
      if (name === '10-chat-answer') await page.waitForTimeout(1500).then(() => page.waitForLoadState('networkidle'))
      // экран целиком (как видит пользователь) и вся страница; JPEG — чтобы не раздувать репозиторий
      await page.screenshot({ path: `${OUT}/${name}-${lang}-${w}x${h}.jpg`, type: 'jpeg', quality: 80 })
      if (process.env.FULL) await page.screenshot({ path: `${OUT}/${name}-${lang}-${w}x${h}-full.jpg`, type: 'jpeg', quality: 80, fullPage: true })
    }
    // онбординг при первом входе
    if (w === 1366 && !ONLY) {
      await page.evaluate(() => localStorage.removeItem('uzbrias.onboarded'))
      await page.goto(BASE + '/', { waitUntil: 'networkidle' })
      await page.screenshot({ path: `${OUT}/00-onboarding-${lang}-${w}x${h}.jpg`, type: 'jpeg', quality: 80 })
    }
    await ctx.close()
  }
}
await browser.close()
console.log(`saved to ${OUT}`)
