import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { chatApi, itemsApi, progressApi } from '../api'
import { ApiError } from '../api/client'
import type { Progress, RecentAttempt, TopicProgress } from '../api/types'
import { MasteryBar } from '../chat/MasteryBar'
import { percent } from '../chat/percent'
import { chatStorage } from '../chat/storage'
import { Alert, Badge, Button, ButtonLink, Card, Loading } from '../components/ui'
import { errorText } from '../i18n/errors'
import { gsap, useGSAP } from '../motion/gsap'
import { DURATION, EASE, MEDIA } from '../motion/tokens'
import type { ChatLocationState } from './ChatPage'

// The progress of the course of the last chat session: the session is also where
// "continue with this topic" leads.
export function ProgressPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const root = useRef<HTMLDivElement>(null)
  const [sessionId] = useState(chatStorage.lastSessionId)
  const [progress, setProgress] = useState<Progress | null>(null)
  const [noSession, setNoSession] = useState(sessionId === null)
  const [error, setError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)
  const [opening, setOpening] = useState<number | null>(null)

  useEffect(() => {
    if (sessionId === null) return
    let cancelled = false
    chatApi
      .session(sessionId)
      .then((session) => progressApi.get(session.course_id))
      .then((data) => {
        if (!cancelled) setProgress(data)
      })
      .catch((err: unknown) => {
        if (cancelled) return
        if (err instanceof ApiError && err.detail === 'session_not_found') setNoSession(true)
        else setError(errorText(t, err))
      })
    return () => {
      cancelled = true
    }
  }, [sessionId, t, reloadKey])

  useGSAP(
    () => {
      if (!progress) return
      const mm = gsap.matchMedia()
      mm.add(MEDIA.motion, () => {
        gsap.from('.mastery-fill', {
          scaleX: 0,
          duration: DURATION.base,
          ease: EASE.out,
          stagger: 0.06,
        })
      })
      return () => mm.revert()
    },
    { scope: root, dependencies: [progress] },
  )

  // Like the Mentor: a topic without attempts starts with an explanation, otherwise
  // with a task.
  async function continueTopic(topic: TopicProgress) {
    if (sessionId === null) return
    chatStorage.saveSession(sessionId, { ...chatStorage.session(sessionId), topicId: topic.topic_id })
    if (topic.attempts_count === 0) {
      const content = t('chat.explainPrompt', { topic: topic.title })
      const state: ChatLocationState = { send: { content, action: 'explain', topicId: topic.topic_id } }
      navigate(`/chat/${sessionId}`, { state })
      return
    }
    setOpening(topic.topic_id)
    setError(null)
    try {
      const item = await itemsApi.next(sessionId, topic.topic_id)
      chatStorage.saveTask(sessionId, item)
      navigate(`/chat/${sessionId}/task`, { state: { item } })
    } catch (err) {
      setError(err instanceof ApiError && err.status === 404 ? t('task.noItems') : errorText(t, err))
      setOpening(null)
    }
  }

  if (noSession) {
    return (
      <Card className="mx-auto w-full max-w-md text-center">
        <h1 className="font-display text-xl font-semibold">{t('progress.title')}</h1>
        <p className="mt-2 text-muted">{t('progress.noSession')}</p>
        <ButtonLink to="/chat" className="mt-4">
          {t('progress.startLearning')}
        </ButtonLink>
      </Card>
    )
  }

  const topics = progress ? [...progress.topics].sort((a, b) => a.position - b.position) : []
  const masteredCount = topics.filter((topic) => topic.mastered).length

  return (
    <div ref={root} className="flex flex-col gap-4">
      <div>
        <h1 className="font-display text-3xl font-bold tracking-tight">{t('progress.title')}</h1>
        {progress && (
          <p className="mt-1 text-muted">
            {t('progress.summary', { mastered: masteredCount, total: topics.length })}{' '}
            {t('progress.thresholdNote', { threshold: percent(progress.threshold) })}
          </p>
        )}
      </div>

      {error && (
        <Alert>
          {error}{' '}
          {!progress && (
            <button
              type="button"
              className="font-medium underline"
              onClick={() => {
                setError(null)
                setReloadKey((key) => key + 1)
              }}
            >
              {t('common.retry')}
            </button>
          )}
        </Alert>
      )}

      {!progress && !error && <Loading label={t('common.loading')} />}

      {progress && (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)] lg:items-start">
          <section aria-labelledby="mastery-map" className="flex flex-col gap-3">
            <h2 id="mastery-map" className="font-display text-lg font-semibold">
              {t('progress.map')}
            </h2>
            <ul className="grid gap-3 sm:grid-cols-2">
              {topics.map((topic) => (
                <li key={topic.topic_id}>
                  <TopicCard
                    topic={topic}
                    threshold={progress.threshold}
                    opening={opening === topic.topic_id}
                    disabled={opening !== null}
                    onContinue={() => void continueTopic(topic)}
                  />
                </li>
              ))}
            </ul>
          </section>

          <section aria-labelledby="attempt-history" className="flex flex-col gap-3">
            <h2 id="attempt-history" className="font-display text-lg font-semibold">
              {t('progress.history')}
            </h2>
            <AttemptList attempts={progress.recent_attempts} topics={topics} />
          </section>
        </div>
      )}
    </div>
  )
}

