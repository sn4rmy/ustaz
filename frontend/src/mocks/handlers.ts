import { ApiError } from '../api/client'
import type {
  AccessToken,
  AttemptResult,
  CheckoutResponse,
  Course,
  Item,
  Language,
  LoginRequest,
  MentorDecision,
  Message,
  PlanInfo,
  Progress,
  RegisterRequest,
  SendMessageRequest,
  StudySession,
  Subscription,
  Topic,
  TokenPair,
  User,
  UserUpdate,
} from '../api/types'
import i18n from '../i18n'
import {
  COURSE,
  EXPLANATIONS,
  HINT,
  ITEMS,
  MATERIALS,
  type MockItem,
  type MockTag,
  NO_TOPIC,
  REVIEW,
  SCHEMA,
  TOPICS,
} from './course'
import { decide, isMastered, pKnown, THRESHOLD, updateMastery } from './mentor'
import { delay, type MockSession, type MockUser, nextId, save, state, today } from './store'

// Fake backend: same answers and error codes as described in docs/api.md.

const FREE_DAILY_LIMIT = 20

function currentLanguage(): Language {
  const lang = i18n.language
  return lang === 'kk' || lang === 'en' ? lang : 'ru'
}

function toUser(user: MockUser): User {
  const { id, email, name, language, role } = user
  return { id, email, name, language, role, plan: state.plan }
}

function issueTokens(user: MockUser): TokenPair {
  return {
    access_token: `mock-access-${user.id}`,
    refresh_token: `mock-refresh-${user.id}`,
    token_type: 'bearer',
  }
}

function userFromToken(token: string | null, prefix: string): MockUser | undefined {
  if (!token?.startsWith(prefix)) return undefined
  const id = Number(token.slice(prefix.length))
  return state.users.find((user) => user.id === id)
}

function requireUser(token: string | null): MockUser {
  if (!token) throw new ApiError(401, 'not_authenticated')
  const user = userFromToken(token, 'mock-access-')
  if (!user) throw new ApiError(401, 'invalid_token')
  return user
}

export const mockAuth = {
  register(data: RegisterRequest): Promise<User> {
    const email = data.email.trim().toLowerCase()
    if (state.users.some((user) => user.email === email)) {
      return Promise.reject(new ApiError(409, 'email_taken'))
    }
    const user: MockUser = { ...data, email, name: data.name.trim(), id: nextId(), role: 'student' }
    state.users.push(user)
    save()
    return delay(toUser(user))
  },

  login(data: LoginRequest): Promise<TokenPair> {
    const email = data.email.trim().toLowerCase()
    const user = state.users.find((u) => u.email === email && u.password === data.password)
    if (!user) return Promise.reject(new ApiError(401, 'invalid_credentials'))
    return delay(issueTokens(user))
  },

  refresh(refreshToken: string): Promise<AccessToken> {
    const user = userFromToken(refreshToken, 'mock-refresh-')
    if (!user) return Promise.reject(new ApiError(401, 'invalid_token'))
    return delay({ access_token: issueTokens(user).access_token, token_type: 'bearer' })
  },

  me(token: string | null): Promise<User> {
    try {
      return delay(toUser(requireUser(token)), 150)
    } catch (error) {
      return Promise.reject(error)
    }
  },

  updateMe(token: string | null, data: UserUpdate): Promise<User> {
    try {
      const user = requireUser(token)
      if (data.name !== undefined) user.name = data.name.trim()
      if (data.language !== undefined) user.language = data.language
      save()
      return delay(toUser(user), 150)
    } catch (error) {
      return Promise.reject(error)
    }
  },
}

export const mockCourses = {
  list: (): Promise<Course[]> => delay([COURSE]),
  topics(courseId: number): Promise<Topic[]> {
    if (courseId !== COURSE.id) return Promise.reject(new ApiError(404, 'course_not_found'))
    return delay(TOPICS)
  },
}

function findSession(sessionId: number) {
  const session = state.sessions.find((s) => s.id === sessionId)
  if (!session) throw new ApiError(404, 'session_not_found')
  return session
}

function countMessage(): void {
  if (state.usage.date !== today()) state.usage = { date: today(), count: 0 }
  if (state.plan === 'free' && state.usage.count >= FREE_DAILY_LIMIT) {
    throw new ApiError(429, 'daily_limit_reached')
  }
  state.usage.count += 1
}

function citationsFor(topicId: number): Message['citations'] {
  const material = MATERIALS[topicId]
  if (!material) return []
  return [{ material_id: material.id, material_title: material.title, chunk_id: material.chunkId }]
}

