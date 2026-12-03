// Демо-видео сайта для презентации (без звука): курсор, подписи, заставки.
//   node scripts/demo-video.mjs [uz|ru] [--rehearse]
// Нужны запущенные API и веб (pnpm dev, http://localhost:5173). Браузер — установленный Chrome.
// Запись: кадры CDP-screencast → пересборка на canvas → MediaRecorder (MP4/H.264) в самом Chrome, ffmpeg не нужен.
import { mkdirSync, rmSync, writeFileSync, readFileSync } from 'node:fs'
import { createServer } from 'node:http'
import { join, resolve } from 'node:path'
import { tmpdir } from 'node:os'
import { chromium } from 'playwright-core'

const LANG = process.argv.find((a) => a === 'uz' || a === 'ru') ?? 'uz'
const REHEARSE = process.argv.includes('--rehearse')
const BASE = process.env.BASE ?? 'http://localhost:5173'
const OUT_DIR = resolve(process.env.OUT ?? '../presentation/video')
const FRAMES = join(tmpdir(), `uzbrias-demo-frames-${LANG}`)
const VIEW = { width: 1536, height: 864 } // × 1.25 = 1920×1080
const SCALE = 1.25

// ------------------------------------------------------------------ тексты
const T = {
  uz: {
    title: 'UzBrias',
    subtitle: 'Davlat xaridlarida til biriktiriş belgilarini aniqlaş',
    tag: 'Demo · Raqobat qómitasi inspektori uçun',
    s1: 'Umumiy kóriniş: lotlar xavf darajalari bóyiça',
    s2: 'Tekşiruv navbati: lotlar ball kamayişi tartibida',
    s3: 'Filtr: faqat şoşilinç lotlar',
    s4: 'Lot kartoçkasi: yakuniy ball va u nimadan taşkil topgan',
    s5: 'SI’siz tuşuntiriş: qaysi tekşiruvlar işlagan',
    s6: 'Iştirokçilar va ularning narx takliflari',
    s7: 'Kompaniya profili: qatnaşuvlar, ğalabalar, bağlanişlar',
    s8: 'Iştirokçilar guruhlari: navbat bilan yutiş sxemalari',
    s9: 'Guruhlar xaritasi: kim kim bilan birga qatnaşadi',
    s10: 'Kompaniyalar: e’tibor talab qiladiganlar',
    s11: 'UzBrias qanday işlaydi: 18 ta tekşiruv + ML modeli',
    s12: 'Inspektor çati: savolga ma’lumotlar asosida javob',
    s13: 'Tezkor qidiriş: Ctrl + K',
    s14: 'Ikki til: ózbekça va ruscha',
    end: 'UzBrias',
    endSub: 'Tekşiruvni eng xavfli lotlardan boşlang',
    labels: { explainNoAi: 'SI’siz tuşuntiriş', rotation: 'Navbat bilan', attention: /^E’tibor talab qiladi\s*\d/ },
  },
  ru: {
    title: 'UzBrias',
    subtitle: 'Выявление признаков сговора в госзакупках',
    tag: 'Демо · для инспектора Комитета по конкуренции',
    s1: 'Обзор: лоты по уровням риска',
    s2: 'Очередь проверки: лоты по убыванию балла',
    s3: 'Фильтр: только срочные лоты',
    s4: 'Карточка лота: итоговый балл и из чего он сложился',
    s5: 'Объяснение без ИИ: какие проверки сработали',
    s6: 'Участники и их ценовые предложения',
    s7: 'Профиль компании: участия, победы, связи',
    s8: 'Группы участников: схемы побед по очереди',
    s9: 'Карта групп: кто с кем участвует вместе',
    s10: 'Компании: требующие внимания',
    s11: 'Как работает UzBrias: 18 проверок + ML-модель',
    s12: 'Чат инспектора: ответы на основе данных',
    s13: 'Быстрый поиск: Ctrl + K',
    s14: 'Два языка: узбекский и русский',
    end: 'UzBrias',
    endSub: 'Начинайте проверку с самых рискованных лотов',
    labels: { explainNoAi: 'Объяснение без ИИ', rotation: 'По очереди', attention: /^Требуют внимания\s*\d/ },
  },
}[LANG]

