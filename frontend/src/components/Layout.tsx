import { useTranslation } from 'react-i18next'
import { Link, NavLink, Outlet } from 'react-router'

import { isMocked } from '../api/config'
import type { Language, Plan } from '../api/types'
import { useAuth } from '../auth/context'
import { AuthPromo } from './AuthPromo'
import { LanguageSwitcher } from './LanguageSwitcher'
import { PageTransition } from './PageTransition'
import { Badge, Button } from './ui'

const anyMocks = (['auth', 'courses', 'chat', 'items', 'billing', 'admin'] as const).some(isMocked)

function navClass({ isActive }: { isActive: boolean }) {
  return `rounded-full px-3.5 py-2 text-sm font-medium transition-colors ${
    isActive ? 'bg-primary-soft text-primary' : 'text-muted hover:bg-surface-muted hover:text-text'
  }`
}

export function Logo() {
  const { t } = useTranslation()
  return (
    <Link to="/" className="flex items-center gap-2 text-text">
      <img src="/favicon.svg" alt="" className="size-7" />
      <span className="font-display text-lg font-semibold tracking-tight">{t('app.name')}</span>
    </Link>
  )
}

export function PlanBadge({ plan }: { plan: Plan }) {
  const { t } = useTranslation()
  const tone = plan === 'premium' ? 'bg-primary text-primary-fg' : 'bg-surface-muted text-muted'
  return <Badge className={tone}>{t(`plans.${plan}`)}</Badge>
}

export function Layout() {
  const { t } = useTranslation()
  const { user, logout, updateProfile } = useAuth()

  function saveLanguage(language: Language) {
    // Not critical: the interface has already switched, the profile can lag behind.
    if (user && user.language !== language) updateProfile({ language }).catch(() => {})
  }

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-10 border-b border-border/70 bg-bg/80 backdrop-blur-md">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-x-4 gap-y-2 px-4 py-2.5">
          <Logo />
          {anyMocks && (
            <span className="hidden sm:inline-flex">
              <Badge className="bg-warning-soft text-warning">{t('common.mockMode')}</Badge>
            </span>
          )}
          <nav className="order-last flex w-full gap-1 sm:order-none sm:w-auto">
            <NavLink to="/chat" className={navClass}>
              {t('nav.chat')}
            </NavLink>
            <NavLink to="/progress" className={navClass}>
              {t('nav.progress')}
            </NavLink>
            <NavLink to="/pricing" className={navClass}>
              {t('nav.pricing')}
            </NavLink>
            {user?.role === 'admin' && (
              <NavLink to="/admin" className={navClass}>
                {t('nav.admin')}
              </NavLink>
            )}
          </nav>
          <div className="ml-auto flex items-center gap-1 sm:gap-2">
            <LanguageSwitcher onChange={saveLanguage} />
            {user && (
              <>
                <span className="hidden max-w-40 truncate text-sm font-medium md:inline">
                  {user.name}
                </span>
                {/* The plan limits only a student's chat. */}
                {user.role === 'student' && (
                  <span className="hidden sm:inline-flex">
                    <PlanBadge plan={user.plan} />
                  </span>
                )}
                <Button variant="ghost" onClick={logout} className="px-2.5">
                  {t('nav.logout')}
                </Button>
              </>
            )}
          </div>
        </div>
      </header>
      <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col px-4 py-6">
        <PageTransition className="flex flex-1 flex-col">
          <Outlet />
        </PageTransition>
      </main>
    </div>
  )
}

export function AuthLayout() {
  return (
    <div className="relative isolate flex min-h-screen flex-col">
      <div aria-hidden="true" className="bg-grid absolute inset-0 -z-10" />
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between px-4 py-3">
        <Logo />
        <LanguageSwitcher />
      </header>
      <main className="mx-auto grid w-full max-w-6xl flex-1 items-start gap-10 px-4 py-8 sm:items-center lg:grid-cols-2">
        <AuthPromo />
        <PageTransition className="flex justify-center">
          <Outlet />
        </PageTransition>
      </main>
    </div>
  )
}
