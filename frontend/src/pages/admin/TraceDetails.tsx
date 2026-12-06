import { useTranslation } from 'react-i18next'

import type { AgentTrace } from '../../api/types'

// Fields that hold a student's SQL query: shown in a monospace font.
const SQL_FIELDS = new Set(['answer', 'student_query'])

// The input and output of one agent call as a list of fields, readable without a JSON viewer.
export function TraceDetails({ trace }: { trace: AgentTrace }) {
  const { t } = useTranslation()
  return (
    <div className="flex flex-col gap-3">
      {trace.agent === 'teacher' && <AnswerKeyCheck input={trace.input} />}
      <div className="grid gap-3 lg:grid-cols-2">
        <FieldList title={t('admin.traces.input')} data={trace.input} />
        <FieldList title={t('admin.traces.output')} data={trace.output} />
      </div>
    </div>
  )
}

// The Teacher must never get the answer key, wherever it could be nested.
function AnswerKeyCheck({ input }: { input: Record<string, unknown> }) {
  const { t } = useTranslation()
  const leaked = JSON.stringify(input).includes('"answer_key"')
  return (
    <p
      className={`rounded-xl px-3 py-2 text-sm font-medium ${
        leaked ? 'bg-danger-soft text-danger' : 'bg-success-soft text-success'
      }`}
    >
      {leaked ? t('admin.traces.answerKeyFound') : t('admin.traces.answerKeyAbsent')}
    </p>
  )
}

function FieldList({ title, data }: { title: string; data: Record<string, unknown> }) {
  return (
    <div className="min-w-0 rounded-xl border border-border bg-surface-muted/50 p-3">
      <h4 className="text-xs font-semibold tracking-wide text-muted uppercase">{title}</h4>
      <Fields data={data} className="mt-2" />
    </div>
  )
}

function Fields({ data, className = '' }: { data: Record<string, unknown>; className?: string }) {
  return (
    <dl className={`flex min-w-0 flex-col gap-2 ${className}`}>
      {Object.entries(data).map(([key, value]) => (
        <div key={key} className="min-w-0">
          <dt className="font-mono text-xs text-muted">{key}</dt>
          <dd className="mt-0.5 text-sm">
            <FieldValue name={key} value={value} />
          </dd>
        </div>
      ))}
    </dl>
  )
}

// Nested objects and lists, e.g. the chat history, become nested field lists, so long
// texts keep their line breaks instead of showing \n inside JSON.
function FieldValue({ name, value }: { name: string; value: unknown }) {
  if (value === null || value === undefined) return <span className="text-muted">—</span>
  if (typeof value === 'string') {
    const mono = SQL_FIELDS.has(name) ? 'font-mono' : ''
    return <p className={`break-words whitespace-pre-wrap ${mono}`}>{value}</p>
  }
  if (typeof value !== 'object') return <span className="font-mono">{String(value)}</span>
  if (Array.isArray(value)) {
    if (value.length === 0) return <span className="text-muted">[]</span>
    if (value.every((entry) => typeof entry !== 'object' || entry === null)) {
      return <span className="font-mono">{value.map(String).join(', ')}</span>
    }
    return (
      <ol className="flex flex-col gap-1.5">
        {value.map((entry, index) => (
          <li key={index} className="rounded-lg border border-border bg-surface p-2">
            <FieldValue name={name} value={entry} />
          </li>
        ))}
      </ol>
    )
  }
  return <Fields data={value as Record<string, unknown>} />
}
