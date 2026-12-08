"""Build a de-duplicated upload plan from HealthKit exports and Garmin inventory."""

from __future__ import annotations

import argparse
import bisect
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path


def parse_garmin_time(value: str) -> datetime:
    """Parse Garmin's startTimeGMT, with or without an explicit offset."""
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def load_fits(fit_dir: Path) -> dict[str, Path]:
    """Map the timestamp prefix of a FIT filename to its path.

    Converter filenames look like ``2026-01-04_040923_Running.fit`` (UTC start).
    """
    return {
        path.name[:17]: path
        for path in Path(fit_dir).glob("**/*.fit")
    }


def build_plan(
    data_dir: Path,
    fit_dir: Path,
    inventory: list[dict],
    *,
    window_seconds: int = 120,
) -> tuple[list[dict], list[dict]]:
    """Return (plan, unresolved) where unresolved workouts have no FIT file."""
    fits = load_fits(fit_dir)
    starts = sorted(parse_garmin_time(a["startTimeGMT"]) for a in inventory)

    def already_present(moment: datetime) -> bool:
        # Check every Garmin activity inside the window, not only the nearest
        # one. Dense schedules can place more than one activity within range.
        delta = timedelta(seconds=window_seconds)
        lo = bisect.bisect_left(starts, moment - delta)
        hi = bisect.bisect_right(starts, moment + delta)
        return any(abs((s - moment).total_seconds()) <= window_seconds for s in starts[lo:hi])

    plan: list[dict] = []
    unresolved: list[dict] = []
    for path in sorted(Path(data_dir).glob("*_*.json")):
        if path.name == "workouts.json":
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        workout = payload.get("workout", {})
        raw_start = workout.get("start_date")
        if not raw_start:
            continue
        start = parse_garmin_time(raw_start)
        fit = fits.get(start.strftime("%Y-%m-%d_%H%M%S"))
        if fit is None:
            unresolved.append({"source_file": str(path), "start": start.isoformat()})
            continue
        plan.append(
            {
                "fit": str(fit),
                "start_utc": start.isoformat(),
                "source": workout.get("source", ""),
                "activity": workout.get("activity_type", ""),
                "decision": "skip" if already_present(start) else "upload",
            }
        )
    return plan, unresolved


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("apple_health_export"))
    parser.add_argument("--fits", type=Path, default=Path("fit_files"))
    parser.add_argument("--inventory", type=Path, default=Path("garmin_inventory.json"))
    parser.add_argument("--out", type=Path, default=Path("migration_plan.json"))
    parser.add_argument("--window", type=int, default=120, help="match window in seconds")
    args = parser.parse_args(argv)

    inventory = json.loads(args.inventory.read_text(encoding="utf-8"))
    plan, unresolved = build_plan(
        args.data, args.fits, inventory, window_seconds=args.window
    )
    args.out.write_text(
        json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    to_upload = sum(1 for item in plan if item["decision"] == "upload")
    print(
        f"[plan] {len(plan)} FIT files: {to_upload} upload, "
        f"{len(plan) - to_upload} already in Garmin, {len(unresolved)} unresolved"
    )
    print(f"[plan] written to {args.out}")


if __name__ == "__main__":
    main()
