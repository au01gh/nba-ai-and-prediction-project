"""get_nba_news: recent articles about one team, from Exa."""

import logging
from datetime import date, timedelta

from exa_py import Exa

from tools.stats import find_team

NEWS_TOOL = {
    "type": "function",
    "function": {
        "name": "get_nba_news",
        "description": (
            "Up to 5 news articles from the last 14 days about one NBA team. "
            "The only source for injuries, trades and lineups. "
            "Team news only: never use it to answer how a player is playing."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "team": {
                    "type": "string",
                    "description": "Team name, nickname or abbreviation, e.g. Warriors or GSW",
                },
                "topic": {"type": "string", "enum": ["injuries", "trade", "lineup", "general"]},
            },
            "required": ["team", "topic"],
        },
    },
}


def get_nba_news(team, topic="general"):
    name = find_team(team)["name"]
    try:
        found = Exa(timeout=15).search(  # reads EXA_API_KEY
            f"{name} NBA news" + ("" if topic == "general" else f" {topic}"),
            category="news",
            num_results=5,
            start_published_date=(date.today() - timedelta(days=14)).isoformat(),
            contents={"highlights": {"max_characters": 800}},
        )
    # exa-py raises ValueError for a bad key or no credit, and OSError when Exa cannot be reached.
    except (OSError, ValueError):
        logging.exception("Exa search failed")
        return {"error": "News search is unavailable right now."}
    # Exa can go over max_characters, so cut here: 5 articles stay near 1,500 tokens.
    return {
        "team": name,
        "articles": [
            {
                "title": (a.title or "")[:150],
                "url": a.url,
                "date": (a.published_date or "")[:10],
                "snippet": " ".join(a.highlights or [])[:800],
            }
            for a in found.results
        ],
    }
