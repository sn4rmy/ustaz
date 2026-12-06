import { type ChangeEvent, type FormEvent, useId, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { coursesApi } from '../../api'
import type { Material } from '../../api/types'
import { Alert, Button, Field } from '../../components/ui'
import { errorText } from '../../i18n/errors'

// The same formats the backend accepts (docs/api.md, POST /api/courses/{id}/materials).
const EXTENSIONS = ['.pdf', '.md', '.txt']

function isSupported(file: File): boolean {
  const name = file.name.toLowerCase()
  return EXTENSIONS.some((ext) => name.endsWith(ext))
}

function titleFromFileName(name: string): string {
  return name.replace(/\.[^.]+$/, '').slice(0, 200)
}

interface Props {
  courseId: number
  onUploaded: (material: Material) => void
}

export function MaterialUploadForm({ courseId, onUploaded }: Props) {
  const { t } = useTranslation()
  const fileId = useId()
  const fileInput = useRef<HTMLInputElement>(null)
  const [title, setTitle] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [titleError, setTitleError] = useState<string | null>(null)
  const [fileError, setFileError] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [success, setSuccess] = useState<string | null>(null)
  const [uploading, setUploading] = useState(false)

  function chooseFile(event: ChangeEvent<HTMLInputElement>) {
    const chosen = event.target.files?.[0] ?? null
    setFile(chosen)
    setSuccess(null)
    setFileError(chosen && !isSupported(chosen) ? t('errors.unsupported_file_type') : null)
    if (chosen && !title.trim()) setTitle(titleFromFileName(chosen.name))
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (uploading) return
    const badTitle = !title.trim()
    const badFile = !file ? t('admin.upload.noFile') : !isSupported(file) ? t('errors.unsupported_file_type') : null
    setTitleError(badTitle ? t('auth.validation.required') : null)
    setFileError(badFile)
    if (badTitle || badFile || !file) return
    setError(null)
    setSuccess(null)
    setUploading(true)
    try {
      const material = await coursesApi.uploadMaterial(courseId, title.trim(), file)
      onUploaded(material)
      setSuccess(t('admin.upload.success', { title: material.title, count: material.chunks_count }))
      setTitle('')
      setFile(null)
      if (fileInput.current) fileInput.current.value = ''
    } catch (err) {
      setError(errorText(t, err))
    } finally {
      setUploading(false)
    }
  }

  return (
    <form
      noValidate
      onSubmit={(event) => void submit(event)}
      className="flex flex-col gap-3 border-t border-border pt-4"
    >
      <h3 className="font-semibold">{t('admin.upload.title')}</h3>
      {error && <Alert>{error}</Alert>}
      {success && <Alert tone="success">{success}</Alert>}

      <div className="flex flex-col gap-1.5">
        <span id={`${fileId}-label`} className="text-sm font-medium">
          {t('admin.upload.file')}
        </span>
        <div className="flex flex-wrap items-center gap-3">
          {/* The native input is hidden: its "No file chosen" text ignores the interface language. */}
          <input
            ref={fileInput}
            id={fileId}
            type="file"
            accept={EXTENSIONS.join(',')}
            aria-labelledby={`${fileId}-label ${fileId}-button`}
            aria-invalid={fileError ? true : undefined}
            aria-describedby={`${fileId}-hint${fileError ? ` ${fileId}-error` : ''}`}
            disabled={uploading}
            onChange={chooseFile}
            className="peer sr-only"
          />
          <label
            id={`${fileId}-button`}
            htmlFor={fileId}
            className="inline-flex min-h-11 cursor-pointer items-center rounded-full border border-border bg-surface px-5 py-2 text-sm font-semibold transition-colors peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-primary peer-disabled:cursor-not-allowed peer-disabled:opacity-50 hover:border-text/30 hover:bg-surface-muted"
          >
            {t('admin.upload.choose')}
          </label>
          <span className="min-w-0 flex-1 truncate text-sm text-muted">
            {file ? file.name : t('admin.upload.noFileChosen')}
          </span>
        </div>
        <p id={`${fileId}-hint`} className="text-sm text-muted">
          {t('admin.upload.formats')}
        </p>
        {fileError && (
          <p id={`${fileId}-error`} className="text-sm text-danger">
            {fileError}
          </p>
        )}
      </div>

      <Field
        label={t('admin.upload.name')}
        value={title}
        maxLength={200}
        disabled={uploading}
        error={titleError ?? undefined}
        onChange={(event) => setTitle(event.target.value)}
      />

      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" loading={uploading}>
          {uploading ? t('admin.upload.uploading') : t('admin.upload.button')}
        </Button>
        {uploading && <span className="text-sm text-muted">{t('admin.upload.wait')}</span>}
      </div>
    </form>
  )
}
