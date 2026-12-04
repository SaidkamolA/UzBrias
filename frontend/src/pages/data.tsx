/**
 * Загрузка новых данных в базу: ZIP с CSV-таблицами или один CSV → POST /data/import → ход и отчёт
 * (GET /data/import/status). Проверка, слияние без дублей и пересчёт баллов идут на сервере.
 */
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { AlertTriangle, BrainCircuit, CheckCircle2, DatabaseZap, FileUp, Loader2, XCircle } from 'lucide-react'
import { apiGet, apiUpload } from '@/api/client'
import { ApiError } from '@/api/types'
import { Page, PageHeader, Section } from '@/components/app/kit'
import { PlainNote } from '@/components/app/plain'
import { btnPrimary, btnSecondary } from '@/lib/ui'
import { useI18n, type DictKey } from '@/i18n'

type TableInfo = { incoming: number; added: number; updated: number; replaced_rows: number; total: number }
type Status = {
  state: 'idle' | 'running' | 'done' | 'rejected' | 'error'
  step?: 'read' | 'validate' | 'write' | 'rescore'
  file?: string
  size_mb?: number
  dry_run?: boolean
  error?: string
  report?: { ok: boolean; tables: Record<string, TableInfo>; errors: string[]; warnings: string[]; backup: string | null;
    rescored: boolean; seconds: number }
}

const STEPS = ['read', 'validate', 'write', 'rescore'] as const

