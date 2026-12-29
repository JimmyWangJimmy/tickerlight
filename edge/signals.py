"""Additional contracts for the hosted Worker. Keep the Python reference API stable."""

from typing import Literal

from pydantic import BaseModel, Field

from tickerlight.mcp_contract import Code, Empty, Symbol


class Profile(Symbol):
    benchmark: Code | None = None


class Basket(Empty):
    codes: list[Code] = Field(min_length=2, max_length=6)
    metric: Literal[
        "return_5d_pct",
        "return_20d_pct",
        "return_60d_pct",
        "volatility_20d_pct",
        "max_drawdown_60d_pct",
        "volume_ratio_5_20",
        "distance_sma20_pct",
    ] = "return_20d_pct"


class Package(Empty):
    package: str = Field(max_length=100, pattern=r"^[a-z0-9][a-z0-9._-]{0,99}$")


class Signal(BaseModel):
    source: str
    source_urls: list[str]
    through: str
    methodology: dict[str, str]


class Metrics(BaseModel):
    code: str
    return_5d_pct: float
    return_20d_pct: float
    return_60d_pct: float
    volatility_20d_pct: float
    max_drawdown_60d_pct: float
    volume_ratio_5_20: float | None
    distance_sma20_pct: float
    rank: int | None


class Factors(Signal):
    start: str
    adjustment: str
    dates: list[str]
    observations: int
    rows: list[Metrics]
    metric: str | None
    benchmark: str | None
    beta_60d: float | None
    correlation_60d: float | None
    excess_20d_pp: float | None


class Trend(Signal):
    entity: str
    code: str | None
    unit: str
    series: list[tuple[str, int]]
    last_7d: int | None
    prior_7d: int | None
    change_pct: float | None
    missing_dates: list[str]


class Margin(Signal):
    code: str
    unit: str
    net_5d: float | None
    balance_change_5d_pct: float | None
    columns: list[str]
    rows: list[list[str | float | None]]


EXTRA = {
    "factor_profile": (
        Profile,
        Factors,
        "Seven price and volume factors from 61 completed daily observations. Optional same-market benchmark adds beta, correlation and excess return. Use verify_research to replay.",
    ),
    "factor_screen": (
        Basket,
        Factors,
        "Rank 2–6 distinct same-market codes on one aligned factor. Low volatility ranks ascending. No silent exclusions. Not a market percentile or investment rating.",
    ),
    "attention_trend": (
        Symbol,
        Trend,
        "English Wikipedia company article views. Curated issuer mappings only. Last 28 UTC days through T-2. Attention is not sentiment, sales or conversion.",
    ),
    "developer_activity": (
        Package,
        Trend,
        "Daily npm registry downloads for an unscoped package such as react or typescript. CI can inflate counts. This does not measure unique developers or revenue.",
    ),
    "margin_activity": (
        Symbol,
        Margin,
        "A-share margin financing and securities lending disclosures. Latest balance, five-observation net purchases, and lending volume. Not investor identity or institutional flow.",
    ),
}


class SchemaName(Empty):
    dataset: Literal["CSMAR", "RESSET"]


class SchemaGuide(BaseModel):
    dataset: str
    example: str
    required: dict[str, str]
    distinct_fields: dict[str, str]
    reference: str
    availability: Literal["schema_only"]
    local_page: str
    subscription_rows: Literal[False]
    notes: list[str]


EXTRA["research_schema"] = (
    SchemaName,
    SchemaGuide,
    "Look up common CSMAR or RESSET daily equity export column names. Metadata only. No campus connection, private file access or subscription records. Never substitute a close ratio for a vendor return.",
)


class CarQuery(Empty):
    make: str = Field(
        min_length=1,
        max_length=64,
        description="Official make, e.g. BYD, TESLA, or ALL for the market.",
    )
    fuel: Literal["electric", "all"] = "electric"


class CarMonth(BaseModel):
    month: str
    registrations: int | None
    market: int
    previous_year: int | None
    share_pct: float | None
    yoy_pct: float | None
    mom_pct: float | None
    share_yoy_pp: float | None


class Registrations(Signal):
    make: str
    fuel: str
    months: list[CarMonth]
    source_sha256: str


