# Demo video script (≤3 minutes)

Format: screen recording of terminal + voiceover (or captions).
Show real live output only — no mock numbers.

**0:00–0:25 — Problem**
"Every day hundreds of new Solana pools trend. The chart shows the
pump. It doesn't show thin liquidity, insane churn, or a mint
authority that can inflate supply after you buy. Checking that by
hand doesn't scale, and AI answers from memory invent numbers."

**0:25–0:45 — What it is**
"Solana Long-Tail Radar: an agent that scans trending Solana pools
with the CoinGecko Onchain API, risk-scores them with transparent
rules, and verifies each token directly on Solana mainnet."
Show repo + README briefly. Mention: no paid key needed to run it.

**0:45–1:40 — Live scan**
Run: `python3 radar.py scan --limit 5`
Walk one calm pool and one flagged pool. Point at: liquidity, churn
flag ("volume 70× liquidity"), 1h move, and the on-chain line
"mint authority revoked / freeze authority revoked".
"Every number here came from CoinGecko or Solana RPC. Every risk
point explains itself."

**1:40–2:15 — Due diligence + watch**
Run: `python3 radar.py diligence <mint from the scan>`
Then: `python3 radar.py watch --rounds 1 --threshold 50`
Show an ALERT line. "Left running, it only speaks when a pool
crosses your risk threshold."

**2:15–2:45 — Honesty + roadmap**
"Scores are heuristics for triage, not financial advice. With the
Analyst key, next steps are holder concentration and LP-lock checks
via CoinGecko's deeper onchain endpoints."

**2:45–3:00 — Close**
"Grounded data, on-chain verification, reproducible from the README
in under a minute. Solana Long-Tail Radar."
End card: repo URL + "Data: CoinGecko API".

## Recording checklist
- [ ] Fresh live run on recording day (numbers will differ — fine)
- [ ] Terminal font large enough to read on mobile
- [ ] No API key visible anywhere on screen
- [ ] Upload unlisted/public YouTube or Loom, anyone-with-link
- [ ] Paste link into Superteam submission + README
