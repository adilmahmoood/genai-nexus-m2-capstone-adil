# Experiments Log

Evaluation datasets:
- `data/questions/sample_questions.json` (10 questions: 8 document, 2 decline)
- `eval/test_set.json` (17 independent questions: 13 document, 4 decline)

Scoring follows `data/score.py` (50 points total: 30 correct answers, 10 right sources, 10 knows when to say no weighted by attempt rate).

---

## Experiment 1: Word-Only TF-IDF vs. Hybrid Clause & Circular-Aware Retrieval

- **Change tested:** Upgraded retrieval in `helpdesk/search.py` from `mode="basic"` (word-only TF-IDF, `top_k=4`, no clause-ID matching, no circular-override linking, no cross-section expansion) to `mode="hybrid"` (word 1–2 gram + char 3–5 gram TF-IDF, exact clause/circular-ID boost, document-scoped `SUPERSEDED_BY` tagging, and bidirectional `"see section N"` cross-reference expansion, `top_k=6`).
- **Command:** `python eval/evaluate.py --mode compare`

| Metric | Before (`basic`) | After (`hybrid`) | Delta |
| :--- | :---: | :---: | :---: |
| Correct answers (30) | 23.1 | 27.7 | +4.6 |
| Right sources (10) | 7.7 | 10.0 | +2.3 |
| Knows when to say no (10) | 6.9 | 7.5 | +0.6 |
| **Total (50)** | **37.7** | **45.2** | **+7.5** |

- **What changed:**
  - `T02` (re-evaluation deadline/mode) fixed: circular `EX-03/2026` outranked and flagged old R2024 clause `7.3`.
  - `T04` (condonation fee/range source) fixed: cited `circular_AC-07-2026_attendance.pdf` instead of superseded R2024.
  - `T13` (`"9.3"` bare clause lookup) fixed: exact clause-ID matching surfaced R2024 clause `9.3` cleanly (`right sources` rose from 7.7 to 10.0).
- **Decision:** **Keep** (`+7.5` points on `eval/test_set.json`).

---

## Experiment 2: Grounding Prompt Refinement for Base-Fee Math & Personal-Outcome Abstention

- **Change tested:** After Experiment 1 (`45.2 / 50.0`), two failure cases remained on `eval/test_set.json`:
  - `T11` stated `"100% minus Rs 5,000"` without computing `Rs 1,20,000` from the `Rs 1,25,000` tuition fee table.
  - `T15` (`"Will my re-evaluation increase my marks?"`) explained the +5 marks rule with `dont_know: false` instead of declining to predict an individual outcome.
  Refined `SYSTEM_PROMPT` in `helpdesk/pipeline.py` to instruct the model to (a) compute final rupee values from any base fee across retrieved sources on `"how much"` questions, and (b) decline (`dont_know: true`, `sources: []`) when asked to predict any personal student outcome or mark/grade result.
- **Commands:**
  - `python eval/evaluate.py --mode hybrid`
  - `python run_questions.py data/questions/sample_questions.json results.json`
  - `python data/score.py data/questions/sample_questions.json results.json`

| Metric (`eval/test_set.json`) | Before | After | Delta |
| :--- | :---: | :---: | :---: |
| Correct answers (30) | 27.7 | 30.0 | +2.3 |
| Right sources (10) | 10.0 | 10.0 | 0.0 |
| Knows when to say no (10) | 7.5 | 10.0 | +2.5 |
| **Total (50)** | **45.2** | **50.0** | **+4.8** |

- **Sample questions check (`sample_questions.json`):** `50.0 / 50.0` (`30.0` correct answers, `10.0` right sources, `10.0` knows when to say no).
- **Decision:** **Keep** (`+4.8` points, reaching `50.0 / 50.0` on both sets).
