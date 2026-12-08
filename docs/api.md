# API

Контракт между frontend и backend для Milestone 2 и 3. Части, которых ещё нет в backend, помечены номером задачи, например «(T31)»: до неё frontend работает на тестовых данных. Формат запросов и ответов меняется только через PR с правкой этого файла.

## Общее

- Базовый адрес при локальном запуске: `http://localhost:8000`. Все пути начинаются с `/api`.
- Запросы и ответы — JSON. Даты — ISO 8601 в UTC. Идентификаторы — целые числа.
- Авторизация: заголовок `Authorization: Bearer <access_token>`. Нужна везде, кроме регистрации, входа, обновления токена, webhook и `/api/health`.
- Ошибка всегда имеет вид `{"detail": "<код или текст>"}`.
- Значения полей: `language` — `kk`, `ru`, `en`; `role` — `student`, `admin`; `plan` — `free`, `premium`.
- Интерактивная документация: `http://localhost:8000/docs`.

| Код | Когда |
|---|---|
| 400 | Неверный запрос |
| 401 | Нет токена (`not_authenticated`), токен неверный или просрочен (`invalid_token`) |
| 403 | Нет прав: нужен администратор (`admin_required`) |
| 404 | Объект не найден |
| 409 | Конфликт: e-mail уже занят (`email_taken`); нечего разбирать (`no_error_to_review`); задание не открыто (`item_not_open`) |
| 422 | Поля не прошли проверку |
| 429 | Дневной лимит сообщений (`daily_limit_reached`); слишком частые запросы (`too_many_requests`) с заголовком `Retry-After` — через сколько секунд можно повторить |

Ограничение частоты (`too_many_requests`) — не больше N запросов за последние 60 секунд:

| Группа | Запросы | Считается | N по умолчанию |
|---|---|---|---|
| Вход | `POST /api/auth/register`, `/login` | по IP-адресу, оба вместе | 10 (`RATE_LIMIT_AUTH_PER_MINUTE`) |
| Учёба | `POST /api/sessions/{id}/messages`, `/next`, `/items/next`, `/attempts` | по пользователю, все четыре вместе | 30 (`RATE_LIMIT_STUDY_PER_MINUTE`) |

`/api/auth/refresh` не ограничивается: refresh-токен нельзя подобрать. В Docker Desktop (Windows, macOS) все клиенты приходят к backend с одного адреса, поэтому лимит входа общий на всех; для демо его поднимают в `.env`.

Отклонённый запрос тоже не выполняется: сообщение не сохраняется и в дневной лимит не засчитывается. Без токена учебные запросы по-прежнему получают 401.

## Служебное

### GET /api/health

Ответ 200:

```json
{"status": "ok"}
```

## Авторизация

### POST /api/auth/register

Запрос:

```json
{"email": "student@example.com", "password": "secret123", "name": "Aliya", "language": "ru"}
```

Ответ 201:

```json
{"id": 1, "email": "student@example.com", "name": "Aliya", "language": "ru", "role": "student", "plan": "free"}
```

E-mail сохраняется в нижнем регистре: `Aliya@Mail.com` и `aliya@mail.com` — один аккаунт.

Ошибки: 409 — e-mail уже занят (`email_taken`); 422 — пароль короче 8 символов или длиннее 72 байт в UTF-8 (ограничение bcrypt; кириллицей это 36 символов), неверный e-mail.

### POST /api/auth/login

Запрос:

```json
{"email": "student@example.com", "password": "secret123"}
```

Ответ 200:

```json
{"access_token": "<jwt>", "refresh_token": "<jwt>", "token_type": "bearer"}
```

Ошибки: 401 — неверный e-mail или пароль (`invalid_credentials`).

### POST /api/auth/refresh

Запрос:

```json
{"refresh_token": "<jwt>"}
```

Ответ 200:

```json
{"access_token": "<jwt>", "token_type": "bearer"}
```

Ошибки: 401 — refresh-токен неверный или просрочен (`invalid_token`). Тогда frontend отправляет пользователя на страницу входа.

### GET /api/users/me

Ответ 200:

