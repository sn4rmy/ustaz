import type {
  AdminItem,
  Course,
  Language,
  Material,
  Message,
  MisconceptionTag,
  Plan,
  Role,
  Topic,
} from '../api/types'
import { COURSE, MATERIALS, TOPICS } from './course'

// State of the fake backend. Kept in localStorage, so a page reload doesn't log you out.

export interface MockUser {
  id: number
  email: string
  password: string
  name: string
  language: Language
  role: Role
}

export interface MockSession {
  id: number
  user_id: number
  course_id: number
  created_at: string
  // Optional: sessions saved before the Mentor existed don't have them.
  current_topic_id?: number
  explained_topic_ids?: number[]
  last_attempt?: { item_id: number; correct: boolean; tags: MisconceptionTag[] }
}

export interface MockAttempt {
  id: number
  item_id: number
  topic_id: number
  correct: boolean
  created_at: string
}

export interface MockState {
  lastId: number
  users: MockUser[]
  courses: Course[]
  // Per course id.
  topics: Record<number, Topic[]>
  materials: Record<number, Material[]>
  // Items made by the "Generate" button; the bank items come from course.ts.
  generatedItems: AdminItem[]
  sessions: MockSession[]
  messages: Record<number, Message[]>
  // Index of the next item to give out, per topic.
  itemCursor: Record<number, number>
  // The student model per topic: probability the topic is known and graded attempts.
  mastery: Record<number, { p: number; attempts: number }>
  // Graded attempts, oldest first.
  attempts: MockAttempt[]
  plan: Plan
  periodEnd: string | null
  usage: { date: string; count: number }
}

const KEY = 'ustaz_mock_state'

// Registration makes only students, so the admin pages need a ready-made admin.
const TEST_ADMIN: MockUser = {
  id: 1,
  email: 'admin@example.com',
  password: 'admin12345',
  name: 'Admin',
  language: 'ru',
  role: 'admin',
}

function initialState(): MockState {
  return {
    lastId: 100,
    users: [TEST_ADMIN],
    courses: [COURSE],
    topics: { [COURSE.id]: TOPICS },
    materials: {
      [COURSE.id]: Object.values(MATERIALS).map(({ id, title }) => ({ id, title, chunks_count: 8 })),
    },
    generatedItems: [],
    sessions: [],
    messages: {},
    itemCursor: {},
    mastery: {},
    attempts: [],
    plan: 'free',
    periodEnd: null,
    usage: { date: today(), count: 0 },
  }
}

export function today(): string {
  return new Date().toISOString().slice(0, 10)
}

function load(): MockState {
  try {
    const saved = localStorage.getItem(KEY)
    if (saved) {
      const loaded = { ...initialState(), ...(JSON.parse(saved) as Partial<MockState>) }
      // State saved before the admin pages existed has no admin user.
      if (!loaded.users.some((user) => user.email === TEST_ADMIN.email)) {
        loaded.users.push(TEST_ADMIN)
      }
      return loaded
    }
  } catch {
    // Broken or unavailable storage: start from scratch.
  }
  return initialState()
}

export const state: MockState = load()

export function save(): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(state))
  } catch {
    // Without storage the test data lives until reload.
  }
}

export function nextId(): number {
  state.lastId += 1
  return state.lastId
}

// Imitates network latency so loading states are visible.
export function delay<T>(value: T, ms = 300): Promise<T> {
  return new Promise((resolve) => setTimeout(() => resolve(value), ms))
}
