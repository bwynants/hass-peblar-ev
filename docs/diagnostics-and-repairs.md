# Diagnostics and repairs

## In short

- **Repairs** (Settings → System → Repairs) lists what needs you: a charger that does not answer, watchdog settings that defeat the watchdog, a watchdog something else keeps changing, and pausing too often.
- **Two of them can be fixed** from the repair dialog; the others clear by themselves.
- **`binary_sensor.peblar_modbus_down`** mirrors the outage issue for automations.
- **The debug log** shows every Modbus read and write.

## Repairs

One issue of each kind per charger. None are kept across a restart: each describes live state and is checked again after the restart.

| Issue | Raised when | Cleared |
|---|---|---|
| Charger not answering over Modbus | No poll has succeeded for 2 minutes. See [Connection](connection.md#link-health). | On the next successful poll. |
| Watchdog switched on but not armed | The *Watchdog* switch is on but the alive timeout option is 0, which disarms it. | **Fixable**: sets the alive timeout to 60 s. |
| Heartbeat slower than the watchdog timeout | The *Watchdog* switch is on and the heartbeat is not shorter than the alive timeout, so the charger falls back between heartbeats while charging. | **Fixable**: sets the heartbeat to at most half the timeout (minimum 5 s). The options form refuses this combination, so it only arises from older options. |
| Charger's watchdog keeps being changed | For 3 polls in a row the charger reports a different alive timeout or fallback current than Home Assistant set (its web interface, another Modbus client, a rejected write). The setting is re-applied. | Once the charger matches again. |
| Charging paused too often | More pauses in 10 minutes than the relay-protection limit. | Once the 10-minute window is back within the limit. |

The two fixable issues show the new values before applying them. Applying changes the entry's options, which reloads it.

## Debug logging

```yaml
logger:
  logs:
    custom_components.peblar_ev: debug
    peblar_modbus: debug
    modbus_connection: debug
```
