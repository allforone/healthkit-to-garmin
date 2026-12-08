import json

from healthkit_garmin.plan import build_plan, parse_garmin_time


def _write_workout(directory, name, start, source="Test Watch"):
    payload = {
        "workout": {
            "start_date": start,
            "end_date": start,
            "activity_type": "running",
            "source": source,
        }
    }
    (directory / name).write_text(json.dumps(payload), encoding="utf-8")


def test_parse_garmin_time_normalises_naive_values():
    parsed = parse_garmin_time("2026-01-04T04:09:23")
    assert parsed.tzinfo is not None
    assert parsed.isoformat().endswith("+00:00")


def test_build_plan_marks_upload_skip_and_unresolved(tmp_path):
    data = tmp_path / "data"
    fits = tmp_path / "fits"
    data.mkdir()
    fits.mkdir()

    (fits / "2026-01-04_040923_Running.fit").write_bytes(b"fit")
    (fits / "2026-01-05_050000_Running.fit").write_bytes(b"fit")

    _write_workout(data, "2026-01-04_running_1.json", "2026-01-04T04:09:23Z")
    _write_workout(data, "2026-01-05_running_2.json", "2026-01-05T05:00:00Z")
    _write_workout(data, "2026-01-06_running_3.json", "2026-01-06T06:00:00Z")

    inventory = [{"startTimeGMT": "2026-01-05T05:00:10Z"}]

    plan, unresolved = build_plan(data, fits, inventory)

    decisions = {item["start_utc"][:10]: item["decision"] for item in plan}
    assert decisions == {
        "2026-01-04": "upload",
        "2026-01-05": "skip",
    }
    assert len(unresolved) == 1
    assert unresolved[0]["start"].startswith("2026-01-06")