```json
{"id": 1, "email": "student@example.com", "name": "Aliya", "language": "ru", "role": "student", "plan": "free"}
```

### PATCH /api/users/me

Меняет имя и язык. Оба поля необязательные.

Запрос:

```json
{"name": "Aliya", "language": "kk"}
```

Ответ 200: пользователь в том же виде, что в `GET /api/users/me`.

## Курсы и материалы

### GET /api/courses

Ответ 200:

```json
[{"id": 1, "title": "Базы данных (SQL)", "language": "ru"}]
```

### GET /api/courses/{course_id}/topics

Ответ 200, темы по порядку (`position`). Курса нет — 404 `course_not_found`.

```json
[
  {"id": 1, "title": "SELECT и WHERE", "position": 1},
  {"id": 2, "title": "Сортировка и LIMIT", "position": 2}
]
```

### POST /api/courses

Только администратор.

Запрос:

```json
{"title": "Базы данных (SQL)", "language": "ru"}
```

Ответ 201: `{"id": 1, "title": "Базы данных (SQL)", "language": "ru"}`.

### POST /api/courses/{course_id}/topics

Только администратор.

Запрос:

```json
{"title": "JOIN", "position": 4}
```

Ответ 201: `{"id": 4, "title": "JOIN", "position": 4}`.

### POST /api/courses/{course_id}/materials

Только администратор. Запрос `multipart/form-data`: поле `title` и поле `file` (PDF, Markdown или TXT).

Ответ 201:

```json
{"id": 3, "title": "Конспект: JOIN", "chunks_count": 12}
```

Ошибки: 400 `unsupported_file_type` (не PDF, `.md` или `.txt`), `unreadable_file` (повреждённый PDF или текст не в UTF-8), `empty_material` (в файле нет текста); 404 `course_not_found`; 503 `llm_unavailable` (не удалось посчитать эмбеддинги, материал не сохранён).

### GET /api/courses/{course_id}/materials

Только администратор. Материалы курса в порядке загрузки, `chunks_count` — число фрагментов для поиска.

Ответ 200:

```json
[
  {"id": 3, "title": "Конспект: JOIN", "chunks_count": 12},
  {"id": 4, "title": "Конспект: GROUP BY", "chunks_count": 9}
]
```

Ошибки: 404 `course_not_found`.

## Чат

Одно сообщение студента — один ответ ассистента. Ответ приходит целиком, без стриминга.

### POST /api/sessions

Запрос:

```json
{"course_id": 1}
```

Ответ 201:

```json
{"id": 10, "course_id": 1, "created_at": "2026-11-16T09:00:00Z"}
```

Ошибки: 404 `course_not_found`.

### GET /api/sessions/{session_id}

Ответ 200 — та же сессия, что в `POST /api/sessions`:

```json
{"id": 10, "course_id": 1, "created_at": "2026-11-16T09:00:00Z"}
```

Ошибки: 404 `session_not_found` — сессии нет или она другого пользователя. Так же отвечают остальные эндпоинты с `{session_id}`.

### GET /api/sessions/{session_id}/messages

Ответ 200, сообщения от старых к новым:

```json
[
  {"id": 100, "role": "user", "agent": null, "content": "Что делает GROUP BY?", "citations": [], "ai_generated": false, "created_at": "2026-11-16T09:01:00Z"},
  {"id": 101, "role": "assistant", "agent": "teacher", "content": "GROUP BY объединяет строки...", "citations": [{"material_id": 3, "material_title": "Конспект: агрегаты и GROUP BY", "chunk_id": 41}], "ai_generated": true, "created_at": "2026-11-16T09:01:06Z"}
]
```

### POST /api/sessions/{session_id}/messages

Запрос. `content` — от 1 до 4000 символов. `topic_id` и `action` необязательные. `action` — `explain` (объяснение), `hint` (наводящий вопрос) или `review_error` (разбор последней неверной попытки), по умолчанию `explain`. Если у студента есть выданное задание без попытки, backend сам отвечает в режиме `hint` с условием этого задания. Задание ищется во всех сессиях студента, поэтому новая сессия не обходит правило. Открытое задание у студента одно: выдача нового закрывает задания в других сессиях. Если SQL из ответа Teacher даёт результат эталона задания курса, которое студент ещё не решил верно, такой ответ не отдаётся: Teacher пишет его заново без этого запроса, а если решение осталось, SQL из ответа убирается. Указанная тема запоминается в сессии для следующих сообщений. Ответ — на языке из профиля пользователя.

