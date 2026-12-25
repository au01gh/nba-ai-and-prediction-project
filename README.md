# nba-ai-and-prediction-project
NBA team predictions, matchups, stats, and news using ML and AI

## Before every deploy
Run the evals and check the pass rate in `evals/check-eval/runs.csv`. They use the free Cloudflare model, not the live Groq quota:

```
api/.venv/bin/python evals/check-eval/run_eval.py
```
