# Superteam Earn submission draft — Long Tail: AI Agents with CoinGecko Data

Deadline: 15 Dec 2026 23:59 UTC = **16 Dec 2026 06:59 WIB**.
Listing: https://superteam.fun/earn/listing/long-tail-ai-agents-with-coingecko-data/

## Project name
Solana Long-Tail Radar

## One-line pitch
An agent that risk-scores trending Solana pools with live CoinGecko
onchain data and verifies each token's mint/freeze authority directly
on Solana mainnet — every number traceable, every risk point explained.

## Description (paste-ready)
Hundreds of new Solana pools trend every day. A chart shows the pump,
not the $3k of liquidity under a $900k FDV, the 66× volume churn, or
the still-live mint authority that can inflate supply after you buy.

Solana Long-Tail Radar scans trending/new Solana pools through the
CoinGecko Onchain API, scores each pool 0–100 with transparent
deterministic rules (liquidity depth, churn, FDV/liquidity, sell
pressure, violent moves, pool age), then verifies the base token on
Solana mainnet via RPC — mint/freeze authority, decimals, supply —
and folds those facts into the score. The output is a memo where every
figure comes from the API response and every risk point lists its
reason. Watch mode rescans and alerts only on threshold crossings.

It runs with zero paid keys (public CoinGecko endpoints + public
Solana RPC, Python standard library only), so a judge can reproduce
the demo from the README in under a minute. An optional CoinGecko key (plan auto-detected: Pro host first,
Demo fallback) raises limits and unlocks per-token pool diligence —
verified live with an Analyst key on 11 Dec 2026.

## How CoinGecko API is used
Core input: `/onchain/networks/solana/trending_pools` and
`/new_pools` (price, reserve/liquidity, volume, FDV, price changes,
buy/sell counts, pool age, DEX) drive the risk score;
`/onchain/networks/solana/tokens/{mint}/pools` powers per-token due
diligence with a Demo/Analyst key. Attribution shown wherever data is
displayed.

## How Solana is used
Each pool's base mint is read from Solana mainnet (`getAccountInfo`)
to verify mint/freeze authority status, decimals, supply, and token
program. Live authorities raise the risk score — on-chain facts, not
just market data.

## Links to fill before submitting
- Live app / demo link: https://github.com/0xwira/solana-long-tail-radar
  (public repo; verify live before submitting)
- Demo video (≤3 min, YouTube/Loom/X, anyone-with-link): demo.mp4
  rendered locally (1:42, English narration) — TODO upload, paste link.
- README in repo: done (setup, CoinGecko section, Solana section,
  .env.example, logo, 3 live screenshots in assets/).

## Team / eligibility notes
- Individual entry, Indonesia. Listing: open worldwide, subject to
  Superteam Earn terms + CoinGecko regional eligibility.
- Project built during the hackathon window (started 11 Dec 2026).
- One project, one track (AI Agents).
- No API keys committed; no fabricated results — example output in
  `examples/` is a real live run dated 11 Dec 2026.
