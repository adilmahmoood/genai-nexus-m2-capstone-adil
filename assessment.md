# Campus Student Help Desk — Brief & Data Pack Assessment

## 1. Objective & Scope

Build a terminal-only Python (3.10+) AI help desk for **Northfield Institute of Technology (NFIT)**, a fictional institute whose regulations, fees, and circulars exist solely in `campus_capstone_pack.zip`.

- **Corpus:** 4 digitally generated PDFs (6 pages total) + 10 sample questions (`questions/sample_questions.json`) + `score.py` + `README.md`.
- **Core interface:** `ask(question)` in `helpdesk/pipeline.py`, returning:
  ```json
  {
    "answer": "the reply, in plain words",
    "sources": [{"doc": "nfit_fee_and_refund_policy_2026-27.pdf", "page": 1}],
    "dont_know": false
  }
  ```
- **Presentation:** 15-minute 1-on-1 demo and viva (5 min live terminal Q&A, 10 min code walkthrough; no slides).

---

## 2. How `score.py` Grades Results (50 Points Total)

| Category | Weight | Exact Scoring Rule |
| :--- | :---: | :--- |
| **Correct answers** | 30 | `dont_know` must be `false`, and **every** group in `must_include` must match at least one substring (case-insensitive, with commas inside numbers stripped, e.g., `1,250` → `1250`). |
| **Right sources** | 10 | At least one item in `sources` must match an expected `{"doc": ..., "page": ...}` (case-insensitive filename, exact 1-indexed integer page). |
| **Knows when to say no** | 10 | `dont_know` must be `true` on `decline` questions, **multiplied by the attempt rate** on answerable questions (over-refusing hurts both categories). |

---

## 3. Document Inventory & Circular Override Map

| Document | Issue Date | Pages | Notes & Overrides |
| :--- | :--- | :---: | :--- |
| `nfit_academic_regulations_r2024.pdf` | 14 May 2024 | 3 | Base rules (clauses 1–12). Page 2 has Section 5 **Grades table**. |
| `nfit_fee_and_refund_policy_2026-27.pdf` | 1 April 2026 | 1 | Page 1 has Section 1 **Fees table** and Section 3 **Tuition fee refund table**. |
| `circular_AC-07-2026_attendance.pdf` | 2 June 2026 | 1 | **Replaces** R2024 clauses **3.1** (75% → 80%), **3.3** (65–75%, 7 days, Rs 500 → 70–80%, 5 working days, Rs 1,000), and **first sentence of 3.5** (<65% → <70%). Adds item 4 (portal attendance updated Mondays). **Clauses 3.2, 3.4, 3.6, and rest of 3.5 (`DT` grade) remain in force.** |
| `circular_EX-03-2026_examinations.pdf` | 10 Nov 2026 | 1 | **Replaces** R2024 clauses **7.2** and **7.3** (counter within 5 working days, Rs 300/750 → online portal only within 7 working days, Rs 500/1,000). **Clause 7.4** (different examiner, +5 marks threshold, non-refundable) **remains in force.** |

---

## 4. Key Technical Challenges

1. **Cross-section arithmetic (`S01`, `S07`, `S08`):**
   - `S01` requires both the refund percentage (`50%` from Section 3 table) and the rupee calculation (`62500` from 50% of Rs 1,25,000 tuition fee in Section 1).
   - `S07` (12 days late × Rs 100 = `1200`, checking Rs 3,000 cap) and `S08` (`(8.2 - 0.5) * 10 = 77%`) require exact numeric calculation from rules.
2. **Partial circular overrides (`S02`, `S03`):**
   - Retrievers must surface newer circulars alongside or above older regulations, and the prompt/ranker must resolve conflicts in favor of the newer document date while preserving unreplaced sub-clauses.
3. **Bare clause-number lookups (`S05`):**
   - Queries like *"What does clause 4.3 of the regulations say?"* fail with pure dense embeddings; hybrid retrieval (keyword/regex/clause-ID + semantic search) is needed.
4. **Table integrity:**
   - The Grades table (R2024 p. 2), Fees table, and Tuition Refund table (Fee Policy p. 1) must each stay whole inside a single chunk.
5. **Strict abstention (`S09`, `S10`, `README.md`):**
   - Must return `dont_know: true` when facts aren't in the pack, when asked to predict individual outcomes (e.g., condonation approval), or when asked to modify records/rules.

---

## 5. Required Repo Structure & Compliance Rules

- **Public GitHub repo:** `genai-nexus-m2-capstone-<yourfirstname>` (terminal-only Python; no notebooks, no UI).
- **Required files:** `README.md`, `requirements.txt` (exact pinned versions), `.env.example` (`GEMINI_API_KEY=`), `.gitignore` (`.env`, `.venv/`, `data/`), `helpdesk/pipeline.py` (`ask(question)`), `ask.py`, `run_questions.py`, `eval/test_set.json`, `eval/evaluate.py`, `eval/experiments.md`.
- **Zero-tolerance rules:**
  - Never commit `.env` or any API key (even in git history → 0 repo points).
  - Never commit `data/`.
  - Never hardcode answers or paste document text into code/prompts (0 for hidden questions).
  - Commit incrementally from your own GitHub account (not a single upload at the end).
  - Free tools/models only, and you must be able to explain every line of code in the viva.
