# Watchdog and safety

## In short

- **The charger's own watchdog makes this safe.** With it armed, the charger falls back to the fallback current (0 A by default, a safe stop) if Home Assistant stops writing.
- **It is armed only while charging.** For a pause it is disarmed: a paused charger is already in its safe state, and left armed it would fall back to the fallback current, which restarts the charge when that is above 0 A.
- **Home Assistant is the boss**: the watchdog registers are forced to match the *Watchdog* switch on set-up, after every reconnect, and whenever the charger drifts.
- **Sync-off**: if the charger stops charging on its own, *Charge enable* is switched off, never on.
- **Relay protection** warns when charging is paused too often, but still pauses.

## The watchdog

The charger's watchdog is armed while the *Watchdog* switch is on **and** a current is commanded. Armed means the alive timeout and fallback current from the [options](configuration.md#options) are written to the charger; disarmed means an alive timeout of 0.

While armed, the coordinator rewrites the current limit every heartbeat interval. Each write resets the charger's timer. If the writes stop for longer than the alive timeout — Home Assistant is down, the network is cut — the charger drops to the fallback current by itself.

### A pause disarms it

When charging is paused (*Charge enable* off, or a requested current of 0 A), the watchdog is disarmed, and armed again when charging resumes:

| | What is written, in this order |
|---|---|
| Pause | 0 A, then alive timeout 0 |
| Resume | fallback current, alive timeout, then the current |

The reason is how the charger treats its fallback: it applies the fallback current even when that is higher than the limit it was last given. With a fallback above 0 A, a pause left armed would time out and the charger would start charging at the fallback current, against the pause. A paused charger has nothing to be protected from: 0 A is the safe state, and it stays there if Home Assistant goes down.

So while the car is paused, the *Watchdog* switch stays on but `sensor.peblar_watchdog_alive_timeout` reads 0. That is as intended.

A current is never written without the watchdog armed first: if arming fails, the current is not written either, and the next heartbeat tries again.

For this to work the heartbeat must be shorter than the alive timeout, preferably by half. The options form refuses anything else, and an existing entry with such settings gets a fixable [repair issue](diagnostics-and-repairs.md#repairs).

## Home Assistant is the boss

The charger's watchdog registers can change behind Home Assistant's back: a charger reboot can leave the watchdog disarmed, and the charger's web interface or another Modbus client can write them. So the registers are forced back to match the switch:

- **on set-up**, when the *Watchdog* switch restores its state;
- **after every reconnect**, once the first poll succeeds, together with the current limit;
- **when they drift while connected**: if the charger reports a different alive timeout or fallback current for 3 polls in a row, the setting is re-applied and a repair issue says that something keeps overriding it.

"Match" follows the rule above: the configured timeout while charging, 0 while paused or with the switch off.

## Current limit

The command written to the charger is the requested current while *Charge enable* is on, capped at the maximum current, and 0 A (a pause) while it is off. Changes are debounced for 2 seconds, so the restored current and *Charge enable* after a restart coalesce into one write. All writes go through one lock in the coordinator, so nothing races.

## Sync-off

If the charger stops charging by itself (its applied limit stays below 1 A for 5 seconds while *Charge enable* is on), *Charge enable* is switched off to match. It only ever follows the charger downwards: adopting its state upwards would let the charger restart a charge nobody asked for.

## Relay protection

Every pause opens the charger's relay. Pausing more often than the configured limit in 10 minutes logs a relay-wear warning and raises a repair issue, but the pause is still written: refusing would leave the charger drawing current against an explicit instruction.
