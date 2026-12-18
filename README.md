# AI Study Planner

An AI-powered personalized study management and learning assistant, built from
the project proposal: adaptive, priority-based study scheduling plus a
dual-mode AI assistant (general study coach / LLM, and RAG over your own
lecture PDFs).

## Features

- **Professional UI + dark mode** — clean slate/indigo dashboard design
  (Inter typography, sidebar navigation, KPI stat cards, muted Chart.js
  charts, refined tables and forms), a chat-style assistant with a subtle
  typing indicator, and a light/dark theme toggle (persisted, respects your
  OS setting and `prefers-reduced-motion`).
- **Accounts** — register, log in/out, hashed passwords, profile page, CSRF-protected forms.
- **Dashboard** — subject priorities with preparation bars, upcoming exams/assignments,
  today's and upcoming sessions, Chart.js chart.
- **Subjects** — CRUD with difficulty (Low/Medium/High), preparation %, target hours.
  Priority score = difficulty (35) + preparation gap (45) + deadline urgency (20),
  so the proposal's sample profile ranks AI/Web Technologies as High and
  Database Systems as Medium.
- **Exams & assignments** — CRUD linked to subjects, countdowns, overdue flags,
  assignment done/reopen toggle.
- **Weekly availability** — define free slots (e.g. Mon 17:00–20:00) with
  overlap validation.
- **Adaptive scheduling** — generates the next 7 days: blocks up to 90 minutes,
  15-minute breaks, allocated by priority. Regenerating replaces future
  *Scheduled* sessions but preserves *Completed/Missed* history.
- **Sessions** — mark Completed (raises subject preparation, capped at 100%,
  and logs progress) or Missed (adaptive re-planning automatically slots a
  replacement session into a future free gap, or regenerates the plan).
- **Progress & analytics** — per-subject preparation, completed vs missed,
  minutes studied in the last 7 days, Chart.js charts, progress log.
- **AI assistant (dual mode)**
  - *PDF / RAG mode:* upload lecture PDFs (max 10 MB), text is extracted with
    PyPDF, chunked, and indexed. Questions retrieve the most relevant chunks
    (local TF-IDF/cosine) and answer with excerpts cited as `[document, p. N]`.
  - *General mode:* uses an OpenAI-compatible LLM if you configure one;
    otherwise a clearly labelled built-in local study coach answers
    study-skills questions. It never pretends to be an LLM.
  - *Auto mode:* uses PDF mode when your notes look relevant.
- **Demo data** — one click on the dashboard loads Artificial Intelligence
  (High, 40%), Database Systems (Medium, 65%), Web Technologies (High, 50%),
  Mathematics, plus availability, exams, assignments, and a generated schedule.
- **Small REST-ish API** — `GET /health`, `GET /api/stats` (login required).

## Tech stack

Python 3.10+, Flask, Flask-SQLAlchemy, **PostgreSQL** (via psycopg),
HTML5/CSS3/JavaScript, Bootstrap 5, Chart.js, PyPDF. Optional
OpenAI-compatible LLM via environment variables. Local TF-IDF retrieval
instead of FAISS/Chroma (see Limitations).

**PostgreSQL is required** — the app will not start without a
`DATABASE_URL` pointing at PostgreSQL, and it prints setup instructions
if the connection fails.

## Run it on Windows 11 with VS Code

1. Install **Python 3.10+** from python.org (tick "Add python.exe to PATH"),
   **VS Code** with the Python extension, and **PostgreSQL** (see
   "PostgreSQL setup" below — do that first).
2. Unzip the project and open the `ai-study-planner` folder in VS Code
   (**File → Open Folder**).
3. Open a terminal in VS Code (**Terminal → New Terminal**) and run:

   ```powershell
   py -m venv .venv
   .venv\Scripts\Activate.ps1
   python -m pip install --upgrade pip
   pip install -r requirements.txt
   Copy-Item .env.example .env   # then edit .env: set DATABASE_URL (below)
   python run.py
   ```

   If PowerShell blocks the activation script, run
   `Set-ExecutionPolicy -Scope Process Bypass` once in that terminal, then
   activate again. (In Command Prompt, use `.venv\Scripts\activate.bat`.)
