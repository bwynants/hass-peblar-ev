# Entities

## In short

- **One device per charger**, named *Peblar*. The device name prefixes every entity id, so the ids below come out as listed; a device renamed to *Garage Peblar* before its entities were created gets `sensor.garage_peblar_power` and so on.
- **Controls:** the requested current, *Charge enable* and *Watchdog*. The coordinator is the source of truth; the entities are views of it.
- **Measurements:** power, current, energy, the control-pilot state, and what the charger actually applies.
- **Diagnostics:** the watchdog registers as the charger reports them, Wi-Fi signal, and *Modbus down*.

The ids match the YAML package this integration replaces.

## Controls

| Entity | Purpose |
|---|---|
| `number.peblar_charge_current_limit` | Requested current (A). The request, not the command: with *Charge enable* off the charger gets 0 A. |
| `switch.peblar_charge_enable` | On: follow the request. Off: pause at 0 A. |
| `switch.peblar_watchdog` | Arm the charger's Alive/Fallback watchdog. See [Watchdog and safety](watchdog-and-safety.md). |

All three restore their state after a restart and push it back into the coordinator, which then writes the charger.

## Measurements

| Entity | Purpose |
|---|---|
| `sensor.peblar_power` / `_current` / `_energy` | Live measurements. |
| `sensor.peblar_charge_state` | Control-pilot state (A–F), as an enum. |
| `sensor.peblar_applied_current_limit` | The current limit the charger actually applies. |
| `sensor.peblar_current_limit_source` | Which limit is binding it (diagnostic). |
| `binary_sensor.peblar_charging` / `_connected` | Derived from the pilot state. |

## Diagnostics

| Entity | Purpose |
|---|---|
| `sensor.peblar_watchdog_alive_timeout` / `_watchdog_fallback_current` | The watchdog registers as the charger reports them. The alive timeout reads 0 while charging is paused, also with *Watchdog* on: a pause disarms it. |
| `sensor.peblar_wlan_signal` | Wi-Fi signal strength. Disabled by default. |
| `binary_sensor.peblar_modbus_down` | On once no poll has succeeded for 5 minutes. Stays available during an outage. Mirrored by a repair issue; see [Diagnostics and repairs](diagnostics-and-repairs.md). |

All other entities go unavailable while the charger does not answer.
