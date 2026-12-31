from datetime import date, datetime
from typing import Literal
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, field_validator

IST = ZoneInfo("Asia/Kolkata")
TOPICS = ("sports", "entertainment", "current_affairs")
Topic = Literal["sports", "entertainment", "current_affairs", "other"]
LIMITS = dict(zip((t + "_fan" for t in TOPICS), (3, 4, 6)))
CREATOR_MODEL = "deepseek/deepseek-v4.1-flash-1214"
PLAYER_MODEL = "zai/glm-4.7"
MODELS = {"creator": CREATOR_MODEL, "player": PLAYER_MODEL}


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class Source(Record):
    title: str = Field(min_length=5)
    url: str
    published_date: date

    @field_validator("url")
    @classmethod
    def real_url(cls, value):
        url = urlparse(value)
        if (
            url.scheme not in {"http", "https"}
            or not url.hostname
            or "." not in url.hostname
            or url.hostname in {"example.com", "example.org", "example.net"}
            or url.username
            or url.password
            or any(c.isspace() for c in value)
        ):
            raise ValueError("Expected a non-placeholder article URL")
        return value


class Article(Record):
    title: str = Field(min_length=5)
    url: str
    published_at: datetime
    topic: Topic
    body: str = Field(min_length=180)

    @field_validator("published_at")
    @classmethod
    def has_offset(cls, value):
        if value.utcoffset() is None:
            raise ValueError("Publication timestamp needs a UTC offset")
        return value

    @field_validator("body")
    @classmethod
    def full_text(cls, value):
        if value.rstrip().endswith(("...", "…", "[…]", "[...]")) or " chars]" in value:
            raise ValueError("Truncated body")
        return value

    def source(self):
        return Source(
            title=self.title,
            url=self.url,
            published_date=self.published_at.astimezone(IST).date(),
        )


class Candidate(Record):
    answer: str = Field(pattern=r"^[A-Z]{3,9}$")
    clue: str = Field(min_length=8, max_length=150)
    source: Source
    topic: Topic
    evidence: str
    bucket: int = Field(ge=0, le=3)


class Word(Record):
    id: str
    direction: Literal["across", "down"]
    row: int
    col: int
    answer: str
    clue: str
    topic: Topic
    source: Source


class Attempt(Record):
    word: str
    guess: str


class Play(Record):
    persona: str
    attempts: tuple[Attempt, ...]
    gave_up: bool
    words_solved: int


class Puzzle(Record):
    puzzle_id: str
    news_date: date
    grid: tuple[str, ...]
    words: tuple[Word, ...]
    plays: tuple[Play, ...]
