"""Versioned public MCP arguments and results. No vendor-specific arguments."""

from typing import Generic, Literal, TypeVar, Annotated
from pydantic import BaseModel, ConfigDict, Field

Code = Annotated[
    str,
    Field(
        min_length=1,
        max_length=32,
        description="Listed ticker or local alias, e.g. QQQ, HK.00700, SH.600519, 腾讯",
    ),
]
Key = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Task = Literal["brief", "challenge", "flow", "relative", "events", "finance", "verify"]


class Empty(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Symbol(Empty):
    code: Code


class Chart(Symbol):
    period: Literal["minute", "day", "week"] = "minute"
    limit: int = Field(48, ge=2, le=120)
    snapshot_id: Key | None = None


class News(Symbol):
    kind: Literal["news", "notice"] = "news"


class Macro(Empty):
    indicator: Literal["cn_cpi", "us_yield_curve"] = "cn_cpi"


class Study(Symbol):
    benchmark: Code | None = None
    task: Task = "brief"
    include_news: bool = True
    include_financials: bool = False


class Compare(Symbol):
    benchmark: Code


class Follow(Empty):
    snapshot_id: Key
    task: Task = "challenge"


class Verify(Empty):
    snapshot_id: Key


class Coverage(BaseModel):
    markets: list[str]
    routing: dict[str, str]
    limits: list[str]
    unsupported: list[str]


class Security(BaseModel):
    code: str
    name: str
    currency: str
    timezone: str


class Quote(Security):
    source: str
    state: str
    event_at: int | None
    fetched_at: int
    age_seconds: int | None
    eligible: bool
    price: float | None
    previous: float | None
    change_pct: float | None


class Series(BaseModel):
    columns: list[str]
    rows: list[list[str | float | int | None]]
    unit: str
    timezone: str
    source: str
    adjustment: str
    code: str | None = None
    state: str
    missing_minutes: int | None = None


class Article(BaseModel):
    title: str
    link: str
    ts: int
    site: str


class Financial(BaseModel):
    end: str
    start: str | None = None
    notice_date: str | None = None
    basis: Literal["quarter", "cumulative"]
    currency: str | None = None
    revenue: float | None = None
    parent_profit: float | None = None
    basic_eps: float | None = None
    sales_per_share_yoy_pct: float | None = None
    eps: float | None = None
    margin_raw: float | None = None
    cash_raw: float | None = None


class Statements(BaseModel):
    fetched_at: int
    code: str
    source: str
    dataset: str
    records: list[Financial]


class Claim(BaseModel):
    key: str
    label: str
    text: str
    method: str
    at: int
    received: int
    provider: str


class Relative(BaseModel):
    label: str
    start: int
    end: int
    minutes: int
    subject: float
    base: float
    excess: float
    members: dict[str, float]


class Report(BaseModel):
    task: Task
    quote: Quote
    comparison: Relative | None
    claims: list[Claim]
    counter: str
    next: str
    headlines: list[Article]
    financials: Statements | None
    checked: bool


class Audit(BaseModel):
    matched: bool
    tasks: list[str]
    digest: str


T = TypeVar("T")


class Result(BaseModel, Generic[T]):
    version: Literal["1"] = "1"
    mode: Literal["public", "demo", "opend", "mixed"]
    status: Literal["ok", "partial", "unavailable", "ambiguous", "refused", "error"]
    summary: str
    asof: int = Field(
        description="UTC epoch seconds, information cutoff / retrieval time, not necessarily market time"
    )
    snapshot_id: str | None = None
    warnings: list[str]
    data: T | None
