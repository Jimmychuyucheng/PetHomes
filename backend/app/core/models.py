"""Domain entities of the Pet-Friendly Smart Home.

The entities are plain dataclasses so the behaviour modules (power manager,
mode manager, rule engine ...) can be unit-tested without a web server or a
database.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class Status(str, Enum):
    """Operating state of a device (see spec §3.1)."""

    OFF = "off"            # 關閉
    ON = "on"              # 運轉中（額定功率）
    REDUCED = "reduced"    # 降載運轉
    WAITING = "waiting"    # 等待中（在延遲佇列）
    FAULT = "fault"        # 故障


class Source(str, Enum):
    """Who asked for the current state of a device."""

    MANUAL = "manual"      # 使用者手動
    MODE = "mode"          # 模式預設
    RULE = "rule"          # 環境規則
    SCHEDULE = "schedule"  # 排程
    SYSTEM = "system"      # 系統（備援、佇列啟動）


class Mode(str, Enum):
    AWAY = "away"    # 離家
    HOME = "home"    # 返家
    SLEEP = "sleep"  # 睡眠


class Level(str, Enum):
    INFO = "info"
    DECISION = "decision"
    WARNING = "warning"
    CRITICAL = "critical"


DEVICE_TYPES = (
    "ac", "dehumidifier", "fan", "light", "washer",
    "rice_cooker", "microwave", "feeder", "other",
)
PRESET_ACTIONS = ("on", "off", "auto")
MIN_PRIORITY, MAX_PRIORITY = 1, 5


@dataclass
class Room:
    id: str
    name: str
    name_en: str = ""
    # initial environment (restored on reset)
    init_temperature: float = 28.0
    init_humidity: float = 60.0
    # runtime environment
    temperature: float = 28.0
    humidity: float = 60.0


@dataclass
class Device:
    # ---- configuration ----
    id: str
    name: str
    room_id: str
    type: str
    rated_power: int
    name_en: str = ""
    reduced_power: Optional[int] = None    # None => cannot be reduced
    interruptible: bool = True             # may be shut down by the system
    deferrable: bool = False               # may wait in the delay queue
    priority: int = 3                      # 1 (lowest) .. 5 (highest)
    pet_protected: bool = False
    cycle_minutes: Optional[int] = None    # finishes by itself after N minutes
    backup_device_id: Optional[str] = None  # started when this device faults (away mode)

    # ---- runtime state ----
    status: Status = Status.OFF
    source: Optional[Source] = None
    manual_override: bool = False
    remaining_minutes: Optional[int] = None
    backup_for: Optional[str] = None       # set while acting as a pet backup
    queued_at: Optional[int] = None
    rule_retry_at: Optional[int] = None

    CONFIG_FIELDS = (
        "id", "name", "name_en", "room_id", "type", "rated_power", "reduced_power",
        "interruptible", "deferrable", "priority", "pet_protected", "cycle_minutes",
        "backup_device_id",
    )

    @property
    def can_reduce(self) -> bool:
        return self.reduced_power is not None

    @property
    def running(self) -> bool:
        return self.status in (Status.ON, Status.REDUCED)

    @property
    def power(self) -> int:
        if self.status == Status.ON:
            return self.rated_power
        if self.status == Status.REDUCED:
            return self.reduced_power or 0
        return 0

    @property
    def protected(self) -> bool:
        """Pet protected devices and active pet backups are never reduced or shed."""
        return self.pet_protected or self.backup_for is not None

    def reset_runtime(self) -> None:
        self.status = Status.OFF
        self.source = None
        self.manual_override = False
        self.remaining_minutes = None
        self.backup_for = None
        self.queued_at = None
        self.rule_retry_at = None

    def config(self) -> dict:
        return {k: getattr(self, k) for k in self.CONFIG_FIELDS}


@dataclass
class ModeConfig:
    mode: Mode
    temp_on: float      # AC turns on above this (°C)
    temp_off: float     # AC turns off below this (°C)
    humid_on: float     # dehumidifier turns on above this (%)
    humid_off: float    # dehumidifier turns off below this (%)
    presets: dict = field(default_factory=dict)  # device_id -> "on" | "off" | "auto"


@dataclass
class Schedule:
    id: str
    device_id: str
    time: str      # "HH:MM"
    action: str    # "on" | "off"

    @property
    def minute_of_day(self) -> int:
        h, m = self.time.split(":")
        return int(h) * 60 + int(m)


@dataclass
class LogEntry:
    id: int
    t: int                 # simulated minutes since Day 1 00:00
    level: Level
    code: str
    params: dict

    def to_dict(self) -> dict:
        return {"id": self.id, "t": self.t, "level": self.level.value,
                "code": self.code, "params": self.params}
