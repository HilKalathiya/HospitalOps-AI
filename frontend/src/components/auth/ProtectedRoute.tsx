import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { Loader2, ShieldAlert } from 'lucide-react'
import { useAuth } from '../../context/AuthContext'

export function ProtectedRoute({ requiredPermission }: { requiredPermission?: string }) {
  const { isAuthenticated, isLoading, hasPermission } = useAuth()
  const location = useLocation()

  if (isLoading) {
    return (
      <div className="grid min-h-screen place-items-center text-fg-3">
        <div className="flex items-center gap-3 text-[13.5px]"><Loader2 className="h-5 w-5 animate-spin text-brand" /> Restoring your session…</div>
      </div>
    )
  }
  if (!isAuthenticated) return <Navigate to="/login" state={{ from: location }} replace />
  if (requiredPermission && !hasPermission(requiredPermission)) {
    return (
      <div className="grid place-items-center py-24 text-center">
        <div className="card card-pad max-w-md">
          <ShieldAlert className="mx-auto h-8 w-8 text-risk-high" />
          <h2 className="mt-3 text-[17px] font-semibold">You do not have access to this page</h2>
          <p className="mt-1 text-[13.5px] text-fg-3">It needs the “{requiredPermission}” permission. Ask an administrator to change your role.</p>
        </div>
      </div>
    )
  }
  return <Outlet />
}
