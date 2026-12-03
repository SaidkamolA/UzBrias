// Узбекский словарь — в новой латинице (проект алфавита): ş, ç, ó, ğ вместо sh, ch, o‘, g‘.
// Падает, если в строках uz.ts / datatext.ts / index.html остались старые o‘ g‘ (с любым апострофом)
// или sh / ch. Комментарии, ссылки, код с «_» и термины (SHAP, Shift) не проверяются.
import { readFileSync } from 'node:fs'

const FILES = ['src/i18n/uz.ts', 'src/lib/datatext.ts', 'index.html']
const OLD = /[OoGg][‘ʻ`’'](?=[a-z])|\b\w*(?:sh|ch|Sh|Ch|SH|CH)\w*\b/g
const SKIP = /https?:\/\/\S+|`[^`]*`|\{[^}]*\}|\b[A-Za-z]+_\w+\b|\b(?:Tree)?SHAP\b|\bShift\b|\bbenchmark\b/g
// в datatext проверяем только строки на узбекском (переводы и шаблоны), а не код
const UZ_LINE = /[ŞşÇçÓóĞğ]|=> `|: '[A-Z][a-z]/
let errors = 0
for (const f of FILES) {
  readFileSync(new URL(`../${f}`, import.meta.url), 'utf8')
    .split('\n')
    .forEach((line, i) => {
      const t = line.trim()
      if (t.startsWith('*') || t.startsWith('//') || t.startsWith('/*')) return
      if (f.endsWith('datatext.ts') && !UZ_LINE.test(line)) return
      // в datatext ключи словарей — русские; смотрим только значения после «:» или «=>»
      const body = f === 'index.html' ? (line.match(/\/ ([^"]+)"/)?.[1] ?? '') : f.endsWith('datatext.ts') ? line.split(/:\s|=>\s/).slice(1).join(' ') : line.replace(/^\s*'[^']+':/, '')
      for (const m of body.replace(SKIP, ' ').matchAll(OLD)) {
        console.error(`${f}:${i + 1}: «${m[0]}» — в новой латинице пишите ş, ç, ó, ğ`)
        errors++
      }
    })
}
if (errors) {
  console.error(`\n${errors} мест со старой латиницей`)
  process.exit(1)
}
console.log('uz: новая латиница в порядке (ş, ç, ó, ğ)')
