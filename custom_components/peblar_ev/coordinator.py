"""Coordinator and policy engine for the Peblar EV (Modbus) integration.

The device library stays pure; ALL charging policy lives here, and this is the
single place that issues writes, so nothing races:

  * effective current-limit write (requested folded with charge-enable), with a
    debounce and the relay-protection pause guard
  * watchdog arm/disarm (AliveTimeout / FallbackCurrent): armed only while
    the switch is on AND a current is commanded, disarmed for a pause
  * heartbeat feeding the watchdog while charging
  * Home-Assistant-is-boss assert of the watchdog on setup and reconnect
    (re-asserted in place: the Modbus connection is shared, so a drop never
    reloads the entry)
  * sync-off: drop charge-enable if the charger stops externally
  * link health, for the connectivity sensor
  * repair issues for whatever needs the user: a sustained outage, a
    watchdog the charger will not keep, options that defeat the watchdog,
    and the relay-protection guard tripping
"""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from datetime import datetime

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    CONF_ALIVE_TIMEOUT,
    CONF_FALLBACK_CURRENT,
    CONF_HEARTBEAT,
    CONF_HOST,
    CONF_MAX_CURRENT,
    CONF_PAUSE_LIMIT,
    DEFAULT_ALIVE_TIMEOUT,
    DEFAULT_FALLBACK_CURRENT,
    DEFAULT_HEARTBEAT,
    DEFAULT_MAX_CURRENT,
    DEFAULT_MIN_CURRENT,
    DEFAULT_PAUSE_LIMIT,
    DOMAIN,
    ISSUE_HEARTBEAT_TOO_SLOW,
    ISSUE_MODBUS_DOWN,
    ISSUE_RELAY_PROTECTION,
    ISSUE_WATCHDOG_MISMATCH,
    ISSUE_WATCHDOG_NO_TIMEOUT,
    LINK_DOWN_GRACE,
    PAUSE_WINDOW,
    SYNC_OFF_DEBOUNCE,
    UPDATE_INTERVAL,
    WATCHDOG_MISMATCH_POLLS,
    WRITE_DEBOUNCE_SECONDS,
)
from .peblar_modbus import PeblarData, PeblarModbusDevice, PeblarModbusError

_LOGGER = logging.getLogger(__name__)


