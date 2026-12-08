#!/usr/bin/env python3
"""Fetch full-resolution workout data from the HealthExport iOS app."""

from __future__ import annotations

import argparse
import json
import os
import time
import urllib.request
from pathlib import Path


def fetch_json(url: str, timeout: int = 60) -> dict | list:
    req = urllib.request.Request(url)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def fetch_all(
    host: str,
    port: int = 8080,
    output_dir: Path = Path("apple_health_export"),
    *,
    sources: list[str] | None = None,
    exclude_sources: list[str] | None = None,
    delay: float = 0.1,
) -> dict:
    """Download every workout and its samples/route from the iPhone app.

    The iOS app displays the URL to use on its main screen, e.g.
    ``http://192.168.1.23:8080``. The iPhone and this machine must be on the
    same network and the app must be running with *Start* tapped.
    """
    base = f"http://{host}:{port}"
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"[fetch] {base}/workouts")
    workouts = fetch_json(f"{base}/workouts")
    if not isinstance(workouts, list):
        raise RuntimeError(f"unexpected /workouts response: {type(workouts)!r}")

    if sources:
        workouts = [w for w in workouts if any(s in w.get("source", "") for s in sources)]
    if exclude_sources:
        workouts = [
            w for w in workouts
            if not any(s in w.get("source", "") for s in exclude_sources)
        ]

    print(f"[fetch] {len(workouts)} workouts selected")
    (output_dir / "workouts.json").write_text(
        json.dumps(workouts, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    failed: list[dict] = []
    for i, workout in enumerate(workouts, 1):
        idx = workout["index"]
        label = f"{workout['start_date'][:10]}_{workout.get('activity_type', 'unknown')}"
        try:
            data = fetch_json(f"{base}/workouts/{idx}", timeout=120)
            route = data.pop("route", [])
            (output_dir / f"{label}_{idx}.json").write_text(
                json.dumps(
                    {"workout": workout, "metrics": data, "route": route},
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            points = sum(len(v) for v in data.values() if isinstance(v, list))
            print(f"[{i}/{len(workouts)}] {label}: {points} samples, {len(route)} GPS")
        except Exception as exc:  # noqa: BLE001 - report and continue
            failed.append({"index": idx, "label": label, "error": str(exc)})
            print(f"[{i}/{len(workouts)}] FAILED {label}: {exc}")
        time.sleep(delay)

    summary = {
        "total": len(workouts),
        "saved": len(workouts) - len(failed),
        "failed": failed,
        "output": str(output_dir),
    }
    print(f"[fetch] done: {summary['saved']}/{summary['total']} saved")
    return summary


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--host",
        default=os.environ.get("HEALTHEXPORT_HOST"),
        help="iPhone IP shown in the HealthExport app (or env HEALTHEXPORT_HOST)",
    )
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--out", type=Path, default=Path("apple_health_export"))
    parser.add_argument("--source", action="append", help="only include sources containing this text")
    parser.add_argument("--exclude-source", action="append", help="drop sources containing this text")
    parser.add_argument("--delay", type=float, default=0.1)
    args = parser.parse_args(argv)

    if not args.host:
        parser.error("--host is required (or set HEALTHEXPORT_HOST)")

    fetch_all(
        args.host,
        args.port,
        args.out,
        sources=args.source,
        exclude_sources=args.exclude_source,
        delay=args.delay,
    )


if __name__ == "__main__":
    main()