// ------------------------------------------------------------------ оверлеи (курсор, клик, подпись, заставка)
const OVERLAY = () => {
  if (document.getElementById('demo-cursor')) return
  const st = document.createElement('style')
  st.textContent = `
  #demo-cursor{position:fixed;left:0;top:0;z-index:2147483647;pointer-events:none;width:30px;height:30px;transform:translate(-4px,-3px);filter:drop-shadow(0 3px 6px rgba(8,26,69,.35))}
  .demo-ripple{position:fixed;z-index:2147483646;pointer-events:none;width:44px;height:44px;margin:-22px 0 0 -22px;border-radius:50%;border:3px solid #1a8cff;background:rgba(26,140,255,.18);animation:demoRip .6s ease-out forwards}
  @keyframes demoRip{from{transform:scale(.3);opacity:1}to{transform:scale(1.6);opacity:0}}
  #demo-cap{position:fixed;left:50%;bottom:34px;z-index:2147483645;pointer-events:none;transform:translate(-50%,16px);opacity:0;transition:opacity .45s ease,transform .45s ease;
    display:flex;align-items:center;gap:14px;padding:12px 26px 12px 12px;border-radius:999px;background:rgba(8,26,69,.88);backdrop-filter:blur(10px);
    color:#fff;font:600 20px/1.2 'Segoe UI',system-ui,sans-serif;letter-spacing:.2px;box-shadow:0 14px 40px -10px rgba(8,26,69,.6);white-space:nowrap}
  #demo-cap.on{opacity:1;transform:translate(-50%,0)}
  #demo-cap b{display:inline-flex;align-items:center;justify-content:center;min-width:34px;height:34px;padding:0 8px;border-radius:999px;background:linear-gradient(90deg,#0a3fd0,#1a8cff);font-size:16px}
  #demo-card{position:fixed;inset:0;z-index:2147483644;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:18px;
    background:radial-gradient(1200px 600px at 30% 20%,#1a4fe0 0%,#0a2a8f 45%,#061638 100%);color:#fff;font-family:'Segoe UI',system-ui,sans-serif;
    opacity:0;transition:opacity .7s ease;pointer-events:none}
  #demo-card.on{opacity:1}
  #demo-card h1{margin:0;font-size:96px;font-weight:800;letter-spacing:-2px}
  #demo-card h1 span{background:linear-gradient(90deg,#fff,#7cc4ff);-webkit-background-clip:text;color:transparent}
  #demo-card p{margin:0;font-size:30px;font-weight:500;opacity:.92}
  #demo-card small{margin-top:18px;padding:8px 18px;border:1px solid rgba(255,255,255,.3);border-radius:999px;font-size:17px;opacity:.8}`
  document.head.appendChild(st)
  const c = document.createElement('div')
  c.id = 'demo-cursor'
  c.innerHTML = '<svg viewBox="0 0 24 24" width="30" height="30"><path d="M4 2.5 20 12l-7.2 1.3L9 20.5z" fill="#fff" stroke="#081a45" stroke-width="1.6" stroke-linejoin="round"/></svg>'
  document.body.appendChild(c)
  const cap = document.createElement('div')
  cap.id = 'demo-cap'
  document.body.appendChild(cap)
  const card = document.createElement('div')
  card.id = 'demo-card'
  document.body.appendChild(card)
  document.addEventListener('mousemove', (e) => { c.style.left = e.clientX + 'px'; c.style.top = e.clientY + 'px' }, true)
  document.addEventListener('mousedown', (e) => {
    const r = document.createElement('div'); r.className = 'demo-ripple'
    r.style.left = e.clientX + 'px'; r.style.top = e.clientY + 'px'
    document.body.appendChild(r); setTimeout(() => r.remove(), 700)
  }, true)
}

const wait = (page, ms) => page.waitForTimeout(ms)
let mouse = { x: VIEW.width / 2, y: VIEW.height / 2 }

async function overlay(page) { await page.evaluate(OVERLAY) }

let stepN = 0
async function caption(page, text, { num = true } = {}) {
  if (num) stepN++
  await page.evaluate(([t, n]) => {
    const cap = document.getElementById('demo-cap')
    cap.classList.remove('on')
    if (!t) return
    setTimeout(() => { cap.innerHTML = (n ? `<b>${n}</b>` : '') + '<span></span>'; cap.querySelector('span').textContent = t; cap.classList.add('on') }, 250)
  }, [text, num ? stepN : 0])
  await wait(page, 900)
}

