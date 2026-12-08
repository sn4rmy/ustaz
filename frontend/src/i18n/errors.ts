import type { TFunction } from 'i18next'

import { ApiError } from '../api/client'

// Error codes from docs/api.md that have their own text in locales/*.json.
const KNOWN_CODES = new Set([
  'network_error',
  'not_authenticated',
  'invalid_token',
  'invalid_credentials',
  'email_taken',
  'admin_required',
  'daily_limit_reached',
  'too_many_requests',
  'llm_unavailable',
  'validation_error',
  'no_error_to_review',
  'item_not_open',
  'unsupported_file_type',
  'unreadable_file',
  'empty_material',
  'course_not_found',
  'topic_not_found',
])

// Pages keep the error itself and translate it when they show it, so the text follows
// a language switch. A string is the translation key of a page's own message.
export function errorText(t: TFunction, error: unknown): string {
  if (typeof error === 'string') return t(error)
  if (error instanceof ApiError) {
    if (KNOWN_CODES.has(error.detail)) return t(`errors.${error.detail}`)
    if (error.status === 422) return t('errors.validation_error')
    if (error.status === 404) return t('errors.not_found')
  }
  return t('errors.unknown')
}