EXTRA["hk_car_registrations"] = (
    CarQuery,
    Registrations,
    "Official Hong Kong private car first registrations over 13 months by make (BYD, TESLA, ALL) and fuel, with shares and monthly and yearly changes. Fixed public snapshot. Not deliveries. Cite data.source and through.",
)


class MonthlyQuery(Empty):
    months: int = Field(
        default=13,
        ge=1,
        le=24,
        description="Calendar months ending at or before through.",
    )
    through: str | None = Field(
        default=None,
        pattern=r"^20[0-9]{2}-(0[1-9]|1[0-2])$",
        description="Optional last month YYYY-MM. Omit for latest.",
    )


class TradeQuery(MonthlyQuery):
    metric: Literal["exports", "imports", "total", "balance"] = "exports"


class PortQuery(MonthlyQuery):
    metric: Literal["total", "kwai_tsing", "other"] = "total"


class PowerQuery(MonthlyQuery):
    metric: Literal["total", "industrial", "commercial", "domestic", "street"] = "total"


class ChipQuery(MonthlyQuery):
    metric: Literal["mos", "mcu", "memory", "linear"] = "mos"


class Observation(BaseModel):
    month: str
    value: float
    previous_year: float | None
    mom_pct: float | None
    yoy_pct: float | None
    yoy_change: float | None
    components: dict[str, float]


class MonthlyReport(Signal):
    region: str
    unit: str
    metric: str
    checked: str
    latest_available: str
    months: list[Observation]
    delivery: str


for name, query, doc in (
    (
        "hk_merchandise_trade",
        TradeQuery,
        "Hong Kong customs declarations. Exports FOB, imports CIF, total trade and balance in HKD million. Balance uses level change, not growth.",
    ),
    (
        "hk_container_throughput",
        PortQuery,
        "Hong Kong container port throughput in thousand TEU, including Kwai Tsing terminals or other facilities. Not freight tonnage.",
    ),
    (
        "hk_electricity_consumption",
        PowerQuery,
        "Hong Kong local electricity consumption in GWh, by user sector. Excludes gas and exported power.",
    ),
    (
        "jp_semiconductor_shipments",
        ChipQuery,
        "Japanese METI report 2360. Semiconductor shipments in thousand units, sales quantity plus other shipments. MCU and memory overlap MOS. No global estimate.",
    ),
):
    EXTRA[name] = (
        query,
        MonthlyReport,
        doc
        + " Monthly observations with YoY, MoM and source links. Check latest_available and checked. Use through for calendar alignment, not historical vintages.",
    )


class GlobalQuery(Empty):
    metric: str = Field(default="hs8542_in", pattern="^[a-z0-9_]{2,32}$")
    markets: list[str] | None = Field(default=None, min_length=1, max_length=12)
    through: str | None = Field(default=None, pattern=r"^20\d{2}(-(0[1-9]|1[0-2]))?$")
    periods: int = Field(default=12, ge=1, le=36)


class WorldMetric(BaseModel):
    metric: str
    group: str
    label: str
    unit: str
    frequency: str
    code: str
    scope: str


class WorldCatalog(BaseModel):
    metrics: list[WorldMetric]
    markets: list[str]
    notes: list[str]


class GlobalComparison(Signal):
    labels: dict[str, str]
    indicator: WorldMetric
    checked: str
    delivery: str
    periods: list[str]
    values: dict[str, list[float | None]]
    change: dict[str, list[float | None]]
    change_unit: str
    latest_common: str | None
    missing_markets: list[str]


EXTRA.update(
    {
        "world_catalog": (
            Empty,
            WorldCatalog,
            "Discover global series IDs, ISO-2 market universe, frequency, units and direction. Availability varies by metric. Use compare_markets for observations.",
        ),
        "compare_markets": (
            GlobalQuery,
            GlobalComparison,
            "Compare 1–12 ISO-2 economies, TWSE companies (tw_sales or tw_ytd) or price benchmarks (price_oil, price_gas, price_metals, price_grain). Use reported_exports/imports for own global trade, e.g. corn_stocks for agricultural estimates. Compare over aligned months or years. Defaults CN US KR TW JP HK. hs8542_in = EU27 imports of integrated circuits from each partner, _out = EU27 exports to partner, not worldwide shipments. Also ports, imports, exports, demand and more via world_catalog. through is inclusive YYYY-MM or YYYY. Replay with verify_research.",
        ),
    }
)