async function card(page, title, sub, tag) {
  await page.evaluate(([a, b, c]) => {
    const el = document.getElementById('demo-card')
    el.innerHTML = `<h1><span></span></h1><p></p>${c ? '<small></small>' : ''}`
    el.querySelector('h1 span').textContent = a
    el.querySelector('p').textContent = b
    if (c) el.querySelector('small').textContent = c
    el.classList.add('on')
  }, [title, sub, tag])
}
async function hideCard(page) {
  await page.evaluate(() => document.getElementById('demo-card').classList.remove('on'))
  await wait(page, 800)
}

// плавное движение курсора с ease-in-out
async function moveTo(page, x, y, ms = 650) {
  const steps = Math.max(12, Math.round(ms / 16))
  const { x: x0, y: y0 } = mouse
  for (let i = 1; i <= steps; i++) {
    const k = i / steps
    const e = k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2
    await page.mouse.move(x0 + (x - x0) * e, y0 + (y - y0) * e)
    await wait(page, ms / steps)
  }
  mouse = { x, y }
}

function need(ok, label) {
  if (!ok) throw new Error(`элемент не найден: ${label}`)
}

async function visible(loc, label) {
  const ok = await loc.first().isVisible().catch(() => false)
  console.log(`${ok ? 'OK  ' : 'FAIL'} ${label}`)
  return ok
}

async function hover(page, loc, label, ms = 650) {
  const el = loc.first()
  need(await visible(el, label), label)
  await el.scrollIntoViewIfNeeded()
  const b = await el.boundingBox()
  await moveTo(page, b.x + b.width / 2, b.y + b.height / 2, ms)
}

async function click(page, loc, label, after = 1400) {
  await hover(page, loc, label)
  await wait(page, 250)
  await page.mouse.down(); await wait(page, 90); await page.mouse.up()
  await wait(page, after)
}

// плавная прокрутка окна к y за ms
async function scrollTo(page, y, ms = 1400) {
  await page.evaluate(([to, d]) => new Promise((res) => {
    const y1 = Math.max(0, Math.min(to, document.documentElement.scrollHeight - innerHeight))
    const y0 = scrollY, t0 = performance.now()
    const tick = (t) => {
      const k = Math.min(1, (t - t0) / d), e = k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2
      window.scrollTo(0, y0 + (y1 - y0) * e)
      k < 1 ? requestAnimationFrame(tick) : res()
    }
    requestAnimationFrame(tick)
  }), [y, ms])
  await wait(page, 300)
}
// прокрутить так, чтобы элемент оказался на offset px ниже верха окна
async function scrollToEl(page, loc, label, ms = 1500, offset = 110) {
  const el = loc.first()
  need(await visible(el, label), label)
  const top = await el.evaluate((n) => n.getBoundingClientRect().top + scrollY)
  await scrollTo(page, top - offset, ms)
}

