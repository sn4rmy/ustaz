import type * as MockHandlers from '../mocks/handlers'
import { request } from './client'
import { isMocked } from './config'
import { tokens } from './tokens'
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
  LoginRequest,
  Material,
  MentorDecision,
  Message,
  PlanInfo,
  Progress,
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
} from './types'

// One function per endpoint of docs/api.md. VITE_MOCK_API decides which ones use test data.

// VITE_MOCK_API is replaced by a constant at build time. With "none" (also the default) the
// import() branch is dropped, so the test data from src/mocks never gets into dist.
function loadMocks(): Promise<typeof MockHandlers> {
  return (import.meta.env.VITE_MOCK_API ?? 'none') === 'none'
    ? Promise.reject(new Error('API mocks are disabled'))
    : import('../mocks/handlers')
}

export const authApi = {
  register: (data: RegisterRequest): Promise<User> =>
    isMocked('auth')
      ? loadMocks().then((m) => m.mockAuth.register(data))
      : request('/api/auth/register', { method: 'POST', body: data, auth: false }),

  login: (data: LoginRequest): Promise<TokenPair> =>
    isMocked('auth')
      ? loadMocks().then((m) => m.mockAuth.login(data))
      : request('/api/auth/login', { method: 'POST', body: data, auth: false }),

  refresh: (refreshToken: string): Promise<AccessToken> =>
    isMocked('auth')
      ? loadMocks().then((m) => m.mockAuth.refresh(refreshToken))
      : request('/api/auth/refresh', {
          method: 'POST',
          body: { refresh_token: refreshToken },
          auth: false,
        }),
}

// The plan comes from billing, so with mocked billing it is taken from the test data.
const planFromBilling = (user: User): User | Promise<User> =>
  isMocked('billing') && !isMocked('auth')
    ? loadMocks().then((m) => m.withMockPlan(user))
    : user

export const usersApi = {
  me: (): Promise<User> =>
    isMocked('auth')
      ? loadMocks().then((m) => m.mockAuth.me(tokens.access()))
      : request<User>('/api/users/me').then(planFromBilling),

  update: (data: UserUpdate): Promise<User> =>
    isMocked('auth')
      ? loadMocks().then((m) => m.mockAuth.updateMe(tokens.access(), data))
      : request<User>('/api/users/me', { method: 'PATCH', body: data }).then(planFromBilling),
}

export const coursesApi = {
  list: (): Promise<Course[]> =>
    isMocked('courses') ? loadMocks().then((m) => m.mockCourses.list()) : request('/api/courses'),

  topics: (courseId: number): Promise<Topic[]> =>
    isMocked('courses')
      ? loadMocks().then((m) => m.mockCourses.topics(courseId))
      : request(`/api/courses/${courseId}/topics`),

  create: (data: CourseCreate): Promise<Course> =>
    isMocked('courses')
      ? loadMocks().then((m) => m.mockCourses.create(data))
      : request('/api/courses', { method: 'POST', body: data }),

  createTopic: (courseId: number, data: TopicCreate): Promise<Topic> =>
    isMocked('courses')
      ? loadMocks().then((m) => m.mockCourses.createTopic(courseId, data))
      : request(`/api/courses/${courseId}/topics`, { method: 'POST', body: data }),

  materials: (courseId: number): Promise<Material[]> =>
    isMocked('courses')
      ? loadMocks().then((m) => m.mockCourses.materials(courseId))
      : request(`/api/courses/${courseId}/materials`),

  uploadMaterial: (courseId: number, title: string, file: File): Promise<Material> => {
    if (isMocked('courses')) {
      return loadMocks().then((m) => m.mockCourses.uploadMaterial(courseId, title, file))
    }
    const form = new FormData()
    form.append('title', title)
    form.append('file', file)
    return request(`/api/courses/${courseId}/materials`, { method: 'POST', body: form })
  },
}

