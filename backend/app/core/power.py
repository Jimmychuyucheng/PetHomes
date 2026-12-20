"""Power manager (用電管理器).

Every request that starts a device goes through `request_on`, which decides to
accept, reduce, delay or reject it (spec §3.4).  The manager also resolves
overloads caused by events that are not requests (capacity lowered, external
load added), processes the delay queue and restores reduced devices once power
becomes available again.
"""
from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING, Optional

from .models import Device, Source, Status

if TYPE_CHECKING:  # pragma: no cover
    from .home import SmartHome


class Result(str, Enum):
    ACCEPTED = "accepted"                    # fits within capacity
    ALREADY_RUNNING = "already_running"
    ACCEPTED_AFTER_REDUCE = "after_reduce"   # strategy 1: reduce
    QUEUED = "queued"                        # strategy 2: delay queue
    ACCEPTED_AFTER_SHED = "after_shed"       # strategy 3: shed lower priority devices
    REJECTED_CAPACITY = "rejected_capacity"  # strategy 4: reject
    REJECTED_FAULT = "rejected_fault"

    @property
    def started(self) -> bool:
        return self in (Result.ACCEPTED, Result.ALREADY_RUNNING,
                        Result.ACCEPTED_AFTER_REDUCE, Result.ACCEPTED_AFTER_SHED)


def _sort_key(d: Device, saving: int, order: dict) -> tuple:
    # lower priority first; same priority -> larger saving first; then config order
    return (d.priority, -saving, order[d.id])


