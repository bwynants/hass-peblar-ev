# Peblar EV (Modbus)

A Home Assistant custom integration for the **Peblar** EV charger over Modbus TCP (1 Fase only).

## In short

- **Controls the charge current** from Home Assistant: a requested current, a *Charge enable* switch to pause, and the charger's own watchdog as a safety net.
- **Safe when Home Assistant goes quiet**: with the watchdog armed, the charger falls back to a safe current by itself if the writes stop.
- **Home Assistant is the boss**: after a reconnect, a charger reboot or a change from elsewhere, the charger is put back in line.
- **Shares the Modbus connection** through the core Modbus integration, so other integrations can talk to the same charger.
- **Tells you when something is wrong**: problems show up under Settings → Repairs, two of them with a one-click fix.

## Requirements

- Home Assistant 2026.9.0 or newer: this integration borrows its connection from the core Modbus integration's shared connections, which arrived in 2026.9.
- A Peblar charger reachable over **Modbus TCP**: enable the Modbus TCP server in the charger's web interface (default port 502).

## Installation

<!-- ha-marketplace:exclude-start -->
[![Open your Home Assistant instance and show this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=bwynants&repository=hass-peblar-ev&category=integration)

### Marketplace (Home Assistant 2026.11 or newer, recommended)

1. Click the badge above, or open **Settings → Marketplace → Add from link** (top right; the Marketplace needs a GitHub account connected for custom repositories).
2. Add `https://github.com/bwynants/hass-peblar-ev` with type **Integration**.
3. Install **Peblar EV (Modbus)** and restart Home Assistant.

### HACS (Home Assistant 2026.10 or older)

1. In HACS, open the overflow menu → **Custom repositories**.
2. Add `https://github.com/bwynants/hass-peblar-ev` with type **Integration**.
3. Install **Peblar EV (Modbus)** and restart Home Assistant.

### Manual installation

1. Copy the `custom_components/peblar_ev/` folder into your HA `config/custom_components/` directory (the folder name must match the integration domain):
   ```
   config/custom_components/peblar_ev/
   ```
2. Restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

After installing, go to **Settings → Devices & Services → Add Integration** and search for **Peblar EV (Modbus)**.

## Getting started

1. Add the integration and enter the charger's **host**; keep port 502, Modbus TCP and unit id 1 unless you changed them on the charger.
2. In the options, set the **maximum current**: 32 A for a 22 kW charger, 16 A for an 11 kW one.
3. Switch on **Watchdog**, so the charger stops by itself if Home Assistant goes quiet.
4. Set the **charge current limit** and switch on **Charge enable** to charge.

## Documentation

| Page | What it covers |
|---|---|
| [Configuration](docs/configuration.md) | The set-up fields, every option, reconfiguring the address |
| [Entities](docs/entities.md) | Every entity the integration creates |
| [Dashboard card](docs/dashboard-card.md) | The built-in card, its options, and what is on it |
| [Watchdog and safety](docs/watchdog-and-safety.md) | The watchdog and heartbeat, re-asserting the charger, sync-off, relay protection |
| [Connection](docs/connection.md) | The shared Modbus connection, reconnects, link health |
| [Diagnostics and repairs](docs/diagnostics-and-repairs.md) | Every repair issue and its fix, the debug log |
| [Development](docs/development.md) | Layout, the vendored device library, what lives where, the checks on GitHub |

## License

[MIT](LICENSE).
