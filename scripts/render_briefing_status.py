"""Render the validated manifest in a deterministic Hermes-friendly format."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from utils.data_quality import DEFAULT_FRESHNESS_HOURS, FRESHNESS_HOURS, parse_timestamp, status_label


MANIFEST = Path("data_cache/status_manifest.json")


def cell(value: object) -> str:
    return escape(" ".join(str(value).split()), quote=False).replace("|", "&#124;")


def render(manifest: dict, *, now: datetime | None = None) -> str:
    now = now or datetime.now(timezone.utc)
    sources = manifest.get("sources", {})
    rows = []
    problem_count = 0
    for key, record in sources.items():
        sport = record.get("sport", key)
        generated = parse_timestamp(record.get("generated_at"))
        age = max(0.0, (now - generated).total_seconds() / 3600) if generated else None
        status = record.get("status", "unknown")
        if age is not None and status in {"ok", "no_picks"}:
            if age > FRESHNESS_HOURS.get(sport, DEFAULT_FRESHNESS_HOURS):
                status = "stale"
        if status not in {"ok", "no_picks", "off_season"}:
            problem_count += 1

        action = list(record.get("errors", []))
        if record.get("source_notes"):
            action.append(f"Producer note: {record['source_notes']}")
        starts = record.get("research_scheduled_starts")
        if isinstance(starts, list) and starts:
            parsed = [parse_timestamp(start) for start in starts]
            upcoming = sum(start is not None and start > now for start in parsed)
            past = sum(start is not None and start <= now for start in parsed)
            unknown = len(starts) - upcoming - past
            action.append(
                f"Research only (not picks): {upcoming} scheduled ahead, "
                f"{past} past scheduled start, {unknown} unknown start"
            )
        rows.append(
            f"| {cell(sport)} | {status_label(status)} | "
            f"{cell(record.get('generated_at') or '-')} | "
            f"{f'{age:.2f}' if age is not None else '-'} | {record.get('bets_count', 0)} | "
            f"{cell(record.get('source_commit', '')[:12] or '-')} | {cell('; '.join(action) or '-')} |"
        )
    lines = [
        f"Aggregation completed: {manifest.get('aggregation_completed_at', 'unknown')}",
        f"Report as of: {now.isoformat()}",
        f"Sources checked: {manifest.get('source_count', len(sources))}",
        f"Health warnings: {problem_count}",
        "",
        "| Sport | Status | Generated | Age (hours) | Bets | Source commit | Action |",
        "|---|---|---|---:|---:|---|---|",
    ]
    return "\n".join(lines + rows)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--now", help="ISO-8601 report time for replays.")
    args = parser.parse_args()
    now = parse_timestamp(args.now)
    if args.now is not None and now is None:
        parser.error("--now must be a valid ISO-8601 timestamp")
    if not MANIFEST.exists():
        print("Source health manifest is missing; aggregation has not completed.")
        return 1
    print(render(json.loads(MANIFEST.read_text(encoding="utf-8")), now=now))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
