"""Environment rule engine (環境規則引擎).

Rules with hysteresis (spec §3.5):
  * AC (type "ac")            : ON when room temperature > temp_on,  OFF when < temp_off
  * Dehumidifier ("dehumidifier"): ON when room humidity  > humid_on, OFF when < humid_off

A rule only controls a device whose preset in the current mode is "auto".
A manual operation blocks the rule until the next mode switch, except that the
rule still turns ON a pet protected device in AWAY mode (pet protection >
manual operation).  The rule never turns OFF a manually locked device.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from .models import Mode, Source, Status
from .power import Result

if TYPE_CHECKING:  # pragma: no cover
    from .home import SmartHome

RULE_RETRY_MINUTES = 5

RULE_TYPES = {
    "ac": ("temperature", "temp_on", "temp_off"),
    "dehumidifier": ("humidity", "humid_on", "humid_off"),
}


class RuleEngine:
    def __init__(self, home: "SmartHome"):
        self.home = home

    def evaluate(self) -> None:
        home = self.home
        cfg = home.modes[home.mode]
        for d in list(home.devices.values()):
            spec = RULE_TYPES.get(d.type)
            if spec is None or cfg.presets.get(d.id) != "auto":
                continue
            if d.status == Status.FAULT:
                continue
            pet_override = d.pet_protected and home.mode == Mode.AWAY
            if d.manual_override and not pet_override:
                continue
            room = home.rooms.get(d.room_id)
            if room is None:
                continue
            attr, on_key, off_key = spec
            value = round(getattr(room, attr), 2)
            on_t, off_t = getattr(cfg, on_key), getattr(cfg, off_key)

            if value > on_t and d.status == Status.OFF:
                if d.rule_retry_at is not None and home.sim_time < d.rule_retry_at:
                    continue
                if d.manual_override:
                    home.log.decision("PET_OVERRIDES_MANUAL", d)
                home.log.info("RULE_ON", d, metric=attr, value=value, threshold=on_t)
                result = home.power.request_on(d, Source.RULE)
                if result in (Result.REJECTED_CAPACITY, Result.REJECTED_FAULT):
                    d.rule_retry_at = home.sim_time + RULE_RETRY_MINUTES
            elif value < off_t and d.status in (Status.ON, Status.REDUCED, Status.WAITING):
                # the pet exception only lets the rule turn a device ON (spec §3.6);
                # a manual lock still blocks the rule from turning it off
                if d.manual_override:
                    continue
                # an active pet backup is kept running in AWAY mode (spec §3.8)
                if d.backup_for is not None and home.mode == Mode.AWAY:
                    continue
                home.log.info("RULE_OFF", d, metric=attr, value=value, threshold=off_t)
                home.turn_off(d, Source.RULE)
