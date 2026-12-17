# Campus Student Help Desk (NFIT)

AI help desk for Northfield Institute of Technology (NFIT) regulations, fee policy, and circulars.

## Setup

1. Create and activate a virtual environment (Python 3.10+):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
2. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
3. Configure your Gemini API key:
   ```powershell
   Copy-Item .env.example .env
   # Edit .env and set GEMINI_API_KEY=your_actual_key
   ```
4. Place the unpacked `campus_capstone_pack.zip` contents inside `data/` so `data/documents/*.pdf` exists.

## Run

Ask a single question:
```powershell
python ask.py "What attendance do I need to write the exam?"
```

Run a questions file and score it:
```powershell
python run_questions.py data/questions/sample_questions.json results.json
python data/score.py data/questions/sample_questions.json results.json
```

Run the evaluation suite (17 independent test questions):
```powershell
python eval/evaluate.py --mode hybrid
```

Run the before-and-after retrieval comparison:
```powershell
python eval/evaluate.py --mode compare
```

## Scores

| Dataset | Correct Answers (30) | Right Sources (10) | Knows When to Say No (10) | Total (50) |
| :--- | :---: | :---: | :---: | :---: |
| `data/questions/sample_questions.json` (10 questions) | 30.0 | 10.0 | 10.0 | **50.0** |
| `eval/test_set.json` (`basic` baseline, 17 questions) | 23.1 | 7.7 | 6.9 | **37.7** |
| `eval/test_set.json` (`hybrid` final, 17 questions) | 30.0 | 10.0 | 10.0 | **50.0** |

See [eval/experiments.md](eval/experiments.md) for the controlled experiment log.