```json
{"content": "Что делает GROUP BY?", "topic_id": 3, "action": "explain"}
```

Ответ 201 — сообщение ассистента:

```json
{
  "id": 101,
  "role": "assistant",
  "agent": "teacher",
  "content": "GROUP BY объединяет строки с одинаковым значением...",
  "citations": [{"material_id": 3, "material_title": "Конспект: агрегаты и GROUP BY", "chunk_id": 41}],
  "ai_generated": true,
  "created_at": "2026-11-16T09:01:06Z"
}
```

Если в материалах курса ответа нет, `citations` пустой, а в `content` об этом сказано прямо.

`review_error`: Teacher объясняет ошибку по диагнозу экзаменатора — условию задания, запросу студента, тегам ошибки и тексту ошибки SQL. Разбирается задание последней попытки, даже если открыто новое задание без попытки. Эталона Teacher не видит и исправленный запрос целиком не пишет. Сообщение считается в дневной лимит. Обычно его отправляет кнопка «Разобрать ошибку» на странице задания.

```json
{"content": "Разбери мою ошибку", "action": "review_error"}
```

Ошибки: 404 `session_not_found`, `topic_not_found` (темы нет или она из другого курса); 409 `no_error_to_review` — в сессии нет попытки или последняя попытка верная (в лимит не засчитывается); 429 `daily_limit_reached` — исчерпан дневной лимит плана Free; 503 `llm_unavailable` — модель не ответила, сообщение не сохранено и в лимит не засчитано.

Сообщения с `ai_generated: true` frontend показывает с пометкой «Сгенерировано ИИ».

## Наставник

Mentor решает, что делать дальше, по карте освоения тем. LLM не вызывается, поэтому в дневной лимит не считается. Текст карточки frontend собирает из переводов по `action`.

### POST /api/sessions/{session_id}/next

Тело запроса пустое.

Ответ 200 — решение наставника (`MentorDecision`):

```json
{"action": "practice", "topic_id": 1, "topic_title": "SELECT и WHERE", "p_known": 0.58, "threshold": 0.95}
```

| `action` | Когда | Что предлагает frontend |
|---|---|---|
| `learn` | Тема ещё не объяснялась в сессии и попыток по ней нет | Объяснить тему (сообщение `explain`) |
| `practice` | Вероятность освоения ниже порога | Задание по теме |
| `next_topic` | Тема освоена; `topic_id` — следующая неосвоенная тема | Перейти на тему |
| `course_done` | Освоены все темы; `topic_id`, `topic_title` и `p_known` — `null` | Открыть прогресс |

`p_known` — вероятность освоения темы от 0 до 1 по модели BKT, `threshold` — порог освоения.

Наставник только предлагает: текущую тему сессии он не меняет. Её меняют `topic_id` в сообщении и `POST /api/sessions/{session_id}/items/next`. Если текущей темы нет, наставник берёт первую неосвоенную; `next_topic` тоже ведёт на первую неосвоенную тему по порядку, поэтому пропущенные темы идут первыми.

Ошибки: 404 `session_not_found`; 429 `too_many_requests`.

## Задания

Эталонный запрос (`answer_key`) не возвращается ни в одном ответе. Задания и попытки не засчитываются в дневной лимит сообщений: модель при проверке не вызывается.

### POST /api/sessions/{session_id}/items/next

Выдаёт следующее задание по теме, самое лёгкое из группы: сначала задания без попыток (освоение меняет только первая попытка), потом нерешённые, потом любые. Открытое сейчас задание снова не выдаётся, если в теме есть другое, поэтому запрос работает и как «Другое задание». Новое задание становится открытым в сессии и закрывает открытые задания студента в других сессиях. Пока по открытому заданию нет попытки, Teacher в чате даёт только наводящий вопрос.

