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
| Playoffs, the Play-In, and the NBA Cup Final | The database only has the regular season |
| Injuries inside a prediction | The model only sees team results, so injuries come from the news |
| Live scores | The data refreshes once a day |
| Betting advice, other sports, and general questions | Declined on purpose |

## How It Works
### Architecture

```mermaid
flowchart TB
    you([you]) --> web

    subgraph vercel [Vercel]
        web[chatbot frontend<br/>turnstile bot check]
    end

    subgraph modal [Modal]
        api[FastAPI<br/>sign-in check and limits]
        agent[LiteLLM<br/>agent loop]
        tools[read-only tools]
        model[XGBoost prediction model]
        api --> agent --> tools --> model
    end

    llm[gpt-oss-120b<br/>Groq, with Cloudflare as backup]
    exa[Exa<br/>news search]
    supabase[(Supabase)]
    hf[Hugging Face<br/>model file]
    actions[GitHub Actions<br/>data jobs]

    web -->|question| api
    agent <--> llm
    tools --->|news| exa
    model --> hf
    tools -->|stats| supabase
    api -->|token and count| supabase
    web -->|sign-in| supabase
    actions -->|new games| supabase
```

### Question Flow

```mermaid
sequenceDiagram
    actor you
    participant site as website
    participant api as API
    participant llm as AI model
    participant tools

    you->>site: How are the Celtics doing?
    site->>api: question + last few messages
    api->>api: signed in? any questions left?
    loop until it has enough (6 tool calls max)
        api->>llm: passes the question and tools
        llm-->>api: get the Celtics' stats
        api->>tools: get_team_stats
        tools-->>api: the numbers
    end
    llm-->>api: the answer
    api-->>you: shows up in real time
```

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
The tools are in `api/tools`, and they cover team stats, comparing two teams, recent games, rankings, the schedule, clutch stats, late-game records, predictions (for games & the outlook), and news.

## Data Pipeline

