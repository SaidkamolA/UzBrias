import { Fragment, type ReactNode } from 'react'
import { Link } from 'react-router'

/**
 * Минимальный markdown → React для ответов агента (без dangerouslySetInnerHTML):
 * заголовки, списки, таблицы, блоки кода, абзацы; жирный, курсив, `код`, ссылки, голые URL.
 * ID лотов MC-123456 превращаются в ссылки на карточку лота.
 */

const INLINE = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\((?:https?:\/\/|\/)[^)\s]+\)|https?:\/\/[^\s)<>\]]+|\bMC-\d{5,}\b|(?<![*\w])\*[^*\s][^*]*\*(?!\*))/g

function inline(text: string, key = ''): ReactNode[] {
  const out: ReactNode[] = []
  let last = 0
  let i = 0
  for (const m of text.matchAll(INLINE)) {
    const tok = m[0]
    const at = m.index ?? 0
    if (at > last) out.push(text.slice(last, at))
    const k = `${key}-${i++}`
    if (tok.startsWith('**')) out.push(<strong key={k}>{inline(tok.slice(2, -2), k)}</strong>)
    else if (tok.startsWith('`')) out.push(<code key={k} className="rounded-md bg-tile px-1.5 py-0.5 text-[0.85em]">{tok.slice(1, -1)}</code>)
    else if (tok.startsWith('[')) {
      const mm = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(tok)!
      out.push(<A key={k} href={mm[2]}>{mm[1]}</A>)
    } else if (tok.startsWith('http')) {
      const clean = tok.replace(/[.,;:]+$/, '')
      out.push(<A key={k} href={clean}>{shortUrl(clean)}</A>)
      if (clean.length < tok.length) out.push(tok.slice(clean.length))
    } else if (tok.startsWith('MC-')) {
      out.push(
        <Link key={k} to={`/tenders/${tok}`} className="font-medium text-primary underline-offset-2 hover:underline">
          {tok}
        </Link>,
      )
    } else if (tok.startsWith('*')) out.push(<em key={k}>{tok.slice(1, -1)}</em>)
    last = at + tok.length
  }
  if (last < text.length) out.push(text.slice(last))
  return out
}

export function shortUrl(u: string) {
  try {
    const url = new URL(u)
    const file = url.pathname.split('/').filter(Boolean).pop() ?? ''
    if (/\.pdf$/i.test(file)) return `${url.hostname} · PDF`
    return `${url.hostname}${url.pathname.length > 1 ? url.pathname.replace(/\/view$/, '') : ''}`
  } catch {
    return u
  }
}

function A({ href, children }: { href: string; children: ReactNode }) {
  if (href.startsWith('/'))
    return (
      <Link to={href} className="font-medium text-primary underline-offset-2 hover:underline">
        {children}
      </Link>
    )
  return (
    <a href={href} target="_blank" rel="noreferrer" className="font-medium break-all text-primary underline-offset-2 hover:underline">
      {children}
    </a>
  )
}

export function Markdown({ text }: { text: string }) {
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
        <pre key={key} className="overflow-x-auto rounded-lg bg-tile p-3 text-[0.8125rem]">
          <code>{body.join('\n')}</code>
        </pre>,
      )
      continue
    }
    const h = /^(#{1,4})\s+(.*)$/.exec(line)
    if (h) {
      blocks.push(
        <p key={key} className="pt-1 text-[0.9375rem] font-semibold">
          {inline(h[2], key)}
        </p>,
      )
      i++
      continue
    }
    if (/^\s*\|.*\|\s*$/.test(line)) {
      const rows: string[][] = []
      while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) {
        const cells = lines[i].trim().slice(1, -1).split('|').map((c) => c.trim())
        if (!cells.every((c) => /^:?-{2,}:?$/.test(c))) rows.push(cells)
        i++
      }
      const [head, ...body] = rows
      blocks.push(
        <div key={key} className="overflow-x-auto">
          <table className="tabular w-full border-separate border-spacing-0 text-[0.8125rem]">
            <thead>
              <tr>
                {head.map((c, j) => (
                  <th key={j} className="bg-tile px-3 py-2 text-left font-medium text-muted-foreground first:rounded-l-lg last:rounded-r-lg">
                    {inline(c, `${key}h${j}`)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {body.map((r, ri) => (
                <tr key={ri} className="[&:not(:last-child)>td]:border-b">
                  {r.map((c, j) => (
                    <td key={j} className="px-3 py-2 align-top">
                      {inline(c, `${key}r${ri}c${j}`)}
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
    if (/^\s*([-*•]|\d+[.)])\s+/.test(line)) {
      const ordered = /^\s*\d+[.)]/.test(line)
      const items: string[] = []
      while (i < lines.length && /^\s*([-*•]|\d+[.)])\s+/.test(lines[i])) {
        items.push(lines[i].replace(/^\s*([-*•]|\d+[.)])\s+/, ''))
        i++
        while (i < lines.length && /^\s{2,}\S/.test(lines[i]) && !/^\s*([-*•]|\d+[.)])\s+/.test(lines[i])) items[items.length - 1] += ` ${lines[i++].trim()}`
      }
      const Tag = ordered ? 'ol' : 'ul'
      blocks.push(
        <Tag key={key} className={ordered ? 'list-decimal space-y-1.5 pl-5' : 'space-y-1.5 pl-1'}>
          {items.map((it, j) => (
            <li key={j} className={ordered ? 'pl-1' : 'flex gap-2.5'}>
              {!ordered && <span className="mt-[0.6em] size-1.5 shrink-0 rounded-full bg-primary/70" />}
              <span>{inline(it, `${key}-${j}`)}</span>
            </li>
          ))}
        </Tag>,
      )
      continue
    }
    if (!line.trim()) {
      i++
      continue
    }
    // первая строка уходит в абзац всегда — иначе недописанная при стриме строка таблицы («| a | b») зациклит разбор
    const para: string[] = [lines[i++]]
    while (i < lines.length && lines[i].trim() && !/^(```|#{1,4}\s|\s*\||\s*([-*•]|\d+[.)])\s+)/.test(lines[i])) para.push(lines[i++])
    blocks.push(
      <p key={key}>
        {para.map((p, j) => (
          <Fragment key={j}>
            {j > 0 && <br />}
            {inline(p, `${key}-${j}`)}
          </Fragment>
        ))}
      </p>,
    )
  }
  return <div className="flex flex-col gap-3 text-[0.9375rem] leading-relaxed">{blocks}</div>
}
