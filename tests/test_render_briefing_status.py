import unittest
from datetime import datetime, timezone

from scripts.render_briefing_status import render

NOW = datetime(2026, 12, 21, 13, 30, tzinfo=timezone.utc)


class RenderBriefingTests(unittest.TestCase):
    def test_research_and_age_use_briefing_time_not_aggregation_time(self):
        manifest = {
            "aggregation_completed_at": "2026-12-20T17:00:00+00:00",
            "sources": {"nba": {
                "sport": "NBA", "status": "no_picks",
                "generated_at": "2026-12-20T15:34:00Z", "age_hours": 1.43, "bets_count": 0,
                "source_notes": "Unpriced | research only",
                "research_scheduled_starts": [
                    "2026-12-20T20:00:00Z", "2026-12-21T13:30:00Z",
                    "2026-12-21T20:00:00Z", None,
                ],
            }},
        }
        result = render(manifest, now=NOW)
        self.assertIn("| 21.93 | 0 |", result)
        self.assertIn("1 scheduled ahead, 2 past scheduled start, 1 unknown start", result)
        self.assertIn("Unpriced &#124; research only", result)
        self.assertNotIn("1.43", result)

    def test_old_no_picks_becomes_stale_but_hold_and_offseason_stay_explicit(self):
        sources = {s: {
            "status": s, "generated_at": "2026-12-19T00:00:00Z",
        } for s in ("no_picks", "release_hold", "off_season")}
        result = render({"sources": sources}, now=NOW)
        self.assertIn("| no_picks | Source is stale |", result)
        self.assertIn("| release_hold | Research only. Public picks are on hold. |", result)
        self.assertIn("| off_season | Off-season |", result)
