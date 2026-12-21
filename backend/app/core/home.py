"""SmartHome: the aggregate that owns all state and coordinates the modules.

Device manager responsibilities (device commands, faults, pet backups, cycles,
schedules, configuration changes) live here; power decisions are delegated to
PowerManager, mode switching to ModeManager and environment rules to RuleEngine.
"""
from __future__ import annotations

import copy
import re
import uuid
from typing import Optional

from . import environment
from .events import EventLog
from .models import (DEVICE_TYPES, MAX_PRIORITY, MIN_PRIORITY, PRESET_ACTIONS, Device, Level,
                     Mode, ModeConfig, Room, Schedule, Source, Status)
from .modes import ModeManager
from .power import PowerManager, Result
from .rules import RuleEngine

MINUTES_PER_DAY = 1440
TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


class DomainError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _to_int(value, code: str, message: str) -> int:
    """Parse an integer input; anything else (text, 1.5, true ...) is a 400 error."""
    if isinstance(value, bool):
        raise DomainError(code, message)
    if isinstance(value, float):
        if not value.is_integer():
            raise DomainError(code, message)
        return int(value)
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        raise DomainError(code, message)


def _to_float(value, code: str, message: str) -> float:
    """Parse a numeric input; text, booleans, NaN and infinity are a 400 error."""
    if isinstance(value, bool):
        raise DomainError(code, message)
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise DomainError(code, message)
    if v != v or v in (float("inf"), float("-inf")):
        raise DomainError(code, message)
    return v


def _to_str(value, code: str, message: str) -> str:
    """Text inputs must be JSON strings (null, numbers, lists ... are a 400 error)."""
    if not isinstance(value, str):
        raise DomainError(code, message)
    return value.strip()


def _to_bool(value, code: str, message: str) -> bool:
    """Flags must be JSON booleans: the text "false" must not become True."""
    if not isinstance(value, bool):
        raise DomainError(code, message)
    return value


