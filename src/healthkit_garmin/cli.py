#!/usr/bin/env python3
"""Command line entry point for healthkit-to-garmin."""

from __future__ import annotations

import argparse
import getpass
import json
import time
from datetime import datetime
from pathlib import Path

from . import convert, fetch, garmin, plan

TOKEN_DIR = Path.home() / ".healthkit-garmin"
TOKEN_FILE = TOKEN_DIR / "garmin_tokens.json"


def gateway() -> garmin.GarminGateway:
    return garmin.GarminGateway(TOKEN_FILE)


def cmd_login(args: argparse.Namespace) -> None:
    gw = gateway()
    email = args.email or input("Garmin email: ")
    password = args.password or getpass.getpass("Garmin password: ")
    gw.login(email=email, password=password, is_cn=args.cn or None, force=args.force)
    print("[ok] login succeeded; tokens cached")


def cmd_fetch(args: argparse.Namespace) -> None:
    fetch.fetch_all(
        args.host,
        args.port,
        args.out,
        sources=args.source,
        exclude_sources=args.exclude_source,
        delay=args.delay,
    )


def cmd_convert(args: argparse.Namespace) -> None:
    argv = [str(args.data), "--output", str(args.out)]
    if args.activity:
        argv.extend(["--activity", args.activity])
    convert.main(argv)


def cmd_inventory(args: argparse.Namespace) -> None:
    gw = gateway()
    items = gw.inventory(args.from_year, args.to_year)
    args.out.write_text(
        json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[ok] {len(items)} activities -> {args.out}")


def cmd_plan(args: argparse.Namespace) -> None:
    plan.main(
        [
            "--data", str(args.data),
            "--fits", str(args.fits),
            "--inventory", str(args.inventory),
            "--out", str(args.out),
            "--window", str(args.window),
        ]
    )


def cmd_upload(args: argparse.Namespace) -> None:
    items = json.loads(args.plan.read_text(encoding="utf-8"))
    todo = [Path(x["fit"]) for x in items if x.get("decision") == "upload"]
    if args.limit:
        todo = todo[: args.limit]

    ledger_path = args.state
    ledger = set()
    if ledger_path.exists():
        ledger = set(json.loads(ledger_path.read_text(encoding="utf-8")))
    todo = [p for p in todo if str(p) not in ledger]

    print(f"[upload] {len(todo)} FIT files pending")
    if args.dry_run or not todo:
        for p in todo[:20]:
            print(f"  {p}")
        if len(todo) > 20:
            print(f"  ... and {len(todo) - 20} more")
        return

    gw = gateway()
    log_path = args.log
    log_path.parent.mkdir(parents=True, exist_ok=True)
    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as log:
        for i, path in enumerate(todo, 1):
            try:
                result = gw.upload(path)
                status = result["status"]
            except Exception as exc:  # noqa: BLE001 - keep going on single failure
                status = f"failed: {type(exc).__name__}: {exc}"
            log.write(
                json.dumps(
                    {"time": datetime.now().isoformat(timespec="seconds"),
                     "fit": str(path), "status": status},
                    ensure_ascii=False,
                )
                + "\n"
            )
            log.flush()
            if status in {"uploaded", "duplicate"}:
                # Failed uploads must stay pending so the next run can retry.
                ledger.add(str(path))
                ledger_path.write_text(
                    json.dumps(sorted(ledger), ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
            if i % 25 == 0 or i == len(todo):
                print(f"[upload] {i}/{len(todo)}: {status}")
            time.sleep(args.pause)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="hk2g",
        description="Migrate Apple Health workouts to Garmin Connect with full-resolution data.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("login", help="log in to Garmin Connect once (MFA supported)")
    p.add_argument("--cn", action="store_true", help="Garmin China account (garmin.cn)")
    p.add_argument("--email")
    p.add_argument("--password")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_login)

    p = sub.add_parser("fetch", help="pull workouts from the HealthExport iPhone app")
    p.add_argument("--host", default=None, help="iPhone IP shown in the app")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--out", type=Path, default=Path("apple_health_export"))
    p.add_argument("--source", action="append")
    p.add_argument("--exclude-source", action="append")
    p.add_argument("--delay", type=float, default=0.1)
    p.set_defaults(func=cmd_fetch)

    p = sub.add_parser("convert", help="convert HealthKit JSON to FIT")
    p.add_argument("--data", type=Path, default=Path("apple_health_export"))
    p.add_argument("--out", type=Path, default=Path("fit_files"))
    p.add_argument("--activity")
    p.set_defaults(func=cmd_convert)

    p = sub.add_parser("inventory", help="fetch existing Garmin activities")
    p.add_argument("--from-year", type=int, default=2010)
    p.add_argument("--to-year", type=int, default=datetime.now().year + 1)
    p.add_argument("--out", type=Path, default=Path("garmin_inventory.json"))
    p.set_defaults(func=cmd_inventory)

    p = sub.add_parser("plan", help="de-duplicate and build the upload plan")
    p.add_argument("--data", type=Path, default=Path("apple_health_export"))
    p.add_argument("--fits", type=Path, default=Path("fit_files"))
    p.add_argument("--inventory", type=Path, default=Path("garmin_inventory.json"))
    p.add_argument("--out", type=Path, default=Path("migration_plan.json"))
    p.add_argument("--window", type=int, default=120)
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("upload", help="upload planned FIT files to Garmin Connect")
    p.add_argument("--plan", type=Path, default=Path("migration_plan.json"))
    p.add_argument("--state", type=Path, default=Path("uploaded.json"))
    p.add_argument("--log", type=Path, default=Path("upload_log.jsonl"))
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--limit", type=int)
    p.add_argument("--pause", type=float, default=1.2)
    p.set_defaults(func=cmd_upload)

    return parser


def main(argv: list[str] | None = None) -> None:
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
