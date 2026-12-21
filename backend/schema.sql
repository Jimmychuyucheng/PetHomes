-- SQLite schema of the Pet-Friendly Smart Home Energy System.
-- Created automatically by app/db.py when the database file does not exist.

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS rooms (
    id               TEXT PRIMARY KEY,
    position         INTEGER NOT NULL,
    name             TEXT NOT NULL,
    name_en          TEXT NOT NULL DEFAULT '',
    init_temperature REAL NOT NULL,
    init_humidity    REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS devices (
    id               TEXT PRIMARY KEY,
    position         INTEGER NOT NULL,
    name             TEXT NOT NULL,
    name_en          TEXT NOT NULL DEFAULT '',
    room_id          TEXT NOT NULL REFERENCES rooms(id),
    type             TEXT NOT NULL,
    rated_power      INTEGER NOT NULL CHECK (rated_power > 0),
    reduced_power    INTEGER,
    interruptible    INTEGER NOT NULL,
    "deferrable"     INTEGER NOT NULL,
    priority         INTEGER NOT NULL CHECK (priority BETWEEN 1 AND 5),
    pet_protected    INTEGER NOT NULL,
    cycle_minutes    INTEGER,
    backup_device_id TEXT
);

CREATE TABLE IF NOT EXISTS mode_settings (
    mode      TEXT PRIMARY KEY CHECK (mode IN ('away', 'home', 'sleep')),
    temp_on   REAL NOT NULL,
    temp_off  REAL NOT NULL,
    humid_on  REAL NOT NULL,
    humid_off REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS mode_presets (
    mode      TEXT NOT NULL REFERENCES mode_settings(mode),
    device_id TEXT NOT NULL REFERENCES devices(id),
    action    TEXT NOT NULL CHECK (action IN ('on', 'off', 'auto')),
    PRIMARY KEY (mode, device_id)
);

CREATE TABLE IF NOT EXISTS schedules (
    id        TEXT PRIMARY KEY,
    device_id TEXT NOT NULL REFERENCES devices(id),
    time      TEXT NOT NULL,
    action    TEXT NOT NULL CHECK (action IN ('on', 'off'))
);

-- every decision / warning of the system (cleared by "reset" and "factory reset")
CREATE TABLE IF NOT EXISTS event_log (
    row_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    sim_time   INTEGER NOT NULL,
    level      TEXT NOT NULL,
    code       TEXT NOT NULL,
    params     TEXT NOT NULL
);
