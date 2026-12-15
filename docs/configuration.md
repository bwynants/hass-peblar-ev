# Configuration

## In short

- **Set-up asks only for the charger's address**: host, port, framing and unit id. The charger is probed before the entry is created, so a wrong address is reported in the form.
- **The options hold the tunables**: maximum current, the watchdog's heartbeat, alive timeout and fallback current, and the relay-protection limit.
- **Reconfigure** moves the charger to a new address without losing its entities.
- **Saving the options reloads the entry.**

## Set-up

**Settings → Devices & services → Add Integration → Peblar EV (Modbus)**:

| Field | Default | Meaning |
|---|---|---|
| Host | — | The charger's IP address or hostname. |
| Port | 502 | The charger's Modbus TCP port. |
| Framing | Modbus TCP | Modbus TCP for a direct connection; RTU over TCP behind a serial gateway. |
| Unit ID | 1 | The charger's Modbus unit (slave) id. |

The Modbus TCP server must be enabled in the charger's web interface first.

If the form says the device *is already in use by another integration with different link settings*, another integration holds the same charger with a different framing. One connection cannot serve both: use the same settings in both places. See [Connection](connection.md).

## Options

**Settings → Devices & services → Peblar EV (Modbus) → Configure**:

| Option | Default | Meaning |
|---|---|---|
| Maximum current | 32 A | 32 A for a 22 kW charger, 16 A for an 11 kW one. Requests above it are capped. |
| Heartbeat interval | 30 s | How often the watchdog is fed while charging. Must be shorter than the alive timeout. |
| Watchdog alive timeout | 60 s | How long the charger waits for Home Assistant before falling back. 0 disarms the watchdog. |
| Watchdog fallback current | 0 A | What the charger falls back to when the watchdog expires while charging. 0 is a safe stop. A value above 0 keeps the car charging slowly when Home Assistant goes quiet; it never restarts a paused charge. |
| Max pauses per 10 min | 3 | Relay-protection limit. Above it a warning is logged and a repair issue raised; the pause still happens. |

The form refuses a heartbeat that is not shorter than the alive timeout. Older entries that have such a combination get a fixable repair issue instead; see [Diagnostics and repairs](diagnostics-and-repairs.md). How these settings work together is described in [Watchdog and safety](watchdog-and-safety.md).

## Reconfigure

**Settings → Devices & services → Peblar EV (Modbus) → ⋮ → Reconfigure** takes the same fields as set-up, probes the new address and reloads the entry.
