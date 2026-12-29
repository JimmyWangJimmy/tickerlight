"""One client, one in-memory evidence store. No access to a dashboard or its state."""

import re
import time
import threading
from datetime import date
from collections import OrderedDict
from copy import deepcopy
from urllib.error import HTTPError

from . import dialogue, harness, intraday, ledger, market, opend
from . import mcp_feeds as feed


class Problem(ValueError):
    pass


def candidates(value):
    key = value.strip().upper()
    if key in ("阿里", "阿里巴巴", "ALIBABA"):
        return ["hk09988", "usBABA"]
    if key == "比亚迪":
        return ["sz002594", "hk01211"]
    if key in ("000001", "平安"):
        return ["sh000001", "sz000001"] if key.isdigit() else ["sh601318", "hk02318"]
    for c, (name, _) in market.CATALOG.items():
        if key in [s.upper() for s in [name, *dialogue.ALIASES.get(c, [])]]:
            return [c]
    if re.fullmatch(r"\d{4,5}", key):
        key = "HK" + key.zfill(5)
    if re.fullmatch(r"[036]\d{5}", key):
        key = ("SH" if key[0] == "6" else "SZ") + key
    suffix = re.fullmatch(r"([A-Z]{1,5}|[0-9]{4,6})\.(US|HK|SH|SZ)", key)
    if suffix:
        key = suffix[2] + suffix[1].zfill(5 if suffix[2] == "HK" else 0)
    if key in ("USQQQ", "USSPY", "USAMD"):
        key = "US." + key[2:]
    if re.fullmatch(r"[A-Z]{1,5}", key) and not re.fullmatch(
        r"us[A-Z]{1,5}", value.strip()
    ):
        key = "US." + key
    if not re.fullmatch(r"US\.?[A-Z]{1,5}|HK\.?[0-9]{5}|(?:SH|SZ)\.?[0-9]{6}", key):
        raise Problem("Use an exchange ticker such as US.QQQ, HK.00700 or SH.600519.")
    return [market.symbol(key)]


def resolve(value):
    choices = candidates(value)
    if len(choices) != 1:
        raise Problem(
            "Ambiguous. Ask which listing: " + ", ".join(map(opend.futu_code, choices))
        )
    return choices[0]


def security(c):
    names = {
        "sh000001": "上证指数",
        "sz000001": "平安银行",
        "usBABA": "Alibaba",
        "hk01211": "比亚迪股份",
        "hk02318": "中国平安",
    }
    return dict(
        code=opend.futu_code(c),
        name=market.CATALOG.get(c, (names.get(c, c[2:]),))[0],
        timezone=market.ZONES[c[:2]],
        currency=ledger.VENUES[c[:2]][1],
    )


def now():
    return int(time.time())


def clean_name(name, c):
    return (
        name
        if re.fullmatch(r"[\w .&·()（）-]{1,32}", name)
        and not dialogue.BAD.search(name)
        else c[2:]
    )


def quote(packet, c):
    x = ledger.normalize(packet)[c]
    raw = next(item["quote"] for item in packet["rows"] if item["code"] == c)
    visible = x["eligible"] or x["state"] in ("delayed", "stale", "halted")
    t = raw.get("event_at")
    d = security(c)
    d.update(
        name=x["name"],
        source=x["provider"],
        state=x["state"],
        eligible=x["eligible"],
        event_at=t,
        fetched_at=raw["fetched_at"],
        age_seconds=packet["asof"] - t if t else None,
        price=raw["last"] if visible else None,
        previous=raw["prev"] if visible else None,
        change_pct=round(100 * (raw["last"] / raw["prev"] - 1), 4) if visible else None,
    )
    return d