// ------------------------------------------------------------------ сценарий
async function scenario(page, ctx) {
  const nav = (href) => page.locator(`aside nav a[href="${href}"]`)
  const firstLot = page.locator('main a[href^="/tenders/SYN"]')

  await page.goto(BASE + '/', { waitUntil: 'networkidle' })
  await overlay(page)
  await page.mouse.move(mouse.x, mouse.y)

  // 0. заставка
  await card(page, T.title, T.subtitle, T.tag)
  await wait(page, 300)
  await ctx.startRec()
  await wait(page, 3800)
  await hideCard(page)

  // 1. обзор
  await caption(page, T.s1)
  const levels = page.locator('main a[href^="/tenders?level="]')
  for (let i = 0; i < 4; i++) { await hover(page, levels.nth(i), `уровень ${i}`, 550); await wait(page, 350) }
  await scrollTo(page, 520, 1600)
  await wait(page, 1600)
  await scrollTo(page, 1150, 1600)
  await hover(page, firstLot, 'первый лот на обзоре')
  await wait(page, 1500)
  await scrollTo(page, 0, 1200)

  // 2. очередь
  await click(page, nav('/tenders'), 'меню: очередь', 1500)
  await caption(page, T.s2)
  await wait(page, 1200)
  await click(page, page.locator('main fieldset button'), 'фильтр: срочные', 1600)
  await caption(page, T.s3)
  await scrollToEl(page, page.locator('main table'), 'таблица очереди')
  const rows = page.locator('main tbody tr')
  for (let i = 0; i < 4; i++) { await hover(page, rows.nth(i), `строка ${i}`, 450); await wait(page, 300) }
  await click(page, page.locator('main th button').nth(1), 'сортировка по цене', 1500)
  await click(page, page.locator('main th button').nth(0), 'сортировка по баллу', 1500)

  // 3. лот
  await click(page, firstLot, 'первый лот', 2200)
  await caption(page, T.s4)
  await wait(page, 1500)
  await scrollTo(page, 260, 1400)
  await wait(page, 2200)
  await scrollTo(page, 0, 900)
  await click(page, page.getByRole('button', { name: T.labels.explainNoAi }), 'объяснение без ИИ', 1800)
  await caption(page, T.s5)
  if (await visible(page.locator('#explain'), 'блок объяснения')) {
    await scrollToEl(page, page.locator('#explain'), 'блок объяснения', 1600)
    await wait(page, 3200)
  }
  const companyLink = page.locator('main a[href^="/companies/"]')
  await scrollToEl(page, companyLink, 'участники лота', 1400, 300)
  await caption(page, T.s6)
  await hover(page, companyLink, 'участник 1')
  await wait(page, 700)
  await hover(page, companyLink.nth(1), 'участник 2')
  await wait(page, 1600)

  // 4. компания
  await click(page, companyLink, 'компания-участник', 2000)
  await caption(page, T.s7)
  await wait(page, 1500)
  await scrollTo(page, 600, 2200)
  await wait(page, 2000)
  await scrollTo(page, 1300, 2200)
  await wait(page, 1800)

  // 5. группы
  await click(page, nav('/groups'), 'меню: группы', 1600)
  await caption(page, T.s8)
  await wait(page, 1200)
  await click(page, page.getByRole('button', { name: T.labels.rotation, exact: true }), 'фильтр: по очереди', 1400)
  const groupCard = page.locator('main button[aria-expanded]')
  await click(page, groupCard, 'карточка группы', 1800)
  await scrollToEl(page, groupCard, 'карточка группы', 1400, 120)
  await wait(page, 3000)
  await scrollToEl(page, page.locator('main h2').last(), 'карта групп', 1800, 100)
  await caption(page, T.s9)
  const nodes = page.locator('main svg circle')
  if (await visible(nodes, 'узлы графа')) for (let i = 0; i < 4; i++) { await hover(page, nodes.nth(i * 3), `узел ${i}`, 500); await wait(page, 500) }
  await wait(page, 1800)

  // 6. компании
  await click(page, nav('/companies'), 'меню: компании', 1600)
  await caption(page, T.s10)
  await click(page, page.getByRole('button', { name: T.labels.attention }), 'фильтр: требуют внимания', 1600)
  const cards = page.locator('main a[href^="/companies/"]')
  for (let i = 0; i < 4; i++) { await hover(page, cards.nth(i), `карточка ${i}`, 450); await wait(page, 350) }
  await scrollTo(page, 500, 1800)
  await wait(page, 1500)

  // 7. как работает
  await click(page, nav('/how'), 'меню: как работает', 1600)
  await caption(page, T.s11)
  const stepsBtn = page.getByRole('button', { name: /^[1-6]\D/ })
  for (let i = 0; i < 6; i++) await click(page, stepsBtn.nth(i), `шаг схемы ${i + 1}`, 1100)
  await scrollTo(page, 1100, 2200)
  await wait(page, 2000)
  await scrollTo(page, 1800, 2000)
  await wait(page, 1800)

  // 8. чат
  await click(page, nav('/chat'), 'меню: чат', 1600)
  await caption(page, T.s12)
  await click(page, page.locator('main button', { hasText: 'SYN-000457' }), 'пример вопроса', 1000)
  ctx.fast(true) // пока модель пишет ответ — в видео ×4
  await page.locator('main button[type="submit"]').waitFor({ state: 'visible', timeout: 90_000 })
  ctx.fast(false)
  await wait(page, 1200)
  await page.evaluate(() => {
    const sc = [...document.querySelectorAll('main *')].filter((e) => e.scrollHeight > e.clientHeight + 40 && /(auto|scroll)/.test(getComputedStyle(e).overflowY))
    sc.forEach((e) => e.scrollTo({ top: e.scrollHeight, behavior: 'smooth' }))
  })
  await wait(page, 4500)

  // 9. Ctrl+K
  await caption(page, T.s13)
  await page.keyboard.press('Control+k')
  await wait(page, 900)
  await page.keyboard.type('SYN-000743', { delay: 90 })
  await wait(page, 1300)
  await page.keyboard.press('Enter')
  await wait(page, 2600)

  // 10. язык
  await caption(page, T.s14)
  const other = LANG === 'uz' ? 'ru' : 'uz'
  await click(page, page.locator(`aside button[lang^="${other}"]`), 'язык: другой', 2600)
  await click(page, page.locator(`aside button[lang^="${LANG}"]`), 'язык: исходный', 1800)

  // финал
  await caption(page, '', { num: false })
  await card(page, T.end, T.endSub, '')
  await wait(page, 3800)
}

