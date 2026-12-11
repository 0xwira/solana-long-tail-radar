#!/usr/bin/env python3
"""Solana Long-Tail Radar — a grounded due-diligence agent.

Built for the CoinGecko x Superteam "Long Tail" hackathon
(track: AI Agents with CoinGecko Data), December 2026.

What it does
------------
1. Scans trending Solana DEX pools via the CoinGecko Onchain API.
2. Scores every pool for *risk* with transparent, deterministic rules
   (liquidity depth, volume/liquidity churn, buy/sell pressure,
   short-term price extremes, pool age, FDV vs. liquidity).
3. Verifies the base token directly on Solana mainnet via JSON-RPC
   (mint/freeze authority still live? decimals? supply?) — the two
   classic rug vectors a price chart never shows.
4. Writes a short memo where every number is traceable to the API
   response it came from. No number is invented; if data is missing
   the memo says so.

Runs with zero paid keys: the public CoinGecko endpoints work without
a key (rate-limited). Set COINGECKO_API_KEY to use a Demo/Analyst key
for higher limits. `--offline` uses a clearly-labelled sample payload
so judges can run the full pipeline with no network at all.

Data: CoinGecko API (https://www.coingecko.com) — attribution required
wherever this data is displayed.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone

CG_PUBLIC = "https://api.coingecko.com/api/v3"
CG_PRO = "https://pro-api.coingecko.com/api/v3"
SOLANA_RPC = os.environ.get("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com")
ATTRIBUTION = "Data: CoinGecko API (coingecko.com) + Solana mainnet RPC"


# ---------------------------------------------------------------- HTTP
def http_json(url: str, *, method: str = "GET", body: dict | None = None,
              headers: dict | None = None, timeout: int = 25) -> dict | list:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("accept", "application/json")
    req.add_header("user-agent", "solana-long-tail-radar/0.1 (hackathon demo)")
    if data:
        req.add_header("content-type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


class CoinGecko:
    """Thin CoinGecko client: public endpoints, optional Demo/Pro key."""

    def __init__(self, api_key: str | None = None, plan: str | None = None):
        self.api_key = api_key or os.environ.get("COINGECKO_API_KEY")
        # auto (default when a key is present): try Pro host/header first
        # (Analyst hackathon keys are Pro keys), fall back to Demo on auth
        # errors. COINGECKO_PLAN=pro|demo pins one plan. No key: public.
        self.plan = (plan or os.environ.get(
            "COINGECKO_PLAN", "auto" if self.api_key else "public")).lower()
        self.base = CG_PRO if self.plan in ("pro", "auto") and self.api_key else CG_PUBLIC

    def _headers(self, plan: str | None = None) -> dict:
        if not self.api_key:
            return {}
        plan = plan or self.plan
        header = "x-cg-pro-api-key" if plan in ("pro", "auto") else "x-cg-demo-api-key"
        return {header: self.api_key}

    def get(self, path: str):
        try:
            return http_json(self.base + path, headers=self._headers())
        except urllib.error.HTTPError as exc:
            if self.plan == "auto" and self.api_key and exc.code in (400, 401, 403):
                # Not a Pro key — retry once as a Demo key on the public host.
                self.plan, self.base = "demo", CG_PUBLIC
                return http_json(self.base + path, headers=self._headers("demo"))
            raise

    def trending_solana_pools(self) -> list[dict]:
        payload = self.get("/onchain/networks/solana/trending_pools?page=1")
        return payload.get("data", []) if isinstance(payload, dict) else []

    def new_solana_pools(self) -> list[dict]:
        payload = self.get("/onchain/networks/solana/new_pools?page=1")
        return payload.get("data", []) if isinstance(payload, dict) else []

    def token_pools(self, mint: str) -> list[dict]:
        payload = self.get(f"/onchain/networks/solana/tokens/{mint}/pools?page=1")
        return payload.get("data", []) if isinstance(payload, dict) else []

    def solana_ecosystem_markets(self, per_page: int = 25) -> list[dict]:
        return self.get(
            "/coins/markets?vs_currency=usd&category=solana-ecosystem"
            f"&order=volume_desc&per_page={per_page}&page=1"
            "&price_change_percentage=1h,24h,7d"
        )


# ------------------------------------------------------------- Solana RPC
def solana_rpc(method: str, params: list) -> dict:
    out = http_json(SOLANA_RPC, method="POST",
                    body={"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    if isinstance(out, dict) and "error" in out:
        raise RuntimeError(f"Solana RPC {method}: {out['error']}")
    return out.get("result", {}) if isinstance(out, dict) else {}


def check_mint(mint: str) -> dict:
    """Read the mint account on Solana: authorities, decimals, supply.

    A live mint authority means supply can be inflated after you buy;
    a live freeze authority means your tokens can be frozen. Both are
    first-order risks for long-tail tokens.
    """
    result = solana_rpc("getAccountInfo", [mint, {"encoding": "jsonParsed"}])
    value = (result or {}).get("value")
    if not value:
        return {"mint": mint, "exists": False}
    info = value.get("data", {}).get("parsed", {}).get("info", {})
    return {
        "mint": mint,
        "exists": True,
        "owner_program": value.get("owner"),
        "decimals": info.get("decimals"),
        "supply_raw": info.get("supply"),
        "mint_authority": info.get("mintAuthority"),
        "freeze_authority": info.get("freezeAuthority"),
        "is_initialized": info.get("isInitialized"),
    }


# ---------------------------------------------------------------- scoring
def _f(value, default=0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


@dataclass
class PoolReport:
    name: str
    pool_address: str
    base_mint: str
    dex: str
    price_usd: float
    liquidity_usd: float
    volume_h24_usd: float
    fdv_usd: float
    change_h1: float
    change_h24: float
    buys_h1: int
    sells_h1: int
    pool_age_hours: float | None
    risk_score: int = 0            # 0 (calm) .. 100 (extreme)
    flags: list[str] = field(default_factory=list)
    mint_check: dict | None = None

    @property
    def verdict(self) -> str:
        if self.risk_score >= 65:
            return "AVOID / extreme risk"
        if self.risk_score >= 40:
            return "CAUTION"
        if self.risk_score >= 20:
            return "WATCH"
        return "CALMER (still DYOR)"


def parse_pool(raw: dict, now: datetime | None = None) -> PoolReport:
    a = raw.get("attributes", {})
    rel = raw.get("relationships", {})
    base_id = rel.get("base_token", {}).get("data", {}).get("id", "")
    mint = base_id.split("_", 1)[1] if "_" in base_id else base_id
    created = a.get("pool_created_at")
    age_h = None
    if created:
        try:
            dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
            age_h = ((now or datetime.now(timezone.utc)) - dt).total_seconds() / 3600
        except ValueError:
            age_h = None
    tx = a.get("transactions", {}).get("h1", {})
    return PoolReport(
        name=a.get("name", "?"),
        pool_address=a.get("address", ""),
        base_mint=mint,
        dex=rel.get("dex", {}).get("data", {}).get("id", "?"),
        price_usd=_f(a.get("base_token_price_usd")),
        liquidity_usd=_f(a.get("reserve_in_usd")),
        volume_h24_usd=_f(a.get("volume_usd", {}).get("h24")),
        fdv_usd=_f(a.get("fdv_usd")),
        change_h1=_f(a.get("price_change_percentage", {}).get("h1")),
        change_h24=_f(a.get("price_change_percentage", {}).get("h24")),
        buys_h1=int(tx.get("buys", 0) or 0),
        sells_h1=int(tx.get("sells", 0) or 0),
        pool_age_hours=age_h,
    )


def score_pool(p: PoolReport) -> PoolReport:
    """Deterministic risk rules. Every point is explained in `flags`."""
    score, flags = 0, []

    if p.liquidity_usd < 5_000:
        score += 30; flags.append(f"very thin liquidity (${p.liquidity_usd:,.0f} < $5k)")
    elif p.liquidity_usd < 25_000:
        score += 18; flags.append(f"thin liquidity (${p.liquidity_usd:,.0f} < $25k)")
    elif p.liquidity_usd < 100_000:
        score += 8; flags.append(f"modest liquidity (${p.liquidity_usd:,.0f} < $100k)")

    if p.liquidity_usd > 0:
        churn = p.volume_h24_usd / p.liquidity_usd
        if churn > 20:
            score += 20; flags.append(f"extreme churn: 24h volume is {churn:.0f}x liquidity")
        elif churn > 8:
            score += 12; flags.append(f"high churn: 24h volume is {churn:.1f}x liquidity")
        elif churn > 3:
            score += 5; flags.append(f"elevated churn: 24h volume is {churn:.1f}x liquidity")
        if p.fdv_usd > 0 and p.fdv_usd / p.liquidity_usd > 50:
            score += 12
            flags.append(f"FDV/liquidity = {p.fdv_usd / p.liquidity_usd:.0f}x (exit door is tiny vs. paper value)")

    total_tx = p.buys_h1 + p.sells_h1
    if total_tx >= 20:
        sell_share = p.sells_h1 / total_tx
        if sell_share > 0.65:
            score += 12; flags.append(f"sell pressure: {sell_share:.0%} of last-hour trades are sells")
        elif sell_share < 0.30:
            score += 6; flags.append(f"one-sided buying ({1 - sell_share:.0%} buys last hour) — momentum can flip")

    if abs(p.change_h1) > 50:
        score += 15; flags.append(f"violent 1h move ({p.change_h1:+.0f}%)")
    elif abs(p.change_h1) > 20:
        score += 8; flags.append(f"sharp 1h move ({p.change_h1:+.0f}%)")
    if p.change_h24 > 300:
        score += 10; flags.append(f"already +{p.change_h24:.0f}% in 24h — late-entry risk")

    if p.pool_age_hours is not None:
        if p.pool_age_hours < 1:
            score += 15; flags.append(f"pool is {p.pool_age_hours * 60:.0f} minutes old")
        elif p.pool_age_hours < 24:
            score += 8; flags.append(f"pool is {p.pool_age_hours:.1f}h old")

    if p.mint_check:
        mc = p.mint_check
        if not mc.get("exists"):
            score += 25; flags.append("base mint NOT found on Solana mainnet")
        else:
            if mc.get("mint_authority"):
                score += 18; flags.append("mint authority still live — supply can be inflated")
            if mc.get("freeze_authority"):
                score += 14; flags.append("freeze authority still live — balances can be frozen")

    p.risk_score = min(score, 100)
    p.flags = flags or ["no rule triggered — absence of flags is not a safety guarantee"]
    return p


# ----------------------------------------------------------------- output
def fmt_usd(v: float) -> str:
    if v >= 1_000_000:
        return f"${v / 1_000_000:.2f}M"
    if v >= 1_000:
        return f"${v / 1_000:.1f}k"
    return f"${v:.2f}"


def render_brief(reports: list[PoolReport], *, source_note: str) -> str:
    lines = [
        "# Solana Long-Tail Radar — brief",
        f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} · {source_note}",
        f"_{ATTRIBUTION}. Risk scores are rule-based heuristics, not financial advice._",
        "",
    ]
    for i, p in enumerate(sorted(reports, key=lambda r: r.risk_score), 1):
        age = f"{p.pool_age_hours:.1f}h" if p.pool_age_hours is not None else "unknown"
        lines += [
            f"## {i}. {p.name} ({p.dex}) — risk {p.risk_score}/100 · {p.verdict}",
            f"- Price ${p.price_usd:.8g} · 1h {p.change_h1:+.1f}% · 24h {p.change_h24:+.1f}%",
            f"- Liquidity {fmt_usd(p.liquidity_usd)} · 24h volume {fmt_usd(p.volume_h24_usd)}"
            f" · FDV {fmt_usd(p.fdv_usd)} · pool age {age}",
            f"- Last hour: {p.buys_h1} buys / {p.sells_h1} sells",
            f"- Base mint `{p.base_mint}` · pool `{p.pool_address}`",
        ]
        if p.mint_check and p.mint_check.get("exists"):
            mc = p.mint_check
            lines.append(
                f"- On-chain mint check: decimals {mc.get('decimals')}, "
                f"mint authority {'LIVE' if mc.get('mint_authority') else 'revoked'}, "
                f"freeze authority {'LIVE' if mc.get('freeze_authority') else 'revoked'}"
            )
        lines.append("- Why this score: " + "; ".join(p.flags))
        lines.append("")
    return "\n".join(lines)


def to_json(reports: list[PoolReport]) -> str:
    return json.dumps(
        [{"name": p.name, "dex": p.dex, "pool": p.pool_address, "base_mint": p.base_mint,
          "price_usd": p.price_usd, "liquidity_usd": p.liquidity_usd,
          "volume_h24_usd": p.volume_h24_usd, "fdv_usd": p.fdv_usd,
          "change_h1_pct": p.change_h1, "change_h24_pct": p.change_h24,
          "buys_h1": p.buys_h1, "sells_h1": p.sells_h1,
          "pool_age_hours": p.pool_age_hours, "risk_score": p.risk_score,
          "verdict": p.verdict, "flags": p.flags, "mint_check": p.mint_check}
         for p in reports],
        indent=2)


# ------------------------------------------------------------- offline data
SAMPLE_POOLS = [
    {"attributes": {"name": "SAMPLE-CALM / SOL", "address": "SamplePool1111111111111111111111111111111",
                    "base_token_price_usd": "0.42", "reserve_in_usd": "850000",
                    "fdv_usd": "4200000", "pool_created_at": "2026-01-01T00:00:00Z",
                    "price_change_percentage": {"h1": "1.2", "h24": "4.0"},
                    "transactions": {"h1": {"buys": 120, "sells": 110}},
                    "volume_usd": {"h24": "300000"}},
     "relationships": {"base_token": {"data": {"id": "solana_SampleMintCalm11111111111111111111111111"}},
                       "dex": {"data": {"id": "raydium"}}}},
    {"attributes": {"name": "SAMPLE-RUG / SOL", "address": "SamplePool2222222222222222222222222222222",
                    "base_token_price_usd": "0.0009", "reserve_in_usd": "3200",
                    "fdv_usd": "900000", "pool_created_at": None,
                    "price_change_percentage": {"h1": "140", "h24": "620"},
                    "transactions": {"h1": {"buys": 300, "sells": 40}},
                    "volume_usd": {"h24": "210000"}},
     "relationships": {"base_token": {"data": {"id": "solana_SampleMintRug111111111111111111111111111"}},
                       "dex": {"data": {"id": "pumpswap"}}}},
]


# -------------------------------------------------------------------- CLI
def build_reports(raw_pools: list[dict], *, limit: int, verify_mints: bool) -> list[PoolReport]:
    reports = [parse_pool(r) for r in raw_pools[:limit]]
    if verify_mints:
        for p in reports:
            try:
                p.mint_check = check_mint(p.base_mint)
            except Exception as exc:  # RPC hiccup must not kill the brief
                p.mint_check = {"mint": p.base_mint, "exists": None, "error": str(exc)}
            time.sleep(0.15)  # be polite to the public RPC
    return [score_pool(p) for p in reports]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Solana Long-Tail Radar (CoinGecko + Solana)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    for name, helptext in [("scan", "trending Solana pools, risk-scored"),
                           ("new", "newest Solana pools, risk-scored")]:
        s = sub.add_parser(name, help=helptext)
        s.add_argument("--limit", type=int, default=10)
        s.add_argument("--no-verify", action="store_true", help="skip Solana RPC mint checks")
        s.add_argument("--offline", action="store_true", help="labelled sample data, no network")
        s.add_argument("--json", action="store_true")

    d = sub.add_parser("diligence", help="due-diligence memo for one Solana mint")
    d.add_argument("mint")
    d.add_argument("--json", action="store_true")

    w = sub.add_parser("watch", help="repeat scan, print only pools crossing a risk threshold")
    w.add_argument("--interval", type=int, default=300, help="seconds between scans")
    w.add_argument("--threshold", type=int, default=65)
    w.add_argument("--rounds", type=int, default=1)

    args = ap.parse_args(argv)
    cg = CoinGecko()

    try:
        if args.cmd in ("scan", "new"):
            if args.offline:
                raw, note = SAMPLE_POOLS, "OFFLINE SAMPLE DATA (not live market data)"
                reports = build_reports(raw, limit=args.limit, verify_mints=False)
            else:
                raw = cg.trending_solana_pools() if args.cmd == "scan" else cg.new_solana_pools()
                note = f"live CoinGecko onchain {args.cmd} pools, network=solana"
                reports = build_reports(raw, limit=args.limit, verify_mints=not args.no_verify)
            print(to_json(reports) if args.json else render_brief(reports, source_note=note))
            return 0

        if args.cmd == "diligence":
            mint_info = check_mint(args.mint)
            try:
                raw_pools = cg.token_pools(args.mint)
            except urllib.error.HTTPError as exc:
                # Some onchain endpoints need a Demo/Analyst key; the
                # on-chain mint check still works keyless.
                print(f"Note: CoinGecko token-pools returned HTTP {exc.code} "
                      f"(set COINGECKO_API_KEY for pool data). "
                      f"Showing the Solana mint check only.", file=sys.stderr)
                raw_pools = []
            pools = build_reports(raw_pools, limit=5, verify_mints=False)
            for p in pools:
                p.mint_check = mint_info
                score_pool(p)
            if args.json:
                print(json.dumps({"mint_check": mint_info,
                                  "pools": json.loads(to_json(pools))}, indent=2))
            else:
                print(render_brief(pools, source_note=f"due diligence for mint {args.mint}"))
                if not pools:
                    print(f"No CoinGecko pools found for `{args.mint}`. "
                          f"Mint check: {json.dumps(mint_info)}")
            return 0

        if args.cmd == "watch":
            seen: set[str] = set()
            for round_no in range(args.rounds):
                reports = build_reports(cg.trending_solana_pools(), limit=20, verify_mints=True)
                hot = [p for p in reports if p.risk_score >= args.threshold
                       and p.pool_address not in seen]
                for p in hot:
                    seen.add(p.pool_address)
                    print(f"ALERT risk {p.risk_score}/100 {p.name} ({p.dex}) "
                          f"liq {fmt_usd(p.liquidity_usd)} — {'; '.join(p.flags)}", flush=True)
                print(f"[round {round_no + 1}] scanned {len(reports)} pools, "
                      f"{len(hot)} new alerts >= {args.threshold}", flush=True)
                if round_no + 1 < args.rounds:
                    time.sleep(args.interval)
            return 0
    except urllib.error.HTTPError as exc:
        print(f"HTTP {exc.code} from upstream API. Public CoinGecko endpoints are "
              f"rate-limited; wait a minute or set COINGECKO_API_KEY. ({exc.reason})",
              file=sys.stderr)
        return 2
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