class PowerManager:
    def __init__(self, home: "SmartHome"):
        self.home = home

    # ------------------------------------------------------------------ basics
    @property
    def capacity(self) -> int:
        return self.home.capacity

    def usage(self) -> int:
        return sum(d.power for d in self.home.devices.values()) + self.home.external_load

    def headroom(self) -> int:
        return self.capacity - self.usage()

    def _order(self) -> dict:
        return {d_id: i for i, d_id in enumerate(self.home.devices)}

    def _start(self, d: Device, status: Status, source: Source) -> None:
        was_running = d.running
        d.status = status
        d.source = source
        d.queued_at = None
        d.rule_retry_at = None
        if not was_running and d.cycle_minutes:
            d.remaining_minutes = d.cycle_minutes

    def stop(self, d: Device) -> None:
        """Stop a device without any power bookkeeping (caller decides)."""
        d.status = Status.OFF
        d.remaining_minutes = None
        d.queued_at = None
        d.backup_for = None

    def _enqueue(self, d: Device, source: Source) -> None:
        if d.status != Status.WAITING or d.queued_at is None:
            d.queued_at = self.home.sim_time
        d.status = Status.WAITING
        d.source = source
        d.remaining_minutes = None

    # ----------------------------------------------------------- request path
    def request_on(self, d: Device, source: Source) -> Result:
        log = self.home.log
        if d.status == Status.FAULT:
            log.warning("REJECT_FAULT", d, source=source.value)
            return Result.REJECTED_FAULT
        if d.running:
            d.source = source
            return Result.ALREADY_RUNNING

        need = d.rated_power
        headroom = self.headroom()
        if need <= headroom:
            self._start(d, Status.ON, source)
            log.info("DEVICE_ON", d, source=source.value, power=need)
            return Result.ACCEPTED

        deficit = need - headroom
        order = self._order()

        # ---- strategy 1: reduce reducible devices -----------------------
        reductions = self._reduction_candidates(d, order)
        plan, freed = [], 0
        for dev, saving in reductions:
            if freed >= deficit:
                break
            plan.append((dev, saving))
            freed += saving
        if freed >= deficit:
            self._apply_reductions(d, plan, source)
            return Result.ACCEPTED_AFTER_REDUCE

        # ---- strategy 2: put a deferrable request into the delay queue ---
        if d.deferrable:
            self._enqueue(d, source)
            log.decision("QUEUED", d, source=source.value, need=need,
                         headroom=headroom, capacity=self.capacity)
            return Result.QUEUED

        # ---- strategy 3: all reductions + shed lower-priority devices -----
        total_reduce = sum(s for _, s in reductions)
        reduced_ids = {dev.id for dev, _ in reductions}
        shed_plan, shed_freed = [], 0
        for dev in self._shed_candidates(d, order, reduced_ids):
            if total_reduce + shed_freed >= deficit:
                break
            extra = dev.reduced_power if dev.id in reduced_ids else dev.power
            shed_plan.append(dev)
            shed_freed += extra
        if total_reduce + shed_freed >= deficit and shed_plan:
            shed_ids = {x.id for x in shed_plan}
            for dev in shed_plan:
                self._shed(dev, reason_device=d)
            self._apply_reductions(d, [(x, s) for x, s in reductions if x.id not in shed_ids], source)
            # some reductions may no longer be needed
            self.restore_reduced()
            return Result.ACCEPTED_AFTER_SHED

        # ---- strategy 4: reject --------------------------------------------
        log.warning("REJECT_CAPACITY", d, source=source.value, need=need,
                    headroom=headroom, capacity=self.capacity)
        return Result.REJECTED_CAPACITY

    def _reduction_candidates(self, req: Device, order: dict) -> list[tuple[Device, int]]:
        """Reducible devices that may be reduced for `req`, in the order they are used.

        * protected (pet) devices are never reduced;
        * a normal request may only reduce devices with priority <= its own;
          a pet-protected request may reduce any unprotected device;
        * the requested device itself may start in reduced mode.
        """
        cands = []
        for dev in self.home.devices.values():
            if dev is req:
                continue
            if dev.status != Status.ON or not dev.can_reduce or dev.protected:
                continue
            if not req.protected and dev.priority > req.priority:
                continue
            cands.append((dev, dev.rated_power - dev.reduced_power))
        if req.can_reduce and not req.protected:
            cands.append((req, req.rated_power - req.reduced_power))
        cands.sort(key=lambda c: _sort_key(c[0], c[1], order))
        return cands

    def _shed_candidates(self, req: Device, order: dict, reduced_ids: set) -> list[Device]:
        """Running, interruptible, unprotected devices with lower priority than req
        (any priority if req is pet protected)."""
        cands = []
        for dev in self.home.devices.values():
            if dev is req or not dev.running or not dev.interruptible or dev.protected:
                continue
            if not req.protected and dev.priority >= req.priority:
                continue
            cands.append(dev)
        cands.sort(key=lambda x: _sort_key(x, x.power, order))
        return cands

    def _apply_reductions(self, req: Device, plan: list[tuple[Device, int]], source: Source) -> None:
        log = self.home.log
        self_reduced = False
        for dev, saving in plan:
            if dev is req:
                self_reduced = True
                continue
            dev.status = Status.REDUCED
            log.decision("REDUCED_FOR", dev, for_device=req.name, for_device_en=req.name_en or req.name,
                         power=dev.reduced_power, saving=saving)
        if self_reduced:
            self._start(req, Status.REDUCED, source)
            log.decision("STARTED_REDUCED", req, source=source.value, power=req.reduced_power)
        else:
            self._start(req, Status.ON, source)
            log.info("DEVICE_ON", req, source=source.value, power=req.rated_power)

    def _shed(self, dev: Device, reason_device: Optional[Device] = None) -> None:
        log = self.home.log
        extra = {}
        if reason_device is not None:
            extra = {"for_device": reason_device.name,
                     "for_device_en": reason_device.name_en or reason_device.name}
        if dev.deferrable:
            source = dev.source or Source.SYSTEM
            dev.status = Status.WAITING
            dev.queued_at = self.home.sim_time
            dev.remaining_minutes = None
            dev.source = source
            log.decision("SHED_TO_QUEUE", dev, **extra)
        else:
            self.stop(dev)
            log.decision("SHED_OFF", dev, **extra)

    # ----------------------------------------------------- overload handling
    def resolve_overload(self) -> None:
        """Bring usage back under capacity after a non-request event."""
        if self.usage() <= self.capacity:
            return
        log = self.home.log
        log.warning("OVERLOAD_DETECTED", usage=self.usage(), capacity=self.capacity)
        order = self._order()
        reducible = [d for d in self.home.devices.values()
                     if d.status == Status.ON and d.can_reduce and not d.protected]
        reducible.sort(key=lambda x: _sort_key(x, x.rated_power - x.reduced_power, order))
        for dev in reducible:
            if self.usage() <= self.capacity:
                return
            dev.status = Status.REDUCED
            log.decision("REDUCED_OVERLOAD", dev, power=dev.reduced_power)
        sheddable = [d for d in self.home.devices.values()
                     if d.running and d.interruptible and not d.protected]
        sheddable.sort(key=lambda x: _sort_key(x, x.power, order))
        for dev in sheddable:
            if self.usage() <= self.capacity:
                break
            self._shed(dev)
        if self.usage() <= self.capacity:
            self.restore_reduced()
        else:
            log.critical("OVERLOAD_UNRESOLVED", usage=self.usage(), capacity=self.capacity)

    # ------------------------------------------------------ queue & restore
    def waiting_queue(self) -> list[Device]:
        q = [d for d in self.home.devices.values() if d.status == Status.WAITING]
        q.sort(key=lambda d: (-d.priority, d.queued_at or 0, self._order()[d.id]))
        return q

    def process_queue(self) -> None:
        log = self.home.log
        for d in self.waiting_queue():
            headroom = self.headroom()
            if d.rated_power <= headroom:
                waited = self.home.sim_time - (d.queued_at or self.home.sim_time)
                self._start(d, Status.ON, d.source or Source.SYSTEM)
                log.decision("QUEUE_STARTED", d, power=d.rated_power, waited=waited)
            elif d.can_reduce and not d.protected and d.reduced_power <= headroom:
                waited = self.home.sim_time - (d.queued_at or self.home.sim_time)
                self._start(d, Status.REDUCED, d.source or Source.SYSTEM)
                log.decision("QUEUE_STARTED_REDUCED", d, power=d.reduced_power, waited=waited)

    def restore_reduced(self) -> None:
        log = self.home.log
        reduced = [d for d in self.home.devices.values() if d.status == Status.REDUCED]
        reduced.sort(key=lambda d: (-d.priority, self._order()[d.id]))
        for d in reduced:
            if d.rated_power - d.reduced_power <= self.headroom():
                d.status = Status.ON
                log.decision("RESTORED", d, power=d.rated_power)

    def after_power_freed(self) -> None:
        self.process_queue()
        self.restore_reduced()
