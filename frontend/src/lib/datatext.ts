/**
 * Тексты из данных (регионы, категории, названия лотов, сигналы, доказательства) приходят из API
 * по-русски или на узбекской кириллице. Для узбекского интерфейса переводим их на латиницу:
 * 1) справочники — по словарю; 2) сгенерированные бэкендом фразы — по шаблонам (числа, ИНН и ссылки
 * сохраняются); 3) остальная кириллица — транслитерация по правилам узбекского латинского алфавита.
 */


const REGIONS: Record<string, string> = {
  'Самаркандская область': 'Samarqand viloyati',
  'Республика Каракалпакстан': 'Qoraqalpoğiston Respublikasi',
  'Ташкентская область': 'Toşkent viloyati',
  'Андижанская область': 'Andijon viloyati',
  'Кашкадарьинская область': 'Qaşqadaryo viloyati',
  'Ферганская область': 'Farğona viloyati',
  'Наманганская область': 'Namangan viloyati',
  'Хорезмская область': 'Xorazm viloyati',
  'Бухарская область': 'Buxoro viloyati',
  'Сурхандарьинская область': 'Surxondaryo viloyati',
  'Навоийская область': 'Navoiy viloyati',
  'Джизакская область': 'Jizzax viloyati',
  'Сырдарьинская область': 'Sirdaryo viloyati',
  'город Ташкент': 'Toşkent şahri',
  'Республиканские межрайоны': 'Respublika tumanlararo',
}

const CATEGORIES: Record<string, string> = {
  'Текущий ремонт': 'Joriy ta’mirlaş',
  'Капитальный ремонт': 'Kapital ta’mirlaş',
  Ремонт: 'Ta’mirlaş',
  Реконструкция: 'Rekonstruksiya',
  Строительство: 'Quriliş',
  Модернизация: 'Modernizatsiya',
}

const STATS: Record<string, string> = { Минимум: 'minimumi', Максимум: 'maksimumi', Среднее: 'órtaçasi', Медиана: 'medianasi' }
const SCREENS: Record<string, string> = {
  'коэффициент вариации': 'variatsiya koeffitsiyenti',
  асимметрия: 'asimmetriya',
  'абсолютный разрыв': 'mutlaq farq',
  'разрыв к отклонению проигравших': 'farqning yutqazganlar oğişiga nisbati',
  'разрыв к среднему шагу': 'farqning órtaça qadamga nisbati',
  'разрыв к шагу проигравших': 'farqning yutqazganlar qadamiga nisbati',
  'разрыв к минимуму, %': 'farqning minimumga nisbati, %',
  'размах к минимуму': 'kenglikning minimumga nisbati',
  'статистика Колмогорова по авторам': 'mualliflar bóyiça Kolmogorov statistikasi',
}

type Rule = [RegExp, (...m: string[]) => string]

