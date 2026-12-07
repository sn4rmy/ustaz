# Ustaz

A learning assistant for university students built around three interacting agents: a Teacher, an Examiner and a Mentor. It teaches SQL using the course's own materials, checks answers by actually running the student's queries, and tracks which topics the student has mastered.

This is the team project for the course and the practical part of our diploma project "Intelligent learning assistant based on interacting agents (teacher, examiner, mentor)".

## Problem

Students preparing for exams mostly use general chatbots. These don't know the course materials, don't remember what the student already knows, often just give away the answer, and grade their own explanations.

## How it works

- **Teacher** explains topics based on the uploaded course materials and cites the source.
- **Examiner** gives tasks and grades them. SQL answers are checked by running the query on a test database, not by the model's opinion.
- **Mentor** keeps a model of the student's knowledge (Bayesian Knowledge Tracing), decides what to do next and plans reviews.

The interface is available in Kazakh, Russian and English.

## Team

| Name | Role |
|---|---|
| Dinmukhamet Arkhabekov | Team Lead, Backend, ML/AI |
| Zhaskanat | Frontend |
| Abylaikhan | DevOps/QA, Payments |

## Tech stack

| Part | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite, Tailwind CSS |
| Backend | Python 3.12, FastAPI, SQLAlchemy, LangGraph |
| Database | PostgreSQL + pgvector |
| ML | pyBKT, pandas, scikit-learn |
| Payments | Paddle (sandbox) |
| Infrastructure | Docker Compose, GitHub Actions |

## Repository structure

```
frontend/   web client
backend/    API, agents, orchestration
ml/         student model training
docs/       diagrams and presentations
```

## Getting started

### Whole project in Docker

Needs [Git](https://git-scm.com) and [Docker Desktop](https://www.docker.com/products/docker-desktop/) (on Windows with WSL 2). Start Docker Desktop before running the commands. Ports 8000 and 5173 must be free.

0. Get the code:

   ```bash
   git clone https://github.com/sn4rmy/ustaz.git
   cd ustaz
   ```

1. Create the settings file and set `JWT_SECRET` in it: any random string of at least 32 characters. For a real LLM also set `GEMINI_API_KEY`, or use `LLM_PROVIDER=fake` to run without a key (the chat then answers with stub text).

   ```bash
   cp .env.example .env    # Windows: copy .env.example .env
   ```

   A random `JWT_SECRET` in Windows PowerShell, without Python:

   ```powershell
   $b = New-Object byte[] 48; [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($b); [Convert]::ToBase64String($b)
   ```

2. Build and start the database, backend and frontend. `-d` runs them in the background and gives the terminal back; without it, run the next steps in a second terminal.

   ```bash
   docker compose up --build -d
   ```

   - site: http://localhost:5173
   - API docs: http://localhost:8000/docs

   Database migrations run automatically when the backend starts.

3. Fill in the SQL course (topics and lecture notes):

   ```bash
   docker compose exec backend python -m app.scripts.seed
   ```

4. Create an administrator (the password is asked for):

   ```bash
   docker compose exec backend python -m app.scripts.create_admin --email admin@example.com --name Admin
   ```

5. Stop with `docker compose down`. The data stays; `docker compose down -v` also deletes the database and uploaded materials.

Payments use the test provider by default. To pay through the Paddle sandbox, see [docs/payments.md](docs/payments.md).

#### If something goes wrong

| Problem | What to do |
|---|---|
| Docker Desktop says "WSL is unresponsive" | Update WSL in PowerShell as administrator: `winget install --id Microsoft.WSL --exact --source winget`, then restart the computer |
| `port is already allocated` | Something else uses port 8000 or 5173: stop it, or stop an older run with `docker compose down` |
| `required variable JWT_SECRET is missing a value` | `.env` is missing or `JWT_SECRET` in it is empty (step 1) |
| Chat answers with stub text | `LLM_PROVIDER=fake` is set; for real answers set `gemini` and `GEMINI_API_KEY` |
| Changed `LLM_PROVIDER` from `fake` to `gemini`, and search in the materials gives nothing useful | The notes were indexed by the fake provider. Start over: `docker compose down -v`, `docker compose up --build -d`, then step 3 again |
| Changed `.env` | Apply it with `docker compose up -d` |

Logs of the backend: `docker compose logs -f backend`.

### Frontend

```bash
cd frontend
cp .env.example .env
npm install
npm run dev    # http://localhost:5173
```

Without a running backend, set `VITE_MOCK_API=all` in `frontend/.env`: the app then works on test data. Details are in [frontend/README.md](frontend/README.md).
