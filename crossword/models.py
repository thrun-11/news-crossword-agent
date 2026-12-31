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
CRITIC_MODEL = "zai/glm-4.7"
PLAYER_MODEL = "nvidia/nemotron-3.5-super-vl-120b-a12b"
MODELS = {"creator": CREATOR_MODEL, "critic": CRITIC_MODEL, "player": PLAYER_MODEL}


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


LEVELS = ("easy", "medium", "hard")


class Candidate(Record):
    """One possible answer with up to three wordings of its clue."""

    answer: str = Field(pattern=r"^[A-Z]{3,9}$")
    clues: dict[Literal["easy", "medium", "hard"], str] = Field(min_length=1)
    fame: int = Field(ge=1, le=5)
    headline: bool
    topic: Topic
    source: Source
    evidence: str
    fun: int = Field(default=3, ge=1, le=5)
    trials: dict[
        str, tuple[bool, bool]
    ] = {}  # Per wording: solved cold, with headlines.
    spare: bool = False  # Dull but safe. Used only when a day has too little news.


class Word(Record):
    id: str
    direction: Literal["across", "down"]
    row: int
    col: int
    answer: str
    clue: str
    topic: Topic
    source: Source

    def cells(self):
        down = self.direction == "down"
        return [
            (self.row + i * down, self.col + i * (not down))
            for i in range(len(self.answer))
        ]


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