Запрос:

```json
{"topic_id": 4}
```

Ответ 200:

```json
{
  "id": 10,
  "topic_id": 4,
  "type": "sql_query",
  "prompt": "Выведите имя каждого сотрудника и название его отдела. Сотрудников без отдела не выводите. Столбцы: имя сотрудника, название отдела.",
  "schema": [
    {"table": "departments", "columns": ["id INTEGER", "name TEXT"]},
    {"table": "employees", "columns": ["id INTEGER", "name TEXT", "department_id INTEGER", "salary INTEGER", "hire_date TEXT"]}
  ],
  "difficulty": 1,
  "source": "bank"
}
```

`source` — `bank` (банк заданий) или `generated` (написано LLM): такое задание frontend показывает с пометкой «Сгенерировано ИИ».

Ошибки: 404 `session_not_found`, `topic_not_found` (темы нет или она из другого курса), `no_items` (в теме нет заданий).

### POST /api/sessions/{session_id}/attempts

Проверяет запрос студента исполнением в учебной базе SQLite и сравнивает результат с результатом эталона. Отвечать можно только на задание, открытое в этой сессии (`items/next`).

Запрос:

```json
{"item_id": 10, "answer": "SELECT e.name, d.name FROM employees e JOIN departments d ON d.id = e.department_id"}
```

`answer` — от 1 до 4000 символов, пробелы по краям обрезаются.

Ответ 201.

```json
{
  "attempt_id": 45,
  "correct": false,
  "score": 0.0,
  "feedback_code": "wrong_result",
  "columns": ["name", "name"],
  "rows": [["Айгерим Садыкова", "Разработка"], ["Ержан Мукашев", "Разработка"]],
  "error": null,
  "misconception_tags": ["missing_rows"],
  "mastery": {"topic_id": 4, "p_before": 0.48, "p_after": 0.31, "mastered": false, "counted": true},
  "next": {"action": "practice", "topic_id": 4, "topic_title": "JOIN", "p_known": 0.31, "threshold": 0.95}
}
```

- `feedback_code` — `correct`, `wrong_result` или `sql_error`. Текст для пользователя frontend берёт из переводов.
- Сравниваются число и порядок столбцов и строки результата. Имена столбцов не важны: `COUNT(*)` и `COUNT(*) AS total` — одно и то же. Порядок строк важен, только если задание требует сортировку.
- `columns` и `rows` — результат запроса студента, не больше 50 строк. При `sql_error` оба пустые.
- `error` — при `sql_error` текст ошибки на английском, иначе `null`. Обычно это текст SQLite (`no such table: staff`), а также:
  - `only SELECT and WITH queries are allowed` — запрос меняет данные или настройки (INSERT, UPDATE, DELETE, DROP, ATTACH, PRAGMA и т. п.);
  - `the query took longer than 2 seconds`;
  - `the result has more than 1000 rows`;
  - `the query returned no result` — пустой запрос или только комментарий.
- После верной попытки задание закрывается; после неверной остаётся открытым, можно пробовать снова.
- `misconception_tags` — диагноз ошибки. Его ставит код по сравнению результатов, а не LLM. При верном ответе список пустой. Список тегов фиксированный, текст для пользователя frontend берёт из переводов по коду тега:

  | Тег | Когда |
  |---|---|
  | `sql_error` | Запрос не выполнился |
  | `wrong_columns` | Другое число столбцов или те же столбцы в другом порядке |
  | `missing_rows` | Не хватает строк эталона |
  | `extra_rows` | Есть лишние строки |
  | `wrong_values` | Строк столько же, но значения другие |
  | `wrong_order` | Данные совпали, порядок нет (когда задание требует сортировку) |

  Обычно тег один. `missing_rows` и `extra_rows` приходят вместе, когда строк другое число и часть из них неверная (например, неверное условие JOIN).

- `mastery` — вероятность освоения темы до и после этой попытки по модели BKT; `mastered` — достигнут ли порог. Освоение меняет только первая попытка студента по заданию, как в данных, на которых обучены параметры BKT. У повторной попытки `counted: false`, а `p_before` и `p_after` равны.
- `next` — следующее решение наставника в том же виде, что в `POST /api/sessions/{session_id}/next`.