/** Шаблоны фраз бэкенда (bidrig/real_scoring.py, bidrig/coalitions.py, bidrig/benchmark.py). */
const RULES: Rule[] = [
  [/^Нет подтверждённого полного комплекта заявок и результата для этой когорты\.$/, () => 'Uşbu kogorta uçun takliflarning tasdiqlangan tóliq tóplami va natijasi yóq.'],
  [/^Проверочный лот вне когорты (\d+) года\.$/, (y) => `${y}-yil kogortasidan taşqari nazorat loti.`],
  [/^Положительных вкладов нет\.$/, () => 'Ijobiy hissalar yóq.'],
  [
    /^Группа (\S+) встречалась в (\d+) лотах\. Одинаковые роли победителя и участника на старте — в (\d+), полный состав у одного заказчика — в (\d+)\.$/,
    (g, n, a, b) =>
      `${g} guruhi ${n} ta lotda uçragan. Ğolib va boşlanğiç narxdagi iştirokçi rollari bir xil — ${a} tasida, bitta buyurtmaçida tóliq tarkib — ${b} tasida.`,
  ],
  [/^Допущенная проигравшая заявка равна стартовой цене при более дешёвой победной\.$/, () => 'Ruxsat etilgan yutqazgan taklif boşlanğiç narxga teng, ğolib taklif esa arzonroq.'],
  [/^Этот состав встречался ранее у того же заказчика в (\d+) лотах сегмента\.$/, (n) => `Bu tarkib avval xuddi şu buyurtmaçida segmentning ${n} ta lotida uçragan.`],
  [/^В последовательных результатах каждый участник состава выиграл один раз\.$/, () => 'Ketma-ket natijalarda tarkibdagi har bir iştirokçi bir martadan yutgan.'],
  [
    /^Разрыв между резервом и победителем выше медианы предыдущих лотов сегмента на ([\d.,]+) п\. п\.$/,
    (x) => `Zaxira va ğolib órtasidagi farq segmentning oldingi lotlari medianasidan ${x} f.p. yuqori.`,
  ],
  [/^Компания уже выигрывала у заказчика в (\d+) предыдущих лотах выборки\.$/, (n) => `Kompaniya uşbu buyurtmaçida tanlovning oldingi ${n} ta lotida ğolib bólgan.`],
  [
    /^Победитель из другого региона повторно выиграл у заказчика, доля приезжих среди прежних победителей с известным регионом ([\d.,]+)%\.$/,
    (x) => `Boşqa hududdan kelgan ğolib buyurtmaçida yana yutgan; hududi ma’lum oldingi ğoliblar orasida kelganlar uluşi ${x}%.`,
  ],
  [/^Совместных лотов с допущенными ставками — (\d+)\.$/, (n) => `Ruxsat etilgan takliflar bilan qóşma lotlar — ${n}.`],
  [
    /^У одного заказчика (.+?) выигрывал, а (.+?) подавал стартовую цену в (\d+) лотах\.$/,
    (a, b, n) => `Bitta buyurtmaçida ${n} ta lotda ${a} yutgan, ${b} esa boşlanğiç narxni bergan.`,
  ],
  [/^Только этот состав у одного заказчика — (\d+) лот\(а\)\.$/, (n) => `Bitta buyurtmaçida faqat şu tarkib — ${n} ta lot.`],
  [
    /^В (\d+) совместных лотах есть ценовой разброс\. Скор бустинга по ним ([\d.,]+), вклад в балл группы ([\d.,]+)\.$/,
    (n, s, c) => `${n} ta qóşma lotda narxlar tarqoqligi bor. Ular bóyiça busting skori ${s}, guruh balliga hissasi ${c}.`,
  ],
  [
    /^(Минимум|Максимум|Среднее|Медиана) по совместным лотам — (.+)$/,
    (st, sc) => `Qóşma lotlar bóyiça ${SCREENS[sc] ?? translit(sc)} ${STATS[st] ?? translit(st)}`,
  ],
  [/^Состав фирм не опубликован\. В Италии все конкурентные строки имеют idfirm_=0\.$/, () => 'Firmalar tarkibi e’lon qilinmagan. Italiyada barça raqobatli qatorlarda idfirm_=0.'],
]

/* ------------------------------------------------------------------------------------------
 * Транслитерация узбекской кириллицы в латиницу
 * ---------------------------------------------------------------------------------------- */

const MAP: Record<string, string> = {
  а: 'a', б: 'b', в: 'v', г: 'g', д: 'd', ё: 'yo', ж: 'j', з: 'z', и: 'i', й: 'y', к: 'k', л: 'l', м: 'm', н: 'n',
  о: 'o', п: 'p', р: 'r', с: 's', т: 't', у: 'u', ф: 'f', х: 'x', ч: 'ç', ш: 'ş', щ: 'ş', ъ: '’', ы: 'i', ь: '',
  э: 'e', ю: 'yu', я: 'ya', ў: 'ó', қ: 'q', ғ: 'ğ', ҳ: 'h',
}
const VOWELS = new Set('аеёиоуўэюяыaeiou'.split(''))
const isCyr = (c: string | undefined) => !!c && /[Ѐ-ӿ]/.test(c)
const isUpper = (c: string | undefined) => !!c && c !== c.toLowerCase()
const isLetter = (c: string | undefined) => !!c && c.toLowerCase() !== c.toUpperCase()