4. Open <http://127.0.0.1:5000> in your browser, register an account, then
   click **Load demo data** on the dashboard to see a full generated plan —
   or add your own subjects and availability and click **Generate schedule**.
5. Stop the server with `Ctrl+C` in the terminal.

On macOS/Linux the same steps work with `python3 -m venv .venv` and
`source .venv/bin/activate`.

## PostgreSQL setup (Windows)

1. Install PostgreSQL from <https://www.postgresql.org/download/windows/>
   (the installer includes pgAdmin and the `psql` command-line tool).
   Remember the password you set for the `postgres` user.
2. Create the database. Either in **pgAdmin**: right-click *Databases* →
   *Create → Database…* → name it `ai_study_planner` → Save. Or in a
   terminal / SQL Shell (psql):

   ```powershell
   psql -U postgres -c "CREATE DATABASE ai_study_planner;"
   ```

3. Copy `.env.example` to `.env` in the project root and set your password:

   ```
   DATABASE_URL=postgresql+psycopg://postgres:yourpassword@localhost:5432/ai_study_planner
   SECRET_KEY=change-me-to-a-long-random-string
   ```

4. Install dependencies and run (from the VS Code terminal, venv active):

   ```powershell
   pip install -r requirements.txt
   python run.py
   ```

   Tables are created automatically on first start via SQLAlchemy
   (`db.create_all()`). `database/schema.sql` contains the same schema in
   PostgreSQL dialect if you want to create/inspect tables manually:
   `psql -U postgres -d ai_study_planner -f database/schema.sql`
   (tables: users, subjects, exams, assignments, availability,
   study_sessions, progress, uploaded_documents, document_chunks).

If PostgreSQL isn't running, the database doesn't exist, or
`DATABASE_URL` is missing/wrong, the app stops with a clear setup error
explaining what to fix — it never silently uses a different database.

## Configuration

Set these in `.env` (copy from `.env.example`). Never commit a real `.env`.

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | **Required.** PostgreSQL URL, e.g. `postgresql+psycopg://postgres:yourpassword@localhost:5432/ai_study_planner` |
| `SECRET_KEY` | Flask session secret. Set a long random value. |
| `LLM_API_KEY` | Enables general/PDF LLM answers. Blank = local study coach + extractive RAG. |
| `LLM_BASE_URL` | OpenAI-compatible base URL, default `https://api.groq.com/openai/v1`. |
| `LLM_MODEL` | Model name, default `llama-3.3-70b-versatile`. |

## Enable the AI assistant (LLM)

The assistant works without a key (built-in local study coach + cited PDF
answers), but a real LLM gives full general-knowledge answers. The
recommended option is **Groq**, which has a free tier and needs no credit
card:

