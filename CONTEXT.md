# Property Risk Intelligence MVP — Project Context

> AI-powered property risk pre-screening engine for Indian bank lending operations.
> Analyzes Sale Deeds and Encumbrance Certificates using OCR + Gemini AI to detect legal risks.

---

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | FastAPI 0.109, Python 3.x |
| Task Queue | Celery 5.3 + Redis (DB 1) |
| Database | PostgreSQL (`property_risk`) |
| AI/LLM | Google Gemini 2.0 Flash |
| OCR | Tesseract (eng, kan, hin, tam, tel) |
| Frontend | React 18 + TypeScript + Vite 6 |
| Styling | Tailwind CSS 3.4 |
| Icons | Lucide React |
| HTTP | Axios |

---

## Project Structure

```
property-risk-mvp/
├── backend/
│   ├── .env                              # Environment variables
│   ├── requirements.txt                  # Python dependencies
│   ├── uploads/                          # Uploaded PDFs (by case ID)
│   └── app/
│       ├── main.py                       # FastAPI app, CORS, router includes
│       ├── config.py                     # Settings + categorized risk keywords (5 languages)
│       ├── core/
│       │   └── database.py               # SQLAlchemy engine, SessionLocal, Base, get_db
│       ├── models/
│       │   ├── property_case.py          # PropertyCase + CaseStatus/RiskLevel enums
│       │   ├── document.py               # Document + DocType enum
│       │   └── risk_finding.py           # RiskFinding + FindingType/Severity enums
│       ├── api/
│       │   ├── upload.py                 # POST /api/cases
│       │   ├── analysis.py              # GET endpoints for cases, chain
│       │   └── export.py                 # Excel + JSON export
│       ├── services/
│       │   ├── pdf_classifier.py         # PDF type detection (text/image/mixed)
│       │   ├── ocr_service.py            # Tesseract OCR wrapper
│       │   ├── gemini_service.py         # Gemini API client + circuit breaker
│       │   ├── field_extractor.py        # Gemini extraction prompts (multilingual)
│       │   ├── risk_engine.py            # Keyword scanning + consistency + missing fields
│       │   └── risk_scorer.py            # Score calculation + structured explanations
│       └── workers/
│           └── tasks.py                  # Celery task: process_case pipeline
│
├── frontend/
│   ├── package.json
│   ├── vite.config.ts                    # Proxy /api → localhost:8001
│   ├── tsconfig.json
│   ├── tailwind.config.js
│   ├── index.html
│   └── src/
│       ├── main.tsx
│       ├── App.tsx                       # Routes: /, /upload, /cases, /cases/:id
│       ├── index.css
│       ├── services/
│       │   └── api.ts                    # TypeScript interfaces + API functions
│       ├── pages/
│       │   ├── Dashboard.tsx             # Stats + recent cases
│       │   ├── Upload.tsx                # Dual file upload + multi-language checkboxes
│       │   ├── CaseList.tsx              # Paginated case list
│       │   └── CaseReport.tsx            # Full risk report + chain + exports
│       └── components/
│           └── layout/
│               └── AppLayout.tsx         # Header nav + disclaimer footer
│
├── .gitignore
└── CONTEXT.md                            # This file
```

---

## Database Models

### PropertyCase
| Column | Type | Notes |
|--------|------|-------|
| id | Integer PK | Auto-increment |
| status | Enum | PENDING, PROCESSING, COMPLETED, FAILED |
| risk_level | Enum | LOW, MEDIUM, HIGH, UNKNOWN |
| risk_score | Integer | 0–100 |
| risk_explanation | Text | Structured summary with severity breakdown |
| processing_time_ms | Integer | End-to-end processing duration |
| ocr_confidence | Float | Average OCR confidence (0.0–1.0) |
| languages | String | Comma-separated: `eng,kan,hin` |
| created_at, updated_at | DateTime | Auto-set |

### Document
| Column | Type | Notes |
|--------|------|-------|
| id | Integer PK | |
| case_id | FK → PropertyCase | CASCADE delete |
| doc_type | Enum | SALE_DEED, ENCUMBRANCE_CERTIFICATE |
| filename | String(500) | Original upload name |
| file_path | String(1000) | Disk path |
| page_count | Integer | |
| extracted_text | Text | Raw OCR/text output |
| extracted_fields | JSON | Structured Gemini extraction |
| sections | JSON | |
| ocr_confidence | Float | Per-document confidence |

