import { lazy, Suspense } from 'react'
import { Route, Routes } from 'react-router'
import { AppShell } from '@/components/layout/app-shell'
import { Loading, Page } from '@/components/app/kit'

const Overview = lazy(() => import('@/pages/overview'))
const Tenders = lazy(() => import('@/pages/tenders'))
const TenderPage = lazy(() => import('@/pages/tender'))
const Groups = lazy(() => import('@/pages/groups'))
const Companies = lazy(() => import('@/pages/companies'))
const CompanyPage = lazy(() => import('@/pages/company'))
const How = lazy(() => import('@/pages/how'))
const CriteriaPage = lazy(() => import('@/pages/criteria'))
const Help = lazy(() => import('@/pages/help'))
const Chat = lazy(() => import('@/pages/chat'))
const DataImport = lazy(() => import('@/pages/data'))
const Analyze = lazy(() => import('@/pages/analyze'))
const NotFound = lazy(() => import('@/pages/not-found'))

function PageFallback() {
  return (
    <Page>
      <Loading rows={8} />
    </Page>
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
                <Route path="how" element={<How />} />
                <Route path="methodology" element={<How />} />
                <Route path="criteria" element={<CriteriaPage />} />
                <Route path="help" element={<Help />} />
                <Route path="chat" element={<Chat />} />
                <Route path="data" element={<DataImport />} />
                <Route path="analyze" element={<Analyze />} />
                <Route path="*" element={<NotFound />} />
              </Routes>
            </Suspense>
          }
        />
      </Route>
    </Routes>
  )
}