export function translit(s: string): string {
  let out = ''
  for (let i = 0; i < s.length; i++) {
    const ch = s[i]
    if (!isCyr(ch)) {
      out += ch
      continue
    }
    const lo = ch.toLowerCase()
    const prev = s[i - 1]?.toLowerCase()
    let lat: string
    if (lo === 'е') lat = !isLetter(prev) || VOWELS.has(prev!) || prev === 'ъ' || prev === 'ь' ? 'ye' : 'e'
    else if (lo === 'ц') lat = !isLetter(prev) || !VOWELS.has(prev!) ? 's' : 'ts'
    else lat = MAP[lo] ?? ch
    if (isUpper(ch) && lat) {
      // слово целиком прописными («ЖХХ») — всё прописными, иначе только первая буква
      const allCaps = isUpper(s[i + 1]) || (isUpper(s[i - 1]) && !isLetter(s[i + 1]))
      lat = allCaps ? lat.toUpperCase() : lat[0].toUpperCase() + lat.slice(1)
    }
    out += lat
  }
  return out
}

/* ------------------------------------------------------------------------------------------ */

const URL_TAIL = /(\s+https?:\/\/\S+)$/

function translateSentence(s: string): string | null {
  for (const [re, fn] of RULES) {
    const m = s.match(re)
    if (m) return fn(...m.slice(1))
  }
  return null
}

/** Текст из данных на узбекской латинице. */
export function toUz(s: string): string {
  const trimmed = s.trim()
  if (REGIONS[trimmed]) return REGIONS[trimmed]
  if (CATEGORIES[trimmed]) return CATEGORIES[trimmed]
  if (!/[Ѐ-ӿ]/.test(s)) return s
  // хвостовая ссылка на протокол сохраняется как есть
  const url = trimmed.match(URL_TAIL)?.[1] ?? ''
  const body = url ? trimmed.slice(0, -url.length) : trimmed
  const whole = translateSentence(body)
  if (whole !== null) return whole + url
  // несколько фраз подряд: «Группа … лотах. Одинаковые …» обрабатываются целиком выше,
  // здесь — по предложениям, чтобы не потерять известные шаблоны внутри длинного текста
  const parts = body.split(/(?<=\.)\s+(?=[А-ЯЁ])/)
  if (parts.length > 1) {
    const tr = parts.map((p) => translateSentence(p))
    if (tr.some((x) => x !== null)) return tr.map((x, i) => x ?? translit(parts[i])).join(' ') + url
  }
  return translit(body) + url
}

/** Перевод текста данных под язык интерфейса (для ru — без изменений). */
export function dataText(s: string, lang: string): string
export function dataText(s: string | null | undefined, lang: string): string | null | undefined
export function dataText(s: string | null | undefined, lang: string) {
  if (s === null || s === undefined || lang !== 'uz') return s
  return normUz(toUz(s))
}

/* Новая латиница (проект алфавита): sh → ş, ch → ç, o‘ → ó, g‘ → ğ. */
const NEW_LETTERS: [RegExp, string][] = [
  [/O‘/g, 'Ó'],
  [/o‘/g, 'ó'],
  [/G‘/g, 'Ğ'],
  [/g‘/g, 'ğ'],
  [/SH/g, 'Ş'],
  [/Sh/g, 'Ş'],
  [/sh/g, 'ş'],
  [/CH/g, 'Ç'],
  [/Ch/g, 'Ç'],
  [/ch/g, 'ç'],
]
/** Не трогаем: ссылки, код, идентификаторы с «_», номера лотов и термины (SHAP, Shift). */
const KEEP_RE = /(https?:\/\/\S+|`[^`]*`|\b[A-Za-z]+_[\w]+\b|\b[A-Z]+-\d+\b|\b(?:Tree)?SHAP\b|\bShift\b)/

/** Узбекский текст из данных и ответов — в новой латинице; старые o‘/g‘ с любым апострофом (ʻ ' ` ’) тоже. */
export function normUz(s: string): string {
  return s
    .split(KEEP_RE)
    .map((part, i) =>
      i % 2 ? part : NEW_LETTERS.reduce((acc, [re, to]) => acc.replace(re, to), part.replace(/([OoGg])[ʻ'`’]/g, '$1‘')),
    )
    .join('')
}
