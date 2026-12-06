import { type FormEvent, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { coursesApi } from '../../api'
import { ApiError } from '../../api/client'
import type { Course, Material, Topic } from '../../api/types'
import { Alert, Button, Card, Field, Loading } from '../../components/ui'
import { errorText } from '../../i18n/errors'
import { MaterialUploadForm } from './MaterialUploadForm'
import { AdminHeader, RetryAlert, SectionTitle } from './parts'

export function AdminCoursePage() {
  const { courseId } = useParams()
  return <CourseAdmin key={courseId} courseId={Number(courseId)} />
}

interface CourseData {
  course: Course
  topics: Topic[]
  materials: Material[]
}

async function loadCourse(courseId: number): Promise<CourseData> {
  const [courses, topics, materials] = await Promise.all([
    coursesApi.list(),
    coursesApi.topics(courseId),
    coursesApi.materials(courseId),
  ])
  const course = courses.find((c) => c.id === courseId)
  if (!course) throw new ApiError(404, 'course_not_found')
  return { course, topics, materials }
}

function byPosition(a: Topic, b: Topic): number {
  return a.position - b.position || a.id - b.id
}

function CourseAdmin({ courseId }: { courseId: number }) {
  const { t } = useTranslation()
  const [data, setData] = useState<CourseData | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let cancelled = false
    loadCourse(courseId).then(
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
  }, [courseId, t, reloadKey])

  const back = { to: '/admin', label: t('admin.allCourses') }

  if (!data) {
    return (
      <div className="mx-auto flex w-full max-w-5xl flex-col gap-6">
        <AdminHeader title={t('admin.course')} back={back} />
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

  const { course, topics, materials } = data
  const nextPosition = Math.max(0, ...topics.map((topic) => topic.position)) + 1

  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col gap-6">
      <AdminHeader
        title={course.title}
        text={t('chat.courseLanguage', { language: t(`languages.${course.language}`) })}
        back={back}
      />

      <div className="grid items-start gap-6 lg:grid-cols-2">
        <Card className="flex flex-col gap-4">
          <section aria-labelledby="admin-topics" className="flex flex-col gap-3">
            <SectionTitle id="admin-topics">{t('admin.topics')}</SectionTitle>
            <p className="text-sm text-muted">{t('admin.topicsText')}</p>
            {topics.length === 0 ? (
              <Alert tone="info">{t('admin.noTopics')}</Alert>
            ) : (
              <ol className="-mx-2 flex flex-col">
                {topics.map((topic) => (
                  <li key={topic.id}>
                    <Link
                      to={`/admin/courses/${course.id}/topics/${topic.id}`}
                      className="flex min-h-11 items-center gap-3 rounded-xl px-2 py-2 hover:bg-surface-muted"
                    >
                      <span className="w-6 shrink-0 text-right font-mono text-sm text-muted">
                        {topic.position}
                      </span>
                      <span className="min-w-0 flex-1 font-medium">{topic.title}</span>
                      <span className="shrink-0 text-sm font-medium text-primary">
                        {t('admin.itemsLink')} →
                      </span>
                    </Link>
                  </li>
                ))}
              </ol>
            )}
          </section>
          {/* A new key after each topic resets the form and its default position. */}
          <NewTopicForm
            key={topics.length}
            courseId={course.id}
            defaultPosition={nextPosition}
            onCreated={(topic) =>
              setData({ ...data, topics: [...topics, topic].sort(byPosition) })
            }
          />
        </Card>

        <Card className="flex flex-col gap-4">
          <section aria-labelledby="admin-materials" className="flex flex-col gap-3">
            <SectionTitle id="admin-materials">{t('admin.materials')}</SectionTitle>
            <p className="text-sm text-muted">{t('admin.materialsText')}</p>
            {materials.length === 0 ? (
              <Alert tone="info">{t('admin.noMaterials')}</Alert>
            ) : (
              <ul className="flex flex-col divide-y divide-border">
                {materials.map((material) => (
                  <li key={material.id} className="flex flex-wrap items-baseline gap-x-3 py-2">
                    <span className="min-w-0 flex-1 font-medium break-words">{material.title}</span>
                    <span className="text-sm text-muted">
                      {t('admin.chunks', { count: material.chunks_count })}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
          <MaterialUploadForm
            courseId={course.id}
            onUploaded={(material) => setData({ ...data, materials: [...materials, material] })}
          />
        </Card>
      </div>
    </div>
  )
}

interface NewTopicFormProps {
  courseId: number
  defaultPosition: number
  onCreated: (topic: Topic) => void
}

function NewTopicForm({ courseId, defaultPosition, onCreated }: NewTopicFormProps) {
  const { t } = useTranslation()
  const [title, setTitle] = useState('')
  const [position, setPosition] = useState(String(defaultPosition))
  const [titleError, setTitleError] = useState<string | null>(null)
  const [positionError, setPositionError] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (saving) return
    const positionNumber = Number(position)
    const badTitle = !title.trim()
    const badPosition = !Number.isInteger(positionNumber) || positionNumber < 1
    setTitleError(badTitle ? t('auth.validation.required') : null)
    setPositionError(badPosition ? t('admin.positionInvalid') : null)
    if (badTitle || badPosition) return
    setError(null)
    setSaving(true)
    try {
      onCreated(await coursesApi.createTopic(courseId, { title: title.trim(), position: positionNumber }))
    } catch (err) {
      setError(errorText(t, err))
      setSaving(false)
    }
  }

  return (
    <form
      noValidate
      onSubmit={(event) => void submit(event)}
      className="flex flex-col gap-3 border-t border-border pt-4"
    >
      <h3 className="font-semibold">{t('admin.newTopic')}</h3>
      {error && <Alert>{error}</Alert>}
      <div className="grid gap-3 sm:grid-cols-[1fr_6rem]">
        <Field
          label={t('admin.topicTitle')}
          value={title}
          maxLength={200}
          error={titleError ?? undefined}
          onChange={(event) => setTitle(event.target.value)}
        />
        <Field
          label={t('admin.position')}
          type="number"
          inputMode="numeric"
          min={1}
          value={position}
          error={positionError ?? undefined}
          onChange={(event) => setPosition(event.target.value)}
        />
      </div>
      <Button type="submit" variant="secondary" loading={saving} className="self-start">
        {t('admin.addTopic')}
      </Button>
    </form>
  )
}
