import { type FormEvent, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { coursesApi } from '../../api'
import type { Course, Language } from '../../api/types'
import { Alert, Button, ButtonLink, Card, Field, Loading, SelectField } from '../../components/ui'
import { LANGUAGES } from '../../i18n'
import { errorText } from '../../i18n/errors'
import { AdminHeader, RetryAlert, SectionTitle } from './parts'

export function AdminCoursesPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [courses, setCourses] = useState<Course[] | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    let cancelled = false
    coursesApi.list().then(
      (list) => {
        if (!cancelled) setCourses(list)
      },
      (err: unknown) => {
        if (!cancelled) setLoadError(errorText(t, err))
      },
    )
    return () => {
      cancelled = true
    }
  }, [t, reloadKey])

  function reload() {
    setLoadError(null)
    setCourses(null)
    setReloadKey((key) => key + 1)
  }

  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <AdminHeader title={t('admin.title')} text={t('admin.text')} />
        <ButtonLink variant="secondary" to="/admin/traces">
          {t('admin.traces.title')}
        </ButtonLink>
      </div>

      {loadError && <RetryAlert message={loadError} onRetry={reload} />}
      {courses === null && !loadError && <Loading label={t('common.loading')} />}

      {courses && (
        <section aria-labelledby="admin-courses" className="flex flex-col gap-3">
          <SectionTitle id="admin-courses">{t('admin.courses')}</SectionTitle>
          {courses.length === 0 && <Alert tone="info">{t('admin.noCourses')}</Alert>}
          {courses.map((course) => (
            <Card key={course.id} className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 className="text-lg font-semibold">{course.title}</h3>
                <p className="text-sm text-muted">
                  {t('chat.courseLanguage', { language: t(`languages.${course.language}`) })}
                </p>
              </div>
              <ButtonLink variant="secondary" to={`/admin/courses/${course.id}`}>
                {t('admin.open')}
              </ButtonLink>
            </Card>
          ))}
        </section>
      )}

      <NewCourseForm onCreated={(course) => navigate(`/admin/courses/${course.id}`)} />
    </div>
  )
}

function NewCourseForm({ onCreated }: { onCreated: (course: Course) => void }) {
  const { t, i18n } = useTranslation()
  const [title, setTitle] = useState('')
  const [language, setLanguage] = useState<Language>(
    LANGUAGES.find((lang) => lang === i18n.language) ?? 'ru',
  )
  const [titleError, setTitleError] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (saving) return
    if (!title.trim()) {
      setTitleError(t('auth.validation.required'))
      return
    }
    setTitleError(null)
    setError(null)
    setSaving(true)
    try {
      onCreated(await coursesApi.create({ title: title.trim(), language }))
    } catch (err) {
      setError(errorText(t, err))
      setSaving(false)
    }
  }

  return (
    <Card>
      <form noValidate onSubmit={(event) => void submit(event)} className="flex flex-col gap-4">
        <SectionTitle>{t('admin.newCourse')}</SectionTitle>
        {error && <Alert>{error}</Alert>}
        <div className="grid gap-4 sm:grid-cols-[1fr_12rem]">
          <Field
            label={t('admin.courseTitle')}
            value={title}
            maxLength={200}
            error={titleError ?? undefined}
            onChange={(event) => setTitle(event.target.value)}
          />
          <SelectField
            label={t('admin.courseLanguage')}
            value={language}
            onChange={(event) => setLanguage(event.target.value as Language)}
          >
            {LANGUAGES.map((lang) => (
              <option key={lang} value={lang}>
                {t(`languages.${lang}`)}
              </option>
            ))}
          </SelectField>
        </div>
        <Button type="submit" loading={saving} className="self-start">
          {t('admin.createCourse')}
        </Button>
      </form>
    </Card>
  )
}
