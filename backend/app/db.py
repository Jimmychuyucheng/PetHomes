"""SQLite persistence of the home configuration and the event log."""
from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

from .core.models import LogEntry
from .seed import default_config

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schema.sql"


class Database:
    def __init__(self, path: str):
        self.path = path
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.execute("PRAGMA foreign_keys = OFF")
        self.lock = threading.Lock()
        with self.lock, self.conn:
            self.conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))

    # ------------------------------------------------------------- config
    def is_empty(self) -> bool:
        return self.conn.execute("SELECT COUNT(*) FROM rooms").fetchone()[0] == 0

    def load_or_seed(self) -> dict:
        if self.is_empty():
            cfg = default_config()
            self.save_config(cfg)
            return cfg
        return self.load_config()

    def load_config(self) -> dict:
        c = self.conn
        settings = dict(c.execute("SELECT key, value FROM settings").fetchall())
        rooms = [dict(zip(("id", "name", "name_en", "init_temperature", "init_humidity"), r))
                 for r in c.execute("SELECT id, name, name_en, init_temperature, init_humidity "
                                    "FROM rooms ORDER BY position")]
        dev_cols = ("id", "name", "name_en", "room_id", "type", "rated_power", "reduced_power",
                    "interruptible", "deferrable", "priority", "pet_protected", "cycle_minutes",
                    "backup_device_id")
        devices = []
        for row in c.execute("SELECT " + ", ".join(f'"{c}"' for c in dev_cols) + " FROM devices ORDER BY position"):
            d = dict(zip(dev_cols, row))
            for k in ("interruptible", "deferrable", "pet_protected"):
                d[k] = bool(d[k])
            devices.append(d)
        modes = {}
        for m, t_on, t_off, h_on, h_off in c.execute(
                "SELECT mode, temp_on, temp_off, humid_on, humid_off FROM mode_settings"):
            modes[m] = {"temp_on": t_on, "temp_off": t_off, "humid_on": h_on, "humid_off": h_off, "presets": {}}
        for m, d_id, action in c.execute("SELECT mode, device_id, action FROM mode_presets"):
            modes[m]["presets"][d_id] = action
        schedules = [dict(zip(("id", "device_id", "time", "action"), r))
                     for r in c.execute("SELECT id, device_id, time, action FROM schedules ORDER BY time")]
        return {
            "capacity": int(settings.get("capacity", 3500)),
            "start_time": int(settings.get("start_time", 720)),
            "start_mode": settings.get("start_mode", "home"),
            "environment": {"outdoor_temperature": float(settings.get("outdoor_temperature", 30)),
                            "outdoor_humidity": float(settings.get("outdoor_humidity", 60))},
            "rooms": rooms, "devices": devices, "modes": modes, "schedules": schedules,
        }

    def save_config(self, cfg: dict) -> None:
        with self.lock, self.conn:
            c = self.conn
            for table in ("settings", "rooms", "devices", "mode_settings", "mode_presets", "schedules"):
                c.execute(f"DELETE FROM {table}")
            settings = {"capacity": cfg["capacity"], "start_time": cfg.get("start_time", 720),
                        "start_mode": cfg.get("start_mode", "home"),
                        "outdoor_temperature": cfg["environment"]["outdoor_temperature"],
                        "outdoor_humidity": cfg["environment"]["outdoor_humidity"]}
            c.executemany("INSERT INTO settings VALUES (?, ?)", [(k, str(v)) for k, v in settings.items()])
            c.executemany("INSERT INTO rooms VALUES (?, ?, ?, ?, ?, ?)",
                          [(r["id"], i, r["name"], r.get("name_en", ""), r["init_temperature"], r["init_humidity"])
                           for i, r in enumerate(cfg["rooms"])])
            c.executemany("INSERT INTO devices VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                          [(d["id"], i, d["name"], d.get("name_en", ""), d["room_id"], d["type"],
                            d["rated_power"], d.get("reduced_power"), int(d["interruptible"]),
                            int(d["deferrable"]), d["priority"], int(d["pet_protected"]),
                            d.get("cycle_minutes"), d.get("backup_device_id"))
                           for i, d in enumerate(cfg["devices"])])
            for m, mc in cfg["modes"].items():
                c.execute("INSERT INTO mode_settings VALUES (?, ?, ?, ?, ?)",
                          (m, mc["temp_on"], mc["temp_off"], mc["humid_on"], mc["humid_off"]))
                c.executemany("INSERT INTO mode_presets VALUES (?, ?, ?)",
                              [(m, d_id, a) for d_id, a in mc.get("presets", {}).items()])
            c.executemany("INSERT INTO schedules VALUES (?, ?, ?, ?)",
                          [(s["id"], s["device_id"], s["time"], s["action"]) for s in cfg.get("schedules", [])])

    # ---------------------------------------------------------- event log
    def append_log(self, e: LogEntry) -> None:
        with self.lock, self.conn:
            self.conn.execute("INSERT INTO event_log (sim_time, level, code, params) VALUES (?, ?, ?, ?)",
                              (e.t, e.level.value, e.code, json.dumps(e.params, ensure_ascii=False)))

    def clear_log(self) -> None:
        with self.lock, self.conn:
            self.conn.execute("DELETE FROM event_log")
