/**
 * Узбекская латиница по новой редакции алфавита: oʻ → ó, gʻ → ǵ, sh → ş, ch → ç.
 * Применяется ко всем узбекским текстам интерфейса и данных при выводе.
 * Не трогаем ссылки, пути, адреса и устоявшиеся иностранные слова и названия.
 */

/** Апострофы, которыми в источниках пишут oʻ / gʻ (‘ ʻ ' ` ’). */
const OG = /([OoGg])[‘ʻ'`’]/g
const SH = /([Ss])([Hh])/g
const CH = /([Cc])([Hh])/g

/** Токены, которые не меняются: ссылки, домены, пути, e-mail, идентификаторы с подчёркиванием. */
const PROTECTED = /^(?:https?:|www\.)|[/@_]|[A-Za-z]\.[A-Za-z]/
/** Иностранные слова и названия: benchmark, портал Shaffof Qurilish. */
const KEEP = /^(?:benchmark\w*|shaffof\w*)$/i

const og = (c: string) => ({ O: 'Ó', o: 'ó', G: 'Ǵ', g: 'ǵ' })[c] ?? c

function convertToken(t: string): string {
  if (PROTECTED.test(t)) return t
  const bare = t.replace(/^[^A-Za-z]+|[^A-Za-z‘ʻ'`’]+$/g, '')
  if (KEEP.test(bare)) return t
  return t
    .replace(OG, (_, c: string) => og(c))
    .replace(SH, (_, s: string) => (s === 'S' ? 'Ş' : 'ş'))
    .replace(CH, (_, c: string) => (c === 'C' ? 'Ç' : 'ç'))
}

/** Названия, которые пишутся как есть (портал «Shaffof Qurilish»). */
const NAMES = /(Shaffof Qurilish)/i

export function newAlphabet(s: string): string {
  return s
    .split(NAMES)
    .map((chunk, i) =>
      i % 2 === 1
        ? chunk
        : chunk
            .split(/(\s+)/)
            .map((part) => (/^\s+$/.test(part) || part === '' ? part : convertToken(part)))
            .join(''),
    )
    .join('')
}
