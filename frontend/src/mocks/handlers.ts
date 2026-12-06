import { ApiError } from '../api/client'
import type {
  AccessToken,
  AdminItem,
  AttemptResult,
  CheckoutResponse,
  Course,
  CourseCreate,
  GenerateItemsRequest,
  AgentTrace,
  GenerateItemsResult,
  Item,
  Language,
  LoginRequest,
  Material,
  Message,
  PlanInfo,
  RegisterRequest,
  SendMessageRequest,
  StudySession,
  Subscription,
  Topic,
  TopicCreate,
  TraceFilters,
  TokenPair,
  User,
  UserUpdate,
} from '../api/types'
import i18n from '../i18n'
import { EXPLANATIONS, HINT, ITEMS, MATERIALS, NO_TOPIC, SCHEMA } from './course'
import { delay, type MockUser, nextId, save, state, today } from './store'
import { TRACES } from './traces'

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

function findCourse(courseId: number): Course {
  const course = state.courses.find((c) => c.id === courseId)
  if (!course) throw new ApiError(404, 'course_not_found')
  return course
}

function findTopic(topicId: number): Topic {
  const topic = Object.values(state.topics)
    .flat()
    .find((t) => t.id === topicId)
  if (!topic) throw new ApiError(404, 'topic_not_found')
  return topic
}

const MATERIAL_EXTENSIONS = ['.pdf', '.md', '.txt']

export const mockCourses = {
  list: (): Promise<Course[]> => delay([...state.courses]),

  topics(courseId: number): Promise<Topic[]> {
    try {
      findCourse(courseId)
    } catch (error) {
      return Promise.reject(error)
    }
    const topics = [...(state.topics[courseId] ?? [])]
    return delay(topics.sort((a, b) => a.position - b.position || a.id - b.id))
  },

  create(data: CourseCreate): Promise<Course> {
    const course: Course = { id: nextId(), title: data.title.trim(), language: data.language }
    state.courses.push(course)
    save()
    return delay({ ...course })
  },

  createTopic(courseId: number, data: TopicCreate): Promise<Topic> {
    try {
      findCourse(courseId)
    } catch (error) {
      return Promise.reject(error)
    }
    const topic: Topic = { id: nextId(), title: data.title.trim(), position: data.position }
    ;(state.topics[courseId] ??= []).push(topic)
    save()
    return delay({ ...topic })
  },

  materials(courseId: number): Promise<Material[]> {
    try {
      findCourse(courseId)
    } catch (error) {
      return Promise.reject(error)
    }
    return delay([...(state.materials[courseId] ?? [])])
  },

  uploadMaterial(courseId: number, title: string, file: File): Promise<Material> {
    try {
      findCourse(courseId)
    } catch (error) {
      return Promise.reject(error)
    }
    const name = file.name.toLowerCase()
    if (!MATERIAL_EXTENSIONS.some((ext) => name.endsWith(ext))) {
      return Promise.reject(new ApiError(400, 'unsupported_file_type'))
    }
    if (file.size === 0) return Promise.reject(new ApiError(400, 'empty_material'))
    // Roughly one fragment per kilobyte, like a real chunker on plain text.
    const material: Material = {
      id: nextId(),
      title: title.trim(),
      chunks_count: Math.max(1, Math.ceil(file.size / 1000)),
    }
    ;(state.materials[courseId] ??= []).push(material)
    save()
    return delay({ ...material }, 1500)
  },
}

function bankItems(topicId: number): AdminItem[] {
  return ITEMS.filter((item) => item.topicId === topicId).map((item) => ({
    id: item.id,
    topic_id: item.topicId,
    type: 'sql_query',
    prompt: item.prompt,
    answer_key: item.answers[0],
    difficulty: item.difficulty,
    ordered: item.answers[0].includes('order by'),
    source: 'bank',
  }))
}

