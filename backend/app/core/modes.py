"""Mode manager (模式管理).

Switching mode (spec §3.3):
  1. all manual overrides are cleared;
  2. when leaving AWAY mode, active pet backups are released;
  3. devices whose preset is "off" are turned off;
  4. devices whose preset is "on" are requested ON (highest priority first),
     each request goes through the power manager;
  5. the environment rules are evaluated for devices whose preset is "auto";
  6. in AWAY mode, faulty pet-protected devices get their backup started;
  7. the delay queue is processed.
Devices without a preset in the mode keep their current state.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from .models import Mode, Source, Status

if TYPE_CHECKING:  # pragma: no cover
    from .home import SmartHome


class ModeManager:
    def __init__(self, home: "SmartHome"):
        self.home = home

    def switch(self, mode: Mode) -> None:
        home = self.home
        old = home.mode
        home.mode = mode
        home.log.info("MODE_CHANGED", old=old.value, new=mode.value)

        for d in home.devices.values():
            d.manual_override = False
            d.rule_retry_at = None

        if mode != Mode.AWAY:
            home.release_backups()

        presets = home.modes[mode].presets
        for d_id, action in presets.items():
            d = home.devices.get(d_id)
            if d is None or action != "off":
                continue
            if d.backup_for is not None and mode == Mode.AWAY:
                continue  # an active pet backup stays on (only possible when AWAY -> AWAY)
            if d.status in (Status.ON, Status.REDUCED, Status.WAITING):
                home.power.stop(d)
                d.source = Source.MODE
                home.log.info("DEVICE_OFF", d, source=Source.MODE.value)

        ons = [home.devices[i] for i, a in presets.items() if a == "on" and i in home.devices]
        ons.sort(key=lambda d: -d.priority)
        for d in ons:
            home.power.request_on(d, Source.MODE)

        home.rules.evaluate()
        if mode == Mode.AWAY:
            for d in home.devices.values():
                if d.status == Status.FAULT:
                    home.activate_backup(d)
        home.power.after_power_freed()
