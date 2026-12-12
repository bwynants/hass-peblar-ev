# Connection

## In short

- **The core Modbus integration owns the connection.** This integration asks it for a unit on the charger; any other integration describing the same charger shares the same socket.
- **The connection reconnects on its own.** A dropped link does not reload the entry; the watchdog and current limit are re-applied after the next successful poll.
- **A sustained outage is reported** after 5 minutes, by `binary_sensor.peblar_modbus_down`, a repair issue and one warning in the log. Shorter dropouts are in the debug log only.
- **The charger is polled every 10 seconds.**

## Who owns the connection

Since Home Assistant 2026.9 the Modbus integration hands out units over connections it shares between integrations (`async_get_unit`, see the [Modbus developer docs](https://developers.home-assistant.io/docs/modbus/introduction)); the old `get_hub` path is [deprecated](https://developers.home-assistant.io/blog/2026/09/02/modbus-get-hub-deprecation/). This integration describes the charger's link in `connection.py` and asks for a unit on it. Any other integration describing the same charger lands on the same socket, and their requests serialize behind its lock.

The connection opens on first use and reconnects on its own, so a charger that is rebooting when Home Assistant starts does not fail set-up. It closes when the last entry holding a unit on it unloads.

Two entries cannot hold the same charger over different link settings (framing): one connection cannot honour both. Set-up then fails with a configuration error rather than retrying.

RTU over TCP is described the way the Modbus integration canonicalises it: serial parameters over a `socket://host:port` device.

## When the link drops

A dropped link does **not** reload the entry: that would churn a connection other integrations may hold. Instead the coordinator notes the drop and, after the next successful poll, re-applies the watchdog and then the current limit, in that order, so a stop is guarded before any current is re-applied. See [Watchdog and safety](watchdog-and-safety.md).

## Link health

A short flap heals itself and should not raise an alarm, so an outage is reported only once no poll has succeeded for 5 minutes. Then:

- `binary_sensor.peblar_modbus_down` turns on (it stays available while every other entity goes unavailable);
- a warning is logged;
- the *charger not answering over Modbus* repair issue is raised.

All three clear on the next successful poll, which logs one more warning that the link is back.

Before the grace period ends nothing reaches the log above debug level: the update coordinator's own "Error fetching" line is suppressed, and a write that fails while the polls are failing too is logged at debug level. A write that fails while polling works is still an error.

Home Assistant's update coordinator notifies its listeners only on the first failed poll, so the sensor would never see the grace period run out on its own. The coordinator therefore arms a one-shot timer on the first failure that fires when the grace period ends, and cancels it on the next successful poll.