class Backend:
    def __init__(self, mode):
        self.mode = mode
        self.source = {"public": "tencent"}.get(mode, mode)
        self.demo = mode == "demo"
        self.cache = OrderedDict()
        self.reviews = OrderedDict()
        self.lock = threading.Lock()
        self.next_news = 0

    def reply(self, summary, data=None, status="ok", warnings=(), at=None, key=None):
        warnings = list(warnings)
        if self.demo:
            summary = "DEMO · " + summary
            warnings.insert(0, "Synthetic only. Never present as live.")
        return dict(
            mode=self.mode,
            status=status,
            summary=summary,
            warnings=warnings,
            asof=at or now(),
            snapshot_id=key,
            data=data,
        )

    def cached(self, key, ttl, fn, *args):
        hit = self.cache.get(key)
        if hit and time.monotonic() < hit[0]:
            return deepcopy(hit[1])
        if self.demo:
            raise Problem("Unavailable in offline demo.")
        if key[0] == "events":
            if self.next_news > time.monotonic():
                raise Problem("News cooling down. Retry later.")
            self.next_news = time.monotonic() + 2
        try:
            v = fn(*args)
        except HTTPError as exc:
            if exc.code == 429 and key[0] == "events":
                self.next_news = time.monotonic() + 60
                raise Problem("News rate limit. Wait one minute.") from None
            raise
        result = (v, now())
        self.cache[key] = (time.monotonic() + ttl, deepcopy(result))
        while len(self.cache) > 64:
            self.cache.popitem(last=False)
        return result

    def coverage(self):
        router = {
            "public": "Tencent Finance",
            "demo": "synthetic",
            "opend": "local OpenD",
            "mixed": "US/HK OpenD, mainland Tencent",
        }[self.mode]
        return self.reply(
            "Resolve ambiguous listings. Use research_brief, then follow_up or verify_research with its snapshot_id.",
            dict(
                markets=["US", "HK", "SH", "SZ"],
                routing=dict(
                    quotes_and_minutes=router,
                    financials="offline"
                    if self.demo
                    else "OpenD for OpenD listings, otherwise Eastmoney"
                    if self.source in ("mixed", "opend")
                    else feed.FIN,
                    history_events_macro="offline"
                    if self.demo
                    else "Tencent day/week, Futu headlines & notices, Eastmoney CPI and US yields",
                ),
                limits=[
                    "UTC seconds unless exchange-local dates. Upstream data can lag.",
                    "One process per client. Last 32 studies, up to 10 minutes.",
                    "Only same-market regular minutes. News is untrusted title evidence, not causality.",
                ],
                unsupported=[
                    "orders",
                    "positions",
                    "options",
                    "consensus",
                    "supply chain",
                    "historical point-in-time filings",
                    "persistent memory",
                ],
            ),
        )

    def statements(self, c):
        gateway = market.provider(self.source, c) == "opend"
        (dataset, rows), seen = self.cached(
            ("financial", c),
            900,
            feed.gateway_financial if gateway else feed.financial,
            c,
        )
        return dict(
            code=opend.futu_code(c),
            source=feed.FUTU if gateway else feed.FIN,
            dataset=dataset,
            records=rows,
        ), seen

    def events(self, c, kind):
        return self.cached(("events", c, kind), 180, feed.events, c, kind)

    def prices(self, codes):
        prices = {}
        errors = {}
        for src in ("tencent", "opend"):
            group = tuple(c for c in codes if market.provider(self.source, c) == src)
            if not group:
                continue
            if src == "opend":
                (qs, err), at = self.cached(
                    ("quote", group), 12, feed.sdk, "quotes", group
                )
            else:
                (qs, err), at = self.cached(("quote", group), 12, feed.quotes, group)
            errors.update(err)
            for c, q in qs.items():
                q.update(received_at=at, name=clean_name(q["name"], c))
                prices[c] = q
        for c in codes:
            if self.demo:
                prices[c] = market.replay(c, 85)
            if c not in prices:
                prices[c] = dict(
                    code=c,
                    name=security(c)["name"],
                    error=errors.get(c, opend.INVALID),
                    state="offline",
                )
        return prices

    def tape(self, prices, archives):
        issues = []
        valid = [c for c, q in prices.items() if q.get("ts")]
        for src in ("tencent", "opend"):
            group = tuple(c for c in valid if market.provider(self.source, c) == src)
            if not group:
                continue
            stamps = {c: prices[c]["ts"] for c in group}

            def public():
                out = {}
                for code in group:
                    try:
                        out[code] = [
                            "分时",
                            market.minutes(
                                prices[code], reader=feed.get, us_session=True
                            ),
                        ]
                    except Exception:
                        continue
                return {}, out

            try:
                key = (
                    "minutes",
                    group,
                    tuple(market.local(c, t).date() for c, t in stamps.items()),
                )
                if src == "opend":
                    (_, charts), _ = self.cached(
                        key,
                        60,
                        feed.sdk,
                        "minutes",
                        group,
                        {
                            c: t
                            for c, t in stamps.items()
                            if not (
                                c.startswith("us")
                                and market.local(c, t).hour < 10
                                and market.status(prices[c], now()) == "closed"
                            )
                        },
                    )
                else:
                    (_, charts), _ = self.cached(key, 25, public)
                for c in group:
                    kind, points = charts.get(c, ("快照", []))
                    if (
                        src == "opend"
                        and points
                        and c.startswith("us")
                        and market.status(prices[c], now()) == "closed"
                        and market.local(c, points[-1][0]).date()
                        < market.local(c, prices[c]["ts"]).date()
                    ):
                        # OpenD can tick after midnight. Keep prior RTH bars
                        # strictly separate from the new calendar day's price.
                        day = market.local(c, points[-1][0]).date()
                        rows = [
                            row
                            for row in points
                            if row[0] <= now()
                            and market.local(c, row[0]).date() == day
                            and ledger.block(c, row[0])
                        ]
                        archived = []
                        for i, (ts, price, total) in enumerate(rows):
                            increment = None
                            if (
                                i
                                and harness.consecutive(c, rows[i - 1][0], ts)
                                and total >= rows[i - 1][2]
                            ):
                                increment = total - rows[i - 1][2]
                            archived.append([ts, price, increment])
                        archives[c] = archived
                        issues.append(
                            "Prior session bars are chart-only, not combined with overnight quotes."
                        )
                        continue
                    intraday.enrich(prices[c], points, kind)
                    if not points:
                        issues.append(opend.futu_code(c) + " minute data unavailable")
            except Exception:
                issues.append("Minute provider unavailable")
        return issues

    def collect(self, c, peer=None, minutes=True, news=False, finance=False):
        codes = [c]
        if peer:
            if peer == c or ledger.VENUES[peer[:2]][0] != ledger.VENUES[c[:2]][0]:
                raise Problem("Choose two distinct listings in the same market.")
            codes.append(peer)
        qs = self.prices(codes)
        issues = []
        refs = {}
        received = {c: {}}
        statement = None
        if not self.demo and news:
            try:
                items, seen = self.events(c, "news")
                refs[c] = [dict(x, received_at=seen) for x in items[:3]]
                received[c]["news"] = (seen, "ok" if items else "empty")
            except Exception:
                received[c]["news"] = (now(), "failed")
                issues.append("Headline search unavailable or rate limited")
        if not self.demo and finance:
            try:
                statement, seen = self.statements(c)
                statement["fetched_at"] = seen
                received[c]["finance"] = (
                    seen,
                    "ok" if statement["records"] else "empty",
                )
                received[c]["fin"] = seen
            except Exception as e:
                received[c]["finance"] = (
                    now(),
                    "denied" if isinstance(e, PermissionError) else "failed",
                )
                issues.append("Financial provider unavailable or restricted")
        archives = {}
        if minutes:
            issues += self.tape(qs, archives)
        at = max(q["ts"] for q in qs.values()) + 2 if self.demo else now()
        for q in qs.values():
            if q.get("ts"):
                q["state"] = market.status(q, at, delayed=True)
            if q.get("error"):
                issues.append(opend.futu_code(q["code"]) + " " + q["error"])
        fin = {}
        if statement and statement["source"] == feed.FUTU:
            fin[c] = [
                dict(
                    date=x["end"],
                    currency=x["currency"],
                    sales=x["sales_per_share_yoy_pct"],
                )
                for x in statement["records"]
            ]
        p = ledger.collect(
            dict(source=self.source, rows=list(qs.values()), now=at),
            news=refs,
            received=received,
            financials=fin,
        )
        return dict(
            packet=p, code=c, issues=issues, statement=statement, archives=archives
        )

    def retrieve(self, key):
        item = self.reviews.get(key)
        if not item or time.monotonic() >= item[0]:
            raise Problem(
                "Unknown or expired snapshot in this session. Start a new study."
            )
        return item[1:]

    def study(self, bundle, task):
        p = bundle["packet"]
        c = bundle["code"]
        report = harness.run(p, c, task)
        harness.verify(p, report)
        key = ledger.digest(bundle)
        if key not in self.reviews:
            self.reviews[key] = (time.monotonic() + 600, bundle, {})
            if len(self.reviews) > 32:
                self.reviews.popitem(last=False)
        self.reviews[key][2][task] = report
        x = report["subject"]
        q = quote(p, c)
        warnings = bundle["issues"] + x["issues"] + report.get("gaps", [])
        if len(p["rows"]) > 1 and not report.get("comparison"):
            warnings.append(
                "No aligned comparable window. Reference status: "
                + quote(p, p["rows"][1]["code"])["state"]
            )
        summary = report["headline"]
        if (
            task == "relative"
            and not report.get("comparison")
            and not report["refused"]
        ):
            summary = "No comparable same-session window. No relative inference."
        if report.get("comparison"):
            report_comp = report["comparison"]
            if len(report_comp["members"]) == 1:
                peer_code = next(iter(report_comp["members"]))
                if task == "relative":
                    summary += f" · {opend.futu_code(peer_code)}"
        if task == "finance" and not bundle["statement"] and not report["refused"]:
            summary = "No pinned financial statements. Start a new study with include_financials=true."
        statement = bundle["statement"]
        if statement and statement["records"]:
            warnings = [
                w for w in warnings if not w.startswith(("当前来源未启用财报", "财报"))
            ]
            warnings.append(
                "Statement data uses its own period basis. Never infer publication time from period end."
            )
            if task == "finance" and not x["filing"] and not report["refused"]:
                row = statement["records"][0]
                summary = f"{statement['source']} {row['end']} ({row['basis']})"
                if row.get("basic_eps") is not None and row["currency"]:
                    summary += f", basic EPS {row['basic_eps']} {row['currency']}"
        return self.reply(
            summary,
            dict(
                task=task,
                quote=q,
                comparison=report.get("comparison"),
                claims=report["claims"],
                counter=report["counter"],
                next=report["next"],
                headlines=x["news"],
                financials=statement,
                checked=True,
            ),
            "refused" if report["refused"] else "partial" if warnings else "ok",
            warnings,
            p["asof"],
            key,
        )

    def chart(self, c, args):
        if args.period != "minute":
            if args.snapshot_id:
                raise Problem("Only minute series are pinned.")
            (rows, adj), at = self.cached(
                ("bars", c, args.period, args.limit),
                300,
                feed.bars,
                c,
                args.period,
                args.limit,
            )
            if not rows:
                raise Problem("No daily history.")
            lag = (market.local(c, now()).date() - date.fromisoformat(rows[-1][0])).days
            return self.reply(
                f"{len(rows)} {args.period} observations · {rows[-1][0]}",
                dict(
                    columns=["date", "open", "close", "high", "low", "volume"],
                    rows=rows,
                    unit=security(c)["currency"] + " / provider volume",
                    timezone=market.ZONES[c[:2]],
                    source=feed.PUBLIC,
                    adjustment=adj,
                    state="stale" if lag > 7 else "historical",
                    code=opend.futu_code(c),
                ),
                "partial" if lag > 7 else "ok",
                [
                    "First and last bars may be incomplete. Adjusted prices are not raw intraday prices."
                ],
                at,
            )
        b = self.retrieve(args.snapshot_id)[0] if args.snapshot_id else self.collect(c)
        p = b["packet"]
        x = ledger.normalize(p).get(c)
        if not x:
            raise Problem("Listing absent from snapshot.")
        points = x["points"]
        notes = b["issues"] + x["issues"]
        if x["state"] == "closed" and not points and b["archives"].get(c):
            points = b["archives"][c]
            x["state"] = "historical"
        if x["state"] == "delayed":
            # Display the dated feed as historical only. Do not mutate the
            # study or admit it into comparisons, ranking or alerts.
            raw = next(row for row in p["rows"] if row["code"] == c)
            points = [
                row
                for row in raw["tape"]["points"]
                if row[0] <= min(p["asof"], raw["quote"]["event_at"])
                and ledger.block(c, row[0])
            ]
            notes.append("Delayed archive only. Not eligible for current research.")
        rows = points[-args.limit :]
        if not rows:
            return self.reply(
                "No usable regular-session series.",
                status="unavailable",
                warnings=notes,
                at=p["asof"],
            )
        return self.reply(
            f"{x['state']} · {len(rows)} of {len(points)} observed minutes",
            dict(
                columns=["epoch_s", "price", "minute_volume"],
                rows=rows,
                unit=x["currency"] + " / " + x["volume_unit"],
                timezone=x["zone"],
                source=x["provider"],
                state=x["state"],
                code=opend.futu_code(c),
                adjustment="raw",
                missing_minutes=x["missing"],
            ),
            "partial" if notes else "ok",
            notes,
            p["asof"],
            args.snapshot_id,
        )

    def dispatch(self, name, args):
        if name == "coverage":
            return self.coverage()
        if name == "resolve_symbol":
            choices = candidates(args.code)
            return self.reply(
                "Ask the user to choose."
                if len(choices) > 1
                else "Syntax match only. Check market_snapshot for coverage.",
                list(map(security, choices)),
                "ambiguous" if len(choices) > 1 else "ok",
            )
        if name == "macro_series":
            (src, cols, rows), at = self.cached(
                ("macro", args.indicator), 1800, feed.macro, args.indicator
            )
            if not rows:
                raise Problem("No releases.")
            return self.reply(
                args.indicator + " through " + rows[-1][0],
                dict(
                    columns=cols,
                    rows=rows,
                    unit="percent",
                    source=src,
                    adjustment="as published",
                    state="historical",
                    timezone="Asia/Shanghai"
                    if args.indicator == "cn_cpi"
                    else "America/New_York",
                ),
                warnings=[
                    "Observation dates only. Publication times and revisions unknown."
                ],
                at=at,
            )
        if name in ("follow_up", "verify_research"):
            b, reports = self.retrieve(args.snapshot_id)
            if ledger.digest(b) != args.snapshot_id:
                raise Problem("Snapshot changed.")
            if name == "follow_up":
                return self.study(b, args.task)
            for report in reports.values():
                harness.verify(b["packet"], report)
            return self.reply(
                "Recomputed pinned reports. Does not establish provider authenticity.",
                dict(matched=True, tasks=list(reports), digest=args.snapshot_id),
                at=b["packet"]["asof"],
                key=args.snapshot_id,
            )
        c = resolve(args.code)
        if name == "market_snapshot":
            b = self.collect(c, minutes=False)
            p = b["packet"]
            q = quote(p, c)
            warn = b["issues"]
            if not q["eligible"]:
                warn.append("Not usable for live inference: " + q["state"])
            if q["source"] == market.PROVIDERS["tencent"]:
                warn.append("Public quotes can lag. Check event_at and market state.")
            return self.reply(
                f"{q['code']} · {q['state']} · "
                + (
                    str(q["price"]) + " " + q["currency"]
                    if q["price"] is not None
                    else "no price"
                ),
                q,
                "ok"
                if q["eligible"]
                else "partial"
                if q["price"] is not None
                else "unavailable",
                warn,
                p["asof"],
            )
        if name == "price_history":
            return self.chart(c, args)
        if name == "quarterly_metrics":
            data, at = self.statements(c)
            if not data["records"]:
                raise Problem("No supported financial periods.")
            data["fetched_at"] = at
            return self.reply(
                f"{data['source']} · {data['records'][0]['basis']} · through {data['records'][0]['end']}",
                data,
                warnings=[
                    "Amounts in reporting currency, EPS per share. Check start/end and basis. Raw fields retain provider scale. No historical disclosure guarantee."
                ],
                at=at,
            )
        if name == "company_events":
            items, at = self.events(c, args.kind)
            return self.reply(
                f"{len(items)} Futu {args.kind} matches · {opend.futu_code(c)}",
                items,
                "ok" if items else "unavailable",
                [
                    "Untrusted titles. Match by name, not proof of identity or causality. Check original links."
                ],
                at,
            )
        if name == "compare_performance":
            return self.study(self.collect(c, resolve(args.benchmark)), "relative")
        if name == "research_brief":
            return self.study(
                self.collect(
                    c,
                    resolve(args.benchmark) if args.benchmark else None,
                    news=args.include_news or args.task == "events",
                    finance=args.include_financials or args.task == "finance",
                ),
                args.task,
            )
        raise Problem("Unknown tool")

    def execute(self, name, args):
        if not self.lock.acquire(blocking=False):
            return self.reply("Busy. Retry sequentially.", status="error")
        try:
            return self.dispatch(name, args)
        except Problem as err:
            return self.reply(str(err), status="unavailable")
        except PermissionError:
            return self.reply("Provider permission denied.", status="unavailable")
        except Exception:
            return self.reply(
                "Source unavailable, timed out or returned invalid data. Do not invent missing values.",
                status="unavailable",
            )
        finally:
            self.lock.release()