### RiskFinding
| Column | Type | Notes |
|--------|------|-------|
| id | Integer PK | |
| case_id | FK → PropertyCase | CASCADE delete |
| document_id | FK → Document | Nullable, CASCADE |
| finding_type | Enum | KEYWORD, INCONSISTENCY, CHAIN_GAP, MISSING_FIELD |
| severity | Enum | LOW, MEDIUM, HIGH |
| title | String(500) | Bank-friendly finding title |
| description | Text | Detailed explanation |
| page_number | Integer | Nullable |
| clause_text | Text | Surrounding context (~150 chars) |
| extra_data | JSON | `recommendation`, `keyword`, `language` (DB column name: `metadata`) |

> **Note:** Python attribute is `extra_data` because SQLAlchemy reserves `metadata`. DB column remains `metadata`.

---

## API Endpoints

### `POST /api/cases`
Upload documents and create a case.
- **Body (multipart):** `sale_deed` (File), `encumbrance_certificate` (File), `languages` (string, default `"eng"`)
- **Returns:** `{ id, status: "pending", documents: [], message }`
- Triggers Celery `process_case.delay(case.id)`

### `GET /api/cases`
List all cases with pagination.
- **Params:** `skip` (default 0), `limit` (default 20, max 100)
- **Returns:** `{ total, cases: PropertyCase[] }`

### `GET /api/cases/{case_id}`
Full case report with documents and findings.
- **Returns:** PropertyCase + `documents: Document[]` + `findings: RiskFinding[]`

### `GET /api/cases/{case_id}/chain`
Ownership chain analysis from Sale Deed seller/buyer data.
- **Returns:** `{ case_id, chain: ChainLink[], gaps: GapDetail[], has_gaps }`

### `GET /api/cases/{case_id}/export/json`
Download case report as JSON with disclaimer.

### `GET /api/cases/{case_id}/export/excel`
Download styled Excel workbook with sheets: Risk Summary, Documents, Risk Findings, Extracted Fields.

### `GET /api/health`
Health check → `{ status: "ok", app: "PropertyRiskIntel" }`

---

## Processing Pipeline

```
Upload → Create Case (PENDING)
           │
           ▼
     Celery Task: process_case
           │
           ├── For each document:
           │     ├── PDFClassifier → TEXT_ONLY / IMAGE_HEAVY / IMAGE_LIGHT / MIXED
           │     ├── OCR (Tesseract) or Gemini Vision → raw text
           │     └── Gemini Field Extraction → structured JSON
           │
           ├── Aggregate all text + fields
           │
           ├── RiskEngine.analyze(text, fields, languages)
           │     ├── English keyword scan (HIGH/MEDIUM/LOW lists)
           │     ├── Regional keyword scan (Kannada/Hindi/Tamil/Telugu)
           │     ├── Consistency checks (amounts, survey numbers, extents)
           │     └── Missing field checks (critical fields)
           │
           ├── calculate_score(findings) → score, level, explanation
           │
           └── Update Case → COMPLETED (or FAILED with retry)
```

---

## Risk Keywords

### English (categorized by severity)
- **HIGH (37):** mortgage, court order, fraud, benami, lis pendens, land acquisition, forgery, illegal, injunction, attachment, adverse possession, GPA sale, disputed, contempt, demolition order, government land, FIR, criminal case, eviction, unauthorized construction, etc.
- **MEDIUM (33):** encumbrance, lien, power of attorney, partition, succession, gift deed, easement, lease, tenancy, notice period, revenue recovery, mutation pending, patta transfer, khata transfer, joint ownership, undivided share, etc.
- **LOW (12):** minor, easement, tax arrears, pending dues, agricultural land, layout approval, conversion order, etc.

### Regional Languages
| Language | Terms | Examples |
|----------|-------|---------|
| Kannada (ಕನ್ನಡ) | 18 | ಅಡಮಾನ (mortgage), ನ್ಯಾಯಾಲಯ ಆದೇಶ (court order), ವಂಚನೆ (fraud) |
| Hindi (हिन्दी) | 19 | बंधक (mortgage), न्यायालय आदेश (court order), धोखाधड़ी (fraud) |
| Tamil (தமிழ்) | 15 | அடமானம் (mortgage), நீதிமன்ற உத்தரவு (court order), மோசடி (fraud) |
| Telugu (తెలుగు) | 14 | తనఖా (mortgage), కోర్టు ఆదేశం (court order), మోసం (fraud) |

Each finding includes a **bank-friendly title**, **detailed description**, and **actionable recommendation**.

---

