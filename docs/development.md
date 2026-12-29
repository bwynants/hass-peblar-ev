# Development

## In short

- **The device library is plain Python** in `peblar_modbus/`, with no Home Assistant imports: the register map, decoding, scaling and write validation. No policy.
- **All charging policy lives in `coordinator.py`**, which is also the only place that writes to the charger.
- **The platforms are views** of the coordinator.
- **The only PyPI requirement is `modbus-connection`**, which the core Modbus integration already ships.
- **Every push is checked on GitHub**: Home Assistant's hassfest and the HACS validation.

## Layout

```
custom_components/peblar_ev/
├── __init__.py          set-up: borrows a Modbus unit, starts the coordinator
├── connection.py        describes the charger's link for the Modbus integration
├── coordinator.py       polling, all charging policy, repair issues
├── config_flow.py       set-up, reconfigure and options
├── repairs.py           fix flows for the two fixable repair issues
├── entity.py            shared entity base
├── card.py              serves the dashboard card, www/peblar-ev-card.js
├── sensor.py / binary_sensor.py / number.py / switch.py
├── strings.json / translations/
├── brand/
└── peblar_modbus/       vendored device library
    ├── components.py    register map
    ├── device.py        reads and writes
    ├── model.py         the decoded snapshot
    ├── enums.py / validators.py / exceptions.py
```

## The device library

`peblar_modbus/` is not published on PyPI, so it ships inside the integration rather than being declared as a requirement. It imports nothing from Home Assistant, so it can be exercised on its own.

## What lives where

- **Library**: the register map, decoding, scaling and write validation. No policy, no Home Assistant.
- **`coordinator.py`**: all charging policy, and the only place that writes: the effective current limit (request folded with *Charge enable*, debounced), watchdog arm/disarm, the heartbeat, sync-off, link health, and raising and withdrawing the repair issues.
- **`repairs.py`**: the fix flows for the repair issues that an options change resolves.
- **Platforms**: views of the coordinator.

## Checks on GitHub

`.github/workflows/validate.yml` runs on every push and pull request, and can be started by hand:

| Job | What it checks |
|---|---|
| Hassfest | Home Assistant's validator for the manifest, translations and repairs |
| HACS validation | The repository layout that HACS and the Marketplace expect |

## Releasing

`.github/workflows/release.yml` publishes a release. Start it by hand as below, or push a tag `v<version>` that matches the version in `manifest.json` (a suffix such as `b1` or `rc2` makes it a pre-release). By hand:

1. Bump `version` in `custom_components/peblar_ev/manifest.json` and push it to `main`.
2. On GitHub, open **Actions → Release → Run workflow**, keep the branch on `main`, and run it. Tick *Mark as a pre-release* for a test version.

Started by hand, the workflow refuses to run from another branch or for a version that is already tagged; started by a tag, it refuses a tag that does not match the manifest. It runs the same hassfest and HACS checks first, then tags the commit `v<version>` and publishes a GitHub release with notes generated from the commits since the previous release. HACS and the Marketplace offer the new version from that release.
