/** Короткая подпись ссылки: хост и путь, для PDF — «хост · PDF», для карточки лота — номер. */
export function shortUrl(u: string) {
  if (u.startsWith('/tenders/')) return decodeURIComponent(u.slice('/tenders/'.length))
  if (u.startsWith('/')) return u
  try {
    const url = new URL(u)
    const file = url.pathname.split('/').filter(Boolean).pop() ?? ''
    if (/\.pdf$/i.test(file)) return `${url.hostname} · PDF`
    return `${url.hostname}${url.pathname.length > 1 ? url.pathname.replace(/\/view$/, '') : ''}`
  } catch {
    return u
  }
}