export const mockAdmin = {
  items(topicId: number): Promise<AdminItem[]> {
    try {
      findTopic(topicId)
    } catch (error) {
      return Promise.reject(error)
    }
    const generated = state.generatedItems.filter((item) => item.topic_id === topicId)
    const items = [...bankItems(topicId), ...generated]
    return delay(items.sort((a, b) => a.difficulty - b.difficulty || a.id - b.id))
  },

  generateItems(topicId: number, data: GenerateItemsRequest): Promise<GenerateItemsResult> {
    let topic: Topic
    try {
      topic = findTopic(topicId)
    } catch (error) {
      return Promise.reject(error)
    }
    // The real Examiner drops items whose answer key fails in the sandbox; here one of several.
    const rejected = data.count > 1 ? 1 : 0
    const created: AdminItem[] = []
    for (let i = 0; i < data.count - rejected; i += 1) {
      const id = nextId()
      created.push({
        id,
        topic_id: topicId,
        type: 'sql_query',
        prompt: `Тестовое задание №${id} по теме «${topic.title}»: выведите имена всех студентов.`,
        answer_key: 'SELECT name FROM students',
        difficulty: data.difficulty,
        ordered: false,
        source: 'generated',
      })
    }
    state.generatedItems.push(...created)
    save()
    return delay({ created, rejected }, 2000)
  },

  traces({ session_id, agent, limit = 50, offset = 0 }: TraceFilters): Promise<AgentTrace[]> {
    const traces = TRACES.filter(
      (trace) =>
        (session_id === undefined || trace.session_id === session_id) &&
        (agent === undefined || trace.agent === agent),
    )
    return delay(traces.slice(offset, offset + limit))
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

function teacherReply(data: SendMessageRequest): Pick<Message, 'content' | 'citations'> {
  const lang = currentLanguage()
  const topicId = data.topic_id
  if (topicId === undefined || !EXPLANATIONS[topicId]) {
    return { content: NO_TOPIC[lang], citations: [] }
  }
  const material = MATERIALS[topicId]
  const citations = [
    { material_id: material.id, material_title: material.title, chunk_id: material.chunkId },
  ]
  const content = data.action === 'hint' ? HINT[lang] : EXPLANATIONS[topicId][lang]
  return { content, citations }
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
    try {
      findSession(sessionId)
      countMessage()
    } catch (error) {
      save()
      return Promise.reject(error)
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
      ...teacherReply(data),
    }
    history.push(answer)
    save()
    return delay({ ...answer }, 900)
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
    try {
      findSession(sessionId)
    } catch (error) {
      return Promise.reject(error)
    }
    const items = ITEMS.filter((item) => item.topicId === topicId)
    if (items.length === 0) return Promise.reject(new ApiError(404, 'no_items'))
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
    const item = ITEMS.find((i) => i.id === itemId)
    if (!state.sessions.some((s) => s.id === sessionId) || !item) {
      return Promise.reject(new ApiError(404, 'item_not_found'))
    }
    const base = { attempt_id: nextId(), columns: [], rows: [] }
    const sql = answer.trim()
    if (WRITE_STATEMENT.test(sql)) {
      return delay({ ...base, correct: false, score: 0, feedback_code: 'sql_error', error: 'attempt to write a readonly database' }, 500)
    }
    if (!/^(select|with)\b/i.test(sql)) {
      return delay({ ...base, correct: false, score: 0, feedback_code: 'sql_error', error: `near "${sql.split(/\s+/)[0] ?? ''}": syntax error` }, 500)
    }
    if (item.answers.map(normalize).includes(normalize(sql))) {
      return delay({ ...base, correct: true, score: 1, feedback_code: 'correct', columns: item.columns, rows: item.rows, error: null }, 500)
    }
    // The fake backend can't run SQL, so a wrong answer comes back without rows.
    return delay({ ...base, correct: false, score: 0, feedback_code: 'wrong_result', error: null }, 500)
  },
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
