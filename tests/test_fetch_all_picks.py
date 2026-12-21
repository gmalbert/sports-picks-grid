import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from scripts import fetch_all_picks


NOW = datetime(2026, 7, 21, 12, tzinfo=timezone.utc)


class FetchAllPicksTests(unittest.TestCase):
    def test_esports_export_is_registered(self):
        self.assertEqual(fetch_all_picks.REPOS['esports'], 'esports')
        self.assertEqual(fetch_all_picks.DISPLAY_NAMES['esports'], 'Esports')

    def test_esports_reads_public_api_without_private_github_access(self):
        urls = []
        def fetch(session, url):
            urls.append(url)
            return {"meta": {"sport": "Esports", "generated_at": NOW.isoformat()}, "bets": []}, 200, None
        fetch_all_picks.fetch_json = fetch
        fetch_all_picks.fetch_source_sha = lambda *args: self.fail('No private GitHub request expected')
        result = fetch_all_picks.fetch_one('esports', 'esports', object(), NOW)
        self.assertEqual(result['status'], 'no_picks')
        self.assertEqual(urls, ['https://api.sidequestbets.com/api/grid-picks'])
        cached = json.loads((self.temp_dir / 'esports.json').read_text())
        self.assertEqual(cached['meta']['source_url'], urls[0])

    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.original_cache_dir = fetch_all_picks.CACHE_DIR
        self.original_fetch_json = fetch_all_picks.fetch_json
        self.original_fetch_sha = fetch_all_picks.fetch_source_sha
        fetch_all_picks.CACHE_DIR = self.temp_dir

    def tearDown(self):
        fetch_all_picks.CACHE_DIR = self.original_cache_dir
        fetch_all_picks.fetch_json = self.original_fetch_json
        fetch_all_picks.fetch_source_sha = self.original_fetch_sha

    def test_fetch_failure_preserves_last_valid_cache(self):
        cache_file = self.temp_dir / "darts.json"
        cache_file.write_text(json.dumps({"meta": {"status": "ok"}, "bets": []}), encoding="utf-8")
        fetch_all_picks.fetch_json = lambda session, url: (None, 404, "HTTP 404")

        result = fetch_all_picks.fetch_one("darts", "darts", object(), NOW)

        self.assertEqual(result["status"], "export_missing")
        self.assertTrue(result["last_valid_cache"])
        self.assertEqual(json.loads(cache_file.read_text())["meta"]["status"], "ok")

    def test_valid_export_is_cached_and_archived(self):
        payload = {
            "meta": {"sport": "Boxing", "generated_at": "2026-07-21T08:00:00+00:00"},
            "bets": [],
        }
        fetch_all_picks.fetch_json = lambda session, url: (payload, 200, None)
        fetch_all_picks.fetch_source_sha = lambda session, repo: "test-sha"

        result = fetch_all_picks.fetch_one("boxing", "boxing", object(), NOW)

        self.assertEqual(result["status"], "no_picks")
        self.assertEqual(result["source_commit"], "test-sha")
        self.assertTrue((self.temp_dir / "boxing.json").exists())
        cached = json.loads((self.temp_dir / "boxing.json").read_text())
        self.assertEqual(cached["meta"]["source_commit"], "test-sha")
        self.assertTrue((self.temp_dir / "history" / "2026-07-21" / "boxing.json").exists())

    def test_nba_briefing_context_is_recorded_without_research_selections(self):
        payload = {
            "meta": {"generated_at": NOW.isoformat(), "notes": "Unverified quotes"},
            "bets": [],
            "research_forecasts": [
                {"scheduled_start": "2026-07-21T14:00:00Z", "pick": "Do not publish"},
                {"scheduled_start": "bad", "game_time": "2026-07-22T14:00:00Z"},
                {"game_date": "2026-07-22"},
            ],
        }
        fetch_all_picks.fetch_json = lambda *_: (payload, 200, None)
        fetch_all_picks.fetch_source_sha = lambda *_: "test-sha"
        record = fetch_all_picks.fetch_one("nba", "nba-predictions", object(), NOW)
        self.assertEqual(record["source_notes"], "Unverified quotes")
        self.assertEqual(record["research_scheduled_starts"], [
            "2026-07-21T14:00:00+00:00", "2026-07-22T14:00:00+00:00", None,
        ])
        self.assertNotIn("Do not publish", repr(record))
        self.assertEqual(record["bets_count"], 0)

    def test_wnba_uses_web_feed_and_preserves_restrictions_in_cache(self):
        calls = []
        payload = {"generated_at": NOW.isoformat(), "games": [{
            "generated_at": NOW.isoformat(), "status": "no_bet", "paper_only": True,
            "home_win_prob": .7, "market_home_prob": .5,
        }]}
        def fetch(session, url):
            calls.append(url)
            return payload, 200, None
        fetch_all_picks.fetch_json = fetch
        fetch_all_picks.fetch_source_sha = lambda session, repo: "wnba-sha"
        record = fetch_all_picks.fetch_one("wnba", "wnba-predictions", object(), NOW)
        self.assertTrue(calls[0].endswith("frontend/public/data/predictions.json"))
        self.assertEqual(record["status"], "no_picks")
        cached = json.loads((self.temp_dir / "wnba.json").read_text())
        self.assertEqual(cached["bets"], [])
        self.assertEqual(cached["meta"]["withheld_games"], 1)
        self.assertEqual(cached["meta"]["source_url"], calls[0])


if __name__ == "__main__":
    unittest.main()
