import json
from pathlib import Path

from healthkit_garmin import cli, convert


def test_parser_accepts_fetch_host():
    args = cli.build_parser().parse_args(["fetch", "--host", "192.0.2.10"])
    assert args.host == "192.0.2.10"
    assert args.port == 8080


def test_convert_is_called_once_with_activity_filter(monkeypatch):
    calls = []
    monkeypatch.setattr(convert, "main", lambda argv: calls.append(argv))

    args = cli.build_parser().parse_args(
        ["convert", "--data", "data", "--out", "fits", "--activity", "running"]
    )
    cli.cmd_convert(args)

    assert calls == [["data", "--output", "fits", "--activity", "running"]]


def test_failed_uploads_are_not_added_to_ledger(monkeypatch, tmp_path):
    class FakeGateway:
        def upload(self, path):
            if path.name == "good.fit":
                return {"status": "uploaded"}
            raise RuntimeError("network down")

    monkeypatch.setattr(cli, "gateway", lambda: FakeGateway())
    monkeypatch.setattr(cli.time, "sleep", lambda _: None)

    bad = tmp_path / "bad.fit"
    good = tmp_path / "good.fit"
    bad.write_bytes(b"x")
    good.write_bytes(b"x")

    plan = tmp_path / "plan.json"
    plan.write_text(
        json.dumps(
            [
                {"fit": str(bad), "decision": "upload"},
                {"fit": str(good), "decision": "upload"},
            ]
        ),
        encoding="utf-8",
    )
    state = tmp_path / "uploaded.json"
    log = tmp_path / "upload.jsonl"

    args = cli.build_parser().parse_args(
        ["upload", "--plan", str(plan), "--state", str(state), "--log", str(log), "--pause", "0"]
    )
    cli.cmd_upload(args)

    ledger = set(json.loads(state.read_text(encoding="utf-8")))
    assert str(good) in ledger
    assert str(bad) not in ledger
    assert Path(log).read_text(encoding="utf-8").count("\n") == 2