Ошибки: 404 `session_not_found`, `item_not_found` (задания нет или оно из другого курса); 409 `item_not_open` — задание не выдано в этой сессии, уже решено верно или заменено другим; 422 — пустой или слишком длинный `answer`.

## Прогресс

### GET /api/progress?course_id=1

Карта освоения тем курса и последние 20 попыток студента в этом курсе, новые сверху.

Ответ 200:

```json
{
  "threshold": 0.95,
  "topics": [
    {"topic_id": 1, "title": "SELECT и WHERE", "position": 1, "p_known": 0.97, "attempts_count": 6, "mastered": true},
    {"topic_id": 2, "title": "Сортировка и LIMIT", "position": 2, "p_known": 0.31, "attempts_count": 2, "mastered": false},
    {"topic_id": 3, "title": "Агрегаты и GROUP BY", "position": 3, "p_known": 0.1, "attempts_count": 0, "mastered": false}
  ],
  "recent_attempts": [
    {"attempt_id": 45, "item_id": 10, "topic_id": 2, "prompt": "Выведите трёх самых высокооплачиваемых сотрудников...", "correct": false, "created_at": "2026-11-30T10:15:00Z"}
  ]
}
```

Темы — по `position`. Если по теме ещё не было попыток, `p_known` — начальное значение модели, `attempts_count` — 0.

Ошибки: 404 `course_not_found`; 422 — нет `course_id`.

## Администратор

Только для `role: admin`, студент получает 403 `admin_required`. Список материалов курса — в разделе «Курсы и материалы».

### GET /api/admin/topics/{topic_id}/items

Задания темы, сначала лёгкие. Эталон `answer_key` есть только в ответах для администратора: здесь, в ответе генерации заданий и в журнале агентов (трасса генерации). Студенту эталон не отдаётся никогда. `source` — `bank` (банк заданий) или `generated` (создано LLM, T38).

Ответ 200:

```json
[
  {
    "id": 10,
    "topic_id": 4,
    "type": "sql_query",
    "prompt": "Выведите имя каждого сотрудника и название его отдела...",
    "answer_key": "SELECT e.name, d.name FROM employees e JOIN departments d ON d.id = e.department_id",
    "difficulty": 1,
    "ordered": false,
    "source": "bank"
  }
]
```

Ошибки: 404 `topic_not_found`.

### GET /api/admin/traces

Журнал агентов: каждый вызов агента — одна строка, новые сверху.

Параметры, все необязательные: `session_id`; `agent` — `teacher`, `examiner` или `mentor`; `limit` — от 1 до 100, по умолчанию 50; `offset` — по умолчанию 0.

```
GET /api/admin/traces?session_id=10&agent=teacher&limit=50&offset=0
```

Ответ 200:

```json
[
  {
    "id": 301,
    "session_id": 10,
    "user_email": "student@example.com",
    "agent": "teacher",
    "model": "gemini-2.5-flash",
    "tokens_in": 1840,
    "tokens_out": 210,
    "latency_ms": 2350,
    "created_at": "2026-11-30T10:16:02Z",
    "input": {"mode": "hint", "question": "Как решить?", "topic_title": "JOIN", "task_prompt": "Выведите имя каждого сотрудника..."},
    "output": {"text": "Подумайте, какое условие связывает две таблицы...", "citations": [{"material_id": 3, "material_title": "Конспект: JOIN", "chunk_id": 41}]}
  },
  {
    "id": 300,
    "session_id": 10,
    "user_email": "student@example.com",
    "agent": "examiner",
    "model": null,
    "tokens_in": 0,
    "tokens_out": 0,
    "latency_ms": 12,
    "created_at": "2026-11-30T10:15:40Z",
    "input": {"action": "next_item", "topic_id": 4},
    "output": {"item_id": 10}
  }
]
```

