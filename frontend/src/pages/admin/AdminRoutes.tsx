import { Route, Routes } from 'react-router'

import { NotFoundPage } from '../NotFoundPage'
import { AdminCoursePage } from './AdminCoursePage'
import { AdminCoursesPage } from './AdminCoursesPage'
import { AdminTopicPage } from './AdminTopicPage'
import { AdminTracesPage } from './AdminTracesPage'

// Everything under /admin; App.tsx loads this file as a separate chunk.
export function AdminRoutes() {
  return (
    <Routes>
      <Route index element={<AdminCoursesPage />} />
      <Route path="courses/:courseId" element={<AdminCoursePage />} />
      <Route path="courses/:courseId/topics/:topicId" element={<AdminTopicPage />} />
      <Route path="traces" element={<AdminTracesPage />} />
      <Route path="*" element={<NotFoundPage />} />
    </Routes>
  )
}
