<p align="center"><img src="assets/logo.png" width="140" alt="Solana Long-Tail Radar logo"></p>

# Solana Long-Tail Radar

A grounded due-diligence agent for Solana's long tail, built for the
**CoinGecko × Superteam "Long Tail" hackathon** (track: AI Agents with
CoinGecko Data), December 2026. Built during the hackathon window
(1–15 Dec 2026); this is a new project, not an existing one.

> Data: CoinGecko API (coingecko.com) + Solana mainnet RPC.
> Risk scores are transparent rule-based heuristics, not financial advice.

## The problem

Every day, hundreds of new Solana pools trend for a few hours. A price
chart shows the pump; it does not show that liquidity is $3k against a
$900k FDV, that 24h volume is 66× the pool's reserves, or that the mint
authority is still live and supply can be inflated after you buy.
Checking all of that by hand, per token, does not scale — and an LLM
answering from memory invents numbers.

## What the agent does

1. **Scans** trending (or newest) Solana DEX pools via the CoinGecko
   Onchain API: price, liquidity (`reserve_in_usd`), 24h volume, FDV,
   1h/24h price change, buy/sell counts, pool age.
2. **Scores risk 0–100** with deterministic, explained rules: thin
   liquidity, volume/liquidity churn, FDV/liquidity gap, sell pressure,
   violent short-term moves, late-entry pumps, brand-new pools.
3. **Verifies the token on Solana mainnet** via JSON-RPC
   (`getAccountInfo`): does the mint exist, are mint/freeze authorities
   revoked, decimals, supply. A live authority adds risk points and a
   plain-language flag.
4. **Writes a memo** (Markdown or JSON) where every figure comes from
   the API response above it, and every risk point lists its reason.
   Missing data is reported as missing — never estimated.
5. **Watches**: `watch` mode rescans on an interval and alerts only
   when a pool crosses your risk threshold.

## How CoinGecko API is used

CoinGecko data is the product's core input, not decoration:

- `GET /onchain/networks/solana/trending_pools` — the scan feed
  (liquidity, volume, FDV, price changes, transactions, pool age, DEX).
- `GET /onchain/networks/solana/new_pools` — new-pool scouting mode.
- `GET /onchain/networks/solana/tokens/{mint}/pools` — per-token
  due-diligence pools (needs a Demo/Analyst key; the agent degrades
  gracefully without one and says so).
- Optional `COINGECKO_API_KEY` raises rate limits and unlocks the
  token-pools endpoint. Plan auto-detects: the Pro host
  (`pro-api.coingecko.com`, `x-cg-pro-api-key`) is tried first —
  Analyst hackathon keys are Pro keys — with automatic fallback to
  the Demo host/header. Pin with `COINGECKO_PLAN=pro|demo`.

The public endpoints work **without any key**, so a judge can run the
full pipeline immediately. `--offline` runs the same pipeline on a
clearly-labelled sample payload with no network at all.

## How Solana is used

Solana is verified directly, not just mentioned:

- Every scanned pool's base mint is read from **Solana mainnet**
  (`getAccountInfo`, jsonParsed) to check mint/freeze authority,
  decimals, supply, and owning token program.
- Those on-chain facts feed the risk score — a token can look calm on
  CoinGecko and still be flagged because its mint authority is live.
- `SOLANA_RPC_URL` can point at any Solana RPC provider.

## Run it (Python 3.10+, standard library only — nothing to install)

```bash
# Live scan of trending Solana pools, risk-scored, mint-verified
python3 radar.py scan --limit 10

# Newest pools instead
python3 radar.py new --limit 10

# Due diligence for one mint
python3 radar.py diligence <MINT_ADDRESS>

# JSON output for piping into other tools
python3 radar.py scan --limit 5 --json

# Watch mode: alert when a pool crosses risk 65
python3 radar.py watch --interval 300 --threshold 65 --rounds 12

# No network? Labelled sample data through the same pipeline
python3 radar.py scan --offline

# Tests
python3 -m unittest discover -s tests -v
```

Optional key (higher limits, token-pools endpoint):

```bash
cp .env.example .env   # fill in your own key; never commit .env
export COINGECKO_API_KEY=...   # Demo/Analyst key
python3 radar.py scan --limit 20
```

## Example output

See [`examples/live-scan-2026-12-11.md`](examples/live-scan-2026-12-11.md)
— a real run against live CoinGecko + Solana mainnet data on
11 Dec 2026 (5 trending pools, risk 0–56, authorities verified on-chain).

## Architecture

```
CoinGecko Onchain API ──► parse_pool ──► score_pool (rules) ──► memo / JSON / alerts
                              ▲                  ▲
Solana mainnet RPC ──► check_mint (authority, decimals, supply)
```

One file (`radar.py`), no dependencies, deterministic scoring — the
same input always produces the same score and the same explanation.
That is deliberate: for a risk tool, reproducibility beats a black box.

## Limitations (honest)

- Public CoinGecko endpoints are rate-limited; heavy use needs a key.
- The token-pools endpoint requires a Demo/Analyst key (HTTP 401
  without one); trending/new pools work keyless. Verified live
  11 Dec 2026 with an Analyst (Pro) key: scan, diligence and watch
  all returned real data.
- Rules are heuristics tuned for triage, not a safety guarantee.
  A low score means "no rule triggered", nothing more.
- Holder concentration and LP-lock status are not checked yet —
  natural next steps with Analyst-tier endpoints (top holders,
  megafilter) once a hackathon key is available.

## Screenshots

Real live runs, 11 Dec 2026 (CoinGecko Pro + Solana mainnet):

![scan](assets/screenshot-scan.png)

![diligence](assets/screenshot-diligence.png)

![watch](assets/screenshot-watch.png)
