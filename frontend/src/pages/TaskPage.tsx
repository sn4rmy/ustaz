import { type KeyboardEvent, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation, useNavigate, useParams } from 'react-router'

import { itemsApi } from '../api'
import { ApiError } from '../api/client'
import type { AttemptResult, Item, MentorDecision } from '../api/types'
import { AttemptResultView } from '../chat/AttemptResultView'
import { chatStorage } from '../chat/storage'
import { SchemaView } from '../chat/TaskParts'
import { Alert, Badge, Button, Card } from '../components/ui'
import { errorText } from '../i18n/errors'
import type { ChatLocationState } from './ChatPage'

export function TaskPage() {
  const { sessionId } = useParams()
  return <TaskSession key={sessionId} sessionId={Number(sessionId)} />
}

function TaskSession({ sessionId }: { sessionId: number }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const location = useLocation()
  const [item, setItem] = useState<Item | null>(
    () => (location.state as { item?: Item } | null)?.item ?? chatStorage.task(sessionId),
  )
  const [answer, setAnswer] = useState('')
  const [result, setResult] = useState<AttemptResult | null>(null)
  const [checking, setChecking] = useState(false)
  const [loadingNext, setLoadingNext] = useState(false)
  // Translated when shown (errorText), so it follows a language switch.
  const [error, setError] = useState<unknown>(null)

  if (!item) {
    return (
      <Card className="mx-auto w-full max-w-md text-center">
        <p>{t('task.noTask')}</p>
        <Link
          to={`/chat/${sessionId}`}
          className="mt-4 inline-block font-medium text-primary hover:underline"
        >
          {t('task.backToChat')}
        </Link>
      </Card>
    )
  }
  const current = item
  // A right answer closes the task: the backend would refuse the same answer again.
  const solved = result?.correct === true

  async function check() {
    if (!answer.trim() || checking || solved) return
    setChecking(true)
    setError(null)
    try {
      const attempt = await itemsApi.attempt(sessionId, current.id, answer)
      setResult(attempt)
      // A solved task is closed, so the chat no longer offers to go back to it.
      if (attempt.correct) chatStorage.removeTask(sessionId)
    } catch (err) {
      setError(err)
    } finally {
      setChecking(false)
    }
  }

  async function nextTask(topicId = current.topic_id) {
    setLoadingNext(true)
    setError(null)
    try {
      const next = await itemsApi.next(sessionId, topicId)
      chatStorage.saveTask(sessionId, next)
      setItem(next)
      setAnswer('')
      setResult(null)
    } catch (err) {
      setError(err instanceof ApiError && err.status === 404 ? 'task.noItems' : err)
    } finally {
      setLoadingNext(false)
    }
  }

  function goToChat(send?: ChatLocationState['send']) {
    const state: ChatLocationState = { send }
    navigate(`/chat/${sessionId}`, { state })
  }

  function askHint() {
    goToChat({ content: t('chat.hintPrompt'), action: 'hint', topicId: current.topic_id })
  }

  function reviewError() {
    goToChat({ content: t('chat.reviewPrompt'), action: 'review_error', topicId: current.topic_id })
  }

  // After a correct answer: the Mentor's next step from the attempt result.
  function followMentor(next: MentorDecision) {
    if (next.action === 'practice' && next.topic_id !== null) {
      void nextTask(next.topic_id)
    } else if (next.action === 'next_topic' && next.topic_id !== null && next.topic_title !== null) {
      const content = t('chat.explainPrompt', { topic: next.topic_title })
      goToChat({ content, action: 'explain', topicId: next.topic_id })
    } else {
      goToChat()
    }
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) {
      event.preventDefault()
      void check()
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <Link to={`/chat/${sessionId}`} className="text-sm font-medium text-primary hover:underline">
        ← {t('task.backToChat')}
      </Link>

      <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <Card className="flex flex-col gap-4">
          <div>
            <div className="flex items-center justify-between gap-2">
              <h1 className="font-display tracking-tight text-lg font-semibold">{t('pages.task')}</h1>
              <span className="flex items-center gap-2 text-xs text-muted">
                {current.source === 'generated' && (
                  <Badge className="bg-warning-soft text-warning">{t('chat.aiGenerated')}</Badge>
                )}
                {t('task.difficulty', { level: current.difficulty })}
              </span>
            </div>
            <p className="mt-3 text-lg leading-relaxed">{current.prompt}</p>
          </div>
          <SchemaView schema={current.schema} />
        </Card>

        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-3 overflow-hidden rounded-[20px] border border-border bg-surface shadow-card">
            <div className="flex items-center gap-1.5 border-b border-border px-4 py-2.5">
              <span aria-hidden="true" className="size-2.5 rounded-full bg-danger/60" />
              <span aria-hidden="true" className="size-2.5 rounded-full bg-warning/60" />
              <span aria-hidden="true" className="size-2.5 rounded-full bg-success/60" />
              <label htmlFor="sql-answer" className="ml-2 text-sm font-medium">
                {t('task.yourQuery')}
              </label>
            </div>
            <textarea
              id="sql-answer"
              rows={7}
              value={answer}
              spellCheck={false}
              autoCapitalize="off"
              autoCorrect="off"
              onChange={(e) => setAnswer(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder="SELECT …"
              className="mx-4 resize-y rounded-xl border border-border bg-surface-muted p-3 font-mono text-sm leading-relaxed transition-shadow outline-none focus:border-primary focus:ring-4 focus:ring-primary/20"
            />
            <div className="flex flex-col gap-3 px-4 pb-4">
              <div className="flex flex-wrap items-center gap-2">
                <Button onClick={() => void check()} loading={checking} disabled={!answer.trim() || solved}>
                  {t('task.check')}
                </Button>
                <span className="text-xs text-muted">{t('task.shortcut')}</span>
                {/* The result of an attempt is not kept, so after a visit to the chat
                    this is the way to another task. */}
                {!result && (
                  <Button
                    variant="ghost"
                    className="ml-auto"
                    loading={loadingNext}
                    onClick={() => void nextTask()}
                  >
                    {t('task.skip')}
                  </Button>
                )}
              </div>
              {error !== null && <Alert>{errorText(t, error)}</Alert>}
            </div>
          </div>

          {result && (
            <AttemptResultView
              result={result}
              loadingNext={loadingNext}
              onOtherTask={() => void nextTask()}
              onNextStep={() => followMentor(result.next)}
              onReview={reviewError}
              onHint={askHint}
            />
          )}
        </div>
      </div>
    </div>
  )
}
