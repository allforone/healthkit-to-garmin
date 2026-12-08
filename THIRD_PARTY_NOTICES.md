# Third-party notices

This project contains code derived from or dependent on the following projects.

## apple-health-export

- URL: https://github.com/brtkwr/apple-health-export
- Used for: iOS HealthKit exporter, HealthKit JSON → FIT conversion, Garmin upload flow
- License: the upstream README declares MIT; the repository does not currently ship a separate LICENSE file.
- Local changes: removed hard-coded source/name filtering, fixed iPhone IP detection, removed Xcode 27 `#Preview` macro usage, added Garmin China support, de-duplication planning, upload idempotency, a unified CLI, and sanitized identifiers.

## fit-tool

- URL: https://github.com/peanutfun/fit-tool
- Used for: FIT file generation
- License: see the upstream repository.

## garminconnect

- URL: https://github.com/cyberjunky/python-garminconnect
- Used for: Garmin Connect authentication, activity inventory, and FIT upload
- License: see the upstream repository.

## Apple and Garmin

Apple HealthKit, Xcode, Garmin Connect, and Garmin devices are trademarks of their respective owners. This project is not endorsed by or affiliated with either company.
