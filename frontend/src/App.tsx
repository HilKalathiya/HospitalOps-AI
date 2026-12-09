import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AuthProvider } from './context/AuthContext'
import { ProtectedRoute } from './components/auth/ProtectedRoute'
import { ErrorBoundary } from './components/common/ErrorBoundary'
import { AppShell } from './layout/AppShell'
import { Login } from './pages/Login'
import { Skeleton } from './ui/primitives'

const HospitalDashboard = lazy(() => import('./pages/HospitalDashboard'))
const Departments = lazy(() => import('./pages/Departments'))
const DepartmentDetail = lazy(() => import('./pages/Departments').then((m) => ({ default: m.DepartmentDetail })))
const BedBoard = lazy(() => import('./pages/BedBoard'))
const Admissions = lazy(() => import('./pages/Admissions'))
const Resources = lazy(() => import('./pages/Resources'))
const Forecasts = lazy(() => import('./pages/Forecasts'))
const Scenarios = lazy(() => import('./pages/Scenarios'))
const Copilot = lazy(() => import('./pages/Copilot'))
const Knowledge = lazy(() => import('./pages/Knowledge'))
const Models = lazy(() => import('./pages/Models'))
const Users = lazy(() => import('./pages/Users'))
const Approvals = lazy(() => import('./pages/Approvals'))

function PageFallback() {
  return (
    <div className="space-y-4">
      <Skeleton className="h-10 w-72" />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">{[0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-28" />)}</div>
      <Skeleton className="h-80" />
    </div>
  )
}

/** Old URLs from the first UI keep working. */
const LEGACY_REDIRECTS: [string, string][] = [
  ['/dashboard', '/'],
  ['/operations', '/'],
  ['/operations/beds', '/beds'],
  ['/operations/resources', '/resources'],
  ['/operations/patients', '/patients'],
  ['/operations/admissions', '/patients'],
  ['/operations/optimization', '/scenarios'],
  ['/simulations', '/scenarios'],
  ['/decision', '/scenarios'],
  ['/optimizations', '/scenarios'],
  ['/evaluation', '/models'],
  ['/datasets', '/models'],
  ['/agents', '/copilot'],
  ['/knowledge/assistant', '/knowledge'],
  ['/administration/users', '/admin/users'],
  ['/alerts', '/approvals'],
  ['/recommendations', '/approvals'],
]

export default function App() {
  return (
    <ErrorBoundary>
      <BrowserRouter>
        <AuthProvider>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route element={<ProtectedRoute />}>
              <Route element={<AppShell />}>
                <Route element={<Suspense fallback={<PageFallback />}><ProtectedRoute requiredPermission="hospital.read" /></Suspense>}>
                  <Route index element={<HospitalDashboard />} />
                  <Route path="departments" element={<Departments />} />
                  <Route path="departments/:id" element={<DepartmentDetail />} />
                  <Route path="beds" element={<BedBoard />} />
                  <Route path="patients" element={<Admissions />} />
                  <Route path="resources" element={<Resources />} />
                  <Route path="forecasts" element={<Forecasts />} />
                  <Route path="scenarios" element={<Scenarios />} />
                  <Route path="copilot" element={<Copilot />} />
                  <Route path="knowledge" element={<Knowledge />} />
                  <Route path="models" element={<Models />} />
                </Route>
                <Route element={<Suspense fallback={<PageFallback />}><ProtectedRoute requiredPermission="alerts.read" /></Suspense>}>
                  <Route path="approvals" element={<Approvals />} />
                </Route>
                <Route element={<Suspense fallback={<PageFallback />}><ProtectedRoute requiredPermission="users.read" /></Suspense>}>
                  <Route path="admin/users" element={<Users />} />
                </Route>
                {LEGACY_REDIRECTS.map(([from, to]) => <Route key={from} path={from} element={<Navigate to={to} replace />} />)}
                <Route path="*" element={<Navigate to="/" replace />} />
              </Route>
            </Route>
          </Routes>
        </AuthProvider>
      </BrowserRouter>
    </ErrorBoundary>
  )
}
