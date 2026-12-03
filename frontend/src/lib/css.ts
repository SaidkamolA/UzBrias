/** Читает CSS-переменную темы (для canvas-графа, где нельзя использовать var()). */
export function cssVar(name: string): string {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim()
}