export default function DataImport() {
  const { t } = useI18n()
  const [file, setFile] = useState<File | null>(null)
  const [dry, setDry] = useState(true)
  const [st, setSt] = useState<Status | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const timer = useRef<number | undefined>(undefined)

  const poll = async () => {
    try {
      const s = await apiGet<Status>('/data/import/status')
      setSt(s)
      if (s.state === 'running') timer.current = window.setTimeout(poll, 1000)
    } catch {
      timer.current = window.setTimeout(poll, 3000)
    }
  }
  useEffect(() => {
    poll()
    return () => window.clearTimeout(timer.current)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const send = async () => {
    if (!file) return
    setErr(null)
    try {
      setSt(await apiUpload<Status>('/data/import', file, { dry_run: dry }))
      window.clearTimeout(timer.current)
      timer.current = window.setTimeout(poll, 600)
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : String(e))
    }
  }

  const running = st?.state === 'running'
  const rep = st?.report
  const cur = STEPS.indexOf(st?.step ?? 'read')

  return (
    <Page>
      <PageHeader icon={DatabaseZap} title={t('data.title')} lead={t('data.lead')} />
      <PlainNote>{t('data.plain')}</PlainNote>
      <Link to="/analyze" className={`${btnSecondary} mt-4`}>
        <BrainCircuit className="size-4" aria-hidden />
        {t('data.analyze')}
      </Link>

      <Section title={t('data.how')} card>
        <ol className="flex max-w-3xl list-decimal flex-col gap-1.5 pl-5 text-[0.9375rem]">
          {(['how1', 'how2', 'how3', 'how4'] as const).map((k) => <li key={k}>{t(`data.${k}` as DictKey)}</li>)}
        </ol>
      </Section>

      <Section title={t('data.upload')} card>
        <div className="flex flex-col gap-4">
          <label className="flex cursor-pointer flex-col items-start gap-2 rounded-xl border-2 border-dashed border-input bg-paper px-5 py-6 hover:border-primary">
            <FileUp className="size-6 text-primary" aria-hidden />
            <span className="font-semibold">{file ? file.name : t('data.pick')}</span>
            <span className="text-sm text-muted-foreground">
              {file ? `${(file.size / 2 ** 20).toFixed(1)} ${t('data.mb')}` : t('data.pick_hint')}
            </span>
            <input type="file" accept=".zip,.csv" className="sr-only" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          </label>
          <label className="flex items-center gap-2 text-[0.9375rem]">
            <input type="checkbox" checked={dry} onChange={(e) => setDry(e.target.checked)} className="size-4" />
            {t('data.dry')}
          </label>
          <div>
            <button type="button" className={btnPrimary} onClick={send} disabled={!file || running}>
              {running ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <FileUp className="size-4" aria-hidden />}
              {dry ? t('data.check') : t('data.send')}
            </button>
          </div>
          {err && <p role="alert" className="text-sm font-medium text-destructive">{err}</p>}
        </div>
      </Section>

      {st && st.state !== 'idle' && (
        <Section
          title={t('data.result')}
          card
          aside={st.file && <span className="text-sm text-muted-foreground">{st.file} · {st.size_mb} {t('data.mb')}</span>}
        >
          <div aria-live="polite" className="flex flex-col gap-4">
            {running && (
              <ol className="flex flex-wrap gap-2">
                {STEPS.filter((s) => !(st.dry_run && (s === 'write' || s === 'rescore'))).map((s, i) => (
                  <li
                    key={s}
                    className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-sm ${
                      i < cur ? 'border-emerald-300 bg-emerald-50 text-emerald-800' : i === cur ? 'border-primary bg-primary/10 font-semibold text-primary' : 'text-muted-foreground'
                    }`}
                  >
                    {i === cur ? <Loader2 className="size-3.5 animate-spin" aria-hidden /> : i < cur ? <CheckCircle2 className="size-3.5" aria-hidden /> : null}
                    {t(`data.step_${s}` as DictKey)}
                  </li>
                ))}
              </ol>
            )}
            {st.state === 'done' && (
              <p className="flex items-center gap-2 font-semibold text-emerald-700">
                <CheckCircle2 className="size-5" aria-hidden />
                {st.dry_run ? t('data.ok_dry') : t('data.ok')} ({rep?.seconds} {t('data.sec')})
              </p>
            )}
            {st.state === 'rejected' && (
              <p className="flex items-center gap-2 font-semibold text-destructive">
                <XCircle className="size-5" aria-hidden />
                {t('data.rejected')}
              </p>
            )}
            {st.state === 'error' && (
              <p className="flex flex-wrap items-center gap-2 font-semibold text-destructive">
                <XCircle className="size-5" aria-hidden />
                {t('data.failed')}: <span className="font-mono text-sm font-normal">{st.error}</span>
              </p>
            )}

            {rep && Object.keys(rep.tables).length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[560px] text-sm">
                  <thead>
                    <tr className="border-b text-left text-muted-foreground">
                      {(['table', 'incoming', 'added', 'updated', 'replaced', 'total'] as const).map((c) => (
                        <th key={c} className={`py-2 pr-4 font-semibold ${c === 'table' ? '' : 'text-right'}`}>
                          {t(`data.col_${c}` as DictKey)}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(rep.tables).map(([name, x]) => (
                      <tr key={name} className="border-b last:border-0">
                        <td className="py-2 pr-4 font-mono">{name}.csv</td>
                        {[x.incoming, x.added, x.updated, x.replaced_rows, x.total].map((v, i) => (
                          <td key={i} className="num py-2 pr-4 text-right">{v.toLocaleString('ru-RU')}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {rep && rep.errors.length > 0 && (
              <div>
                <p className="mb-1 font-semibold">{t('data.errors')}</p>
                <ul className="list-disc pl-5 text-sm text-destructive">{rep.errors.map((e, i) => <li key={i}>{e}</li>)}</ul>
              </div>
            )}
            {rep && rep.warnings.length > 0 && (
              <div>
                <p className="mb-1 flex items-center gap-1.5 font-semibold">
                  <AlertTriangle className="size-4 text-amber-600" aria-hidden />
                  {t('data.warnings')}
                </p>
                <ul className="list-disc pl-5 text-sm">{rep.warnings.map((w, i) => <li key={i}>{w}</li>)}</ul>
              </div>
            )}
            {rep?.backup && (
              <p className="text-sm text-muted-foreground">
                {t('data.backup')}: <span className="font-mono">{rep.backup}</span>
              </p>
            )}
          </div>
        </Section>
      )}
    </Page>
  )
}
