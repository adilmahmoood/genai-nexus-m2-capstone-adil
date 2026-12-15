# Build Plan — Campus Student Help Desk (NFIT)

## Step 1: Scaffold Repo and Unpack Data (Done)
- Create the required repository layout: `.gitignore`, `.env.example`, `requirements.txt`, `README.md`, `helpdesk/`, `eval/`, `ask.py`, `run_questions.py`.
- Copy unpacked `campus_capstone_pack.zip` into `data/` (ignored by Git).
- Initialize Git (`git init`), verify `data/` and `.env` are ignored, and smoke-test CLI wiring with `ask.py`, `run_questions.py`, and `data/score.py`.

## Step 2: Build PDF Ingestion and Chunking (`helpdesk/ingest.py`) (Done)
- Parse all PDFs under `data/documents/` using `pdfplumber` (and `pymupdf` if needed for layout verification).
- Extract text and structured Markdown tables per page (1-indexed `page`), stripping repetitive header/footer boilerplate.
- Parse and attach document metadata (`doc`, `page`, `doc_date`, `doc_type`, `title`).
- Chunk at clause/section boundaries (e.g., `3.1`, `9.3`, `Section 5` table) so every table and numbered clause stays intact in a single chunk, tagged with extracted clause IDs.

## Step 3: Implement Hybrid Search and Ranking (`helpdesk/search.py`)
- Combine:
  1. **Exact / clause-number matching** (detecting patterns like `9.3`, `clause 4.3`, `AC-07/2026`, `EX-03/2026`).
  2. **Keyword / lexical scoring** (TF-IDF / BM25 over chunks).
  3. **Semantic similarity** (optional Gemini embeddings or TF-IDF + character n-gram fallback, tested in `eval/experiments.md`).
- Return top-k chunks with metadata (`doc`, `page`, `doc_date`, `clauses`) and include related newer circulars whenever a base regulation clause is matched.

## Step 4: Build Grounded Answering with Gemini (`helpdesk/pipeline.py`)
- Load `GEMINI_API_KEY` via `python-dotenv` from `.env`.
- Prompt Gemini (`google-genai`) with the retrieved chunks (including `doc`, `page`, and `doc_date`) using structured JSON output matching:
  `{"answer": str, "sources": [{"doc": str, "page": int}], "dont_know": bool}`.
- Enforce system rules:
  - Answer strictly from provided chunks.
  - Newer circular overrides older regulation clauses when they conflict; unreplaced clauses stay valid.
  - Perform explicit step-by-step arithmetic when fees/CGPA formulas apply.
  - Set `dont_know: true` and `sources: []` when unanswerable, predictive/student-specific, or requesting record changes.

## Step 5: Test Baseline on Sample Questions
- Run:
  ```powershell
  python run_questions.py data/questions/sample_questions.json results.json
  python data/score.py data/questions/sample_questions.json results.json
  ```
- Inspect any missed keywords, wrong page citations, or false refusals, and refine chunking/prompting until the sample score reaches 50/50.

## Step 6: Build Eval Suite and Iterate (`eval/`)
- Author 10 independent test questions in `eval/test_set.json` covering tables, clause lookups, circular overrides, multi-step math, and decline/change-request cases.
- Implement `eval/evaluate.py` to score `eval/test_set.json` consistently with `score.py`.
- Run at least one controlled experiment (e.g., pure vector/TF-IDF vs. hybrid clause-aware search, or naive fixed-size chunking vs. clause+table-aware chunking).
- Record before-and-after metrics in `eval/experiments.md` and `README.md`, keeping only changes that improve accuracy.
- Final check: clean `.venv` install from `requirements.txt`, confirm `git log` has no secrets or `data/`, and review all code for the 10-minute viva.