class PeblarCoordinator(DataUpdateCoordinator[PeblarData]):
    """Poll the charger and own all write policy."""

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, device: PeblarModbusDevice
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
            config_entry=entry,
        )
        self.device = device
        self._options = {**entry.data, **entry.options}

        # Policy state. This is the source of truth; entities are views of it
        # and push their restored values back into it.
        self.requested_current: float = DEFAULT_MIN_CURRENT
        self.charge_enable: bool = False
        self.watchdog: bool = False

        # Write serialization, debounce and the pause guard.
        self._write_lock = asyncio.Lock()
        self._debounce_cancel = None
        self._pause_times: deque[datetime] = deque()
        self._actual_zero_since: datetime | None = None
        self._heartbeat_cancel = None
        self._last_success: datetime | None = None
        # Set when the link drops; the next successful poll re-asserts policy.
        self._reassert_pending = False
        # One-shot timer that wakes the listeners once LINK_DOWN_GRACE has
        # passed during an outage. Needed because DataUpdateCoordinator only
        # notifies listeners on the FIRST failed poll (a failure following a
        # failure is swallowed), so without it the connectivity sensor
        # evaluates `link_down` 10 s into the outage, sees "not yet", and is
        # never asked again until the link is back - at which point there is
        # nothing to report. That is exactly how a 13-hour outage on
        # 2026-10-29 went unannounced.
        self._link_down_cancel = None
        # Repair issues currently raised by this entry, by translation key.
        self._issues: set[str] = set()
        # Set once the platforms have restored the policy flags; before that
        # the charger legitimately disagrees with our defaults.
        self._policy_ready = False
        # Consecutive polls on which the charger's watchdog disagreed with ours.
        self._watchdog_mismatch_polls = 0
        # Whether the charger's watchdog was last written armed (True) or
        # disarmed (False); None while unknown (nothing written yet, or the
        # last write failed), which makes the next current write set it.
        self._watchdog_applied: bool | None = None

    # -- tunables -----------------------------------------------------------
    @property
    def max_current(self) -> float:
        """The charger's maximum current in Amperes."""
        return float(self._options.get(CONF_MAX_CURRENT, DEFAULT_MAX_CURRENT))

    @property
    def heartbeat_seconds(self) -> int:
        """How often to feed the charger's watchdog."""
        return int(self._options.get(CONF_HEARTBEAT, DEFAULT_HEARTBEAT))

    @property
    def alive_timeout_seconds(self) -> int:
        """The watchdog timeout to arm the charger with."""
        return int(self._options.get(CONF_ALIVE_TIMEOUT, DEFAULT_ALIVE_TIMEOUT))

    @property
    def fallback_current_a(self) -> float:
        """The current the charger falls back to when the watchdog expires."""
        return float(
            self._options.get(CONF_FALLBACK_CURRENT, DEFAULT_FALLBACK_CURRENT)
        )

    @property
    def pause_limit(self) -> int:
        """How many pauses per 10 minutes the relay-protection guard allows."""
        return int(self._options.get(CONF_PAUSE_LIMIT, DEFAULT_PAUSE_LIMIT))

    # -- link health ---------------------------------------------------------
    @property
    def link_down(self) -> bool:
        """Whether the Modbus link has been down long enough to report it.

        A brief flap self-heals and should not raise an alarm, so this only
        turns true once polling has been failing for the whole grace period.
        """
        if self.last_update_success:
            return False
        if self._last_success is None:
            return True
        return dt_util.utcnow() - self._last_success >= LINK_DOWN_GRACE

    # -- polling ------------------------------------------------------------
    async def _async_refresh(self, log_failures: bool = True, *args, **kwargs) -> None:
        """Refresh without DataUpdateCoordinator's own failure log.

        The base class logs "Error fetching ... data" at the FIRST failed
        poll, so every short flap landed in the log. The outage is logged by
        `_link_down_tick` instead, once it has lasted LINK_DOWN_GRACE, and
        `_async_update_data` logs the recovery. Unexpected exceptions are
        still logged by the base class.
        """
        await super()._async_refresh(False, *args, **kwargs)

    async def _async_update_data(self) -> PeblarData:
        """Read the charger."""
        try:
            data = await self.device.async_update()
        except PeblarModbusError as err:
            _LOGGER.debug("Peblar: poll failed: %s", err)
            self._arm_link_down_timer()
            raise UpdateFailed(str(err)) from err
        if ISSUE_MODBUS_DOWN in self._issues and self._last_success is not None:
            _LOGGER.warning(
                "Peblar: Modbus link back after %d min",
                (dt_util.utcnow() - self._last_success).total_seconds() // 60,
            )
        self._last_success = dt_util.utcnow()
        self._cancel_link_down_timer()
        self._set_issue(ISSUE_MODBUS_DOWN, False)
        if self._reassert_pending:
            self._reassert_pending = False
            # Not eager: let the coordinator publish this poll first, so
            # the re-assert runs against the fresh snapshot.
            self.hass.async_create_task(
                self.async_reassert_policy(), eager_start=False
            )
        self._check_sync_off(data)
        self._check_watchdog(data)
        self._check_relay_protection()
        return data

    def _arm_link_down_timer(self) -> None:
        """Make sure the listeners are woken once the grace period has passed.

        Armed on every failed poll, but only the first one schedules anything;
        the timer fires at the moment `link_down` turns true (plus a second of
        slack so the clock comparison cannot land a hair early).
        """
        if self._link_down_cancel is not None:
            return
        remaining = 0.0
        if self._last_success is not None:
            elapsed = dt_util.utcnow() - self._last_success
            remaining = max((LINK_DOWN_GRACE - elapsed).total_seconds(), 0.0)
        self._link_down_cancel = async_call_later(
            self.hass, remaining + 1.0, self._link_down_tick
        )

    @callback
    def _cancel_link_down_timer(self) -> None:
        if self._link_down_cancel is not None:
            self._link_down_cancel()
            self._link_down_cancel = None

    @callback
    def _link_down_tick(self, _now) -> None:
        self._link_down_cancel = None
        if self.last_update_success:
            return
        _LOGGER.warning(
            "Peblar: no Modbus reply from the charger for %s - reporting the link down",
            LINK_DOWN_GRACE,
        )
        self._set_issue(ISSUE_MODBUS_DOWN, True, severity=ir.IssueSeverity.ERROR)
        # Re-evaluates PeblarLinkProblem.is_on -> on.
        self.async_update_listeners()

    # -- repair issues -----------------------------------------------------
    def _issue_id(self, key: str) -> str:
        return f"{key}_{self.config_entry.entry_id}"

    @callback
    def _set_issue(
        self,
        key: str,
        active: bool,
        *,
        severity: ir.IssueSeverity = ir.IssueSeverity.WARNING,
        fixable: bool = False,
        **placeholders: str,
    ) -> None:
        """Raise or withdraw one of this entry's repair issues.

        Not persistent: every issue describes live state that is re-evaluated
        after a restart, so a restart starts clean.
        """
        if not active:
            if key in self._issues:
                self._issues.discard(key)
                ir.async_delete_issue(self.hass, DOMAIN, self._issue_id(key))
            return
        if key in self._issues:
            return
        self._issues.add(key)
        entry = self.config_entry
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._issue_id(key),
            is_fixable=fixable,
            is_persistent=False,
            severity=severity,
            translation_key=key,
            translation_placeholders={
                "name": entry.title,
                "host": str(entry.data.get(CONF_HOST, "?")),
                "grace": str(int(LINK_DOWN_GRACE.total_seconds() // 60)),
                **placeholders,
            },
            data={"entry_id": entry.entry_id},
        )

    @callback
    def clear_issues(self) -> None:
        """Withdraw every issue this entry raised (on unload)."""
        for key in list(self._issues):
            self._set_issue(key, False)

    @callback
    def _check_options(self) -> None:
        """Flag tunables that quietly defeat the watchdog.

        Only relevant while the watchdog switch is on: with it off, neither
        the heartbeat nor the timeout is used.
        """
        armed = self.watchdog
        timeout = self.alive_timeout_seconds
        self._set_issue(
            ISSUE_WATCHDOG_NO_TIMEOUT,
            armed and timeout <= 0,
            fixable=True,
        )
        self._set_issue(
            ISSUE_HEARTBEAT_TOO_SLOW,
            armed and 0 < timeout <= self.heartbeat_seconds,
            fixable=True,
            heartbeat=str(self.heartbeat_seconds),
            timeout=str(timeout),
        )

    def _check_watchdog(self, data: PeblarData) -> None:
        """Notice the charger's watchdog drifting away from ours.

        Something other than Home Assistant (the charger's web interface,
        another Modbus client, a rejected write) has changed it. Home
        Assistant is boss, so the policy is re-applied, and an issue says
        that something keeps overriding it.
        """
        if not self._policy_ready or data.alive_timeout is None:
            return
        expected = self.alive_timeout_seconds if self._watchdog_wanted() else 0
        matches = data.alive_timeout == expected
        if matches and expected and data.fallback_current is not None:
            matches = abs(data.fallback_current - self.fallback_current_a) < 0.5
        if matches:
            self._watchdog_mismatch_polls = 0
            self._set_issue(ISSUE_WATCHDOG_MISMATCH, False)
            return
        self._watchdog_mismatch_polls += 1
        if self._watchdog_mismatch_polls < WATCHDOG_MISMATCH_POLLS:
            return
        self._watchdog_mismatch_polls = 0
        if ISSUE_WATCHDOG_MISMATCH not in self._issues:
            _LOGGER.warning(
                "Peblar: the charger's watchdog (timeout %s s, fallback %s A) "
                "does not match Home Assistant's - re-applying it",
                data.alive_timeout,
                data.fallback_current,
            )
        self._set_issue(
            ISSUE_WATCHDOG_MISMATCH,
            True,
            severity=ir.IssueSeverity.ERROR,
            actual=str(data.alive_timeout),
            expected=str(expected),
        )
        self.hass.async_create_task(self.async_apply_watchdog(), eager_start=False)

    @callback
    def _check_relay_protection(self) -> None:
        """Withdraw the relay-protection issue once the window has cooled."""
        if ISSUE_RELAY_PROTECTION in self._issues:
            self._prune_pauses()
            if len(self._pause_times) <= self.pause_limit:
                self._set_issue(ISSUE_RELAY_PROTECTION, False)

    # -- reconnect ----------------------------------------------------------
    @callback
    def mark_connection_lost(self) -> None:
        """Note that the link dropped, so policy is re-asserted once it is back.

        The connection belongs to the Modbus integration, is shared with any
        other entry on the same device and reconnects on its own, so a drop
        must not reload this entry. What a drop invalidates is the policy
        asserted on the charger - a reboot can leave the watchdog disarmed
        behind our back - and that is put back after the next successful poll.
        """
        self._reassert_pending = True

    async def async_reassert_policy(self) -> None:
        """Force the charger back in line with Home Assistant after a reconnect.

        Watchdog first, so a stop is guarded before any current is re-applied.
        """
        _LOGGER.info(
            "Peblar: the link is back - re-asserting the watchdog and current limit"
        )
        await self.async_apply_watchdog()
        await self.async_write_effective()

    # -- effective current limit -------------------------------------------
    def _effective_current(self) -> float:
        """The current to command: the request when enabled, else 0 (pause)."""
        if self.charge_enable and self.requested_current > 0:
            return min(self.requested_current, self.max_current)
        return 0.0

    @callback
    def schedule_effective_write(self) -> None:
        """Debounce writes triggered by requested/charge-enable changes."""
        if self._debounce_cancel is not None:
            self._debounce_cancel()

        async def _fire(_now) -> None:
            self._debounce_cancel = None
            await self.async_write_effective()

        self._debounce_cancel = async_call_later(
            self.hass, WRITE_DEBOUNCE_SECONDS, _fire
        )

    async def async_write_effective(self) -> None:
        """Write the effective current limit to the charger."""
        amps = self._effective_current()
        if amps == 0 and not self._allow_pause():
            # Warn but still write: refusing to pause would leave the charger
            # drawing current against the user's explicit instruction, which is
            # worse than the relay wear this guard is watching for.
            _LOGGER.warning(
                "Peblar: more than %s pauses in 10 min - relay protection; "
                "writing anyway",
                self.pause_limit,
            )
            self._set_issue(
                ISSUE_RELAY_PROTECTION, True, limit=str(self.pause_limit)
            )
        armed = self._watchdog_wanted()
        async with self._write_lock:
            try:
                # The watchdog follows the current: armed before a current
                # goes out, so a charge is never unguarded; disarmed after
                # the 0 A of a pause, so the pause cannot time out to a
                # fallback current that is above 0.
                if armed and self._watchdog_applied is not True:
                    await self._write_watchdog(True)
                await self.device.async_set_charge_current(amps)
                if not armed and self._watchdog_applied is not False:
                    await self._write_watchdog(False)
            except PeblarModbusError as err:
                self._log_write_failure("writing the current limit", err)

    def _allow_pause(self) -> bool:
        """Track pause (0 A) writes in a rolling 10-minute window."""
        self._prune_pauses()
        self._pause_times.append(dt_util.utcnow())
        return len(self._pause_times) <= self.pause_limit

    def _prune_pauses(self) -> None:
        now = dt_util.utcnow()
        while self._pause_times and now - self._pause_times[0] > PAUSE_WINDOW:
            self._pause_times.popleft()

    # -- watchdog -----------------------------------------------------------
    def _watchdog_wanted(self) -> bool:
        """Whether the charger's watchdog should be armed right now.

        Only while the switch is on AND a current is commanded. A paused
        charger is already in its safe state and has nothing to fall back
        from; left armed, the pause would time out to the fallback current,
        which the charger applies even when it is higher than the 0 A it
        was told (so a fallback above 0 would restart the charge).
        """
        return self.watchdog and self._effective_current() > 0

    async def _write_watchdog(self, armed: bool) -> None:
        """Write the watchdog registers. The caller holds the write lock."""
        # Unknown until every register is written: a failure half-way leaves
        # the next current write to try again.
        self._watchdog_applied = None
        if armed:
            # The fallback first, so the timer never runs against a stale one.
            await self.device.async_set_fallback_current(self.fallback_current_a)
            await self.device.async_set_alive_timeout(self.alive_timeout_seconds)
        else:
            await self.device.async_set_alive_timeout(0)
        self._watchdog_applied = armed

    async def async_apply_watchdog(self) -> None:
        """Force the charger's watchdog registers to what they should be.

        Unlike the current write, which only writes them on a change, this
        always writes: it is what puts back a watchdog the charger lost.
        """
        self._check_options()
        async with self._write_lock:
            try:
                await self._write_watchdog(self._watchdog_wanted())
            except PeblarModbusError as err:
                self._log_write_failure("applying the watchdog", err)

    def _log_write_failure(self, what: str, err: PeblarModbusError) -> None:
        """Log a failed write as an error only while polling succeeds.

        While the polls fail too, the write failed because the link is down:
        that is reported once by the link-down warning, not every few seconds
        by each write (EMS writes the current every cycle).
        """
        if self.last_update_success:
            _LOGGER.error("Peblar: %s failed: %s", what, err)
        else:
            _LOGGER.debug("Peblar: %s failed (link down): %s", what, err)

    # -- heartbeat ----------------------------------------------------------
    def start_heartbeat(self) -> None:
        """Start feeding the charger's watchdog.

        Called once the platforms have restored the policy flags, so from here
        on a charger that disagrees with them is worth reporting.
        """
        self._policy_ready = True
        self._check_options()
        self._schedule_heartbeat()

    def _schedule_heartbeat(self) -> None:
        self._heartbeat_cancel = async_call_later(
            self.hass, self.heartbeat_seconds, self._heartbeat_tick
        )

    async def _heartbeat_tick(self, _now) -> None:
        # Only while the watchdog is armed, which is while a current is
        # commanded: for a pause it is disarmed and needs no feeding.
        if self._watchdog_wanted():
            await self.async_write_effective()
        self._schedule_heartbeat()

    def stop_heartbeat(self) -> None:
        """Stop the heartbeat and cancel any pending debounced write."""
        if self._heartbeat_cancel is not None:
            self._heartbeat_cancel()
            self._heartbeat_cancel = None
        if self._debounce_cancel is not None:
            self._debounce_cancel()
            self._debounce_cancel = None
        self._cancel_link_down_timer()
        self._policy_ready = False

    # -- sync-off -----------------------------------------------------------
    def _check_sync_off(self, data: PeblarData) -> None:
        """Drop charge-enable if the charger stopped on its own.

        Only ever turns charging off, never on: adopting the charger's state
        upwards would let it restart a charge the user did not ask for.
        """
        actual = data.current_limit_actual
        if actual is None or actual >= 1 or not self.charge_enable:
            self._actual_zero_since = None
            return
        now = dt_util.utcnow()
        if self._actual_zero_since is None:
            self._actual_zero_since = now
        elif now - self._actual_zero_since >= SYNC_OFF_DEBOUNCE:
            self._actual_zero_since = None
            _LOGGER.info("Peblar: the charger stopped externally - disabling charge")
            self.hass.async_create_task(self.async_set_charge_enable(False))

    # -- setters used by entities ------------------------------------------
    async def async_set_requested_current(self, amps: float) -> None:
        """Set the requested charge current."""
        self.requested_current = amps
        self.async_update_listeners()
        self.schedule_effective_write()

    async def async_set_charge_enable(self, enabled: bool) -> None:
        """Enable or pause charging."""
        self.charge_enable = enabled
        self.async_update_listeners()
        self.schedule_effective_write()

    async def async_set_watchdog(self, enabled: bool) -> None:
        """Arm or disarm the charger's watchdog."""
        self.watchdog = enabled
        self.async_update_listeners()
        await self.async_apply_watchdog()
