import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Alert } from '../../components/ui'

interface AdminHeaderProps {
  title: string
  text?: ReactNode
  back?: { to: string; label: string }
}

export function AdminHeader({ title, text, back }: AdminHeaderProps) {
  return (
    <div>
      {back && (
        <Link to={back.to} className="text-sm font-medium text-primary hover:underline">
          ← {back.label}
        </Link>
      )}
      <h1 className="mt-1 font-display text-3xl font-bold tracking-tight">{title}</h1>
      {text && <p className="mt-1 text-muted">{text}</p>}
    </div>
  )
}

export function SectionTitle({ id, children }: { id?: string; children: ReactNode }) {
  return (
    <h2 id={id} className="font-display text-xl font-semibold tracking-tight">
      {children}
    </h2>
  )
}

export function RetryAlert({ message, onRetry }: { message: string; onRetry: () => void }) {
  const { t } = useTranslation()
  return (
    <Alert>
      {message}{' '}
      <button type="button" className="font-medium underline" onClick={onRetry}>
        {t('common.retry')}
      </button>
    </Alert>
  )
}
