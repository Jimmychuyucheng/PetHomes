"""Simulated physics of the indoor environment (one call = one simulated minute).

Per room and per minute (spec §3.7):
  temperature += (outdoor_temp - temperature) * LEAK
                 - AC_FULL   for each running AC (AC_REDUCED when reduced)
                 - FAN_COOL  for each running fan
  humidity    += (outdoor_humidity - humidity) * LEAK
                 - DEHUMID_FULL for each running dehumidifier (DEHUMID_REDUCED when reduced)
                 - AC_DRY       for each running AC
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from .models import Status

if TYPE_CHECKING:  # pragma: no cover
    from .home import SmartHome

LEAK = 0.02
AC_FULL, AC_REDUCED = 0.4, 0.2
FAN_COOL = 0.05
DEHUMID_FULL, DEHUMID_REDUCED = 0.8, 0.4
AC_DRY = 0.1


def simulate_minute(home: "SmartHome") -> None:
    for room in home.rooms.values():
        t = room.temperature + (home.outdoor_temperature - room.temperature) * LEAK
        h = room.humidity + (home.outdoor_humidity - room.humidity) * LEAK
        for d in home.devices.values():
            if d.room_id != room.id or not d.running:
                continue
            full = d.status == Status.ON
            if d.type == "ac":
                t -= AC_FULL if full else AC_REDUCED
                h -= AC_DRY
            elif d.type == "fan":
                t -= FAN_COOL
            elif d.type == "dehumidifier":
                h -= DEHUMID_FULL if full else DEHUMID_REDUCED
        room.temperature = round(min(50.0, max(-10.0, t)), 3)
        room.humidity = round(min(100.0, max(0.0, h)), 3)
