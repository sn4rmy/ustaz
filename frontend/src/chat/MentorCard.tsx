import { useTranslation } from 'react-i18next'

import type { MentorDecision } from '../api/types'
import { Button } from '../components/ui'
import { MasteryBar } from './MasteryBar'
import { percent } from './percent'

interface Props {
  decision: MentorDecision
  busy: boolean
  onAction: () => void
}

// What the Mentor suggests next and why. The Mentor works without an LLM, so there is
// no "AI-generated" mark here.
export function MentorCard({ decision, busy, onAction }: Props) {
  const { t } = useTranslation()
  const mentor = t('chat.agents.mentor')
  const topic = decision.topic_title ?? ''
  const p = decision.p_known === null ? null : percent(decision.p_known)
  const threshold = percent(decision.threshold)
  const button = {
    learn: t('chat.actions.explain'),
    practice: t('chat.actions.task'),
    next_topic: t('mentor.goToTopic'),
    course_done: t('mentor.openProgress'),
  }[decision.action]

  return (
    // On phones the circle and the bar are hidden, so the message list keeps its height;
    // the percentage stays in the reason text.
    <section
      aria-label={mentor}
      className="flex items-center gap-3 rounded-2xl border border-primary/25 bg-primary-soft/40 px-3 py-2 sm:py-2.5"
    >
      <span
        aria-hidden="true"
        className="hidden size-8 shrink-0 place-items-center rounded-full bg-primary font-display text-sm font-semibold text-primary-fg sm:grid"
      >
        {mentor.charAt(0)}
      </span>
      <div className="min-w-0 flex-1">
        <p className="text-xs sm:text-sm">
          <span className="font-semibold text-primary">{mentor}</span>
          <span aria-hidden="true" className="text-muted">
            {' · '}
          </span>
          <span className="font-medium">{t(`mentor.${decision.action}.title`, { topic })}</span>
        </p>
        <p className="mt-0.5 text-xs text-muted">
          {t(`mentor.${decision.action}.reason`, { p, threshold })}
        </p>
        {decision.p_known !== null && (
          <MasteryBar
            value={decision.p_known}
            threshold={decision.threshold}
            label={t('mentor.mastery', { topic })}
            className="mt-2 hidden max-w-xs sm:block"
          />
        )}
      </div>
      {button && (
        <Button className="min-h-9 shrink-0 px-3.5 text-xs" loading={busy} onClick={onAction}>
          {button}
        </Button>
      )}
    </section>
  )
}
