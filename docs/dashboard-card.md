# Dashboard card

## In short

- **The card comes with the integration.** There is no dashboard resource to add: edit a dashboard, **Add card**, and pick **Peblar EV**.
- **It needs no entity ids.** It finds the charger's entities by itself, so renamed entities keep working.
- **It shows** the charge state and power, the last day's charging power, the current that was asked for and the one the charger applies, and what limits it.
- **It controls** *Charge enable*, the requested current and the *Watchdog* switch.
- **After an update,** restart Home Assistant and reload the browser tab once.

## Adding and configuring it

```yaml
type: custom:peblar-ev-card
```

All options are optional and can be set in the card's visual editor:

| Option | Default | |
|---|---|---|
| `device_id` | the first charger | Which charger to show |
| `title` | the card's own name | An empty title hides it |
| `details` | `true` | `false` leaves out the fold-out part |

## What is on it

- **Header**: the charge state and the charging power. The colour follows the state: blue with a car connected, green while charging, red on a fault or without a Modbus connection.
- **Allow charging** and **Requested current**: the *Charge enable* switch and the *Charge current limit* number. The slider writes once, when it is let go.
- **Measurements**: the current, the applied limit, what limits it, and the total energy. *Limited by* turns orange when charging is allowed and something other than Home Assistant holds the current back.
- **Charging power** over the last 24 hours, when there was any.
- **Details** (folded): the *Watchdog* switch with the timeout and fallback current read back from the charger, and the Wi-Fi signal when that entity is enabled. The timeout reads 0 while charging is paused; see [Watchdog and safety](watchdog-and-safety.md).

Click a name or a measurement for its history. The card is in English and Dutch, after the language of your Home Assistant profile.
