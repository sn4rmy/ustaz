import type { MentorAction, MentorDecision, Topic } from '../api/types'
import { TOPICS } from './course'
import { type MockSession, state } from './store'

// The fake Mentor: a BKT student model and the same decision rules as the backend Mentor.

// Typical starting parameters; the backend takes trained ones from the topics table.
const BKT = { pL0: 0.1, pT: 0.15, pS: 0.1, pG: 0.2 }
export const THRESHOLD = 0.95

export function pKnown(topicId: number): number {
  return state.mastery[topicId]?.p ?? BKT.pL0
}

// One BKT step: what the answer says about knowing the topic, then the chance to learn it.
export function updateMastery(topicId: number, correct: boolean): { before: number; after: number } {
  const { pT, pS, pG } = BKT
  const before = pKnown(topicId)
  const evidence = correct
    ? (before * (1 - pS)) / (before * (1 - pS) + (1 - before) * pG)
    : (before * pS) / (before * pS + (1 - before) * (1 - pG))
  const after = evidence + (1 - evidence) * pT
  const attempts = (state.mastery[topicId]?.attempts ?? 0) + 1
  state.mastery[topicId] = { p: after, attempts }
  return { before, after }
}

export function isMastered(p: number): boolean {
  return p >= THRESHOLD
}

function suggest(action: MentorAction, topic: Topic): MentorDecision {
  return {
    action,
    topic_id: topic.id,
    topic_title: topic.title,
    p_known: pKnown(topic.id),
    threshold: THRESHOLD,
  }
}

// learn -> practice -> next_topic -> course_done, as in the Mentor section of docs/api.md.
export function decide(session: MockSession): MentorDecision {
  const unmastered = TOPICS.filter((topic) => !isMastered(pKnown(topic.id)))
  const current = TOPICS.find((topic) => topic.id === session.current_topic_id) ?? unmastered[0]
  if (!current) {
    return { action: 'course_done', topic_id: null, topic_title: null, p_known: null, threshold: THRESHOLD }
  }
  const explained = session.explained_topic_ids?.includes(current.id) ?? false
  const attempts = state.mastery[current.id]?.attempts ?? 0
  if (!explained && attempts === 0) return suggest('learn', current)
  if (!isMastered(pKnown(current.id))) return suggest('practice', current)
  if (unmastered.length > 0) return suggest('next_topic', unmastered[0])
  return { action: 'course_done', topic_id: null, topic_title: null, p_known: null, threshold: THRESHOLD }
}
