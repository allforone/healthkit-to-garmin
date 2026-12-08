# healthkit-to-garmin

Migrate historical Apple Health workouts to Garmin Connect at full resolution.

Apple's **Export All Health Data** archive aggregates workout heart rate into coarse intervals; a one-hour run can collapse to only a couple of dozen points. This project reads the same workouts directly from HealthKit with `HKQuantitySeriesSampleQuery`, converts them to FIT, and uploads them to Garmin Connect.

中文文档：[README.zh-CN.md](README.zh-CN.md)

> This project is not affiliated with Apple or Garmin. Garmin's private web API is used only for uploads; it can change without notice. Prefer manual import through Garmin Connect if you do not want to rely on an unofficial endpoint.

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

## 1. Install the iOS exporter

1. Open `ios/HealthExport.xcodeproj` in Xcode.
2. Select the **HealthExport** target → **Signing & Capabilities**.
3. Set **Team** to your own Apple developer team.
4. Change **Bundle Identifier** from `com.example.HealthExport` to a unique value, for example `com.<your-name>.HealthExport`. A shared/borrowed identifier cannot be registered and will fail with *Failed Registering Bundle Identifier*.
5. Connect your iPhone by USB and run the app on the device.
6. On the iPhone, go to **Settings → General → VPN & Device Management** and trust your developer certificate. On iOS 16+, enable **Developer Mode** if prompted.
7. Open the app and tap **Start**. It displays `http://<iphone-ip>:8080`.

If the app shows `127.0.0.1:8080`, rebuild and reinstall. The bundled exporter selects the first non-loopback IPv4 address; older revisions hard-coded `en0`, which is not the iPhone Wi-Fi interface.

## 2. Fetch HealthKit data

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

## 3. Convert to FIT

```bash
hk2g convert
# optional: only one activity type
hk2g convert --activity running
```

FIT files are written to `fit_files/<year>/<month>/`, named by UTC start time, for example `2026-01-04_040923_Running.fit`.

## 4. Authenticate with Garmin Connect

```bash
hk2g login            # international Garmin Connect
hk2g login --cn       # Garmin China (garmin.cn)
```

Credentials are entered interactively; MFA codes are prompted when required. Tokens are cached at `~/.healthkit-garmin/garmin_tokens.json`. Use `--force` to re-authenticate.

## 5. Build a de-duplicated plan

```bash
hk2g inventory --from-year 2010 --out garmin_inventory.json
hk2g plan --window 120
```

`hk2g inventory` downloads the activities already in your Garmin account. `hk2g plan` marks each FIT file as `skip` or `upload` by matching its UTC start time against the inventory within a ±120-second window. Adjust the window with `--window` if needed.

Output: `migration_plan.json`.

## 6. Upload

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