interface TopicCardProps {
  topic: TopicProgress
  threshold: number
  opening: boolean
  disabled: boolean
  onContinue: () => void
}

function TopicCard({ topic, threshold, opening, disabled, onContinue }: TopicCardProps) {
  const { t } = useTranslation()
  return (
    <Card className="flex h-full flex-col gap-3">
      <div className="flex items-start gap-3">
        <span
          aria-hidden="true"
          className={`grid size-8 shrink-0 place-items-center rounded-full text-sm font-semibold ${
            topic.mastered ? 'bg-success-soft text-success' : 'bg-primary-soft text-primary'
          }`}
        >
          {topic.position}
        </span>
        <div className="min-w-0 flex-1">
          <h3 className="font-medium break-words">{topic.title}</h3>
          <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
            {t('progress.attempts', { n: topic.attempts_count })}
            {topic.mastered && (
              <Badge className="bg-success-soft text-success">{t('task.mastered')}</Badge>
            )}
          </p>
        </div>
        <span className="font-display text-xl font-semibold tabular-nums">{percent(topic.p_known)}%</span>
      </div>
      <MasteryBar
        value={topic.p_known}
        threshold={threshold}
        label={t('mentor.mastery', { topic: topic.title })}
      />
      <Button
        variant="secondary"
        className="mt-auto min-h-9 self-start px-3.5 text-xs"
        loading={opening}
        disabled={disabled && !opening}
        onClick={onContinue}
      >
        {t('progress.continue')}
      </Button>
    </Card>
  )
}

function AttemptList({ attempts, topics }: { attempts: RecentAttempt[]; topics: TopicProgress[] }) {
  const { t, i18n } = useTranslation()
  if (attempts.length === 0) {
    return (
      <Card>
        <p className="text-sm text-muted">{t('progress.noAttempts')}</p>
      </Card>
    )
  }
  // Numeric: browsers have little Kazakh data for month names.
  const date = new Intl.DateTimeFormat(i18n.language, {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
  return (
    <div className="rounded-[20px] border border-border bg-surface shadow-card">
      <ul className="divide-y divide-border">
        {attempts.map((attempt) => (
          <li key={attempt.attempt_id} className="flex gap-3 px-4 py-3">
            <span
              className={`mt-0.5 grid size-6 shrink-0 place-items-center rounded-full text-xs font-bold ${
                attempt.correct ? 'bg-success-soft text-success' : 'bg-danger-soft text-danger'
              }`}
            >
              <span aria-hidden="true">{attempt.correct ? '✓' : '✗'}</span>
              <span className="sr-only">
                {attempt.correct ? t('progress.correct') : t('progress.wrong')}
              </span>
            </span>
            <div className="min-w-0 flex-1">
              <p className="line-clamp-2 text-sm break-words">{attempt.prompt}</p>
              <p className="mt-0.5 text-xs text-muted">
                {topics.find((topic) => topic.topic_id === attempt.topic_id)?.title}
                {' · '}
                <time dateTime={attempt.created_at}>{date.format(new Date(attempt.created_at))}</time>
              </p>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}