function teacherReply(
  data: SendMessageRequest,
  session: MockSession,
): Pick<Message, 'content' | 'citations'> {
  const lang = currentLanguage()
  const lastAttempt = session.last_attempt
  if (data.action === 'review_error' && lastAttempt) {
    const tag = lastAttempt.tags[0]
    const texts = tag in REVIEW ? REVIEW[tag as MockTag] : REVIEW.wrong_values
    const topicId = ITEMS.find((item) => item.id === lastAttempt.item_id)?.topicId
    return { content: texts[lang], citations: topicId === undefined ? [] : citationsFor(topicId) }
  }
  // Like the backend, the topic of an earlier message stays for the next ones.
  const topicId = data.topic_id ?? session.current_topic_id
  if (topicId === undefined || !EXPLANATIONS[topicId]) {
    return { content: NO_TOPIC[lang], citations: [] }
  }
  const content = data.action === 'hint' ? HINT[lang] : EXPLANATIONS[topicId][lang]
  return { content, citations: citationsFor(topicId) }
}

export const mockChat = {
  createSession(courseId: number): Promise<StudySession> {
    const session = {
      id: nextId(),
      user_id: 0,
      course_id: courseId,
      created_at: new Date().toISOString(),
    }
    state.sessions.push(session)
    state.messages[session.id] = []
    save()
    const { id, course_id, created_at } = session
    return delay({ id, course_id, created_at })
  },

  session(sessionId: number): Promise<StudySession> {
    try {
      const { id, course_id, created_at } = findSession(sessionId)
      return delay({ id, course_id, created_at }, 150)
    } catch (error) {
      return Promise.reject(error)
    }
  },

  messages(sessionId: number): Promise<Message[]> {
    try {
      findSession(sessionId)
      // A copy: the page keeps its own list in React state.
      return delay([...(state.messages[sessionId] ?? [])])
    } catch (error) {
      return Promise.reject(error)
    }
  },

  send(sessionId: number, data: SendMessageRequest): Promise<Message> {
    let session: MockSession
    try {
      session = findSession(sessionId)
      const lastAttempt = session.last_attempt
      // Checked before the limit: a refused review isn't counted.
      if (data.action === 'review_error' && (!lastAttempt || lastAttempt.correct)) {
        throw new ApiError(409, 'no_error_to_review')
      }
      countMessage()
    } catch (error) {
      save()
      return Promise.reject(error)
    }
    if (data.topic_id !== undefined) session.current_topic_id = data.topic_id
    const topicId = session.current_topic_id
    const explained = session.explained_topic_ids ?? []
    if ((data.action ?? 'explain') === 'explain' && topicId !== undefined && !explained.includes(topicId)) {
      session.explained_topic_ids = [...explained, topicId]
    }
    const now = new Date().toISOString()
    const history = (state.messages[sessionId] ??= [])
    history.push({
      id: nextId(),
      role: 'user',
      agent: null,
      content: data.content,
      citations: [],
      ai_generated: false,
      created_at: now,
    })
    const answer: Message = {
      id: nextId(),
      role: 'assistant',
      agent: 'teacher',
      ai_generated: true,
      created_at: now,
      ...teacherReply(data, session),
    }
    history.push(answer)
    save()
    return delay({ ...answer }, 900)
  },

  next(sessionId: number): Promise<MentorDecision> {
    try {
      return delay(decide(findSession(sessionId)), 200)
    } catch (error) {
      return Promise.reject(error)
    }
  },
}

const WRITE_STATEMENT = /\b(insert|update|delete|drop|alter|create|replace|truncate|attach|pragma)\b/i

