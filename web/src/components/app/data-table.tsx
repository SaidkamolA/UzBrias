import { useState, type ReactNode } from 'react'
import {
  flexRender,
  getCoreRowModel,
  getPaginationRowModel,
  getSortedRowModel,
  useReactTable,
  type ColumnDef,
  type SortingState,
} from '@tanstack/react-table'
import { ArrowDown, ArrowUp, ChevronLeft, ChevronRight, ChevronsUpDown } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useI18n } from '@/i18n'
import { fmtInt } from '@/lib/format'
import { cn } from '@/lib/utils'

export interface ColumnMeta {
  align?: 'left' | 'right'
  className?: string
}

/** Таблица на TanStack Table: сортировка по клику на заголовок, постраничный вывод, клик по строке. */
export function DataTable<T>({
  data,
  columns,
  onRowClick,
  pageSize = 25,
  initialSorting = [],
  empty,
  dense = false,
  getRowClassName,
}: {
  data: T[]
  columns: ColumnDef<T, any>[]
  onRowClick?: (row: T) => void
  pageSize?: number | null
  initialSorting?: SortingState
  empty?: ReactNode
  dense?: boolean
  getRowClassName?: (row: T) => string | undefined
}) {
  const { t, locale } = useI18n()
  const [sorting, setSorting] = useState<SortingState>(initialSorting)
  const table = useReactTable({
    data,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    ...(pageSize ? { getPaginationRowModel: getPaginationRowModel() } : {}),
    initialState: pageSize ? { pagination: { pageSize, pageIndex: 0 } } : undefined,
    autoResetPageIndex: true,
  })
  const rows = table.getRowModel().rows
  const pages = table.getPageCount()

  return (
    <div className="flex min-w-0 flex-col gap-3">
      <div className="overflow-hidden rounded-md border">
      <Table className="tabular border-separate border-spacing-0">
        <TableHeader className="[&_tr]:border-b-0">
          {table.getHeaderGroups().map((hg) => (
            <TableRow key={hg.id} className="hover:bg-transparent">
              {hg.headers.map((h) => {
                const meta = h.column.columnDef.meta as ColumnMeta | undefined
                const sorted = h.column.getIsSorted()
                const canSort = h.column.getCanSort()
                return (
                  <TableHead
                    key={h.id}
                    className={cn(
                      'h-9 border-b bg-accent/70 px-3 text-xs font-semibold whitespace-nowrap text-accent-foreground first:pl-4 last:pr-4',
                      meta?.align === 'right' && 'text-right',
                      meta?.className,
                    )}
                    aria-sort={sorted === 'asc' ? 'ascending' : sorted === 'desc' ? 'descending' : undefined}
                  >
                    {h.isPlaceholder ? null : canSort ? (
                      <button
                        type="button"
                        onClick={h.column.getToggleSortingHandler()}
                        className={cn(
                          'inline-flex items-center gap-1 rounded-sm hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring/50 focus-visible:outline-none',
                          meta?.align === 'right' && 'flex-row-reverse',
                          sorted && 'text-foreground',
                        )}
                      >
                        {flexRender(h.column.columnDef.header, h.getContext())}
                        {sorted === 'asc' ? (
                          <ArrowUp className="size-3.5" />
                        ) : sorted === 'desc' ? (
                          <ArrowDown className="size-3.5" />
                        ) : (
                          <ChevronsUpDown className="size-3.5 opacity-40" />
                        )}
                      </button>
                    ) : (
                      flexRender(h.column.columnDef.header, h.getContext())
                    )}
                  </TableHead>
                )
              })}
            </TableRow>
          ))}
        </TableHeader>
        <TableBody>
          {rows.length ? (
            rows.map((row) => {
              const clickable = !!onRowClick
              return (
                <TableRow
                  key={row.id}
                  className={cn(
                    'border-0 transition-colors hover:bg-accent/45 [&:not(:last-child)>td]:border-b [&>td]:border-border',
                    clickable && 'cursor-pointer outline-none focus-visible:bg-accent',
                    getRowClassName?.(row.original),
                  )}
                  onClick={clickable ? () => onRowClick?.(row.original) : undefined}
                  tabIndex={clickable ? 0 : undefined}
                  onKeyDown={
                    clickable
                      ? (e) => {
                          if (e.key === 'Enter') onRowClick?.(row.original)
                        }
                      : undefined
                  }
                >
                  {row.getVisibleCells().map((cell) => {
                    const meta = cell.column.columnDef.meta as ColumnMeta | undefined
                    return (
                      <TableCell
                        key={cell.id}
                        className={cn(
                          'px-3 first:pl-4 last:pr-4',
                          dense ? 'py-2' : 'py-3',
                          meta?.align === 'right' && 'text-right',
                          meta?.className,
                        )}
                      >
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </TableCell>
                    )
                  })}
                </TableRow>
              )
            })
          ) : (
            <TableRow className="hover:bg-transparent">
              <TableCell colSpan={columns.length} className="p-0">
                {empty}
              </TableCell>
            </TableRow>
          )}
        </TableBody>
      </Table>
      </div>
      {pageSize && pages > 1 && (
        <div className="flex items-center justify-between gap-2 px-1 text-sm text-muted-foreground">
          <span className="tabular">{t('common.rows', { n: fmtInt(data.length, locale) })}</span>
          <div className="flex items-center gap-2">
            <span className="tabular">
              {t('common.page', { page: table.getState().pagination.pageIndex + 1, pages })}
            </span>
            <Button
              variant="outline"
              size="icon-sm"
              onClick={() => table.previousPage()}
              disabled={!table.getCanPreviousPage()}
              aria-label={t('common.prev')}
            >
              <ChevronLeft />
            </Button>
            <Button
              variant="outline"
              size="icon-sm"
              onClick={() => table.nextPage()}
              disabled={!table.getCanNextPage()}
              aria-label={t('common.next')}
            >
              <ChevronRight />
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}
