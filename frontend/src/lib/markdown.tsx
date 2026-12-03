import { Fragment, type ReactNode } from 'react'
import { Link } from 'react-router'
import { shortUrl } from './url'

/**
 * Минимальный markdown → React для ответов чата (без dangerouslySetInnerHTML):
 * заголовки, списки, таблицы, абзацы; жирный, курсив, `код`, ссылки, голые URL.
 * Номера лотов SYN-000748 и MC-293439 — ссылки на карточку лота, 9-значные ИНН — на карточку фирмы.
 * С `verify` (ответ готов) суммы ≥ 10 000, ИНН и номера лотов помечаются автопроверкой:
 * найденное в данных — штрихом маркера, не найденное — волнистым подчёркиванием.
 */

export interface Verify {
  unverified: string[]
  okTitle: string
  badTitle: string
}

const INLINE =
  /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\((?:https?:\/\/|\/)[^)\s]+\)|https?:\/\/[^\s)<>\]]+|\b(?:SYN|MC)-\d{3,}\b|\b\d{9}\b|\b\d{1,3}(?:[   ]\d{3})+\b|\b\d{5,}\b|(?<![*\w])[*_][^*_\s][^*_]*[*_](?![*\w]))/g

const squash = (s: string) => s.replace(/\s/g, '')

function Checked({ raw, v, children }: { raw: string; v?: Verify | null; children: ReactNode }) {
  if (!v) return <>{children}</>
  const bad = v.unverified.some((u) => squash(u) === squash(raw))
  return bad ? (
    <span className="underline decoration-stamp decoration-wavy decoration-1 underline-offset-4" title={v.badTitle}>
      {children}
    </span>
  ) : (
    <span className="fact" title={v.okTitle}>
      {children}
    </span>
  )
}

