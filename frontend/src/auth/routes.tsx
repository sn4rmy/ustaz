import { useTranslation } from 'react-i18next'
import { Navigate, Outlet, useLocation } from 'react-router'

import { Loading } from '../components/ui'
import { useAuth } from './context'

export interface FromState {
  from?: string
}

// Pages behind this route need a signed-in user; others are sent to /login.
export function RequireAuth() {
  const { status } = useAuth()
  const { t } = useTranslation()
  const location = useLocation()

  if (status === 'loading') return <Loading label={t('common.loading')} />
  if (status === 'anonymous') {
    const from = location.pathname + location.search
    return <Navigate to="/login" replace state={{ from } satisfies FromState} />
  }
  return <Outlet />
}

// Admin pages; goes inside RequireAuth, so the user is already loaded. The backend checks the
// role too (403 admin_required), this only keeps students away from pages they can't use.
export function RequireAdmin() {
  const { user } = useAuth()
  if (user?.role !== 'admin') return <Navigate to="/chat" replace />
  return <Outlet />
}

// Login and registration make no sense for a signed-in user.
export function GuestOnly() {
  const { status } = useAuth()
  const { t } = useTranslation()

  if (status === 'loading') return <Loading label={t('common.loading')} />
  if (status === 'authenticated') return <Navigate to="/chat" replace />
  return <Outlet />
}
