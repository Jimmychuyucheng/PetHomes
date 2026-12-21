"""FastAPI application: REST API + static hosting of the built frontend."""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StrictBool, StrictFloat, StrictInt

from .core.home import DomainError, SmartHome
from .db import Database
from .seed import default_config

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "pethome.db"
FRONTEND_DIST = ROOT.parent / "frontend" / "dist"


class Service:
    """Holds the single SmartHome instance and serialises access to it."""

    def __init__(self, db_path: str):
        self.db = Database(db_path)
        self.lock = threading.RLock()
        self.home = SmartHome(self.db.load_or_seed())
        self._attach_log()
        for e in self.home.log.entries:
            self.db.append_log(e)

    def _attach_log(self):
        self.home.log.listener = self.db.append_log

    def save(self):
        self.db.save_config(self.home.export_config())

    def reset(self):
        # spec §3.10: reset clears the log, including the history in event_log
        self.db.clear_log()
        self.home.reset()

    def factory_reset(self):
        self.db.clear_log()
        self.db.save_config(default_config())
        self.home.log.listener = None
        self.home.load_config(self.db.load_config())
        self._attach_log()
        self.home.reset()


# ------------------------------------------------------------------ schemas
class CommandIn(BaseModel):
    action: str


class ModeIn(BaseModel):
    mode: str


class WattsIn(BaseModel):
    watts: StrictInt  # text, decimals and booleans are a 400 error (spec §3.10)


class MinutesIn(BaseModel):
    minutes: StrictInt


class TimeIn(BaseModel):
    time: str


class RoomEnv(BaseModel):
    temperature: Optional[StrictFloat] = None
    humidity: Optional[StrictFloat] = None


class EnvIn(BaseModel):
    outdoor_temperature: Optional[StrictFloat] = None
    outdoor_humidity: Optional[StrictFloat] = None
    rooms: dict[str, RoomEnv] = {}


class FaultIn(BaseModel):
    fault: StrictBool


class ResetIn(BaseModel):
    factory: StrictBool = False


def create_app(db_path: Optional[str] = None) -> FastAPI:
    service = Service(db_path or os.environ.get("PETHOME_DB", str(DEFAULT_DB)))
    app = FastAPI(title="PetHome Smart Energy API", version="1.0.0")
    app.state.service = service
    app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(DomainError)
    async def domain_error(_: Request, exc: DomainError):
        return JSONResponse(status_code=exc.status, content={"error": exc.code, "message": exc.message})

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        # spec §3.10: invalid input is answered with HTTP 400 and a readable message
        parts = []
        for e in exc.errors():
            field = ".".join(str(x) for x in e.get("loc", ()) if x != "body")
            parts.append(f"{field}: {e.get('msg')}" if field else str(e.get("msg")))
        return JSONResponse(status_code=400, content={"error": "BAD_REQUEST", "message": "; ".join(parts)})

    def run(fn, save=False, **extra):
        with service.lock:
            result = fn()
            if save:
                service.save()
            body = {"state": service.home.snapshot()}
            if result is not None:
                body["result"] = result
            body.update(extra)
            return body

    def raw(data):
        return data if isinstance(data, dict) else data.model_dump()

    # ------------------------------------------------------------- state
    @app.get("/api/state")
    def get_state(logs: int = 200):
        with service.lock:
            return service.home.snapshot(log_limit=max(1, min(logs, 2000)))

    # ----------------------------------------------------- user commands
    @app.post("/api/devices/{device_id}/command")
    def command(device_id: str, body: CommandIn):
        return run(lambda: service.home.manual_command(device_id, body.action))

    @app.post("/api/mode")
    def set_mode(body: ModeIn):
        return run(lambda: service.home.set_mode(body.mode))

    # ----------------------------------------------------- configuration
    @app.post("/api/rooms")
    def add_room(body: dict):
        return run(lambda: service.home.add_room(body).id, save=True)

    @app.put("/api/rooms/{room_id}")
    def update_room(room_id: str, body: dict):
        return run(lambda: service.home.update_room(room_id, body).id, save=True)

    @app.delete("/api/rooms/{room_id}")
    def delete_room(room_id: str):
        return run(lambda: service.home.delete_room(room_id), save=True)

    @app.post("/api/devices")
    def add_device(body: dict):
        return run(lambda: service.home.add_device(body).id, save=True)

    @app.put("/api/devices/{device_id}")
    def update_device(device_id: str, body: dict):
        return run(lambda: service.home.update_device(device_id, body).id, save=True)

    @app.delete("/api/devices/{device_id}")
    def delete_device(device_id: str):
        return run(lambda: service.home.delete_device(device_id), save=True)

    @app.put("/api/modes/{mode}")
    def update_mode(mode: str, body: dict):
        return run(lambda: service.home.update_mode_config(mode, body) and None, save=True)

    @app.post("/api/schedules")
    def add_schedule(body: dict):
        return run(lambda: service.home.add_schedule(body).id, save=True)

    @app.delete("/api/schedules/{schedule_id}")
    def delete_schedule(schedule_id: str):
        return run(lambda: service.home.delete_schedule(schedule_id), save=True)

    @app.put("/api/settings/capacity")
    def set_config_capacity(body: WattsIn):
        return run(lambda: service.home.set_config_capacity(body.watts), save=True)

    # --------------------------------------------------------- simulation
    @app.post("/api/sim/reset")
    def reset(body: ResetIn = ResetIn()):
        def do():
            if body.factory:
                service.factory_reset()
            else:
                service.reset()
        return run(do)

    @app.post("/api/sim/advance")
    def advance(body: MinutesIn):
        return run(lambda: service.home.advance(body.minutes))

    @app.post("/api/sim/time")
    def set_time(body: TimeIn):
        return run(lambda: service.home.set_time(body.time))

    @app.post("/api/sim/environment")
    def set_env(body: EnvIn):
        rooms = {k: v.model_dump() for k, v in body.rooms.items()}
        return run(lambda: service.home.set_environment(body.outdoor_temperature, body.outdoor_humidity, rooms))

    @app.post("/api/sim/capacity")
    def set_capacity(body: WattsIn):
        return run(lambda: service.home.set_capacity(body.watts))

    @app.post("/api/sim/external-load")
    def set_external_load(body: WattsIn):
        return run(lambda: service.home.set_external_load(body.watts))

    @app.post("/api/sim/devices/{device_id}/fault")
    def set_fault(device_id: str, body: FaultIn):
        if body.fault:
            return run(lambda: service.home.set_fault(device_id))
        return run(lambda: service.home.repair(device_id))

    @app.post("/api/sim/events/{name}")
    def trigger_event(name: str):
        return run(lambda: service.home.trigger_event(name))

    # ----------------------------------------------------- static frontend
    if FRONTEND_DIST.exists():
        app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

        @app.get("/{path:path}")
        def spa(path: str):
            if path.startswith("api"):
                raise HTTPException(404)
            f = FRONTEND_DIST / path
            if path and f.is_file() and FRONTEND_DIST in f.resolve().parents:
                return FileResponse(f)
            return FileResponse(FRONTEND_DIST / "index.html")
    else:
        @app.get("/")
        def no_frontend():
            return {"message": "Frontend not built. Run `npm install && npm run build` in frontend/, "
                               "or use the Vite dev server (npm run dev) on http://localhost:5173."}

    return app