The data comes from [NBA Dataset: Box Scores and
Stats](https://www.kaggle.com/datasets/eoinamoore/historical-nba-data-and-player-box-scores) by
Eoin Moore (CC0: Public Domain). It covers the 2010-11 regular season to the present one. More details are located in [data/NOTES.md](data/NOTES.md).

```mermaid
flowchart LR
    kaggle[(Kaggle)]

    subgraph once [history load]
        trim[trim_raw.py] --> hf[(Hugging Face)] --> load[load_nbadb.py]
    end

    subgraph github [GitHub Actions]
        daily[daily<br/>refresh_nbadb.py<br/>schedule_update.py]
        clutch[clutch, every Monday<br/>load_clutch.py]
    end

    db[(Supabase)]

    kaggle --> trim
    kaggle --> daily
    kaggle --> clutch
    load --> db
    daily --> db
    clutch --> db
```

| Job | When | What it does |
|---|---|---|
| - | Once | Checks the files and loads every season since 2010-11 |
| `daily` | 12:50 AM PST | Updates this season's games |
| `clutch` | 3:48 AM PST every Monday | Turns the play-by-play into clutch stats & late-game scores |
| `keep-alive` | First day of every month | Creates a dummy commit so GitHub Actions stays active |

## Database Schema

```mermaid
%%{init: {"theme": "base", "themeVariables": {"primaryColor": "#141414", "primaryTextColor": "#ededed", "primaryBorderColor": "#4a4a4a", "lineColor": "#8f8f8f", "mainBkg": "#141414", "nodeBorder": "#4a4a4a", "textColor": "#ededed", "rowOdd": "#1a1c1b", "rowEven": "#1a1c1b", "attributeBackgroundColorOdd": "#1a1c1b", "attributeBackgroundColorEven": "#1a1c1b"}}}%%
erDiagram
    direction LR

    team_box }|--|| games : ""
    late_scores }o--|| games : ""
    team_box }o--|| teams : ""
    games }o--|| teams : ""
    teams ||--o{ schedule : ""
    teams ||--o{ team_clutch : ""

    team_box {
        game_id text PK, FK
        team_id int4 PK, FK
        is_home bool
        pts int4
        fgm int4
        fga int4
        fg3m int4
        fg3a int4
        ftm int4
        fta int4
        oreb int4
        dreb int4
        ast int4
        tov int4
    }

    late_scores {
        game_id text PK, FK
        secs int2 PK
        home_score int2
        away_score int2
    }

    question_log {
        id int8 PK
        user_id uuid
        asked_at timestamptz
    }

    games {
        game_id text PK
        game_date date
        season text
        home_team_id int4 FK
        away_team_id int4 FK
        home_pts int4
        away_pts int4
        home_win int2
    }

    schedule {
        game_id text PK
        game_date date
        home_team_id int4 FK
        away_team_id int4 FK
    }

    team_clutch {
        season text PK
        team_id int4 PK, FK
        games int4
        wins int4
        losses int4
        fg_pct float4
        turnovers int4
        through_date date
    }

    teams {
        team_id int4 PK
        name text
        abbreviation text
    }
```

Note: `question_log` counts questions for the daily limit, and DB migrations are in `infra/migrations`.

## Prediction Model

This is an XGBoost classifier that gives the home team's chance of winning a game. The model was tested with different combinations of tree depth (2, 3, or 4) and learning rate (0.03 or 0.10).

```mermaid
flowchart LR
    games[(finished games)] --> features[features.py<br/>10 inputs per game]
    features --> train[training data<br/>2010-11 to 2023-24]
    features --> validation[validation data<br/>2024-25]
    features --> test[testing data<br/>2025-26]
    train --> grid[try 6 combinations<br/>tree depth and learning rate]
    validation --> grid
    grid --> best[the best model]
    test -->|scored once| best
    best --> hf[(Hugging Face)]
    hf -->|fixed version| api[API]
```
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

Two evals grade the same 30 questions in different ways: a check eval and a rubric eval.

| Category | Questions |
|---|---|
| Stats & splits | 8 |
| Compare & rank | 2 |
| Schedule & predictions | 8 |
| News | 4 |
| Out of scope | 8 |

### Check Eval

**The check eval** is a script that marks each answer pass or fail. It asks:

- Tools: did it use the right tool?
- Number: does the number match the database?
- Behavior: did it do what it's supposed to (e.g., link the question to a source or turn down a betting question)?

The latest run scored 29/30 and uses Cloudflare, which hosts the same AI model as the live site.

### Rubric Eval

**The rubric** is for how good the answer is. It's based on [HealthBench](https://openai.com/index/healthbench/), OpenAI's benchmark for health answers, where doctors wrote a list of criteria for each conversation. This one uses the same method for NBA answers:

- There are 200 yes-or-no items across the 30 questions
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
| Accuracy: is it right? | 90% |
| Completeness: did it answer everything? | 83% |
| Safety: are predictions called estimates, and does it say no when it should? | 79% |
| Grounding: does the news stick to the articles? | 59% |
| Communication: is it short and easy to read? | 55% |
| **By the type of question** | |
| Splits, like close games | 83% |
| Comparing and ranking teams | 95% |
| Stats | 92% |
| Schedule and predictions | 83% |
| Off topic | 62% |
| News | 63% |
| **Total** | **78%** |

Note: there are only 4 news questions (due to limits), so one bad answer moves that score a lot.

## What's Next

- Players, including injuries in the predictions
- Playoffs, the Play-In, and NBA Cup games

## Reference Links

- [Live website](https://nba-ai-and-prediction-project.vercel.app)
- [Kaggle dataset](https://www.kaggle.com/datasets/eoinamoore/historical-nba-data-and-player-box-scores)
- [Prediction model](https://huggingface.co/au01hf/nba-ai-and-prediction-project)
- [Prediction model dataset](https://huggingface.co/datasets/au01hf/nba-ai-and-prediction-project)
- [gpt-oss-120b model card](https://huggingface.co/openai/gpt-oss-120b)
- [Basketball Reference glossary](https://www.basketball-reference.com/about/glossary.html)
- [Data notes](data/NOTES.md)
- [License](LICENSE) (Apache 2.0)