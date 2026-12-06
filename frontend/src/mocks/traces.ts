import type { AgentName, AgentTrace } from '../api/types'

// Test trace log in the shape the backend writes: one study session per student, the
// steps of one request share created_at, like rows written in one transaction.

const MODEL = 'gemini-2.5-flash'
const TOPIC = 'SELECT и WHERE'
const TASK = 'Выведите имена студентов группы IT-2401.'
const WRONG_QUERY = 'SELECT * FROM students'
const MASTERY = { '1': 0.1, '2': 0.1, '3': 0.1, '4': 0.1, '5': 0.1 }

type Step = Pick<AgentTrace, 'agent' | 'input' | 'output'> & Partial<AgentTrace>

function teacherInput(mode: string, question: string, extra: Record<string, unknown> = {}) {
  return {
    mode,
    question,
    course_id: 1,
    topic_title: TOPIC,
    language: 'ru',
    history: [],
    task_prompt: null,
    student_query: null,
    misconception_tags: [],
    sql_error: null,
    ...extra,
  }
}

function teacherOutput(text: string) {
  return {
    text,
    citations: [{ material_id: 1, material_title: 'Конспект: SELECT и WHERE', chunk_id: 11 }],
    fragments: [{ chunk_id: 11, score: 0.82 }],
  }
}

function llm(tokensIn: number, tokensOut: number, latency: number): Partial<AgentTrace> {
  return { model: MODEL, tokens_in: tokensIn, tokens_out: tokensOut, latency_ms: latency }
}

function plan(p: number, action: string) {
  return {
    agent: 'mentor' as AgentName,
    input: { action: 'plan', current_topic_id: 1, explained_topic_ids: [1], mastery: { ...MASTERY, '1': p } },
    output: { action, topic_id: 1, topic_title: TOPIC, p_known: p, threshold: 0.95 },
  }
}

// The requests of one study session, oldest first: each inner list is one request.
const STORY: Step[][] = [
  [
    {
      agent: 'mentor',
      input: { action: 'plan', current_topic_id: null, explained_topic_ids: [], mastery: MASTERY },
      output: { action: 'learn', topic_id: 1, topic_title: TOPIC, p_known: 0.1, threshold: 0.95 },
    },
  ],
  [
    {
      agent: 'teacher',
      input: teacherInput('explain', `Объясни тему «${TOPIC}»`),
      output: teacherOutput('SELECT выбирает столбцы, а WHERE оставляет строки, для которых условие истинно.'),
      ...llm(1650, 240, 2100),
    },
  ],
  [{ agent: 'examiner', input: { action: 'next_item', topic_id: 1 }, output: { item_id: 11 } }],
  [
    {
      agent: 'teacher',
      input: teacherInput('hint', 'Как решить?', { task_prompt: TASK }),
      output: teacherOutput('Подумайте, какое условие в WHERE оставит только одну группу.'),
      ...llm(1820, 120, 1700),
    },
  ],
  [
    {
      agent: 'examiner',
      input: { action: 'grade', item_id: 11, answer: WRONG_QUERY },
      output: {
        attempt_id: 41,
        correct: false,
        feedback_code: 'wrong_result',
        error: null,
        misconception_tags: ['wrong_columns', 'extra_rows'],
      },
    },
    {
      agent: 'mentor',
      input: { action: 'update', topic_id: 1, correct: false, p_known: 0.1 },
      output: { p_known: 0.16, mastered: false },
    },
    plan(0.16, 'practice'),
  ],
  [
    {
      agent: 'teacher',
      input: teacherInput('review_error', 'Разбери мою ошибку', {
        student_query: WRONG_QUERY,
        misconception_tags: ['wrong_columns', 'extra_rows'],
      }),
      output: teacherOutput('Запрос выводит все столбцы и всех студентов. Какие столбцы просит условие?'),
      ...llm(1930, 180, 1900),
    },
  ],
  [
    {
      agent: 'examiner',
      input: { action: 'grade', item_id: 11, answer: "SELECT name FROM students WHERE group_name = 'IT-2401'" },
      output: { attempt_id: 42, correct: true, feedback_code: 'correct', error: null, misconception_tags: [] },
    },
    {
      agent: 'mentor',
      input: { action: 'update', topic_id: 1, correct: true, p_known: 0.16 },
      output: { p_known: 0.54, mastered: false },
    },
    plan(0.54, 'practice'),
  ],
]

const STUDENTS = ['aliya@example.com', 'arman@example.com', 'dana@example.com', 'timur@example.com', 'aigerim@example.com']

// Newest first, like GET /api/admin/traces. Built once per page load, relative to now.
export const TRACES: AgentTrace[] = buildTraces()

function buildTraces(): AgentTrace[] {
  const traces: AgentTrace[] = []
  const start = Date.now() - 6 * 60 * 60 * 1000
  let id = 500
  STUDENTS.forEach((email, index) => {
    const sessionId = 201 + index
    STORY.forEach((request, step) => {
      const createdAt = new Date(start + index * 60 * 60 * 1000 + step * 45 * 1000).toISOString()
      for (const trace of request) {
        id += 1
        traces.push({
          id,
          session_id: sessionId,
          user_email: email,
          model: null,
          tokens_in: 0,
          tokens_out: 0,
          latency_ms: 8,
          created_at: createdAt,
          ...trace,
        })
      }
    })
  })
  return traces.reverse()
}