// ------------------------------------------------------------------ запуск
const ENCODE_ONLY = process.argv.includes('--encode-only')
const browser = await chromium.launch({ channel: process.env.PW_CHANNEL ?? 'chrome' })
let frames = []
let fast = [] // [{from, to}] — участки, ускоренные в видео в FAST раз
const FAST = 4

if (!ENCODE_ONLY) {
  const context = await browser.newContext({ viewport: VIEW, deviceScaleFactor: SCALE, colorScheme: 'light', locale: LANG === 'uz' ? 'uz-Latn' : 'ru-RU' })
  await context.addInitScript((l) => {
    localStorage.setItem('uzbrias.lang', l)
    localStorage.setItem('uzbrias.onboarded', '1')
  }, LANG)
  const page = await context.newPage()
  page.setDefaultTimeout(15_000)

  const cdp = await context.newCDPSession(page)
  let recording = false
  cdp.on('Page.screencastFrame', ({ data, metadata, sessionId }) => {
    cdp.send('Page.screencastFrameAck', { sessionId }).catch(() => {})
    if (!recording) return
    const i = frames.length
    writeFileSync(join(FRAMES, `${i}.jpg`), Buffer.from(data, 'base64'))
    frames.push({ i, t: metadata.timestamp })
  })

  if (!REHEARSE) {
    rmSync(FRAMES, { recursive: true, force: true })
    mkdirSync(FRAMES, { recursive: true })
  }
  const ctx = {
    fast: (on) => (on ? fast.push({ from: Date.now() / 1000, to: Infinity }) : (fast.at(-1).to = Date.now() / 1000)),
    startRec: async () => {
      if (REHEARSE) return
      recording = true
      await cdp.send('Page.startScreencast', { format: 'jpeg', quality: 92, maxWidth: 1920, maxHeight: 1080, everyNthFrame: 1 })
    },
  }

  // пока страница статична, screencast кадров не шлёт — «пульс» держит поток кадров
  const pulse = setInterval(() => page.evaluate(() => { const c = document.getElementById('demo-cursor'); if (c) c.style.opacity = c.style.opacity === '0.999' ? '1' : '0.999' }).catch(() => {}), 100)
  try {
    await scenario(page, ctx)
    console.log(REHEARSE ? 'REHEARSAL PASSED' : `captured ${frames.length} frames`)
  } catch (e) {
    console.error('DEMO ERROR:', e.message)
    await page.screenshot({ path: join(tmpdir(), 'uzbrias-demo-error.png') }).catch(() => {})
    process.exitCode = 1
  } finally {
    clearInterval(pulse)
    if (!REHEARSE) await cdp.send('Page.stopScreencast').catch(() => {})
    await context.close()
  }
  if (REHEARSE || process.exitCode || frames.length < 2) {
    await browser.close()
    process.exit()
  }
  writeFileSync(join(FRAMES, 'frames.json'), JSON.stringify({ frames, fast }))
} else {
  ;({ frames, fast } = JSON.parse(readFileSync(join(FRAMES, 'frames.json'), 'utf8')))
}

