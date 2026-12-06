import type { TFunction } from 'i18next'
import { type FormEvent, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useParams } from 'react-router'

import { adminApi, coursesApi } from '../../api'
import { ApiError } from '../../api/client'
import type { AdminItem, Topic } from '../../api/types'
import { Alert, Badge, Button, Card, Loading, SelectField } from '../../components/ui'
import { errorText } from '../../i18n/errors'
import { AdminHeader, RetryAlert, SectionTitle } from './parts'

export function AdminTopicPage() {
  const { courseId, topicId } = useParams()
  return (
    <TopicAdmin key={`${courseId}-${topicId}`} courseId={Number(courseId)} topicId={Number(topicId)} />
  )
}

interface TopicData {
  topic: Topic
  items: AdminItem[]
}

async function loadTopic(courseId: number, topicId: number): Promise<TopicData> {
  const [topics, items] = await Promise.all([coursesApi.topics(courseId), adminApi.items(topicId)])
  const topic = topics.find((t) => t.id === topicId)
  if (!topic) throw new ApiError(404, 'topic_not_found')
  return { topic, items }
}

function easyFirst(a: AdminItem, b: AdminItem): number {
  return a.difficulty - b.difficulty || a.id - b.id
}

const COUNTS = [1, 2, 3, 4, 5]
const DIFFICULTIES = [1, 2, 3]

function generateErrorText(t: TFunction, err: unknown): string {
  // Until T38 the backend has no generate route and answers with a plain 404 or 405.
  if (
    err instanceof ApiError &&
    (err.status === 404 || err.status === 405) &&
    err.detail !== 'topic_not_found'
  ) {
    return t('admin.generate.unavailable')
  }
  return errorText(t, err)
}

function TopicAdmin({ courseId, topicId }: { courseId: number; topicId: number }) {
  const { t } = useTranslation()
  const [data, setData] = useState<TopicData | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let cancelled = false
    loadTopic(courseId, topicId).then(
      (loaded) => {
        if (!cancelled) setData(loaded)
      },
      (err: unknown) => {
        if (!cancelled) setLoadError(errorText(t, err))
      },
    )
    return () => {
      cancelled = true
    }
  }, [courseId, topicId, t, reloadKey])

  const back = { to: `/admin/courses/${courseId}`, label: t('admin.backToCourse') }

  if (!data) {
    return (
      <div className="mx-auto flex w-full max-w-3xl flex-col gap-6">
        <AdminHeader title={t('admin.items.title')} back={back} />
        {loadError ? (
          <RetryAlert
            message={loadError}
            onRetry={() => {
              setLoadError(null)
              setReloadKey((key) => key + 1)
            }}
          />
        ) : (
          <Loading label={t('common.loading')} />
        )}
      </div>
    )
  }

  const { topic, items } = data

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-6">
      <AdminHeader title={topic.title} text={t('admin.items.text')} back={back} />

      <GenerateForm
        topicId={topic.id}
        onCreated={(created) => setData({ topic, items: [...items, ...created].sort(easyFirst) })}
      />

      <section aria-labelledby="admin-items" className="flex flex-col gap-3">
        <SectionTitle id="admin-items">
          {t('admin.items.title')} <span className="text-muted">· {items.length}</span>
        </SectionTitle>
        {items.length === 0 && <Alert tone="info">{t('admin.items.empty')}</Alert>}
        {items.map((item) => (
          <ItemCard key={item.id} item={item} />
        ))}
      </section>
    </div>
  )
}

function ItemCard({ item }: { item: AdminItem }) {
  const { t } = useTranslation()
  return (
    <Card className="flex flex-col gap-3">
      <div className="flex flex-wrap gap-2">
        <Badge className="bg-surface-muted text-muted">
          {t('task.difficulty', { level: item.difficulty })}
        </Badge>
        <Badge
          className={
            item.source === 'generated' ? 'bg-warning-soft text-warning' : 'bg-primary-soft text-primary'
          }
        >
          {t(`admin.items.source.${item.source}`)}
        </Badge>
        {item.ordered && (
          <Badge className="bg-surface-muted text-muted">{t('admin.items.ordered')}</Badge>
        )}
      </div>
      <p>{item.prompt}</p>
      <div>
        <p className="mb-1 text-sm font-medium">{t('admin.items.answerKey')}</p>
        <pre className="overflow-x-auto rounded-xl border border-border bg-surface-muted px-3 py-2 font-mono text-sm">
          <code>{item.answer_key}</code>
        </pre>
      </div>
    </Card>
  )
}

function GenerateForm({
  topicId,
  onCreated,
}: {
  topicId: number
  onCreated: (created: AdminItem[]) => void
}) {
  const { t } = useTranslation()
  const [count, setCount] = useState(3)
  const [difficulty, setDifficulty] = useState(1)
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<string | null>(null)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (generating) return
    setGenerating(true)
    setError(null)
    setResult(null)
    try {
      const { created, rejected } = await adminApi.generateItems(topicId, { count, difficulty })
      onCreated(created)
      setResult(t('admin.generate.result', { created: created.length, rejected }))
    } catch (err) {
      setError(generateErrorText(t, err))
    } finally {
      setGenerating(false)
    }
  }

  return (
    <Card>
      <form onSubmit={(event) => void submit(event)} className="flex flex-col gap-4">
        <div>
          <SectionTitle>{t('admin.generate.title')}</SectionTitle>
          <p className="mt-1 text-sm text-muted">{t('admin.generate.text')}</p>
        </div>
        {error && <Alert tone="warning">{error}</Alert>}
        {result && <Alert tone="success">{result}</Alert>}
        <div className="flex flex-wrap items-end gap-3">
          <SelectField
            label={t('admin.generate.count')}
            value={count}
            disabled={generating}
            onChange={(event) => setCount(Number(event.target.value))}
            className="w-32"
          >
            {COUNTS.map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </SelectField>
          <SelectField
            label={t('admin.generate.difficulty')}
            value={difficulty}
            disabled={generating}
            onChange={(event) => setDifficulty(Number(event.target.value))}
            className="w-32"
          >
            {DIFFICULTIES.map((n) => (
              <option key={n} value={n}>
                {n}
              </option>
            ))}
          </SelectField>
          <Button type="submit" loading={generating}>
            {generating ? t('admin.generate.running') : t('admin.generate.button')}
          </Button>
        </div>
      </form>
    </Card>
  )
}
