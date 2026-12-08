# healthkit-to-garmin

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-blue.svg)](pyproject.toml)
[![Platform](https://img.shields.io/badge/Platform-macOS%20%2B%20iOS-lightgrey.svg)](#requirements)
[![PRs welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](#acknowledgements)

**Apple Health → Garmin Connect, at full resolution.**  
Migrate historical Apple Watch / Apple Health workouts into Garmin Connect (佳明) without losing per-second heart rate, running dynamics, or GPS. This project reads HealthKit directly, converts workouts to FIT files, and imports them into Garmin Connect — the workflow people look for as *Apple Health to Garmin*, *import Apple Watch workouts into Garmin Connect*, or *苹果健康运动记录导入佳明*.

[中文文档 / 简体中文说明](README.zh-CN.md) · [Quick start](#install) · [FAQ](#faq) · [Why Apple's XML export is not enough](#why-this-exists)

> This project is not affiliated with Apple or Garmin. Garmin's private web API is used only for uploads; it can change without notice. Prefer manual import through Garmin Connect if you do not want to rely on an unofficial endpoint.

## Table of contents

- [Why this exists](#why-this-exists)
- [Who is this for](#who-is-this-for)
- [Pipeline](#pipeline)
- [What is preserved](#what-is-preserved)
- [Limitations](#limitations)
- [Requirements](#requirements)
- [Install & quick start](#install)
- [Command reference](#command-reference)
- [FAQ](#faq)
- [Related search terms](#related-search-terms)
- [Development](#development)
- [Acknowledgements](#acknowledgements)
- [License](#license)

## Why this exists

There is no official **Apple Health → Garmin Connect** sync. Garmin does not import Apple Health data, and Apple's **Export All Health Data** archive (`export.xml`) aggregates workout heart rate into coarse chunks — a one-hour run can collapse to roughly two dozen HR points, while the same workout in HealthKit contains hundreds of per-second samples.

`healthkit-to-garmin` bypasses that limitation with a small sideloaded iOS app that calls `HKQuantitySeriesSampleQuery`, streams full-resolution samples over a local HTTP server, and converts them into standard FIT activity files. Garmin Connect accepts those files through its normal **Import Data** flow, so you can bulk-import years of Apple Watch running, cycling, hiking, and swimming history into your Garmin account.

In short: **HealthKit → JSON → FIT → Garmin Connect**, with the detail intact.

## Who is this for

- You switched from **Apple Watch to a Garmin watch** and want to keep your historical runs, rides, and hikes (Apple Watch 换佳明，历史跑步/骑行记录迁移).
- You want to **import Apple Health workouts into Garmin Connect** (苹果健康运动记录导入佳明 Connect) rather than start from zero.
- You found that Apple's health export has **too few heart-rate points** and need the original per-second series.
- You need running dynamics — power, stride length, vertical oscillation, ground contact time — not just summary totals.
- Your history includes third-party sources such as **Keep** or **Garmin Connect** and you want them migrated too, not only Apple Watch workouts.
- You prefer a **local/offline workflow**: health data is pulled from the iPhone to your own machine, with no third-party cloud service involved.

## Pipeline

```mermaid
graph LR
  A[iPhone HealthKit] -->|local HTTP JSON| B[hk2g fetch]
  B -->|apple_health_export/*.json| C[hk2g convert]
  C -->|fit_files/**/*.fit| D[hk2g plan]
  E[Garmin Connect inventory] --> D
  D -->|migration_plan.json| F[hk2g upload]
  F --> G[Garmin Connect]
```

## What is preserved

| Data | Included |
| --- | --- |
| Start/end time and duration | Yes |
| GPS route, altitude | Yes |
| Heart rate (full-resolution series) | Yes |
| Running power, speed | Yes |
| Stride length, vertical oscillation, ground contact time | Yes |
| Distance, active calories | Yes |
| Workout name / source | Metadata only |

Workouts with **no heart-rate samples and no GPS route** are skipped by the converter because a valid FIT activity cannot be built from them.

## Limitations

- Garmin Connect imports create **Connect activities**. They do not backfill the on-device activity list and usually do not appear through TrueUp on the watch.
- The iPhone app must stay in the foreground with the screen unlocked while data is fetched. iOS suspends HealthKit queries otherwise.
- The iOS app's HTTP server has no authentication. Run it only on a trusted LAN and stop it after export.
- Sideloading the iOS exporter requires a Mac with Xcode. The Python CLI itself is cross-platform once the JSON has been exported.
- The Garmin login flow uses `garminconnect`; China accounts require `--cn`.
- Uploads are paced to reduce rate limiting. Failed uploads stay pending; successful and duplicate uploads are written to an idempotency ledger.

## Requirements

- iPhone with the workouts you want to migrate
- Mac with Xcode and an Apple ID enrolled as a development team
- Python 3.11+
- [uv](https://docs.astral.sh/uv/) or `pip`

## Install

```bash
git clone https://github.com/allforone/healthkit-to-garmin.git
cd healthkit-to-garmin

uv sync --extra dev
# or
python3 -m pip install -e '.[dev]'
```

### 1. Install the iOS exporter

1. Open `ios/HealthExport.xcodeproj` in Xcode.
2. Select the **HealthExport** target → **Signing & Capabilities**.
3. Set **Team** to your own Apple developer team.
4. Change **Bundle Identifier** from `com.example.HealthExport` to a unique value, for example `com.<your-name>.HealthExport`. A shared/borrowed identifier cannot be registered and will fail with *Failed Registering Bundle Identifier*.
5. Connect your iPhone by USB and run the app on the device.
6. On the iPhone, go to **Settings → General → VPN & Device Management** and trust your developer certificate. On iOS 16+, enable **Developer Mode** if prompted.
7. Open the app and tap **Start**. It displays `http://<iphone-ip>:8080`.

If the app shows `127.0.0.1:8080`, rebuild and reinstall. The bundled exporter selects the first non-loopback IPv4 address; older revisions hard-coded `en0`, which is not the iPhone Wi-Fi interface.

### 2. Fetch HealthKit data

The phone and Mac must be on the same network. Keep the app in the foreground and the screen unlocked.

```bash
export HEALTHEXPORT_HOST=<iphone-ip-from-app>

hk2g fetch
```

Equivalent:

```bash
hk2g fetch --host <iphone-ip-from-app> --port 8080 --out apple_health_export
```

By default every workout source is included. Third-party sources such as Keep or Connect can be filtered explicitly:

```bash
hk2g fetch --source "Apple Watch"
hk2g fetch --exclude-source Keep --exclude-source Connect
```

Output:

```text
apple_health_export/
  workouts.json
  2026-01-04_running_12.json
  ...
```

### 3. Convert to FIT

```bash
hk2g convert
# optional: only one activity type
hk2g convert --activity running
```

FIT files are written to `fit_files/<year>/<month>/`, named by UTC start time, for example `2026-01-04_040923_Running.fit`.

### 4. Authenticate with Garmin Connect

```bash
hk2g login            # international Garmin Connect
hk2g login --cn       # Garmin China (garmin.cn)
```

Credentials are entered interactively; MFA codes are prompted when required. Tokens are cached at `~/.healthkit-garmin/garmin_tokens.json`. Use `--force` to re-authenticate.

### 5. Build a de-duplicated plan

```bash
hk2g inventory --from-year 2010 --out garmin_inventory.json
hk2g plan --window 120
```

`hk2g inventory` downloads the activities already in your Garmin account. `hk2g plan` marks each FIT file as `skip` or `upload` by matching its UTC start time against the inventory within a ±120-second window. Adjust the window with `--window` if needed.

Output: `migration_plan.json`.

### 6. Upload

Preview first:

```bash
hk2g upload --dry-run
```

Then upload:

```bash
hk2g upload --pause 1.2
```

Useful options:

- `--limit N` — upload only the first N pending files
- `--state uploaded.json` — idempotency ledger (failed files are retried)
- `--log upload_log.jsonl` — append-only result log

You can also skip the CLI entirely and import `fit_files/**/*.fit` manually via Garmin Connect → **+ → Import Data**.

## Command reference

```text
hk2g login      [--cn] [--email EMAIL] [--password PASSWORD] [--force]
hk2g fetch      [--host HOST] [--port PORT] [--out DIR] [--source S] [--exclude-source S] [--delay SEC]
hk2g convert    [--data DIR] [--out DIR] [--activity TYPE]
hk2g inventory  [--from-year YEAR] [--to-year YEAR] [--out FILE]
hk2g plan       [--data DIR] [--fits DIR] [--inventory FILE] [--out FILE] [--window SEC]
hk2g upload     [--plan FILE] [--state FILE] [--log FILE] [--dry-run] [--limit N] [--pause SEC]
```

`hk2g <command> --help` prints the full help for any command.

## FAQ

**Can I import Apple Health workouts into Garmin Connect?**  
Yes. Garmin has no official import from Apple Health, but Garmin Connect accepts standard FIT activity files. This project converts HealthKit workouts into FIT and uploads them, so historical Apple Watch activities appear in your Garmin Connect calendar.

**Does Apple Health export full heart-rate data?**  
No. Apple's `export.xml` stores aggregated heart-rate records across roughly 15-minute windows. The full per-second series remains available on the iPhone through `HKQuantitySeriesSampleQuery`, which is what this project reads.

**Why does my Apple Health export have so few heart-rate points?**  
Because Apple aggregates workout heart rate in the XML archive. A 65-minute run may show around 20–30 points in the export while the HealthKit series contains hundreds. See [Why this exists](#why-this-exists).

**Will imported activities show up on my Garmin watch or through TrueUp?**  
No. Uploaded activities live in Garmin Connect. They are not backfilled into the watch's on-device activity history, and TrueUp generally does not recreate them.

**Is there an official Apple Watch → Garmin history sync?**  
No. Apple and Garmin do not provide a reverse migration path. FIT files are the practical interchange format.

**Do I need a jailbroken iPhone or a paid Apple Developer Program membership?**  
No jailbreak is required. A free Apple ID with Xcode's automatic personal-team signing is sufficient; the sideloaded app is installed to your own device.

**Does it work with Garmin China (`garmin.cn`) accounts?**  
Yes — use `hk2g login --cn`. International accounts use `hk2g login`.

**Can I migrate workouts from Keep, Strava, or other apps?**  
Any workout stored in Apple Health can be exported, regardless of its source. Use `hk2g fetch` without filters, or `--source` / `--exclude-source` to select sources.

**Can I do this on Windows or Linux?**  
The Python CLI is cross-platform, but building and installing the iOS exporter requires a Mac with Xcode. Once the JSON is on disk, conversion and upload run anywhere Python 3.11+ runs.

**Is my health data sent to a third-party server?**  
No. The iPhone serves data over your local network to your own machine. Only the final FIT upload goes to Garmin Connect.

## Related search terms

People also find this project when searching for: *Apple Health to Garmin*, *import Apple Watch workouts into Garmin Connect*, *transfer Apple Health data to Garmin*, *move running history from Apple Watch to Garmin*, *Apple Health export to FIT*, *Garmin Connect bulk import FIT*, *HealthKit export heart rate*, *Apple Watch 换佳明 历史记录迁移*, *苹果健康 导入 佳明*, *苹果健康数据导入 Garmin Connect*, *佳明 导入历史运动数据*, *Apple 健康导出心率点太少*.

## Development

```bash
uv run pytest -v
```

`tests/` uses synthetic HealthKit JSON and a fake Garmin inventory; no account, phone, or network access is required.

## iOS exporter API

The app listens on port 8080:

| Endpoint | Description |
| --- | --- |
| `GET /workouts` | Workout metadata with array indexes |
| `GET /workouts/{index}` | Full-resolution metrics and GPS route for one workout |

## Project layout

```text
ios/HealthExport/              SwiftUI + HealthKit exporter app
src/healthkit_garmin/
  fetch.py                     HTTP fetch from the iPhone app
  convert.py                   HealthKit JSON → FIT
  garmin.py                    Garmin login, inventory, upload
  plan.py                      de-duplication and upload planning
  cli.py                       hk2g command line entry point
examples/                      reusable shell workflow
```

## Acknowledgements

Based on the public [apple-health-export](https://github.com/brtkwr/apple-health-export) project, with fixes for source filtering, iPhone IP detection, Xcode 27 preview builds, Garmin China accounts, de-duplication, and upload idempotency. FIT generation uses [fit-tool](https://github.com/peanutfun/fit-tool); Garmin authentication uses [garminconnect](https://github.com/cyberjunky/python-garminconnect). See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## License

MIT. See [LICENSE](LICENSE).