// ------------------------------------------------------------------ кодирование: WebCodecs H.264 в Chrome, ровно 30 к/с
const FPS = 30
const ENCODER = `<!doctype html><meta charset="utf-8"><script>
window.encode = async () => {
  const FPS = ${FPS}
  const list = await (await fetch('/frames.json')).json()
  const times = await (await fetch('/times.json')).json(), total = times.length
  let config
  for (const codec of ['avc1.640028', 'avc1.4d0028', 'avc1.42002a']) {
    const c = { codec, width: 1920, height: 1080, bitrate: 10000000, framerate: FPS, avc: { format: 'avc' } }
    if ((await VideoEncoder.isConfigSupported(c)).supported) { config = c; break }
  }
  if (!config) throw new Error('H.264 VideoEncoder не поддерживается')
  const chunks = []
  let description = null, failure = null
  const enc = new VideoEncoder({
    output: (ch, meta) => {
      if (meta && meta.decoderConfig && meta.decoderConfig.description && !description) description = new Uint8Array(meta.decoderConfig.description)
      const b = new Uint8Array(ch.byteLength); ch.copyTo(b)
      chunks.push({ b, key: ch.type === 'key', ts: ch.timestamp })
    },
    error: (e) => { failure = e },
  })
  enc.configure(config)
  const cv = new OffscreenCanvas(1920, 1080), g = cv.getContext('2d')
  const bitmaps = new Map()
  const getBlob = async (i, tries = 5) => { try { const r = await fetch('/f/' + i + '.jpg'); if (!r.ok) throw new Error(r.status); return await r.blob() } catch (e) { if (tries <= 0) throw e; await new Promise((r) => setTimeout(r, 200)); return getBlob(i, tries - 1) } }
  const bmp = (i) => { if (!bitmaps.has(i)) bitmaps.set(i, getBlob(i).then((b) => createImageBitmap(b))); return bitmaps.get(i) }
  let k = 0
  for (let n = 0; n < total; n++) {
    if (failure) throw failure
    const t = times[n]
    while (k < list.length - 1 && list[k + 1].t <= t) k++
    for (const key of [...bitmaps.keys()]) if (key < list[k].i) { bitmaps.get(key).then((b) => b.close()); bitmaps.delete(key) }
    for (let j = k; j < Math.min(k + 12, list.length); j++) bmp(list[j].i)
    g.drawImage(await bmp(list[k].i), 0, 0, 1920, 1080)
    const vf = new VideoFrame(cv, { timestamp: Math.round((n * 1e6) / FPS), duration: Math.round(1e6 / FPS) })
    enc.encode(vf, { keyFrame: n % (FPS * 2) === 0 })
    vf.close()
    while (enc.encodeQueueSize > 8) await new Promise((r) => setTimeout(r, 2))
  }
  await enc.flush()
  enc.close()
  for (let i = 1; i < chunks.length; i++) if (chunks[i].ts <= chunks[i - 1].ts) throw new Error('кадры не по порядку (B-кадры)')
  const head = new TextEncoder().encode(JSON.stringify({ sizes: chunks.map((c) => c.b.length), keys: chunks.map((c, i) => (c.key ? i : -1)).filter((i) => i >= 0) }))
  await fetch('/upload', { method: 'POST', headers: { 'x-head-len': String(head.length), 'x-desc-len': String(description.length) }, body: new Blob([head, description, ...chunks.map((c) => c.b)]) })
  return config.codec + ', frames: ' + chunks.length
}
</script>`

// минимальный MP4-муксер: ftyp + moov (один видеотрек, без фрагментов) + mdat
function box(type, ...parts) {
  const body = Buffer.concat(parts.map((p) => (Buffer.isBuffer(p) ? p : Buffer.from(p, 'latin1'))))
  const h = Buffer.alloc(8)
  h.writeUInt32BE(8 + body.length, 0)
  h.write(type, 4, 'latin1')
  return Buffer.concat([h, body])
}
const u32 = (...v) => { const b = Buffer.alloc(4 * v.length); v.forEach((x, i) => b.writeUInt32BE(x >>> 0, 4 * i)); return b }
const u16 = (...v) => { const b = Buffer.alloc(2 * v.length); v.forEach((x, i) => b.writeUInt16BE(x, 2 * i)); return b }
const zero = (n) => Buffer.alloc(n)
const MATRIX = u32(0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)