// Lowercase, single spaces, no spaces around punctuation, no trailing semicolon.
function normalize(sql: string): string {
  return sql
    .toLowerCase()
    .replace(/"/g, "'")
    .replace(/\s+/g, ' ')
    .replace(/\s*([,()=<>*])\s*/g, '$1')
    .replace(/;\s*$/, '')
    .trim()
}

export const mockItems = {
  next(sessionId: number, topicId: number): Promise<Item> {
    let session: MockSession
    try {
      session = findSession(sessionId)
    } catch (error) {
      return Promise.reject(error)
    }
    const items = ITEMS.filter((item) => item.topicId === topicId)
    if (items.length === 0) return Promise.reject(new ApiError(404, 'no_items'))
    session.current_topic_id = topicId
    const cursor = state.itemCursor[topicId] ?? 0
    state.itemCursor[topicId] = cursor + 1
    save()
    const item = items[cursor % items.length]
    return delay({
      id: item.id,
      topic_id: item.topicId,
      type: 'sql_query',
      prompt: item.prompt,
      schema: SCHEMA,
      difficulty: item.difficulty,
    })
  },

  attempt(sessionId: number, itemId: number, answer: string): Promise<AttemptResult> {
    const session = state.sessions.find((s) => s.id === sessionId)
    const item = ITEMS.find((i) => i.id === itemId)
    if (!session) return Promise.reject(new ApiError(404, 'session_not_found'))
    if (!item) return Promise.reject(new ApiError(404, 'item_not_found'))
    const { tags, ...graded } = grade(item, answer.trim())
    const { before, after } = updateMastery(item.topicId, graded.correct)
    session.current_topic_id = item.topicId
    session.last_attempt = { item_id: item.id, correct: graded.correct, tags }
    const attemptId = nextId()
    state.attempts.push({
      id: attemptId,
      item_id: item.id,
      topic_id: item.topicId,
      correct: graded.correct,
      created_at: new Date().toISOString(),
    })
    save()
    return delay(
      {
        ...graded,
        attempt_id: attemptId,
        score: graded.correct ? 1 : 0,
        misconception_tags: tags,
        mastery: { topic_id: item.topicId, p_before: before, p_after: after, mastered: isMastered(after) },
        next: decide(session),
      },
      500,
    )
  },
}

const RECENT_ATTEMPTS = 20

export const mockProgress = {
  get(courseId: number): Promise<Progress> {
    if (courseId !== COURSE.id) return Promise.reject(new ApiError(404, 'course_not_found'))
    const topics = TOPICS.map((topic) => {
      const p = pKnown(topic.id)
      return {
        topic_id: topic.id,
        title: topic.title,
        position: topic.position,
        p_known: p,
        attempts_count: state.mastery[topic.id]?.attempts ?? 0,
        mastered: isMastered(p),
      }
    })
    const recent = state.attempts.slice(-RECENT_ATTEMPTS).reverse()
    return delay({
      threshold: THRESHOLD,
      topics,
      recent_attempts: recent.map((attempt) => ({
        attempt_id: attempt.id,
        item_id: attempt.item_id,
        topic_id: attempt.topic_id,
        prompt: ITEMS.find((item) => item.id === attempt.item_id)?.prompt ?? '',
        correct: attempt.correct,
        created_at: attempt.created_at,
      })),
    })
  },
}

type Graded = Pick<AttemptResult, 'correct' | 'feedback_code' | 'columns' | 'rows' | 'error'> & {
  tags: MockTag[]
}

function selectList(sql: string): string {
  return normalize(sql).match(/^select (.*?) from /)?.[1] ?? ''
}

function grade(item: MockItem, sql: string): Graded {
  const sqlError = (error: string): Graded => ({
    correct: false,
    feedback_code: 'sql_error',
    columns: [],
    rows: [],
    error,
    tags: ['sql_error'],
  })
  if (WRITE_STATEMENT.test(sql)) return sqlError('only SELECT and WITH queries are allowed')
  if (!/^(select|with)\b/i.test(sql)) return sqlError(`near "${sql.split(/\s+/)[0] ?? ''}": syntax error`)
  if (item.answers.map(normalize).includes(normalize(sql))) {
    const { columns, rows } = item
    return { correct: true, feedback_code: 'correct', columns, rows, error: null, tags: [] }
  }
  // The fake backend can't run SQL: a wrong answer comes back without rows, and the tag
  // is a guess from the column list.
  const sameColumns = item.answers.some((accepted) => selectList(accepted) === selectList(sql))
  return {
    correct: false,
    feedback_code: 'wrong_result',
    columns: [],
    rows: [],
    error: null,
    tags: [sameColumns ? 'wrong_values' : 'wrong_columns'],
  }
}

function subscription(): Subscription {
  const premium = state.plan === 'premium'
  return {
    plan: state.plan,
    status: 'active',
    current_period_end: state.periodEnd,
    messages_used_today: state.usage.date === today() ? state.usage.count : 0,
    daily_message_limit: premium ? null : FREE_DAILY_LIMIT,
  }
}

// With a real auth backend but mocked billing, the plan shown in the header follows the mock.
export function withMockPlan(user: User): User {
  return { ...user, plan: state.plan }
}

export const mockBilling = {
  plans: (): Promise<PlanInfo[]> =>
    delay([
      { code: 'free', daily_message_limit: FREE_DAILY_LIMIT, price: null },
      {
        code: 'premium',
        daily_message_limit: null,
        price: { amount: '4.99', currency: 'USD', interval: 'month' },
      },
    ]),
  subscription: (): Promise<Subscription> => delay(subscription(), 200),
  checkout: (): Promise<CheckoutResponse> => delay({ provider: 'mock' }),
  completeMock(): Promise<Subscription> {
    state.plan = 'premium'
    const end = new Date()
    end.setMonth(end.getMonth() + 1)
    state.periodEnd = end.toISOString()
    save()
    return delay(subscription(), 800)
  },
}