1. Go to [console.groq.com](https://console.groq.com) and sign up / log in.
2. Open **API Keys** and click **Create API Key**. Copy the key (starts
   with `gsk_`).
3. In your `.env` file (in the project root, next to `run.py`), set:

   ```
   LLM_API_KEY=gsk_your_key_here
   LLM_BASE_URL=https://api.groq.com/openai/v1
   LLM_MODEL=llama-3.3-70b-versatile
   ```

4. Restart the app (`Ctrl+C`, then `python run.py` again). The AI Assistant
   page will show **"LLM connected"** and General mode will use Groq.

Any OpenAI-compatible provider works the same way — `.env.example` includes
ready-to-uncomment blocks for OpenAI and Google Gemini. Never commit your
real key: `.env` is gitignored, keep it that way.

## Deploy on Vercel (free)

The app is Vercel-ready: `api/index.py` exposes the Flask app to Vercel's
Python runtime and `vercel.json` routes all paths to it. Vercel has no
database of its own, so use a free hosted PostgreSQL from Neon.

1. **Create the database (Neon):** sign up at
   [neon.tech](https://neon.tech) (GitHub login works), create a project,
   and copy the connection string. It looks like
   `postgresql://user:password@ep-xxxx.region.aws.neon.tech/neondb?sslmode=require`
   — paste it as-is; the app handles the format. Tables are created
   automatically on first start.
2. **Import into Vercel:** sign up at [vercel.com](https://vercel.com)
   with GitHub, click **Add New → Project**, and import
   `daniiyalll/-ai_study_planner`. Keep the default settings (no build
   command or output directory needed).
3. **Set Environment Variables** in the Vercel project before deploying:

   | Variable | Value |
   |---|---|
   | `DATABASE_URL` | The Neon connection string from step 1 |
   | `SECRET_KEY` | A long random string (generate one, e.g. `python -c "import secrets; print(secrets.token_hex(32))"`) |
   | `LLM_API_KEY` | Optional — your Groq key (`gsk_...`) for real LLM answers |
   | `LLM_BASE_URL` | Optional — `https://api.groq.com/openai/v1` |
   | `LLM_MODEL` | Optional — `llama-3.3-70b-versatile` |

4. Click **Deploy**. You get a public `https://<project>.vercel.app` URL;
   every push to `main` redeploys automatically. Check `/health` on the
   deployed URL to confirm the app and database are up.

Notes for the free tier:

- **Cold starts:** after inactivity the first request can take a few
  seconds while the serverless function and database wake up. This is
  normal on free hosting.
- **Uploaded PDFs are ephemeral on Vercel:** the serverless filesystem is
  read-only except `/tmp`, so uploaded lecture PDFs (and their extracted
  chunks' source files) may disappear between deployments/restarts.
  Re-upload if the assistant loses a document. Locally, uploads persist
  in `instance/uploads/`.
- Never put real secrets in the repo — Vercel Environment Variables and
  your local `.env` (gitignored) are the only places they belong.


## Tests

```powershell
pip install -r requirements-dev.txt
python -m pytest -q
```

Tests cover the priority engine (including the proposal's sample profile),
schedule allocation (90-minute cap, breaks, no overlaps, replacement slots),
RAG chunking/retrieval/citations, and full auth + subject + seed + session
flows through Flask's test client. The test harness uses its own isolated
temporary test database so the suite runs without a live PostgreSQL server;
that is test-only and is not a way to run the app.

## Project structure

```
ai-study-planner/
├── run.py                  # entry point: python run.py
├── api/index.py            # Vercel serverless entry point
├── vercel.json             # routes all paths to the Flask app
├── requirements.txt        # runtime deps (requirements-dev.txt adds pytest)
├── .env.example            # copy to .env to configure (never commit .env)
├── app/
│   ├── __init__.py         # app factory, CSRF protection
│   ├── models.py           # SQLAlchemy models
│   ├── routes.py           # all pages + /api/stats
│   ├── services/
│   │   ├── priority.py     # priority engine
│   │   ├── scheduling.py   # schedule allocation + adaptive re-planning
│   │   ├── rag.py          # PDF extraction, chunking, TF-IDF retrieval
│   │   └── llm.py          # optional LLM + local study coach
│   ├── templates/          # Bootstrap 5 pages
│   └── static/css/style.css
├── database/schema.sql     # PostgreSQL schema (reference / manual setup)
└── tests/                  # pytest suite
```

## Known limitations / defaults chosen

- **PostgreSQL is required** to run the app (see setup above). The schema
  in `database/schema.sql` mirrors the SQLAlchemy models, which create the
  tables automatically on first start.
- **Local TF-IDF retrieval** instead of FAISS/Chroma embeddings: same
  retrieve-then-answer RAG workflow, no heavy dependencies, works offline.
  Swapping in embeddings later only means replacing `app/services/rag.py`'s
  `retrieve()`.
- **No LLM key = local study coach** for general questions (study-skills
  guidance) and extractive, cited answers for PDF questions. Add
  `LLM_API_KEY` for full general-knowledge answers.
- Scanned/image-only PDFs have no extractable text and are rejected with a
  clear message (OCR is out of scope).
- Completing a session raises preparation by roughly 4% per study hour
  (minimum 1%, capped at 100%). Un-completing a session does not subtract it
  back — edit the subject's preparation % manually if needed.
- **Uploaded PDFs are ephemeral on Vercel** (serverless `/tmp` storage);
  they persist locally in `instance/uploads/`.
- Single-user-per-account design; no teacher portal, grading, or calendar
  sync (out of scope per the proposal; listed there as future work).
