import { type FormEvent, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'

import { adminApi } from '../../api'
import type { AgentName, AgentTrace } from '../../api/types'
import { Alert, Badge, Button, Card, Field, Loading, SelectField } from '../../components/ui'
import { errorText } from '../../i18n/errors'
import { AdminHeader, RetryAlert } from './parts'
import { TraceDetails } from './TraceDetails'

const PAGE_SIZE = 50
const AGENTS: AgentName[] = ['teacher', 'examiner', 'mentor']
const AGENT_TONE: Record<AgentName, string> = {
  teacher: 'bg-primary-soft text-primary',
  examiner: 'bg-warning-soft text-warning',
  mentor: 'bg-success-soft text-success',
}

function parseSession(value: string | null): number | undefined {
  const id = Number(value)
  return value && Number.isInteger(id) && id > 0 ? id : undefined
}

function parseAgent(value: string | null): AgentName | undefined {
  return AGENTS.find((agent) => agent === value)
}

// The API has no request id. The steps of one request are written in one transaction, so
// they share the session and created_at and come one after another in the list.
function groupByRequest(traces: AgentTrace[]): AgentTrace[][] {
  const groups: AgentTrace[][] = []
  for (const trace of traces) {
    const last = groups.at(-1)
    const same = last?.[0].session_id === trace.session_id && last[0].created_at === trace.created_at
    if (last && same) last.push(trace)
    else groups.push([trace])
  }
  // The list is newest first; inside a request the steps go in the order they ran.
  return groups.map((group) => [...group].sort((a, b) => a.id - b.id))
}

export function AdminTracesPage() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const sessionId = parseSession(params.get('session_id'))
  const agent = parseAgent(params.get('agent'))
  const [traces, setTraces] = useState<AgentTrace[] | null>(null)
  const [hasMore, setHasMore] = useState(false)
  const [loadingMore, setLoadingMore] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)
  const [open, setOpen] = useState<Set<number>>(new Set())

  useEffect(() => {
    let cancelled = false
    adminApi.traces({ session_id: sessionId, agent, limit: PAGE_SIZE }).then(
      (page) => {
        if (cancelled) return
        setTraces(page)
        setHasMore(page.length === PAGE_SIZE)
      },
      (err: unknown) => {
        if (!cancelled) setError(errorText(t, err))
      },
    )
    return () => {
      cancelled = true
    }
  }, [sessionId, agent, t, reloadKey])

  async function loadMore() {
    if (!traces) return
    setLoadingMore(true)
    setError(null)
    try {
      const page = await adminApi.traces({
        session_id: sessionId,
        agent,
        limit: PAGE_SIZE,
        offset: traces.length,
      })
      setTraces([...traces, ...page])
      setHasMore(page.length === PAGE_SIZE)
    } catch (err) {
      setError(errorText(t, err))
    } finally {
      setLoadingMore(false)
    }
  }

  // The effect loads the new list; until then the old one is not shown.
  function showLoading() {
    setTraces(null)
    setError(null)
  }

  function setFilter(name: 'session_id' | 'agent', value: string | undefined) {
    const next = new URLSearchParams(params)
    if (value) next.set(name, value)
    else next.delete(name)
    if (next.toString() === params.toString()) return
    showLoading()
    setParams(next)
  }

  function toggle(id: number) {
    const next = new Set(open)
    if (next.has(id)) next.delete(id)
    else next.add(id)
    setOpen(next)
  }

  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col gap-6">
      <AdminHeader
        title={t('admin.traces.title')}
        text={t('admin.traces.text')}
        back={{ to: '/admin', label: t('admin.title') }}
      />

      <Filters
        key={sessionId ?? ''}
        sessionId={sessionId}
        agent={agent}
        onSession={(value) => setFilter('session_id', value)}
        onAgent={(value) => setFilter('agent', value)}
        onReset={() => {
          if (params.toString() === '') return
          showLoading()
          setParams(new URLSearchParams())
        }}
      />

      {error && traces === null && (
        <RetryAlert
          message={error}
          onRetry={() => {
            showLoading()
            setReloadKey((key) => key + 1)
          }}
        />
      )}
      {traces === null && !error && <Loading label={t('common.loading')} />}
      {traces?.length === 0 && <Alert tone="info">{t('admin.traces.empty')}</Alert>}

      {traces && traces.length > 0 && (
        <ol className="flex flex-col gap-3">
          {groupByRequest(traces).map((group) => (
            <li key={group[0].id}>
              <RequestCard
                group={group}
                open={open}
                onToggle={toggle}
                onSession={(id) => setFilter('session_id', String(id))}
              />
            </li>
          ))}
        </ol>
      )}

      {error && traces !== null && <Alert>{error}</Alert>}
      {hasMore && (
        <Button variant="secondary" className="self-center" loading={loadingMore} onClick={() => void loadMore()}>
          {t('admin.traces.loadMore')}
        </Button>
      )}
    </div>
  )
}