export const adminApi = {
  items: (topicId: number): Promise<AdminItem[]> =>
    isMocked('admin')
      ? loadMocks().then((m) => m.mockAdmin.items(topicId))
      : request(`/api/admin/topics/${topicId}/items`),

  generateItems: (topicId: number, data: GenerateItemsRequest): Promise<GenerateItemsResult> =>
    isMocked('admin')
      ? loadMocks().then((m) => m.mockAdmin.generateItems(topicId, data))
      : request(`/api/admin/topics/${topicId}/items/generate`, { method: 'POST', body: data }),

  traces: (filters: TraceFilters): Promise<AgentTrace[]> =>
    isMocked('admin')
      ? loadMocks().then((m) => m.mockAdmin.traces(filters))
      : request(`/api/admin/traces?${traceQuery(filters)}`),
}

function traceQuery(filters: TraceFilters): string {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined) query.set(key, String(value))
  }
  return query.toString()
}

export const chatApi = {
  createSession: (courseId: number): Promise<StudySession> =>
    isMocked('chat')
      ? loadMocks().then((m) => m.mockChat.createSession(courseId))
      : request('/api/sessions', { method: 'POST', body: { course_id: courseId } }),

  session: (sessionId: number): Promise<StudySession> =>
    isMocked('chat')
      ? loadMocks().then((m) => m.mockChat.session(sessionId))
      : request(`/api/sessions/${sessionId}`),

  messages: (sessionId: number): Promise<Message[]> =>
    isMocked('chat')
      ? loadMocks().then((m) => m.mockChat.messages(sessionId))
      : request(`/api/sessions/${sessionId}/messages`),

  send: (sessionId: number, data: SendMessageRequest): Promise<Message> =>
    isMocked('chat')
      ? loadMocks().then((m) => m.mockChat.send(sessionId, data))
      : request(`/api/sessions/${sessionId}/messages`, { method: 'POST', body: data }),

  // The Mentor's decision; no LLM call, so it doesn't count towards the daily limit.
  next: (sessionId: number): Promise<MentorDecision> =>
    isMocked('chat')
      ? loadMocks().then((m) => m.mockChat.next(sessionId))
      : request(`/api/sessions/${sessionId}/next`, { method: 'POST' }),
}

export const itemsApi = {
  next: (sessionId: number, topicId: number): Promise<Item> =>
    isMocked('items')
      ? loadMocks().then((m) => m.mockItems.next(sessionId, topicId))
      : request(`/api/sessions/${sessionId}/items/next`, {
          method: 'POST',
          body: { topic_id: topicId },
        }),

  attempt: (sessionId: number, itemId: number, answer: string): Promise<AttemptResult> =>
    isMocked('items')
      ? loadMocks().then((m) => m.mockItems.attempt(sessionId, itemId, answer))
      : request(`/api/sessions/${sessionId}/attempts`, {
          method: 'POST',
          body: { item_id: itemId, answer },
        }),
}

export const progressApi = {
  get: (courseId: number): Promise<Progress> =>
    isMocked('progress')
      ? loadMocks().then((m) => m.mockProgress.get(courseId))
      : request(`/api/progress?course_id=${courseId}`),
}

export const billingApi = {
  plans: (): Promise<PlanInfo[]> =>
    isMocked('billing')
      ? loadMocks().then((m) => m.mockBilling.plans())
      : request('/api/billing/plans'),

  subscription: (): Promise<Subscription> =>
    isMocked('billing')
      ? loadMocks().then((m) => m.mockBilling.subscription())
      : request('/api/billing/subscription'),

  checkout: (): Promise<CheckoutResponse> =>
    isMocked('billing')
      ? loadMocks().then((m) => m.mockBilling.checkout())
      : request('/api/billing/checkout', { method: 'POST' }),

  completeMock: (): Promise<Subscription> =>
    isMocked('billing')
      ? loadMocks().then((m) => m.mockBilling.completeMock())
      : request('/api/billing/mock/complete', { method: 'POST' }),
}
