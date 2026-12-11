import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import radar


class ScoringTests(unittest.TestCase):
    def test_sample_rug_scores_higher_than_sample_calm(self):
        calm, rug = (radar.score_pool(radar.parse_pool(p)) for p in radar.SAMPLE_POOLS)
        self.assertGreater(rug.risk_score, calm.risk_score)
        self.assertGreaterEqual(rug.risk_score, 65)
        self.assertLess(calm.risk_score, 20)

    def test_live_mint_authority_adds_risk_and_flag(self):
        p = radar.parse_pool(radar.SAMPLE_POOLS[0])
        base = radar.score_pool(radar.parse_pool(radar.SAMPLE_POOLS[0])).risk_score
        p.mint_check = {"exists": True, "mint_authority": "SomeAuthority",
                        "freeze_authority": None, "decimals": 6}
        radar.score_pool(p)
        self.assertEqual(p.risk_score, base + 18)
        self.assertTrue(any("mint authority" in f for f in p.flags))

    def test_missing_mint_is_flagged(self):
        p = radar.parse_pool(radar.SAMPLE_POOLS[0])
        p.mint_check = {"exists": False}
        radar.score_pool(p)
        self.assertTrue(any("NOT found" in f for f in p.flags))

    def test_parse_pool_extracts_mint_and_age(self):
        now = datetime(2026, 1, 2, tzinfo=timezone.utc)
        p = radar.parse_pool(radar.SAMPLE_POOLS[0], now=now)
        self.assertTrue(p.base_mint.startswith("SampleMintCalm"))
        self.assertAlmostEqual(p.pool_age_hours, 24.0)

    def test_brief_contains_attribution_and_flags(self):
        reports = [radar.score_pool(radar.parse_pool(p)) for p in radar.SAMPLE_POOLS]
        text = radar.render_brief(reports, source_note="test")
        self.assertIn("CoinGecko", text)
        self.assertIn("Why this score", text)
        self.assertIn("not financial advice", text)


if __name__ == "__main__":
    unittest.main()