interface FiltersProps {
  sessionId: number | undefined
  agent: AgentName | undefined
  onSession: (value: string | undefined) => void
  onAgent: (value: string | undefined) => void
  onReset: () => void
}

function Filters({ sessionId, agent, onSession, onAgent, onReset }: FiltersProps) {
  const { t } = useTranslation()
  const [session, setSession] = useState(sessionId === undefined ? '' : String(sessionId))
  const [sessionError, setSessionError] = useState<string | null>(null)

  function submit(event: FormEvent) {
    event.preventDefault()
    const value = session.trim()
    if (value && parseSession(value) === undefined) {
      setSessionError(t('admin.traces.sessionInvalid'))
      return
    }
    setSessionError(null)
    onSession(value || undefined)
  }

  return (
    <Card>
      <form onSubmit={submit} className="flex flex-wrap items-start gap-3">
        <Field
          label={t('admin.traces.session')}
          inputMode="numeric"
          placeholder={t('admin.traces.allSessions')}
          value={session}
          error={sessionError ?? undefined}
          onChange={(e) => setSession(e.target.value)}
          className="w-full sm:w-44"
        />
        <SelectField
          label={t('admin.traces.agent')}
          value={agent ?? ''}
          onChange={(e) => onAgent(e.target.value || undefined)}
          className="w-full sm:w-48"
        >
          <option value="">{t('admin.traces.allAgents')}</option>
          {AGENTS.map((name) => (
            <option key={name} value={name}>
              {t(`chat.agents.${name}`)}
            </option>
          ))}
        </SelectField>
        <div className="flex gap-2 sm:mt-7">
          <Button type="submit">{t('admin.traces.apply')}</Button>
          <Button type="button" variant="ghost" onClick={onReset}>
            {t('admin.traces.reset')}
          </Button>
        </div>
      </form>
    </Card>
  )
}

interface RequestCardProps {
  group: AgentTrace[]
  open: Set<number>
  onToggle: (id: number) => void
  onSession: (id: number) => void
}

// One request of a student: its agent steps in the order they ran.
function RequestCard({ group, open, onToggle, onSession }: RequestCardProps) {
  const { t, i18n } = useTranslation()
  const first = group[0]
  const sessionId = first.session_id
  const time = new Intl.DateTimeFormat(i18n.language, {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  }).format(new Date(first.created_at))

  return (
    <div className="overflow-hidden rounded-[20px] border border-border bg-surface shadow-card">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-border px-4 py-2.5 text-sm">
        <time dateTime={first.created_at} className="font-medium tabular-nums">
          {time}
        </time>
        {sessionId === null ? (
          // Item generation by an admin runs outside a study session.
          <span className="font-medium text-muted">{t('admin.traces.noSession')}</span>
        ) : (
          <button
            type="button"
            className="font-medium text-primary hover:underline"
            title={t('admin.traces.onlySession')}
            onClick={() => onSession(sessionId)}
          >
            {t('admin.traces.sessionNumber', { id: sessionId })}
          </button>
        )}
        {first.user_email && <span className="min-w-0 truncate text-muted">{first.user_email}</span>}
        {group.length > 1 && (
          <span className="text-xs text-muted sm:ml-auto">
            {t('admin.traces.steps', { n: group.length })}
          </span>
        )}
      </div>
      <ol className="divide-y divide-border">
        {group.map((trace, index) => {
          const expanded = open.has(trace.id)
          return (
            <li key={trace.id}>
              <button
                type="button"
                aria-expanded={expanded}
                onClick={() => onToggle(trace.id)}
                className="flex w-full flex-wrap items-center gap-x-3 gap-y-1 px-4 py-2.5 text-left text-sm transition-colors hover:bg-surface-muted/60"
              >
                <span className="w-5 shrink-0 text-xs text-muted tabular-nums">{index + 1}.</span>
                <Badge className={AGENT_TONE[trace.agent]}>{t(`chat.agents.${trace.agent}`)}</Badge>
                <span className="font-mono text-xs">{summary(trace)}</span>
                <span className="order-last flex w-full flex-wrap gap-x-3 pl-8 text-xs text-muted tabular-nums sm:order-none sm:ml-auto sm:w-auto sm:pl-0">
                  <span>{trace.model ?? t('admin.traces.noLlm')}</span>
                  {trace.model && (
                    <span>{t('admin.traces.tokens', { in: trace.tokens_in, out: trace.tokens_out })}</span>
                  )}
                  <span>{t('admin.traces.latency', { ms: trace.latency_ms })}</span>
                </span>
                <span aria-hidden="true" className="ml-auto text-muted sm:ml-0">
                  {expanded ? '▴' : '▾'}
                </span>
              </button>
              {expanded && (
                <div className="px-4 pb-4">
                  <TraceDetails trace={trace} />
                </div>
              )}
            </li>
          )
        })}
      </ol>
    </div>
  )
}

// What the step did, from the input: the Teacher's mode or the action of the other agents.
function summary(trace: AgentTrace): string {
  const value = trace.input.mode ?? trace.input.action
  return typeof value === 'string' ? value : ''
}
