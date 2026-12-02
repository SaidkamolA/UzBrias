import { lazy, Suspense } from 'react'
import { Route, Routes } from 'react-router'
import { AppShell } from '@/components/layout/app-shell'
import { Skeleton } from '@/components/ui/skeleton'

const Overview = lazy(() => import('@/pages/overview'))
const Tenders = lazy(() => import('@/pages/tenders'))
const TenderPage = lazy(() => import('@/pages/tender'))
const Groups = lazy(() => import('@/pages/groups'))
const Companies = lazy(() => import('@/pages/companies'))
const CompanyPage = lazy(() => import('@/pages/company'))
const Score = lazy(() => import('@/pages/score'))
const Model = lazy(() => import('@/pages/model'))
const NotFound = lazy(() => import('@/pages/not-found'))

function PageFallback() {
  return (
    <div className="mx-auto flex w-full max-w-[1440px] flex-col gap-6 px-4 py-8 md:px-8">
      <Skeleton className="h-8 w-72" />
      <Skeleton className="h-4 w-96" />
      <Skeleton className="h-64 w-full" />
    </div>
  )
}

export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route
          path="*"
          element={
            <Suspense fallback={<PageFallback />}>
              <Routes>
                <Route index element={<Overview />} />
                <Route path="tenders" element={<Tenders />} />
                <Route path="tenders/:id" element={<TenderPage />} />
                <Route path="groups" element={<Groups />} />
                <Route path="companies" element={<Companies />} />
                <Route path="companies/:id" element={<CompanyPage />} />
                <Route path="score" element={<Score />} />
                <Route path="model" element={<Model />} />
                <Route path="*" element={<NotFound />} />
              </Routes>
            </Suspense>
          }
        />
      </Route>
    </Routes>
  )
}