## Gemini Prompt Design

### Field Extraction
- **Sale Deed:** Extracts parties, property details, registration info, clauses, previous ownership, risk flags
- **EC:** Extracts property, period, transactions, encumbrances, risk flags

### Prompt Features
- `LANGUAGE_HANDLING` block with transliteration examples for all 4 regional languages
- `OCR DENOISING` instruction to handle OCR artifacts
- `RISK_FLAGGING` section asking Gemini to flag risk terms even when mentioned in negative context
- Regional term examples embedded (e.g., `"ನೋಂದಣಿ ಶುಲ್ಕ"` for registration fee in Kannada)

---

## Frontend Routes

| Route | Page | Purpose |
|-------|------|---------|
| `/` | Dashboard | Stats cards (total, high/medium/low), recent cases table |
| `/upload` | Upload | Dual file upload + multi-language checkboxes + polling |
| `/cases` | CaseList | Paginated list with status, risk, score, confidence |
| `/cases/:id` | CaseReport | Risk header, extracted fields, findings with recommendations, ownership chain, export buttons |

### Upload Language Selection
English is always selected. User can toggle: Kannada (ಕನ್ನಡ), Hindi (हिन्दी), Tamil (தமிழ்), Telugu (తెలుగు). Sent as comma-separated string: `eng,kan,hin`.

---

## Environment Variables

```env
# Backend (.env)
APP_NAME=PropertyRiskIntel
ENVIRONMENT=development
DATABASE_URL=postgresql://postgres:admin@localhost:5432/property_risk
GEMINI_API_KEY=<your-key>
GEMINI_MODEL=gemini-2.0-flash
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
CELERY_BROKER_URL=redis://localhost:6379/1
CELERY_RESULT_BACKEND=redis://localhost:6379/1
REDIS_URL=redis://localhost:6379/1
UPLOAD_DIR=./uploads
```

Frontend uses Vite proxy (`/api` → `http://localhost:8001`), no separate env needed.

---

## How to Run

```bash
# 1. Backend (terminal 1)
cd backend
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload

# 2. Celery worker (terminal 2)
cd backend
celery -A app.workers.tasks worker --loglevel=info --pool=solo

# 3. Frontend (terminal 3)
cd frontend
npm install
npm run dev
```

**Prerequisites:** PostgreSQL running with `property_risk` database, Redis on port 6379, Tesseract OCR installed, Gemini API key.

---

## Resilience & Error Handling

- **Celery retries:** 3 attempts, 60s initial delay, exponential backoff (max 600s)
- **Gemini circuit breaker:** Opens after 5 failures, 60s recovery timeout
- **OCR fallback:** Gemini Vision if Tesseract unavailable
- **Frontend polling:** Every 2s for case status, auto-stop after 5 minutes
- **File limits:** 50MB max upload, 50 max OCR pages, 4000px max image dimension

---

## Risk Engine — Negation & False-Positive Handling

Indian property documents contain extensive boilerplate legal language with phrases like:
> "free from all encumbrances, mortgages, litigations, charges, maintenance charges, claims and demands, court attachments, departmental and governmental proceedings and acquisitions"

The Risk Engine handles this through:

### Clause-Aware Negation Detection (`RiskEngine._is_negated`)
- Finds the **start of the current clause** (sentence/semicolon boundary) and checks for negation phrases within the entire clause, up to **500 characters** before the keyword match.
- This correctly handles long comma-separated enumerations where the negation prefix ("free from all") is far from later keywords in the list.
- Negation phrases include: `free from`, `free of`, `not subject to`, `not subject matter of any`, `shall not encumber`, `including all claims by way of`, etc.

### Gemini Risk Flag Filtering (`_convert_gemini_risk_flags`)
- Gemini AI is instructed to flag terms even in negative context (to avoid missing genuine mentions).
- However, when converting Gemini flags to RiskFindings, flags whose assessment contains safe phrases (`"negative mention"`, `"declares property is free"`, `"standard clause"`, `"boilerplate"`, etc.) are **skipped** and not stored as findings.

---

## Key Gotchas

1. `RiskFinding.extra_data` is the Python attribute; DB column is `metadata` (SQLAlchemy reserves `metadata`)
2. Gemini model is `gemini-2.0-flash` (not `gemini-2.0-flash-exp` — deprecated)
3. Redis uses DB 1 (not 0) to avoid conflicts with other projects
4. No authentication — this is a bank demo tool
5. CORS allows `localhost:5173` and `localhost:3000` only
