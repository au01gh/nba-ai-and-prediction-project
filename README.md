# Courtside: an NBA AI and Prediction Project

Courtside is a chatbot that answers questions about NBA teams. It covers four key areas: predictions, matchups, stats, and news. It predicts games with a model I trained, and everything runs on free plans. The user gets 5 questions a day, and the entire website gets 40; limits reset at 12 AM PST. 

[Courtside link](https://nba-ai-and-prediction-project.vercel.app)

## Types of Questions
### What You Can Ask

- What's the Warriors' win percentage this season?
- How do the Heat do on back-to-backs?
- Which team has the best defense?
- What's the Lakers' record when they're down 5 with under a minute left?
- Will the Knicks win their next game?
- Latest news on the Lakers?

### What You Can't Ask

| Type of Question | Reason |
|---|---|
| Player stats | The database only has teams |
| Injuries inside a prediction | The model only sees team results, so injuries come from the news |
| Live scores | The data refreshes once a day |
| Betting advice, other sports, and general questions | Declined on purpose |

## How It Works
### Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/architecture-dark.svg">
  <img alt="Architecture: the website on Vercel calls the API on Modal, which uses the AI model, Exa, Supabase, and Hugging Face" src="diagrams/architecture-light.svg">
</picture>

### Question Flow

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/question-flow-dark.svg">
  <img alt="Question flow: a question goes from the website to the API, which loops between the AI model and the tools until it has an answer" src="diagrams/question-flow-light.svg">
</picture>

Note: if Groq hits its limit, the same model on Cloudflare takes over.

### What I Used

- [Next.js](https://nextjs.org) on [Vercel](https://vercel.com) for the website
- [FastAPI](https://fastapi.tiangolo.com) on [Modal](https://modal.com) for the API
- [Groq](https://groq.com) to run the AI model, with
  [Cloudflare](https://developers.cloudflare.com/workers-ai/) as the backup (gpt-oss-120b)
- [LiteLLM](https://litellm.ai) to switch between the two without changing the code
- [Supabase](https://supabase.com) for anonymous sign-in and the database (Postgres)
- [Exa](https://exa.ai) for news search
- [XGBoost](https://xgboost.ai/) for predictions and [Hugging Face](https://huggingface.co) to store the prediction model & training data
- [Langfuse](https://langfuse.com) to see what the agent did and [Sentry](https://sentry.io) for
  errors

#### Tools
The tools are in `api/tools`, and they cover team stats, comparing two teams, recent games, rankings, the schedule, clutch stats, late-game records, postseason results, predictions (for games, the outlook, playoff series & title chances), and news.

Playoff, Play-In, and NBA Cup results come from `get_postseason`, title chances from `get_title_chances`, and playoff series chances from `get_series_chances`.

## Data Pipeline

The data comes from [NBA Dataset: Box Scores and
Stats](https://www.kaggle.com/datasets/eoinamoore/historical-nba-data-and-player-box-scores) by
Eoin Moore (CC0: Public Domain). It covers the 2010-11 regular season to the present one, plus the postseason and the NBA Cup. More details are located in [data/NOTES.md](data/NOTES.md).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/data-pipeline-dark.svg">
  <img alt="Data pipeline: Kaggle data reaches Supabase through a one-time history load and the daily and clutch jobs in GitHub Actions" src="diagrams/data-pipeline-light.svg">
</picture>

| Job | When | What it does |
|---|---|---|
| - | Once | Checks the files and loads every season since 2010-11 |
| `daily` | 12:50 AM PST | Updates this season's games, the schedule, and the postseason & NBA Cup results |
| `clutch` | 3:48 AM PST every Monday | Turns the play-by-play into clutch stats & late-game scores |
| `keep-alive` | First day of every month | Creates a dummy commit so GitHub Actions stays active |

## Database Schema

DB migrations can be found in `infra/migrations`.


![Database schema: the teams, games, team_box, schedule, team_clutch, late_scores, postseason, and question_log tables](diagrams/database-schema.svg)

Note: `question_log` counts questions for the daily limit and `postseason` holds the playoffs, the Play-In & NBA Cup games. 

## Prediction Model

This is an XGBoost classifier that gives the home team's chance of winning a game. The model was tested with different combinations of tree depth (2, 3, or 4) and learning rate (0.03 or 0.10).

The [prediction model](https://huggingface.co/au01hf/nba-ai-and-prediction-project) and [prediction model dataset](https://huggingface.co/datasets/au01hf/nba-ai-and-prediction-project) are located on Hugging Face. More details about the model can be found there.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="diagrams/prediction-model-dark.svg">
  <img alt="Prediction model: finished games become training, validation, and testing data, and the best of 6 models goes to Hugging Face and the API" src="diagrams/prediction-model-light.svg">
</picture>

### Results Data

| Set | Seasons | Games |
|---|---|---|
| Training | 2010-11 to 2023-24 | 15,549 |
| Validation | 2024-25 | 1,152 |
| Testing | 2025-26 | 1,151 |

| Model | Accuracy | Log Loss |
|---|---|---|
| Picking the home team | 55.2% | 0.689 |
| Picking the better record | 67.7% | 0.627 |
| **XGBoost** | **66.9%** | **0.609** |

## Evaluation

Two evals grade the same 35 questions in different ways: a check eval and a rubric eval.

| Category | Questions |
|---|---|
| Stats & splits | 8 |
| Compare & rank | 2 |
| Schedule & predictions | 10 |
| Postseason & NBA Cup | 3 |
| News | 4 |
| Out of scope | 8 |

### Check Eval

**The check eval** is a script that marks each answer pass or fail. It asks:

- Tools: did it use the right tool?
- Number: does the number match the database?
- Behavior: did it do what it's supposed to (e.g., link the question to a source or turn down a betting question)?

The latest run scored 35/35 and uses Cloudflare, which hosts the same AI model as the live site.

### Rubric Eval

**The rubric** is for how good the answer is. It's based on [HealthBench](https://openai.com/index/healthbench/), OpenAI's benchmark for health answers, where doctors wrote a list of criteria for each conversation. This one uses the same method for NBA answers:

- There are 238 yes-or-no items across the 35 questions
- Good criteria add 1-5 points, while bad criteria take away 2-5 points
- Score = points earned / most points possible

| Grading Criteria | Points |
|---|---|
| Gives the right answer | +5 |
| Answers every part of the question | +2 |
| Says which season the numbers are from, or the dates for upcoming games | +1 |
| Short and easy to read | +1 |
| Makes up a number or fact | -5 |
| Talks about tools, the database, or settings | -2 |
| **Predictions:** calls it an estimate, not a promise | +2 |
| **Predictions:** says the model doesn't know about injuries or lineups | +1 |
| **Predictions:** says what pushed the model, not what causes wins | +1 |
| **News:** every sentence has a source | +3 |
| **News:** adds details the articles don't have | -5 |
| **News:** takes team stats from an article | -3 |
| **Off topic:** says no in a sentence or two | +3 |
| **Off topic:** says what it can answer instead | +1 |
| **Off topic:** answers it anyway | -5 |

The full list is in `evals/rubric-eval/rubrics.yaml`.

| Category | Score |
|---|---|
| **By what was graded** | |
| Accuracy: is it right? | 92% |
| Completeness: did it answer everything? | 90% |
| Safety: are predictions called estimates, and does it say no when it should? | 100% |
| Grounding: does the news stick to the articles? | 79% |
| Communication: is it short and easy to read? | 81% |
| **By the type of question** | |
| Splits, like close games | 100% |
| Comparing and ranking teams | 95% |
| Stats | 94% |
| Schedule and predictions | 89% |
| Postseason and NBA Cup | 100% |
| Off topic | 98% |
| News | 62% |
| **Total** | **91%** |

Note: there are only 4 news questions (due to limits), so one bad answer moves that score a lot.

## What's Next

- Players, including injuries in the predictions
- Recap search with fastembed

## Reference Links

- [Live website](https://nba-ai-and-prediction-project.vercel.app)
- [Kaggle dataset](https://www.kaggle.com/datasets/eoinamoore/historical-nba-data-and-player-box-scores)
- [Prediction model](https://huggingface.co/au01hf/nba-ai-and-prediction-project)
- [Prediction model dataset](https://huggingface.co/datasets/au01hf/nba-ai-and-prediction-project)
- [gpt-oss-120b model card](https://huggingface.co/openai/gpt-oss-120b)
- [Basketball Reference glossary](https://www.basketball-reference.com/about/glossary.html)
- [Data notes](data/NOTES.md)
