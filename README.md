# EngiAI 3.0 — AI-Powered Engineering Data Assistant

**Tagline:** *Engineering Intelligence. Procurement Confidence.*

Built for **TECHgium 10th Edition (PID TG0910341)** — automating Centrifugal Pump procurement from Process Data Sheets (PDS) to Mechanical Data Sheets (MDS) and explainable Technical Bid Evaluation (TBE).

## Architecture
- **Frontend (`/frontend`):** Next.js App Router, TypeScript, Tailwind CSS, shadcn/ui, Framer Motion, Three.js / React Three Fiber / Drei, Recharts, React Hook Form + Zod.
- **Backend (`/backend`):** Python FastAPI (`/api/v1`), SQLAlchemy 2, Pydantic v2, PostgreSQL + pgvector, Redis + Celery, PyMuPDF, pandas, openpyxl, python-docx, OpenAI API.
- **Infrastructure:** Docker Compose (`postgres`, `redis`, `backend`, `worker`, `frontend`).

## Quick Start (Docker Compose)
```bash
cp .env.example .env
docker compose up --build
```

## Local Development
### Backend
```bash
cd backend
./venv/bin/uvicorn app.main:app --reload --port 8000
```
### Frontend
```bash
cd frontend
npm run dev
```
Demo Lead Engineer credentials: `lead@engiai.io` / `EngiAI@2026`
