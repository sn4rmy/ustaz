import type { TFunction } from 'i18next'
import { useRef } from 'react'
import { useTranslation } from 'react-i18next'

import type { AttemptResult, MentorDecision } from '../api/types'
import { Alert, Badge, Button, Card } from '../components/ui'
import { gsap, useGSAP } from '../motion/gsap'
import { DURATION, EASE, MEDIA } from '../motion/tokens'
import { MasteryBar } from './MasteryBar'
import { percent } from './percent'
import { ResultTable } from './TaskParts'

const FEEDBACK_TONE = { correct: 'success', wrong_result: 'warning', sql_error: 'error' } as const

interface Props {
  result: AttemptResult
  loadingNext: boolean
  // Another task of the same topic, after a wrong answer.
  onOtherTask: () => void
  // The Mentor's next step (result.next), after a correct answer.
  onNextStep: () => void
  onReview: () => void
  onHint: () => void
}

function nextStepLabel(t: TFunction, next: MentorDecision): string {
  if (next.action === 'practice') return t('task.next')
  if (next.action === 'next_topic') return t('task.goToTopic', { topic: next.topic_title ?? '' })
  return t('task.backToChat')
}

// The check result. Each new result: the card fades in, the mastery bar moves from the old
// value to the new one, the rows of the table appear one by one, and for a correct answer
// the check mark is drawn.
export function AttemptResultView({
  result,
  loadingNext,
  onOtherTask,
  onNextStep,
  onReview,
  onHint,
}: Props) {
  const { t } = useTranslation()
  const root = useRef<HTMLDivElement>(null)
  const { mastery, next } = result
  const before = percent(mastery.p_before)
  const after = percent(mastery.p_after)

  useGSAP(
    () => {
      const mm = gsap.matchMedia()
      mm.add(MEDIA.motion, () => {
        const tl = gsap.timeline({ defaults: { ease: EASE.out } })
        tl.from(root.current, { opacity: 0, y: 12, duration: DURATION.fast })
        // From the old value to the new one: scaleX keeps the animation off the layout.
        tl.from('.mastery-fill', { scaleX: mastery.p_before / mastery.p_after, duration: DURATION.base }, '<')
        if (result.correct) {
          gsap.set('.result-check', { strokeDasharray: 1, strokeDashoffset: 1 })
          tl.to('.result-check', { strokeDashoffset: 0, duration: DURATION.base })
        }
        // The whole wave takes at most 0.6 s, even for 50 rows.
        tl.from(
          'tbody tr',
          { opacity: 0, y: 8, duration: DURATION.fast, stagger: { amount: Math.min(0.6, result.rows.length * 0.08) } },
          '<',
        )
      })
      return () => mm.revert()
    },
    { scope: root, dependencies: [result], revertOnUpdate: true },
  )

  return (
    <div ref={root}>
      <Card className="flex flex-col gap-3">
        <Alert tone={FEEDBACK_TONE[result.feedback_code]}>
          <span className="flex items-center gap-2">
            {result.correct && (
              <svg viewBox="0 0 24 24" className="size-5 shrink-0" aria-hidden="true">
                <circle cx="12" cy="12" r="10" className="fill-none stroke-current" strokeWidth={2} />
                <path
                  d="M7 12.5l3.2 3.2L17 9"
                  pathLength={1}
                  className="result-check fill-none stroke-current"
                  strokeWidth={2.4}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              </svg>
            )}
            {t(`feedback.${result.feedback_code}`)}
          </span>
        </Alert>
        {result.error && (
          <pre className="overflow-x-auto rounded-xl bg-danger-soft p-3 font-mono text-sm whitespace-pre-wrap text-danger">
            {result.error}
          </pre>
        )}
        {result.misconception_tags.length > 0 && (
          <div>
            <p className="text-sm font-medium">{t('task.whatsWrong')}</p>
            <ul className="mt-1 flex flex-col gap-1 text-sm">
              {result.misconception_tags.map((tag) => (
                <li key={tag} className="flex gap-2">
                  <span aria-hidden="true" className="mt-2 size-1.5 shrink-0 rounded-full bg-warning" />
                  {t(`misconceptions.${tag}`)}
                </li>
              ))}
            </ul>
          </div>
        )}
        {result.columns.length > 0 && <ResultTable columns={result.columns} rows={result.rows} />}
        <div className="rounded-xl border border-border px-3 py-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
            <span>{t('task.mastery', { before, after })}</span>
            {mastery.mastered && (
              <Badge className="bg-success-soft text-success">{t('task.mastered')}</Badge>
            )}
          </div>
          <MasteryBar
            value={mastery.p_after}
            threshold={next.threshold}
            label={t('task.masteryLabel')}
            className="mt-2"
          />
          {!mastery.counted && <p className="mt-2 text-xs text-muted">{t('task.notCounted')}</p>}
        </div>
        <div className="flex flex-wrap gap-2">
          {result.correct ? (
            <Button onClick={onNextStep} loading={loadingNext}>
              {nextStepLabel(t, next)}
            </Button>
          ) : (
            <>
              <Button onClick={onReview}>{t('task.reviewError')}</Button>
              <Button variant="secondary" onClick={onHint}>
                {t('task.askHint')}
              </Button>
              <Button variant="ghost" onClick={onOtherTask} loading={loadingNext}>
                {t('task.skip')}
              </Button>
            </>
          )}
        </div>
      </Card>
    </div>
  )
}
