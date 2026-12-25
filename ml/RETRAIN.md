# Retrain the win model

Do this once a year, on July 1, when the season (playoffs included) is over. Run every command
from the repo root with the repo `.venv`. `.env` needs `NBA_WRITE_DATABASE_URL` and `HF_TOKEN`.

1. **Check the data is current.** The daily GitHub Action keeps Postgres up to date. Make sure
   its last run passed (Actions tab). If not, run it by hand first.
2. **Check the seasons.** `TEST` in `data/features.py` must be the season that just ended and
   `VALID` the one before it. For July 1, 2027 that is already set: `"2025-26", "2026-27"`.
   After the run, move both forward one season for next year.
3. **Build the inputs:** `python data/features.py`. Check the row counts it prints.
4. **Train:** `python ml/train.py`. It picks settings on the validation season, scores the
   test season, and compares the new model with the one the API uses now on test games that
   the current model never trained on. It stops if the new model is worse.
5. **Read the scores** it prints and `ml/out/metrics.json`. The model must beat the
   better-record rule, and `calibration_test` should show "said" close to "won".
6. **Upload** only if it passed: `python data/features.py --upload`, then
   `python ml/train.py --upload`. The upload does not change the app: the app pins a version.
7. **Promote:** set `REVISION` in `api/tools/predict.py` to the version printed in step 6.
   Then run `MODEL_NAME=x .venv/bin/python -m tests.test_predict` from `api/`, commit, and
   deploy with `modal deploy api/modal_app.py` from the repo root.
8. **Roll back:** put the old `REVISION` back and deploy again.

The saved model is refit on every finished game with the chosen settings. Its scores in
`metrics.json` (`test`, `against_current`) come from the model fit before that refit, which had
not seen the test games.
