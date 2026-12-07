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

## MVP

| ID | User story | Milestone | Required part |
|---|---|---|---|
| US-01 | As a student, I want to sign up and log in so that my progress is saved | M2 | |
| US-02 | As an administrator, I want to create the "Databases (SQL)" course with topics and upload materials so that the assistant teaches from them | M2 | |
| US-03 | As a student, I want to ask a question on a topic and get an explanation that cites the source | M2 | **AI agent** (Teacher) |
| US-04 | As a student, I want to solve an SQL task and find out right away whether my query is correct | M2 | **AI agent** (Examiner) |
| US-05 | As a student, I want to buy Premium to remove the daily message limit | M2 | **Payment** |
| US-06 | As a student, I want to use the interface in Kazakh, Russian or English | M2 | |
| US-07 | As a student, I want to see a mastery map of the topics so that I know what to review before the exam | M3 | **ML** (BKT) |
| US-08 | As a student, I want the assistant to suggest the next step itself: an explanation, a task or a review | M3 | **AI agent** (Mentor) |
| US-09 | As a student, I want my mistake explained, not just marked "wrong" | M3 | **AI agent** (Examiner → Teacher) |
| US-10 | As an administrator, I want to see the log of agent calls to find errors | M3 | |

Where the required parts live:

- **Payment:** Paddle Billing in sandbox mode: checkout in the browser, a signed webhook updates the subscription. A mock provider gives the same flow without Paddle. Code: `backend/app/billing`, setup: [docs/payments.md](docs/payments.md).
- **AI agents:** Teacher, Examiner and Mentor, called only by the LangGraph orchestrator. Code: `backend/app/agents`, `backend/app/orchestrator`.
- **ML:** Bayesian Knowledge Tracing. Trained with pyBKT on open datasets in `ml/` (results: [ml/bkt/results.md](ml/bkt/results.md)); the backend updates each topic's mastery after every graded attempt (`backend/app/student_model`).

## Team

| Name | Role | Responsible for |
|---|---|---|
| Dinmukhamet Arkhabekov | Team Lead, Backend, ML/AI | Agents and orchestrator, LLM adapter, course materials search, SQL sandbox, BKT model |
| Zhaskanat Zhabykbai | Frontend | Web client, design, Kazakh/Russian/English interface |
| Abylaikhan Bazarbai | DevOps/QA, Payments | Docker, CI, payments and subscriptions, API tests |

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

## Documentation

| Document | What it covers |
|---|---|
| [docs/api.md](docs/api.md) | API contract between frontend and backend |
| [docs/architecture.png](docs/architecture.png) | Component diagram |
| [docs/gantt.md](docs/gantt.md) | Gantt chart: tasks by week, owners, dependencies |
| [docs/risks.md](docs/risks.md) | Risks and plan B |
| [docs/competitors.md](docs/competitors.md) | Competitor analysis |
| [docs/design.md](docs/design.md) | Screen design |
| [docs/payments.md](docs/payments.md) | Paddle sandbox setup and webhook |
| [docs/presentation/m1-pitch.pdf](docs/presentation/m1-pitch.pdf) | Milestone 1 pitch |
| [ml/README.md](ml/README.md), [ml/bkt/results.md](ml/bkt/results.md) | BKT training and quality metrics |
| [frontend/README.md](frontend/README.md) | Frontend settings and test data |

## Getting started

### Whole project in Docker

Needs [Docker Desktop](https://www.docker.com/products/docker-desktop/) (on Windows with WSL 2).

1. Create the settings file and set `JWT_SECRET` in it: any random string of at least 32 characters. For a real LLM also set `GEMINI_API_KEY`, or use `LLM_PROVIDER=fake` to run without a key.

   ```bash
   cp .env.example .env    # Windows: copy .env.example .env
   ```

2. Build and start the database, backend and frontend:

   ```bash
   docker compose up --build
   ```

   - site: http://localhost:5173
   - API docs: http://localhost:8000/docs

   Database migrations run automatically when the backend starts.

3. Fill in the SQL course (topics, lecture notes and tasks):

   ```bash
   docker compose exec backend python -m app.scripts.seed
   ```

4. Create an administrator (the password is asked for):

   ```bash
   docker compose exec backend python -m app.scripts.create_admin --email admin@example.com --name Admin
   ```

5. Stop with `docker compose down`. The data stays; `docker compose down -v` also deletes the database and uploaded materials.

Payments use the test provider by default. To pay through the Paddle sandbox, see [docs/payments.md](docs/payments.md).

### Frontend

```bash
cd frontend
cp .env.example .env
npm install
npm run dev    # http://localhost:5173
```

Without a running backend, set `VITE_MOCK_API=all` in `frontend/.env`: the app then works on test data. Details are in [frontend/README.md](frontend/README.md).