`model` — `null`, если агент не вызывал LLM (проверка в песочнице, решения наставника). `session_id` и `user_email` — `null` у вызовов вне учебной сессии (генерация заданий администратором). Состав `input` и `output` зависит от агента и режима. У Teacher `output.blocked_item_id` — id задания, которое решал бы этот ответ; такой ответ студенту не ушёл, следующая строка журнала — ответ, написанный заново (во входе `blocked_query`).

Ошибки: 422 — неизвестный `agent`, `limit` или `offset` вне диапазона.

### POST /api/admin/topics/{topic_id}/items/generate

Examiner через LLM предлагает SQL-задания по теме. Образец для модели — до трёх заданий банка этой темы (сначала той же сложности) и учебная база темы; условия остальных заданий темы, включая созданные раньше, передаются с просьбой их не повторять. Каждое задание проверяется: эталон должен выполниться в песочнице без ошибки и вернуть хотя бы одну строку, задание с `ordered: true` — содержать `ORDER BY` и быть в теме, где в банке есть задания с сортировкой, а результат не должен совпадать с результатом другого задания темы (или задания из того же ответа модели) с тем же `ordered`; иначе задание отбрасывается. Сохранённые задания получают `source: generated` и сложность из запроса. Если модель трижды подряд ответила невалидным JSON — 503. Вызов пишется в журнал агентов (`agent: examiner`, без сессии).

Запрос: `count` — от 1 до 5, `difficulty` — от 1 до 3.

```json
{"count": 3, "difficulty": 1}
```

Ответ 201: `created` — сохранённые задания в том же виде, что в `GET /api/admin/topics/{topic_id}/items`; `rejected` — сколько отброшено проверкой. Причина каждого отказа — в журнале агентов.

```json
{"created": [{"id": 21, "topic_id": 4, "type": "sql_query", "prompt": "...", "answer_key": "SELECT ...", "difficulty": 1, "ordered": false, "source": "generated"}], "rejected": 1}
```

Ошибки: 404 `topic_not_found`, `no_items` (в теме нет заданий банка — нет ни образца, ни учебной базы); 422 — `count` или `difficulty` вне диапазона; 503 `llm_unavailable`.

## Оплата

### GET /api/billing/plans

Ответ 200. Сумма в примере условная.

```json
[
  {"code": "free", "daily_message_limit": 20, "price": null},
  {"code": "premium", "daily_message_limit": null, "price": {"amount": "4.99", "currency": "USD", "interval": "month"}}
]
```

### GET /api/billing/subscription

Ответ 200:

```json
{"plan": "free", "status": "active", "current_period_end": null, "messages_used_today": 7, "daily_message_limit": 20, "provider": "mock"}
```

Для Premium `daily_message_limit` равен `null`, `current_period_end` — дата конца оплаченного периода. `provider` — `mock` (тестовый провайдер, Premium подключается сразу) или `paddle`.

### POST /api/billing/checkout

Возвращает данные, по которым frontend открывает оплату. Тело запроса пустое.

Ответ 200, провайдер Paddle:

```json
{
  "provider": "paddle",
  "environment": "sandbox",
  "client_token": "test_xxxxxxxx",
  "price_id": "pri_xxxxxxxx",
  "custom_data": {"user_id": "1"}
}
```

Frontend инициализирует Paddle.js значениями `environment` и `client_token` и открывает Paddle Checkout с `price_id`, e-mail пользователя и `custom_data`.

Ответ 200, тестовый провайдер:

```json
{"provider": "mock"}
```

В этом случае frontend вызывает `POST /api/billing/mock/complete`.

### POST /api/billing/mock/complete

Работает только с тестовым провайдером. Включает Premium текущему пользователю.

Ответ 200: подписка в том же виде, что в `GET /api/billing/subscription`. Если провайдер не тестовый — 404.

### POST /api/billing/webhook

Вызывает Paddle, не frontend. Авторизация — подпись в заголовке `Paddle-Signature`, токен не нужен.

Ответ 200: `{"received": true}`. Неверная подпись — 400 `{"detail": "invalid_signature"}`, данные не меняются.

После успешной оплаты подписка меняется не мгновенно: frontend несколько секунд опрашивает `GET /api/billing/subscription`.