class SmartHome:
    def __init__(self, config: dict):
        self.log = EventLog(lambda: self.sim_time)
        self.power = PowerManager(self)
        self.rules = RuleEngine(self)
        self.mode_manager = ModeManager(self)
        self.sim_time = 0
        self.load_config(config)
        self.reset()

    # ================================================================ config
    def load_config(self, config: dict) -> None:
        cfg = copy.deepcopy(config)
        self.config_capacity = int(cfg["capacity"])
        self.start_time = int(cfg.get("start_time", 12 * 60))
        self.start_mode = Mode(cfg.get("start_mode", "home"))
        env = cfg.get("environment", {})
        self.init_outdoor_temperature = float(env.get("outdoor_temperature", 30))
        self.init_outdoor_humidity = float(env.get("outdoor_humidity", 60))
        self.rooms: dict[str, Room] = {}
        for r in cfg["rooms"]:
            room = Room(id=r["id"], name=r["name"], name_en=r.get("name_en", ""),
                        init_temperature=float(r.get("init_temperature", 28)),
                        init_humidity=float(r.get("init_humidity", 60)))
            self.rooms[room.id] = room
        self.devices: dict[str, Device] = {}
        for d in cfg["devices"]:
            dev = Device(**{k: d.get(k) for k in Device.CONFIG_FIELDS if k in d})
            self.devices[dev.id] = dev
        self.modes: dict[Mode, ModeConfig] = {}
        for m in Mode:
            mc = cfg["modes"][m.value]
            self.modes[m] = ModeConfig(mode=m, temp_on=float(mc["temp_on"]), temp_off=float(mc["temp_off"]),
                                       humid_on=float(mc["humid_on"]), humid_off=float(mc["humid_off"]),
                                       presets=dict(mc.get("presets", {})))
        self.schedules: list[Schedule] = [Schedule(**s) for s in cfg.get("schedules", [])]

    def export_config(self) -> dict:
        return {
            "capacity": self.config_capacity,
            "start_time": self.start_time,
            "start_mode": self.start_mode.value,
            "environment": {"outdoor_temperature": self.init_outdoor_temperature,
                            "outdoor_humidity": self.init_outdoor_humidity},
            "rooms": [{"id": r.id, "name": r.name, "name_en": r.name_en,
                       "init_temperature": r.init_temperature, "init_humidity": r.init_humidity}
                      for r in self.rooms.values()],
            "devices": [d.config() for d in self.devices.values()],
            "modes": {m.value: {"temp_on": c.temp_on, "temp_off": c.temp_off,
                                "humid_on": c.humid_on, "humid_off": c.humid_off,
                                "presets": dict(c.presets)} for m, c in self.modes.items()},
            "schedules": [{"id": s.id, "device_id": s.device_id, "time": s.time, "action": s.action}
                          for s in self.schedules],
        }

    # ================================================================ reset
    def reset(self) -> None:
        """Bring the runtime state back to the known initial state (spec §3.10)."""
        self.log.clear()
        self.sim_time = self.start_time
        self.capacity = self.config_capacity
        self.external_load = 0
        self.outdoor_temperature = self.init_outdoor_temperature
        self.outdoor_humidity = self.init_outdoor_humidity
        for r in self.rooms.values():
            r.temperature = r.init_temperature
            r.humidity = r.init_humidity
        for d in self.devices.values():
            d.reset_runtime()
        self.mode = self.start_mode
        self.log.info("RESET")
        self.mode_manager.switch(self.start_mode)

    # ============================================================== helpers
    def get_device(self, device_id: str) -> Device:
        d = self.devices.get(device_id)
        if d is None:
            raise DomainError("DEVICE_NOT_FOUND", f"device {device_id} not found", 404)
        return d

    def first_device(self, dtype: str, prefer_pet: bool = False) -> Optional[Device]:
        cands = [d for d in self.devices.values() if d.type == dtype]
        if prefer_pet:
            cands.sort(key=lambda d: not d.pet_protected)
        return cands[0] if cands else None

    # ============================================================= commands
    def turn_off(self, d: Device, source: Source) -> None:
        if d.status == Status.FAULT:
            return
        if d.status == Status.OFF:
            d.source = source
            return
        was_waiting = d.status == Status.WAITING
        self.power.stop(d)
        d.source = source
        self.log.info("QUEUE_CANCELLED" if was_waiting else "DEVICE_OFF", d, source=source.value)
        if not was_waiting:
            self.power.after_power_freed()

    def manual_command(self, device_id: str, action: str) -> str:
        d = self.get_device(device_id)
        if action == "on":
            result = self.power.request_on(d, Source.MANUAL)
            # only a request that took effect locks the device against the rules;
            # a rejected request leaves the device as it was (spec §3.9 #4)
            if result.started or result == Result.QUEUED:
                d.manual_override = True
            return result.value
        if action == "off":
            if d.backup_for and self.mode == Mode.AWAY:
                self.log.warning("BACKUP_LOCKED", d)
                return "rejected_backup"
            if d.status == Status.FAULT:
                return "off"  # no effect on a faulty device (spec §3.8), so no manual lock either
            d.manual_override = True
            self.turn_off(d, Source.MANUAL)
            return "off"
        raise DomainError("BAD_ACTION", "action must be on or off")

    def set_mode(self, mode: str) -> None:
        try:
            m = Mode(mode)
        except ValueError:
            raise DomainError("BAD_MODE", f"unknown mode {mode}")
        self.mode_manager.switch(m)

    # ======================================================= faults & backup
    def set_fault(self, device_id: str) -> None:
        d = self.get_device(device_id)
        if d.status == Status.FAULT:
            return
        was_running = d.running
        backing_up = self.devices.get(d.backup_for) if d.backup_for else None
        self.power.stop(d)
        d.status = Status.FAULT
        d.source = Source.SYSTEM
        self.log.critical("FAULT", d, released=was_running)
        if backing_up is not None:
            # the pet device this one was backing up is unprotected again
            self.log.critical("PET_BACKUP_FAILED", d, for_device=backing_up.name,
                              for_device_en=backing_up.name_en or backing_up.name)
        if self.mode == Mode.AWAY:
            self.activate_backup(d)
        self.power.after_power_freed()

    def repair(self, device_id: str) -> None:
        d = self.get_device(device_id)
        if d.status != Status.FAULT:
            return
        d.status = Status.OFF
        d.source = None
        d.rule_retry_at = None
        self.log.info("REPAIRED", d)
        self.release_backups_for(d.id)
        self.rules.evaluate()
        self.power.after_power_freed()

    def activate_backup(self, d: Device) -> None:
        if not (self.mode == Mode.AWAY and d.pet_protected and d.backup_device_id):
            return
        b = self.devices.get(d.backup_device_id)
        if b is None:
            return
        if b.backup_for == d.id and b.running:
            return
        names = {"for_device": d.name, "for_device_en": d.name_en or d.name}
        if b.status == Status.FAULT:
            self.log.critical("PET_BACKUP_FAILED", b, **names)
            return
        b.backup_for = d.id
        if b.running:
            # keep the original source: a device started by the user stays on
            # when the backup is released (spec §3.8: only system-started backups are turned off)
            self.log.critical("PET_BACKUP_ACTIVATED", b, **names)
            return
        result = self.power.request_on(b, Source.SYSTEM)
        if result.started:
            self.log.critical("PET_BACKUP_ACTIVATED", b, **names)
        else:
            b.backup_for = None
            if b.status == Status.WAITING:
                # do not leave an unprotected "backup" waiting in the queue
                self.power.stop(b)
            self.log.critical("PET_BACKUP_FAILED", b, **names)

    def _release(self, b: Device, src: Optional[Device]) -> None:
        """End the backup role of `b`; a backup started by the system is turned off."""
        b.backup_for = None
        if b.running and b.source == Source.SYSTEM:
            self.power.stop(b)
            self.log.info("BACKUP_RELEASED", b,
                          for_device=src.name if src else "",
                          for_device_en=(src.name_en or src.name) if src else "")

    def release_backups_for(self, src_id: str) -> None:
        src = self.devices.get(src_id)
        for b in self.devices.values():
            if b.backup_for == src_id:
                self._release(b, src)

    def release_backups(self) -> None:
        for b in self.devices.values():
            if b.backup_for is not None:
                self._release(b, self.devices.get(b.backup_for))

    # ============================================================ simulation
    def set_capacity(self, watts: int) -> None:
        if watts < 100 or watts > 100000:
            raise DomainError("BAD_CAPACITY", "capacity must be between 100 and 100000 W")
        old = self.capacity
        self.capacity = int(watts)
        self.log.info("CAPACITY_CHANGED", old=old, new=self.capacity)
        self.power.resolve_overload()
        self.power.after_power_freed()

    def set_external_load(self, watts: int) -> None:
        if watts < 0 or watts > 100000:
            raise DomainError("BAD_LOAD", "external load must be between 0 and 100000 W")
        old = self.external_load
        self.external_load = int(watts)
        self.log.info("EXTERNAL_LOAD_CHANGED", old=old, new=self.external_load)
        self.power.resolve_overload()
        self.power.after_power_freed()

    def set_environment(self, outdoor_temperature=None, outdoor_humidity=None, rooms=None) -> None:
        def check_t(v):
            if not -10 <= v <= 50:
                raise DomainError("BAD_TEMPERATURE", "temperature must be between -10 and 50")
            return float(v)

        def check_h(v):
            if not 0 <= v <= 100:
                raise DomainError("BAD_HUMIDITY", "humidity must be between 0 and 100")
            return float(v)

        rooms = rooms or {}
        for rid in rooms:
            if rid not in self.rooms:
                raise DomainError("ROOM_NOT_FOUND", f"room {rid} not found", 404)
        if outdoor_temperature is not None:
            self.outdoor_temperature = check_t(outdoor_temperature)
        if outdoor_humidity is not None:
            self.outdoor_humidity = check_h(outdoor_humidity)
        for rid, vals in rooms.items():
            r = self.rooms[rid]
            if vals.get("temperature") is not None:
                r.temperature = check_t(vals["temperature"])
            if vals.get("humidity") is not None:
                r.humidity = check_h(vals["humidity"])
        self.log.info("ENV_CHANGED", outdoor_temperature=self.outdoor_temperature,
                      outdoor_humidity=self.outdoor_humidity)
        self.rules.evaluate()
        self.power.after_power_freed()

    def set_time(self, hhmm: str) -> None:
        if not TIME_RE.match(hhmm or ""):
            raise DomainError("BAD_TIME", "time must be HH:MM")
        h, m = map(int, hhmm.split(":"))
        target = (self.sim_time // MINUTES_PER_DAY) * MINUTES_PER_DAY + h * 60 + m
        if target < self.sim_time:
            target += MINUTES_PER_DAY
        self.sim_time = target
        self.log.info("TIME_SET", time=hhmm)

    def advance(self, minutes: int) -> None:
        if not 1 <= minutes <= MINUTES_PER_DAY:
            raise DomainError("BAD_MINUTES", "minutes must be between 1 and 1440")
        for _ in range(minutes):
            self.tick()

    def tick(self) -> None:
        self.sim_time += 1
        environment.simulate_minute(self)
        for d in self.devices.values():
            if d.running and d.remaining_minutes is not None:
                d.remaining_minutes -= 1
                if d.remaining_minutes <= 0:
                    self.power.stop(d)
                    self.log.info("CYCLE_DONE", d)
        minute = self.sim_time % MINUTES_PER_DAY
        for s in list(self.schedules):
            if s.minute_of_day != minute or s.device_id not in self.devices:
                continue
            d = self.devices[s.device_id]
            self.log.info("SCHEDULE_FIRED", d, time=s.time, action=s.action)
            if s.action == "on":
                self.power.request_on(d, Source.SCHEDULE)
            elif d.backup_for is not None and self.mode == Mode.AWAY:
                self.log.decision("BACKUP_KEPT", d)  # an active pet backup is not turned off
            else:
                self.turn_off(d, Source.SCHEDULE)
        self.rules.evaluate()
        self.power.after_power_freed()

    # ------------------------------------------------------- named events
    EVENTS = ("return_home", "heat_wave", "humid_day", "power_surge", "surge_end",
              "ac_failure", "cool_down")

    def trigger_event(self, name: str) -> None:
        if name not in self.EVENTS:
            raise DomainError("BAD_EVENT", f"unknown event {name}")
        self.log.info("EVENT", event=name)
        if name == "return_home":
            self.mode_manager.switch(Mode.HOME)
            for dtype in ("rice_cooker", "microwave", "washer"):
                d = self.first_device(dtype)
                if d is not None:
                    self.manual_command(d.id, "on")
        elif name == "heat_wave":
            self.set_environment(outdoor_temperature=36,
                                 rooms={r.id: {"temperature": max(r.temperature, 33.0)}
                                        for r in self.rooms.values()})
        elif name == "humid_day":
            self.set_environment(outdoor_humidity=90,
                                 rooms={r.id: {"humidity": max(r.humidity, 80.0)}
                                        for r in self.rooms.values()})
        elif name == "cool_down":
            self.set_environment(outdoor_temperature=22, outdoor_humidity=50,
                                 rooms={r.id: {"temperature": 24.0, "humidity": 50.0}
                                        for r in self.rooms.values()})
        elif name == "power_surge":
            self.set_external_load(self.external_load + 1500)
        elif name == "surge_end":
            self.set_external_load(0)
        elif name == "ac_failure":
            d = self.first_device("ac", prefer_pet=True)
            if d is not None:
                self.set_fault(d.id)

    # ======================================================= config editing
    def _check_room_fields(self, data: dict) -> dict:
        out = {}
        if "name" in data:
            name = _to_str(data["name"], "BAD_NAME", "name is required")
            if not name:
                raise DomainError("BAD_NAME", "name is required")
            out["name"] = name
        if data.get("name_en") is not None:
            out["name_en"] = _to_str(data["name_en"], "BAD_NAME", "name_en must be text")
        elif "name_en" in data:
            out["name_en"] = ""
        for k, lo, hi in (("init_temperature", -10, 50), ("init_humidity", 0, 100)):
            if data.get(k) is not None:
                v = _to_float(data[k], "BAD_VALUE", f"{k} must be a number")
                if not lo <= v <= hi:
                    raise DomainError("BAD_VALUE", f"{k} out of range")
                out[k] = v
        return out

    def add_room(self, data: dict) -> Room:
        fields = self._check_room_fields(data)
        if "name" not in fields:
            raise DomainError("BAD_NAME", "name is required")
        room = Room(id=f"room-{uuid.uuid4().hex[:6]}", **fields)
        room.temperature, room.humidity = room.init_temperature, room.init_humidity
        self.rooms[room.id] = room
        self.log.info("CONFIG_ROOM_ADDED", room=room.name, room_en=room.name_en or room.name)
        return room

    def update_room(self, room_id: str, data: dict) -> Room:
        room = self.rooms.get(room_id)
        if room is None:
            raise DomainError("ROOM_NOT_FOUND", "room not found", 404)
        for k, v in self._check_room_fields(data).items():
            setattr(room, k, v)
        self.log.info("CONFIG_ROOM_UPDATED", room=room.name, room_en=room.name_en or room.name)
        return room

    def delete_room(self, room_id: str) -> None:
        if room_id not in self.rooms:
            raise DomainError("ROOM_NOT_FOUND", "room not found", 404)
        if any(d.room_id == room_id for d in self.devices.values()):
            raise DomainError("ROOM_NOT_EMPTY", "remove the devices of this room first", 409)
        room = self.rooms.pop(room_id)
        self.log.info("CONFIG_ROOM_DELETED", room=room.name, room_en=room.name_en or room.name)

    def _check_device_fields(self, data: dict, current: Optional[Device] = None) -> dict:
        merged = current.config() if current else {}
        for k in Device.CONFIG_FIELDS:
            if k in data and k != "id":
                merged[k] = data[k]
        merged["name"] = _to_str(merged.get("name"), "BAD_NAME", "name is required")
        if not merged["name"]:
            raise DomainError("BAD_NAME", "name is required")
        name_en = merged.get("name_en")
        merged["name_en"] = "" if name_en is None else _to_str(name_en, "BAD_NAME", "name_en must be text")
        room_id = merged.get("room_id")
        if not isinstance(room_id, str) or room_id not in self.rooms:
            raise DomainError("ROOM_NOT_FOUND", "room not found")
        if not isinstance(merged.get("type"), str) or merged["type"] not in DEVICE_TYPES:
            raise DomainError("BAD_TYPE", f"type must be one of {', '.join(DEVICE_TYPES)}")
        if merged.get("rated_power") in ("", None):
            raise DomainError("BAD_POWER", "rated_power is required")
        merged["rated_power"] = _to_int(merged["rated_power"], "BAD_POWER", "rated_power must be an integer")
        if not 1 <= merged["rated_power"] <= 20000:
            raise DomainError("BAD_POWER", "rated_power must be 1..20000 W")
        rp = merged.get("reduced_power")
        if rp in ("", None):
            merged["reduced_power"] = None
        else:
            rp = _to_int(rp, "BAD_REDUCED_POWER", "reduced_power must be an integer")
            if not 1 <= rp < merged["rated_power"]:
                raise DomainError("BAD_REDUCED_POWER", "reduced_power must be smaller than rated_power")
            merged["reduced_power"] = rp
        pr = merged.get("priority")
        merged["priority"] = 3 if pr in ("", None) else _to_int(pr, "BAD_PRIORITY", "priority must be 1..5")
        if not MIN_PRIORITY <= merged["priority"] <= MAX_PRIORITY:
            raise DomainError("BAD_PRIORITY", "priority must be 1..5")
        for k, default in (("interruptible", True), ("deferrable", False), ("pet_protected", False)):
            v = merged.get(k)
            merged[k] = default if v is None else _to_bool(v, "BAD_FLAG", f"{k} must be true or false")
        cm = merged.get("cycle_minutes")
        if cm in ("", None):
            merged["cycle_minutes"] = None
        else:
            cm = _to_int(cm, "BAD_CYCLE", "cycle_minutes must be 1..1440")
            if not 1 <= cm <= 1440:
                raise DomainError("BAD_CYCLE", "cycle_minutes must be 1..1440")
            merged["cycle_minutes"] = cm
        b = merged.get("backup_device_id") or None
        if b is not None:
            if not isinstance(b, str) or b not in self.devices or (current is not None and b == current.id):
                raise DomainError("BAD_BACKUP", "backup device must be another existing device")
        merged["backup_device_id"] = b
        merged.pop("id", None)
        return merged

    def add_device(self, data: dict) -> Device:
        fields = self._check_device_fields(data)
        dev = Device(id=f"dev-{uuid.uuid4().hex[:6]}", **fields)
        self.devices[dev.id] = dev
        self.log.info("CONFIG_DEVICE_ADDED", dev)
        return dev

    def update_device(self, device_id: str, data: dict) -> Device:
        d = self.get_device(device_id)
        fields = self._check_device_fields(data, d)
        backing_up = d.backup_for            # pet device this one is backing up, if any
        old_backup = d.backup_device_id
        if d.status != Status.OFF and d.status != Status.FAULT:
            self.power.stop(d)
            d.source = Source.SYSTEM
            self.log.info("CONFIG_DEVICE_STOPPED", d)
        for k, v in fields.items():
            setattr(d, k, v)
        self.log.info("CONFIG_DEVICE_UPDATED", d)
        if self.mode == Mode.AWAY:
            if d.status == Status.FAULT and (d.backup_device_id != old_backup or not d.pet_protected):
                self.release_backups_for(d.id)      # the old backup is no longer the backup
            if d.status == Status.FAULT:
                self.activate_backup(d)
            src = self.devices.get(backing_up) if backing_up else None
            if src is not None and src.status == Status.FAULT:
                self.activate_backup(src)           # the stopped backup takes its role again
        self.power.after_power_freed()
        return d

    def delete_device(self, device_id: str) -> None:
        d = self.get_device(device_id)
        backing_up = self.devices.get(d.backup_for) if d.backup_for else None
        self.release_backups_for(device_id)
        self.power.stop(d)
        del self.devices[device_id]
        for mc in self.modes.values():
            mc.presets.pop(device_id, None)
        self.schedules = [s for s in self.schedules if s.device_id != device_id]
        for other in self.devices.values():
            if other.backup_device_id == device_id:
                other.backup_device_id = None
        self.log.info("CONFIG_DEVICE_DELETED", d)
        if backing_up is not None and backing_up.status == Status.FAULT:
            self.log.critical("PET_BACKUP_FAILED", d, for_device=backing_up.name,
                              for_device_en=backing_up.name_en or backing_up.name)
        self.power.after_power_freed()

    def update_mode_config(self, mode: str, data: dict) -> ModeConfig:
        try:
            m = Mode(mode)
        except ValueError:
            raise DomainError("BAD_MODE", f"unknown mode {mode}")
        mc = self.modes[m]
        vals = {}
        for k in ("temp_on", "temp_off", "humid_on", "humid_off"):
            v = data.get(k)
            vals[k] = getattr(mc, k) if v is None else _to_float(v, "BAD_THRESHOLD", f"{k} must be a number")
        if vals["temp_off"] >= vals["temp_on"]:
            raise DomainError("BAD_THRESHOLD", "temp_off must be lower than temp_on")
        if vals["humid_off"] >= vals["humid_on"]:
            raise DomainError("BAD_THRESHOLD", "humid_off must be lower than humid_on")
        presets = mc.presets
        if "presets" in data:
            raw = data["presets"] or {}
            if not isinstance(raw, dict):
                raise DomainError("BAD_PRESET", "presets must be an object of device id -> on/off/auto")
            presets = {}
            for d_id, action in raw.items():
                if action in (None, "", "keep"):
                    continue
                if d_id not in self.devices:
                    raise DomainError("DEVICE_NOT_FOUND", f"device {d_id} not found")
                if action not in PRESET_ACTIONS:
                    raise DomainError("BAD_PRESET", "preset must be on, off or auto")
                presets[d_id] = action
        for k, v in vals.items():
            setattr(mc, k, v)
        mc.presets = presets
        self.log.info("CONFIG_MODE_UPDATED", mode=m.value)
        if m == self.mode:
            self.rules.evaluate()
            self.power.after_power_freed()
        return mc

    def add_schedule(self, data: dict) -> Schedule:
        if not isinstance(data.get("device_id"), str) or data["device_id"] not in self.devices:
            raise DomainError("DEVICE_NOT_FOUND", "device not found")
        if not isinstance(data.get("time"), str) or not TIME_RE.match(data["time"]):
            raise DomainError("BAD_TIME", "time must be HH:MM")
        if data.get("action") not in ("on", "off"):
            raise DomainError("BAD_ACTION", "action must be on or off")
        s = Schedule(id=f"sch-{uuid.uuid4().hex[:6]}", device_id=data["device_id"],
                     time=data["time"], action=data["action"])
        self.schedules.append(s)
        self.schedules.sort(key=lambda x: x.minute_of_day)
        return s

    def delete_schedule(self, schedule_id: str) -> None:
        before = len(self.schedules)
        self.schedules = [s for s in self.schedules if s.id != schedule_id]
        if len(self.schedules) == before:
            raise DomainError("SCHEDULE_NOT_FOUND", "schedule not found", 404)

    def set_config_capacity(self, watts: int) -> None:
        if watts < 100 or watts > 100000:
            raise DomainError("BAD_CAPACITY", "capacity must be between 100 and 100000 W")
        self.config_capacity = int(watts)
        self.set_capacity(watts)

    # ============================================================= snapshot
    def snapshot(self, log_limit: int = 200) -> dict:
        usage = self.power.usage()
        queue = self.power.waiting_queue()
        return {
            "sim_time": self.sim_time,
            "mode": self.mode.value,
            "capacity": self.capacity,
            "config_capacity": self.config_capacity,
            "external_load": self.external_load,
            "usage": usage,
            "device_usage": usage - self.external_load,
            "overloaded": usage > self.capacity,
            "outdoor": {"temperature": round(self.outdoor_temperature, 2),
                        "humidity": round(self.outdoor_humidity, 2)},
            "rooms": [{"id": r.id, "name": r.name, "name_en": r.name_en,
                       "temperature": round(r.temperature, 2), "humidity": round(r.humidity, 2),
                       "init_temperature": r.init_temperature, "init_humidity": r.init_humidity}
                      for r in self.rooms.values()],
            "devices": [{**d.config(),
                         "status": d.status.value,
                         "source": d.source.value if d.source else None,
                         "power": d.power,
                         "manual_override": d.manual_override,
                         "remaining_minutes": d.remaining_minutes,
                         "backup_for": d.backup_for,
                         "protected": d.protected,
                         "queued_at": d.queued_at}
                        for d in self.devices.values()],
            "queue": [{"device_id": d.id, "queued_at": d.queued_at, "priority": d.priority,
                       "rated_power": d.rated_power} for d in queue],
            "modes": {m.value: {"temp_on": c.temp_on, "temp_off": c.temp_off,
                                "humid_on": c.humid_on, "humid_off": c.humid_off,
                                "presets": dict(c.presets)} for m, c in self.modes.items()},
            "schedules": [{"id": s.id, "device_id": s.device_id, "time": s.time, "action": s.action}
                          for s in self.schedules],
            "logs": self.log.recent(log_limit),
            "latest_critical": self.log.latest(Level.CRITICAL),
            "events": list(self.EVENTS),
        }
