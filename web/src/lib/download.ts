import Papa from 'papaparse'

export function downloadCsv(filename: string, rows: Record<string, unknown>[]) {
  const csv = Papa.unparse(
    rows.map((r) =>
      Object.fromEntries(
        Object.entries(r).map(([k, v]) => [k, Array.isArray(v) ? v.join(' | ') : v !== null && typeof v === 'object' ? JSON.stringify(v) : v]),
      ),
    ),
  )
  // BOM — чтобы Excel корректно открыл кириллицу
  const blob = new Blob(['﻿' + csv], { type: 'text/csv;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
