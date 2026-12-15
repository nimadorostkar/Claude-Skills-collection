---
name: mobile-release
description: Use when preparing a mobile app for release. Covers versioning, signing, staged rollout, crash monitoring, store review requirements, and rollback when an update goes wrong. Trigger on "ready to submit to the app store", "app got rejected in review", "crash rate spiked after the update", "set up a staged rollout". Do not use for general CI pipeline design — see the ci-cd skill.
metadata:
  category: mobile
  version: 1.1.0
  tags: [release, app-store, play-store, ci-cd, rollout]
---

# Mobile Release

## Purpose

Ship a mobile release safely. Unlike a web deploy, a bad mobile release cannot be rolled back — users have already installed it. The process must therefore prevent the bad release rather than recover from it.

## When to Use

- Preparing a store submission.
- Setting up a mobile CI/CD pipeline.
- Responding to a crash spike after a release.
- Establishing a release process for a team that does not have one.

## Capabilities

- Version and build-number strategy.
- Code signing and credential management.
- Staged rollout and kill switches.
- Crash and performance monitoring with alerting.
- Store review preparation and common rejection avoidance.

## Inputs

- The build, its version, and what changed.
- Store credentials and signing keys.
- The current crash-free rate as a baseline.

## Outputs

- A signed, reproducible build from CI.
- A staged rollout plan with defined abort criteria.
- Monitoring that will detect a regression before users report it.

## Workflow

1. **Build in CI, never on a laptop** — A build that only one machine can produce is a build you cannot reproduce when it breaks.
2. **Test the release build** — On real devices, including the oldest supported OS version. Debug builds hide crashes that only occur under release optimization.
3. **Ship behind a flag** — Anything risky is remotely toggleable. A feature flag is the only rollback a mobile app has.
4. **Stage the rollout** — 1%, then 10%, then 50%, then 100%, with at least a day between steps. Watch the crash-free rate at each stage.
5. **Define the abort criteria before you start** — For example: crash-free sessions below 99.5%, or any new crash affecting more than 0.1% of sessions. Halt the rollout automatically, do not debate it.
6. **Keep the previous build ready** — On Android you can halt a staged rollout; on iOS you can pause a phased release, for up to 30 days in total, though anyone can still install the version by hand. Neither one removes the bad build from a device that has it, so the fix is always a new build. Have one prepared.

## Best Practices

- A staged rollout is the only safety net that exists. Shipping to 100% immediately is a decision to have no rollback.
- Every release needs a kill switch for its risky feature. Server-side flags cost a day to build and save a release.
- Monitor the crash-free *session* rate, not the crash-free user rate. The latter hides a crash that occurs on one screen in ten sessions.
- Symbolicate crash reports in CI by uploading dSYMs and mapping files as part of the build. A crash report without symbols is useless at 2am.
- Never bump only the marketing version. The build number must increase on every submission or the store rejects it.
- Store review rejections cluster around permissions, in-app purchase rules, and misleading metadata. Read the guideline before you build the feature, not after the rejection.

## Examples

**Rollout gate with explicit abort criteria:**

```yaml
# .github/workflows/release.yml (excerpt)
- name: Staged rollout to Play Store
  run: |
    fastlane supply \
      --track production \
      --rollout 0.01 \
      --aab app/build/outputs/bundle/release/app-release.aab
```

```yaml
# .github/workflows/rollout-guard.yml (excerpt) — enable it while a rollout is live.
# A schedule, not a sleep in the release job: a hosted runner kills a job at 6 hours.
on:
  schedule:
    - cron: "17 * * * *"

jobs:
  guard:
    runs-on: ubuntu-latest
    steps:
      # ...checkout, fastlane, and Play credentials, then:
      - name: Halt the rollout if it is crashing
        run: |
          # Your script, querying the crash reporter's API or data export.
          # Prints: <crash-free session percentage> <session count>
          read -r RATE SESSIONS <<< "$(./scripts/crash-free-rate "$VERSION_CODE")"
          echo "crash-free sessions: ${RATE}% of ${SESSIONS}"

          if (( SESSIONS < 5000 )); then
            echo "Too few sessions to judge. Checking again next hour."
          elif awk -v rate="$RATE" 'BEGIN { exit !(rate < 99.5) }'; then
            # "halted" is a release status. A rollout fraction of 0 is not a halt.
            fastlane supply --track production --version_code "$VERSION_CODE" \
              --release_status halted --rollout 0.01 \
              --skip_upload_aab --skip_upload_apk --skip_upload_metadata \
              --skip_upload_changelogs --skip_upload_images --skip_upload_screenshots
            echo "::error::Rollout halted: ${RATE}% is below the 99.5% threshold"
            exit 1
          fi
```

**A kill switch that makes the release recoverable:**

```dart
if (await flags.isEnabled('checkout.new_payment_sheet')) {
  return NewPaymentSheet();
}
return LegacyPaymentSheet();   // the fallback path stays in the binary for one release
```

## Notes

- Keep the previous implementation in the binary for one release cycle after replacing it. A flag that flips to code that is not there is not a kill switch.
- Apple's expedited review exists and works, but it is a limited resource — use it for a genuine crash-level regression, not for a missed marketing date.
- Android's in-app update API can force users off a broken version. iOS has no equivalent, which is why a server-side flag matters more there.