function inline(text: string, key: string, v?: Verify | null): ReactNode[] {
  const out: ReactNode[] = []
  let last = 0
  let i = 0
  for (const m of text.matchAll(INLINE)) {
    const tok = m[0]
    const at = m.index ?? 0
    if (at > last) out.push(text.slice(last, at))
    const k = `${key}-${i++}`
    if (tok.startsWith('**')) out.push(<strong key={k}>{inline(tok.slice(2, -2), k, v)}</strong>)
    else if (tok.startsWith('`')) out.push(<code key={k} className="ident bg-subtle px-1">{tok.slice(1, -1)}</code>)
    else if (tok.startsWith('[')) {
      const mm = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(tok)!
      out.push(<A key={k} href={mm[2]}>{mm[1]}</A>)
    } else if (tok.startsWith('http')) {
      const clean = tok.replace(/[.,;:]+$/, '')
      out.push(<A key={k} href={clean}>{shortUrl(clean)}</A>)
      if (clean.length < tok.length) out.push(tok.slice(clean.length))
    } else if (/^(SYN|MC)-/.test(tok))
      out.push(
        <Checked key={k} raw={tok} v={v}>
          <A href={`/tenders/${tok}`}>
            <span className="ident">{tok}</span>
          </A>
        </Checked>,
      )
    else if (/^\d{9}$/.test(tok))
      out.push(
        <Checked key={k} raw={tok} v={v}>
          <A href={`/companies/${tok}`}>
            <span className="ident">{tok}</span>
          </A>
        </Checked>,
      )
    else if (/^\d/.test(tok)) {
      if (Number(tok.replace(/\D/g, '')) >= 10000)
        out.push(
          <Checked key={k} raw={tok} v={v}>
            <span className="num whitespace-nowrap">{tok}</span>
          </Checked>,
        )
      else out.push(tok)
    } else out.push(<em key={k}>{tok.slice(1, -1)}</em>)
    last = at + tok.length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

export function A({ href, children }: { href: string; children: ReactNode }) {
  const cls = 'font-medium text-primary underline decoration-primary/40 underline-offset-2 hover:decoration-primary'
  if (href.startsWith('/'))
    return (
      <Link to={href} className={cls}>
        {children}
      </Link>
    )
  return (
    <a href={href} target="_blank" rel="noreferrer" className={`${cls} break-all`}>
      {children}
    </a>
  )
}

const LIST = /^\s*([-*•]|\d+[.)])\s+/

export function Markdown({ text, verify }: { text: string; verify?: Verify | null }) {
  const lines = text.replace(/\r\n/g, '\n').split('\n')
  const blocks: ReactNode[] = []
  let i = 0
  let n = 0
  while (i < lines.length) {
    const line = lines[i]
    const key = `b${n++}`
    if (/^```/.test(line)) {
      const body: string[] = []
      i++
      while (i < lines.length && !/^```/.test(lines[i])) body.push(lines[i++])
      i++
      blocks.push(
        <pre key={key} className="ident overflow-x-auto border bg-subtle p-3 text-[0.8125rem]">
          <code>{body.join('\n')}</code>
        </pre>,
      )
      continue
    }
    const h = /^(#{1,4})\s+(.*)$/.exec(line)
    if (h) {
      blocks.push(
        <p key={key} className="pt-1 text-[1.0625rem] font-semibold">
          {inline(h[2], key, verify)}
        </p>,
      )
      i++
      continue
    }
    if (/^\s*\|.*\|\s*$/.test(line)) {
      const rows: string[][] = []
      const align: ('l' | 'r')[] = []
      while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) {
        const cells = lines[i].trim().slice(1, -1).split('|').map((c) => c.trim())
        if (cells.every((c) => /^:?-{2,}:?$/.test(c))) cells.forEach((c, j) => (align[j] = c.endsWith(':') ? 'r' : 'l'))
        else rows.push(cells)
        i++
      }
      const [head, ...body] = rows
      blocks.push(
        <div key={key} className="overflow-x-auto border bg-paper">
          <table className="data-table">
            <thead>
              <tr>
                {head.map((c, j) => (
                  <th key={j} className={align[j] === 'r' ? 'r' : undefined}>
                    {inline(c, `${key}h${j}`, verify)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {body.map((r, ri) => (
                <tr key={ri}>
                  {r.map((c, j) => (
                    <td key={j} className={align[j] === 'r' ? 'r num' : undefined}>
                      {inline(c, `${key}r${ri}c${j}`, verify)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      )
      continue
    }
    if (LIST.test(line)) {
      const ordered = /^\s*\d+[.)]/.test(line)
      const items: string[] = []
      while (i < lines.length && LIST.test(lines[i])) {
        items.push(lines[i].replace(LIST, ''))
        i++
        while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !LIST.test(lines[i])) items[items.length - 1] += ` ${lines[i++].trim()}`
      }
      const Tag = ordered ? 'ol' : 'ul'
      blocks.push(
        <Tag key={key} className={ordered ? 'list-decimal space-y-1 pl-5 marker:font-mono marker:text-muted-foreground' : 'list-[square] space-y-1 pl-5 marker:text-muted-foreground'}>
          {items.map((it, j) => (
            <li key={j}>{inline(it, `${key}-${j}`, verify)}</li>
          ))}
        </Tag>,
      )
      continue
    }
    if (!line.trim()) {
      i++
      continue
    }
    // первая строка уходит в абзац всегда — иначе недописанная строка таблицы («| a | b») зациклит разбор
    const para: string[] = [lines[i++]]
    while (i < lines.length && lines[i].trim() && !/^(```|#{1,4}\s|\s*\||\s*([-*•]|\d+[.)])\s+)/.test(lines[i])) para.push(lines[i++])
    blocks.push(
      <p key={key}>
        {para.map((p, j) => (
          <Fragment key={j}>
            {j > 0 && <br />}
            {inline(p, `${key}-${j}`, verify)}
          </Fragment>
        ))}
      </p>,
    )
  }
  return <div className="flex flex-col gap-3 text-[0.9375rem] leading-relaxed">{blocks}</div>
}