function mp4({ sizes, keys, desc, data, w = 1920, h = 1080 }) {
  const n = sizes.length, TS = FPS * 1000, durMs = Math.round((n * 1000) / FPS)
  const moov = (offset) => box('moov',
    box('mvhd', u32(0, 0, 0, 1000, durMs, 0x10000), u16(0x100), zero(10), MATRIX, zero(24), u32(2)),
    box('trak',
      box('tkhd', u32(3, 0, 0, 1, 0, durMs), zero(8), u16(0, 0, 0, 0), MATRIX, u32(w * 65536, h * 65536)),
      box('mdia',
        box('mdhd', u32(0, 0, 0, TS, n * 1000), u16(0x55c4, 0)),
        box('hdlr', u32(0, 0), 'vide', zero(12), 'VideoHandler\0'),
        box('minf',
          box('vmhd', u32(1), zero(8)),
          box('dinf', box('dref', u32(0, 1), box('url ', u32(1)))),
          box('stbl',
            box('stsd', u32(0, 1), box('avc1', zero(6), u16(1), zero(16), u16(w, h), u32(0x480000, 0x480000, 0), u16(1), zero(32), u16(0x18, 0xffff), box('avcC', desc))),
            box('stts', u32(0, 1, n, 1000)),
            box('stss', u32(0, keys.length), u32(...keys.map((k) => k + 1))),
            box('stsc', u32(0, 1, 1, n, 1)),
            box('stsz', u32(0, 0, n), u32(...sizes)),
            box('stco', u32(0, 1, offset)),
          ),
        ),
      ),
    ),
  )
  const ftyp = box('ftyp', 'isom', u32(0x200), 'isomiso2avc1mp41')
  const len = moov(0).length
  const mdatHead = Buffer.alloc(8)
  mdatHead.writeUInt32BE(8 + data.length, 0)
  mdatHead.write('mdat', 4, 'latin1')
  return Buffer.concat([ftyp, moov(ftyp.length + len + 8), mdatHead, data])
}

// время исходника для каждого выходного кадра: обычный темп, на участках fast — ×FAST
function sourceTimes() {
  const t0 = frames[0].t, end = frames.at(-1).t + 0.6, out = []
  for (let t = t0; t < end; ) {
    out.push(t)
    const f = fast.find((r) => t >= r.from && t < r.to)
    t += (f ? FAST : 1) / FPS
  }
  return out
}

let saved = null
const server = createServer((req, res) => {
  if (req.url === '/') { res.setHeader('content-type', 'text/html; charset=utf-8'); return res.end(ENCODER) }
  if (req.url === '/frames.json') return res.end(JSON.stringify(frames))
  if (req.url === '/times.json') return res.end(JSON.stringify(sourceTimes()))
  if (req.url.startsWith('/f/')) { try { const f = readFileSync(join(FRAMES, req.url.slice(3))); res.setHeader('content-type', 'image/jpeg'); return res.end(f) } catch { res.statusCode = 404; return res.end() } }
  if (req.url === '/upload') {
    const parts = []
    req.on('data', (d) => parts.push(d))
    req.on('end', () => {
      const all = Buffer.concat(parts)
      const hl = Number(req.headers['x-head-len']), dl = Number(req.headers['x-desc-len'])
      const head = JSON.parse(all.subarray(0, hl).toString('utf8'))
      const desc = all.subarray(hl, hl + dl)
      const data = all.subarray(hl + dl)
      mkdirSync(OUT_DIR, { recursive: true })
      saved = join(OUT_DIR, `UzBrias-demo-${LANG}.mp4`)
      writeFileSync(saved, mp4({ sizes: head.sizes, keys: head.keys, desc, data }))
      console.log('Video saved:', saved, `(${(head.sizes.length / FPS).toFixed(1)} s)`)
      res.end('ok')
    })
    return
  }
  res.statusCode = 404
  res.end()
})
await new Promise((r) => server.listen(0, '127.0.0.1', r))
const enc = await (await browser.newContext({ viewport: { width: 400, height: 300 } })).newPage()
await enc.goto(`http://127.0.0.1:${server.address().port}/`)
console.log(`frames: ${frames.length}, encoding…`)
const info = await enc.evaluate(() => window.encode()).catch((e) => (console.error('ENCODE ERROR:', e.message), null))
console.log('encoded:', info)
server.close()
await browser.close()
if (saved && !process.argv.includes('--keep-frames')) rmSync(FRAMES, { recursive: true, force: true })
