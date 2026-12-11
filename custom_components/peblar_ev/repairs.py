"""Fix flows for the repair issues that a change of options can resolve.

The other issues (Modbus down, watchdog overridden, relay protection) describe
live state and clear themselves; these two describe options that defeat the
watchdog, so the fix is to change the options. Saving them reloads the entry,
which re-evaluates the issues.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.repairs import RepairsFlow
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult

from .const import (
    CONF_ALIVE_TIMEOUT,
    CONF_HEARTBEAT,
    DEFAULT_ALIVE_TIMEOUT,
    DEFAULT_HEARTBEAT,
    ISSUE_HEARTBEAT_TOO_SLOW,
    ISSUE_WATCHDOG_NO_TIMEOUT,
)

# The options flow's lower bound on the heartbeat.
_MIN_HEARTBEAT = 5


def _fixed_options(kind: str, options: dict[str, Any]) -> dict[str, Any]:
    """The options with the problem resolved, keeping everything else."""
    heartbeat = int(options.get(CONF_HEARTBEAT, DEFAULT_HEARTBEAT))
    timeout = int(options.get(CONF_ALIVE_TIMEOUT, DEFAULT_ALIVE_TIMEOUT))
    if kind == ISSUE_WATCHDOG_NO_TIMEOUT:
        timeout = DEFAULT_ALIVE_TIMEOUT
    # Feed the watchdog at least twice per timeout, so one late or lost write
    # does not let it expire.
    if heartbeat * 2 > timeout:
        heartbeat = max(_MIN_HEARTBEAT, timeout // 2)
    if heartbeat * 2 > timeout:
        timeout = heartbeat * 2
    return {**options, CONF_HEARTBEAT: heartbeat, CONF_ALIVE_TIMEOUT: timeout}


class WatchdogOptionsFixFlow(RepairsFlow):
    """Show the corrected heartbeat and timeout, and apply them on confirm."""

    def __init__(self, kind: str, entry_id: str) -> None:
        """Remember which issue and entry this flow fixes."""
        self._kind = kind
        self._entry_id = entry_id

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Start at the confirmation step."""
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Apply the corrected options."""
        entry = self.hass.config_entries.async_get_entry(self._entry_id)
        if entry is None:
            return self.async_abort(reason="entry_removed")
        fixed = _fixed_options(self._kind, dict(entry.options))
        if user_input is not None:
            # The entry's update listener reloads it with the new options.
            self.hass.config_entries.async_update_entry(entry, options=fixed)
            return self.async_create_entry(data={})
        return self.async_show_form(
            step_id="confirm",
            data_schema=vol.Schema({}),
            description_placeholders={
                "name": entry.title,
                "heartbeat": str(fixed[CONF_HEARTBEAT]),
                "timeout": str(fixed[CONF_ALIVE_TIMEOUT]),
            },
        )


async def async_create_fix_flow(
    hass: HomeAssistant, issue_id: str, data: dict[str, Any] | None
) -> RepairsFlow:
    """Create the fix flow for a fixable issue."""
    entry_id = str((data or {}).get("entry_id", ""))
    kind = (
        ISSUE_WATCHDOG_NO_TIMEOUT
        if issue_id.startswith(ISSUE_WATCHDOG_NO_TIMEOUT)
        else ISSUE_HEARTBEAT_TOO_SLOW
    )
    return WatchdogOptionsFixFlow(kind, entry_id)
