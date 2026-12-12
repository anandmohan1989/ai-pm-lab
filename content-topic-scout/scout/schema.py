"""The shape of a topic idea.

This file is the contract between the model and the rest of your code.
Memory (Step 4) stores these objects, and evals (Steps 5-6) check them.
Every field here is something you can later measure.

The Field descriptions are sent to the model as part of the JSON schema,
so they work like extra instructions. Write them carefully.
"""

from typing import List, Literal

from pydantic import BaseModel, Field

Pillar = Literal[
    "investing",
    "tax",
    "credit_and_loans",
    "insurance",
    "saving_and_budgeting",
    "banking_and_payments",
    "markets_and_economy",
    "scams_and_safety",
]

Audience = Literal[
    "students",
    "early_career",
    "salaried_mid_career",
    "families",
    "self_employed",
    "retirees",
]

ReelFormat = Literal[
    "explainer",
    "myth_vs_fact",
    "comparison",
    "news_breakdown",
    "checklist",
    "story",
]

Timeliness = Literal[
    "breaking",   # happened in the last few days
    "this_week",  # a deadline, event or announcement this week
    "seasonal",   # tied to the time of year (tax season, festivals, bonus season)
    "evergreen",  # works any week
]


class TopicIdea(BaseModel):
    title: str = Field(description="Working title for the reel: 12 words at most. Count the words before you "
                                   "answer. Keep details for the hook and angle, not the title.")
    hook: str = Field(description="The first line spoken in the first 3 seconds. Must create curiosity or tension.")
    angle: str = Field(description="What makes this take specific and different from the generic version of the topic.")
    why_now: str = Field(description="Why this topic fits this particular week. For evergreen topics, say why it is still worth making now.")
    timeliness: Timeliness
    pillar: Pillar
    audience: Audience
    format: ReelFormat
    sources: List[str] = Field(description="URLs that back up any facts or news in the idea. Leave empty if none are available. Never invent URLs.")


class ScoutReport(BaseModel):
    topics: List[TopicIdea]
    notes: str = Field(description="Anything the creator should know about these ideas, such as limits on what you could check.")
