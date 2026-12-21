"""Behaviour tests of the domain engine.  Each test maps to a scenario of the
Testing Guide (docs/規格文件), so the TA can cross-check the specification."""
import pytest

from app.core.home import DomainError, SmartHome
from app.core.models import Mode, Status
from app.seed import default_config


@pytest.fixture
def home():
    return SmartHome(default_config())


def st(home, device_id):
    return home.devices[device_id].status


def codes(home):
    return home.log.codes()


# ---------------------------------------------------------------- T1 initial
def test_initial_state(home):
    assert home.mode == Mode.HOME
    assert home.sim_time == 720
    assert home.capacity == 3500
    assert st(home, "living-light") == Status.ON
    assert st(home, "kitchen-light") == Status.ON
    assert home.power.usage() == 80


# ---------------------------------------------------------------- T2 modes
def test_mode_switch_applies_presets_and_clears_manual(home):
    home.manual_command("bedroom-light", "on")
    assert home.devices["bedroom-light"].manual_override
    home.set_mode("away")
    assert st(home, "living-light") == Status.OFF
    assert st(home, "kitchen-light") == Status.OFF
    assert st(home, "bedroom-light") == Status.OFF
    assert not home.devices["bedroom-light"].manual_override
    home.set_mode("home")
    assert st(home, "living-light") == Status.ON


def test_manual_operation_kept_until_mode_switch(home):
    home.manual_command("living-light", "off")
    home.advance(10)
    assert st(home, "living-light") == Status.OFF
    home.set_mode("home")
    assert st(home, "living-light") == Status.ON


# ---------------------------------------------------------------- T3 rules
def test_ac_rule_with_hysteresis(home):
    home.set_mode("away")  # 30 / 27
    home.set_environment(rooms={"living": {"temperature": 30.0}})
    assert st(home, "living-ac") == Status.OFF          # 30 is not > 30
    home.set_environment(rooms={"living": {"temperature": 30.5}})
    assert st(home, "living-ac") == Status.ON
    home.set_environment(rooms={"living": {"temperature": 28.0}})
    assert st(home, "living-ac") == Status.ON           # between 27 and 30: keep
    home.set_environment(rooms={"living": {"temperature": 26.9}})
    assert st(home, "living-ac") == Status.OFF


def test_ac_cools_room_and_turns_off_by_itself(home):
    home.set_mode("away")
    home.set_environment(outdoor_temperature=30, rooms={"living": {"temperature": 31.0}})
    assert st(home, "living-ac") == Status.ON
    for _ in range(30):
        home.advance(1)
        if st(home, "living-ac") == Status.OFF:
            break
    assert st(home, "living-ac") == Status.OFF
    assert home.rooms["living"].temperature < 27.0
    assert "RULE_OFF" in codes(home)


def test_dehumidifier_rule(home):
    home.set_environment(rooms={"living": {"humidity": 75}})
    assert st(home, "living-dehumidifier") == Status.ON
    home.set_environment(rooms={"living": {"humidity": 65}})
    assert st(home, "living-dehumidifier") == Status.ON
    home.set_environment(rooms={"living": {"humidity": 59}})
    assert st(home, "living-dehumidifier") == Status.OFF


def test_rule_ignored_for_device_without_auto_preset(home):
    home.set_mode("away")  # bedroom-ac preset off
    home.set_environment(rooms={"bedroom": {"temperature": 35}})
    assert st(home, "bedroom-ac") == Status.OFF


def test_manual_blocks_rule_but_pet_protection_wins_in_away(home):
    # home mode: manual off blocks the rule
    home.manual_command("bedroom-ac", "off")
    home.set_environment(rooms={"bedroom": {"temperature": 33}})
    assert st(home, "bedroom-ac") == Status.OFF
    # away mode: pet protected AC is re-enabled despite manual off
    home.set_mode("away")
    home.manual_command("living-ac", "off")
    home.set_environment(rooms={"living": {"temperature": 33}})
    assert st(home, "living-ac") == Status.ON
    assert "PET_OVERRIDES_MANUAL" in codes(home)


# ---------------------------------------------------------------- T4 power
def test_accept_when_within_capacity(home):
    assert home.manual_command("rice-cooker", "on") == "accepted"
    assert home.power.usage() == 880


def test_strategy1_reduce(home):
    home.set_capacity(2500)
    home.trigger_event("heat_wave")  # living AC 1200 + bedroom AC 1000 + lights 80 = 2280
    assert home.power.usage() == 2280
    # dehumidifier (300W, prio 2) -> deficit 80; dehumidifier may start reduced (150W)
    home.set_environment(rooms={"living": {"humidity": 80}})
    assert st(home, "living-dehumidifier") == Status.REDUCED
    assert home.power.usage() <= 2500
    assert "STARTED_REDUCED" in codes(home)


def test_strategy1_reduce_other_device(home):
    home.trigger_event("heat_wave")  # 2280
    home.manual_command("bedroom-light", "on")  # 2310
    # microwave (1100, prio 4): deficit 2310+1100-3500 = -90 -> fits? no: 3410 <= 3500 fits
    assert home.manual_command("microwave", "on") == "accepted"
    # now 3410; washer 500 (prio 1) deferrable -> queued, not reducing anything
    assert home.manual_command("washer", "on") == "queued"
    assert st(home, "bedroom-ac") == Status.ON


def test_reduce_bedroom_ac_for_higher_priority_request(home):
    home.trigger_event("heat_wave")              # 2280
    home.set_external_load(1000)                 # 3280
    # microwave 1100 prio 4 -> deficit 880 -> bedroom AC (prio 3) reduce saves 500 -> not enough,
    # not deferrable -> shed bedroom AC (prio 3 < 4) -> accepted
    assert home.manual_command("microwave", "on") == "after_shed"
    assert st(home, "bedroom-ac") == Status.OFF
    assert st(home, "living-ac") == Status.ON     # pet protected never shed
    assert home.power.usage() <= home.capacity


def test_strategy1_reduce_only(home):
    home.trigger_event("heat_wave")              # 2280
    home.set_external_load(700)                  # 2980
    # microwave needs 1100, headroom 520 -> deficit 580; bedroom AC reduce saves 500 (not enough)
    home.set_external_load(600)                  # 2880 -> deficit 480 -> reduce bedroom AC is enough
    assert home.manual_command("microwave", "on") == "after_reduce"
    assert st(home, "bedroom-ac") == Status.REDUCED
    assert st(home, "microwave") == Status.ON
    assert "REDUCED_FOR" in codes(home)


def test_strategy2_queue_and_auto_start(home):
    home.trigger_event("heat_wave")              # 2280
    home.manual_command("microwave", "on")       # 3380
    assert home.manual_command("washer", "on") == "queued"
    assert st(home, "washer") == Status.WAITING
    assert [q["device_id"] for q in home.snapshot()["queue"]] == ["washer"]
    home.advance(5)                              # microwave finishes after 5 minutes
    assert st(home, "microwave") == Status.OFF
    assert st(home, "washer") == Status.ON
    assert "QUEUE_STARTED" in codes(home)


def test_queue_priority_order(home):
    home.set_external_load(3400)
    assert home.manual_command("washer", "on") == "queued"       # prio 1
    assert home.manual_command("rice-cooker", "on") == "queued"  # prio 3
    q = [x["device_id"] for x in home.snapshot()["queue"]]
    assert q == ["rice-cooker", "washer"]
    home.set_external_load(2700)  # headroom = 3500-80-2700 = 720 -> washer fits only
    assert st(home, "washer") == Status.ON
    assert st(home, "rice-cooker") == Status.WAITING
    home.set_external_load(0)
    assert st(home, "rice-cooker") == Status.ON


def test_strategy4_reject(home):
    home.set_external_load(3000)
    # microwave 1100 non-deferrable, nothing to reduce or shed -> rejected
    assert home.manual_command("microwave", "on") == "rejected_capacity"
    assert st(home, "microwave") == Status.OFF
    assert home.log.entries[-1].code == "REJECT_CAPACITY"
    assert home.log.entries[-1].level.value == "warning"


def test_pet_protected_never_reduced_or_shed(home):
    home.trigger_event("heat_wave")
    home.set_capacity(1500)  # living AC 1200 alone
    assert st(home, "living-ac") == Status.ON
    assert st(home, "bedroom-ac") == Status.OFF
    assert home.power.usage() <= 1500


def test_capacity_drop_resolves_overload(home):
    home.trigger_event("heat_wave")  # 2280
    home.set_capacity(2000)
    overload = [e for e in home.log.entries if e.code == "OVERLOAD_DETECTED"][-1]
    assert (overload.params["usage"], overload.params["capacity"]) == (2280, 2000)
    # reduce bedroom AC (prio 3) to 500 -> 1780 OK
    assert st(home, "bedroom-ac") == Status.REDUCED
    assert home.power.usage() == 1780
    home.set_capacity(3500)
    assert st(home, "bedroom-ac") == Status.ON   # restored
    assert "RESTORED" in codes(home)


def test_overload_unresolved_critical(home):
    home.set_mode("away")
    home.set_environment(rooms={"living": {"temperature": 35}})
    home.manual_command("rice-cooker", "on")  # non interruptible
    home.set_external_load(3000)
    assert home.power.usage() > home.capacity
    assert "OVERLOAD_UNRESOLVED" in codes(home)
    assert st(home, "living-ac") == Status.ON


def test_power_surge_event(home):
    home.trigger_event("heat_wave")
    home.trigger_event("power_surge")  # +1500 -> 3780 > 3500
    assert home.external_load == 1500
    overload = [e for e in home.log.entries if e.code == "OVERLOAD_DETECTED"][-1]
    assert overload.params["usage"] == 3780
    assert st(home, "bedroom-ac") == Status.REDUCED
    assert home.power.usage() == 3280
    assert st(home, "living-ac") == Status.ON
    home.trigger_event("surge_end")
    assert home.external_load == 0
    assert st(home, "bedroom-ac") == Status.ON
    assert codes(home)[-1] == "RESTORED"


# ---------------------------------------------------------------- T5 faults
def test_fault_releases_power_and_rejects_requests(home):
    home.manual_command("microwave", "on")
    home.set_fault("microwave")
    assert st(home, "microwave") == Status.FAULT
    assert home.power.usage() == 80
    assert home.manual_command("microwave", "on") == "rejected_fault"
    home.repair("microwave")
    assert st(home, "microwave") == Status.OFF
    assert home.manual_command("microwave", "on") == "accepted"


def test_away_ac_fault_starts_backup_fan(home):
    home.set_mode("away")
    home.set_environment(rooms={"living": {"temperature": 33}})
    assert st(home, "living-ac") == Status.ON
    home.trigger_event("ac_failure")
    assert st(home, "living-ac") == Status.FAULT
    assert st(home, "living-fan") == Status.ON
    assert home.devices["living-fan"].backup_for == "living-ac"
    assert "PET_BACKUP_ACTIVATED" in codes(home)
    # backup cannot be turned off manually in away mode
    assert home.manual_command("living-fan", "off") == "rejected_backup"
    # backup is protected from shedding
    home.set_external_load(3480)
    assert st(home, "living-fan") == Status.ON
    home.set_external_load(0)
    # repair -> AC back by rule, fan released
    home.repair("living-ac")
    assert st(home, "living-ac") == Status.ON
    assert st(home, "living-fan") == Status.OFF
    assert "BACKUP_RELEASED" in codes(home)


def test_fault_in_home_mode_has_no_backup(home):
    home.trigger_event("ac_failure")
    assert st(home, "living-fan") == Status.OFF
    # switching to away later activates the backup
    home.set_mode("away")
    assert st(home, "living-fan") == Status.ON


def test_manually_started_backup_stays_on_when_released(home):
    # spec 3.8: a released backup is turned off only if the system started it
    home.set_mode("away")
    home.manual_command("living-fan", "on")
    home.trigger_event("ac_failure")
    assert home.devices["living-fan"].backup_for == "living-ac"
    home.repair("living-ac")
    assert st(home, "living-fan") == Status.ON
    assert home.devices["living-fan"].backup_for is None
    assert "BACKUP_RELEASED" not in codes(home)


def test_backup_fails_when_fan_faulty(home):
    home.set_mode("away")
    home.set_fault("living-fan")
    home.set_fault("living-ac")
    assert "PET_BACKUP_FAILED" in codes(home)


# ---------------------------------------------------------------- T6 schedules & cycles
def test_schedule_feeder(home):
    home.set_time("17:59")
    home.advance(1)
    assert st(home, "pet-feeder") == Status.ON
    assert "SCHEDULE_FIRED" in codes(home)
    home.advance(5)
    assert st(home, "pet-feeder") == Status.OFF
    assert "CYCLE_DONE" in codes(home)


# ---------------------------------------------------------------- T7 return home event
def test_return_home_event(home):
    home.trigger_event("heat_wave")
    home.trigger_event("return_home")
    assert st(home, "rice-cooker") == Status.ON
    assert st(home, "microwave") == Status.ON
    assert st(home, "bedroom-ac") == Status.OFF       # shed so the microwave could start
    assert st(home, "washer") == Status.WAITING
    assert home.power.usage() == 3180
    for _ in range(10):
        home.advance(1)
        assert home.power.usage() <= home.capacity
    assert st(home, "washer") == Status.ON
    assert st(home, "bedroom-ac") == Status.REDUCED   # comes back reduced


def test_usage_never_exceeds_capacity_during_long_run(home):
    home.trigger_event("heat_wave")
    home.trigger_event("humid_day")
    home.trigger_event("return_home")
    for _ in range(120):
        home.advance(1)
        assert home.power.usage() <= home.capacity


# ---------------------------------------------------------------- T8 reset & config
def test_reset_restores_known_state(home):
    home.trigger_event("heat_wave")
    home.trigger_event("ac_failure")
    home.set_capacity(2000)
    home.reset()
    assert home.power.usage() == 80
    assert home.capacity == 3500
    assert all(d.status != Status.FAULT for d in home.devices.values())
    assert home.rooms["living"].temperature == 28.0
    assert home.sim_time == 720


def test_config_validation(home):
    with pytest.raises(DomainError):
        home.add_device({"name": "x", "room_id": "living", "type": "ac", "rated_power": 100, "reduced_power": 200})
    with pytest.raises(DomainError):
        home.update_mode_config("home", {"temp_on": 25, "temp_off": 26})
    with pytest.raises(DomainError):
        home.delete_room("living")
    d = home.add_device({"name": "電暖器", "room_id": "bedroom", "type": "other", "rated_power": 1500,
                         "priority": 2, "interruptible": True})
    assert home.manual_command(d.id, "on") == "accepted"
    home.delete_device(d.id)
    assert d.id not in home.devices


@pytest.mark.parametrize("field, value", [
    ("priority", 0), ("priority", 6), ("priority", "abc"), ("priority", 2.5),
    ("reduced_power", "abc"), ("rated_power", "abc"), ("rated_power", True),
    ("cycle_minutes", 0), ("cycle_minutes", "abc"),
])
def test_device_field_validation(home, field, value):
    data = {"name": "x", "room_id": "living", "type": "other", "rated_power": 100, field: value}
    with pytest.raises(DomainError):
        home.add_device(data)


def test_mode_threshold_validation(home):
    before = home.export_config()["modes"]["home"]
    with pytest.raises(DomainError):
        home.update_mode_config("home", {"temp_on": "abc"})
    assert home.export_config()["modes"]["home"] == before


def test_room_field_validation(home):
    with pytest.raises(DomainError):
        home.add_room({"name": "書房", "init_temperature": "abc"})


def test_update_running_device_stops_it(home):
    home.update_device("living-light", {"rated_power": 60})
    assert st(home, "living-light") == Status.OFF
    assert home.devices["living-light"].rated_power == 60


# ------------------------------------------------- regression tests (review fixes)
def test_rule_does_not_turn_off_manually_started_pet_device_in_away(home):
    # §3.6: the pet exception lets the rule turn a locked device ON, never OFF
    home.set_mode("away")
    home.set_environment(rooms={"living": {"temperature": 26}})
    home.manual_command("living-ac", "on")
    home.advance(1)
    assert st(home, "living-ac") == Status.ON
    assert "RULE_OFF" not in codes(home)


def test_rejected_manual_request_does_not_lock_device(home):
    home.set_external_load(3400)
    assert home.manual_command("bedroom-ac", "on") == "rejected_capacity"
    assert not home.devices["bedroom-ac"].manual_override
    home.set_external_load(0)
    home.set_environment(rooms={"bedroom": {"temperature": 33}})
    assert st(home, "bedroom-ac") == Status.ON   # the rule still controls it


def test_manual_on_rejected_for_fault_then_rule_restarts_after_repair(home):
    home.set_environment(rooms={"bedroom": {"temperature": 33}})
    home.set_fault("bedroom-ac")
    assert home.manual_command("bedroom-ac", "on") == "rejected_fault"
    assert home.manual_command("bedroom-ac", "off") == "off"
    assert not home.devices["bedroom-ac"].manual_override
    home.repair("bedroom-ac")
    assert st(home, "bedroom-ac") == Status.ON


def test_backup_fault_is_reported_as_pet_backup_failed(home):
    home.set_mode("away")
    home.trigger_event("ac_failure")
    assert home.devices["living-fan"].backup_for == "living-ac"
    home.set_fault("living-fan")
    assert codes(home)[-2:] == ["FAULT", "PET_BACKUP_FAILED"]


def test_switching_away_again_keeps_backup_running(home):
    home.set_mode("away")
    home.trigger_event("ac_failure")
    n = len(codes(home))
    home.set_mode("away")
    assert st(home, "living-fan") == Status.ON
    assert home.devices["living-fan"].backup_for == "living-ac"
    assert "DEVICE_OFF" not in codes(home)[n:]
    assert "PET_BACKUP_ACTIVATED" not in codes(home)[n:]


def test_schedule_does_not_turn_off_active_backup(home):
    home.set_mode("away")
    home.trigger_event("ac_failure")
    home.add_schedule({"device_id": "living-fan", "time": "12:01", "action": "off"})
    home.advance(1)
    assert st(home, "living-fan") == Status.ON
    assert "BACKUP_KEPT" in codes(home)


def test_deleting_faulty_pet_device_releases_its_backup(home):
    home.set_mode("away")
    home.trigger_event("ac_failure")
    home.delete_device("living-ac")
    assert st(home, "living-fan") == Status.OFF
    assert "BACKUP_RELEASED" in codes(home)


def test_deleting_active_backup_is_reported(home):
    home.set_mode("away")
    home.trigger_event("ac_failure")
    home.delete_device("living-fan")
    assert codes(home)[-1] == "PET_BACKUP_FAILED"


def test_editing_active_backup_restarts_it_as_backup(home):
    home.set_mode("away")
    home.trigger_event("ac_failure")
    home.update_device("living-fan", {"rated_power": 80})
    fan = home.devices["living-fan"]
    assert "CONFIG_DEVICE_STOPPED" in codes(home)
    assert fan.status == Status.ON and fan.backup_for == "living-ac" and fan.power == 80


def test_changing_backup_of_faulty_device_switches_backup(home):
    home.set_mode("away")
    home.trigger_event("ac_failure")
    home.update_device("living-ac", {"backup_device_id": "bedroom-ac"})
    assert st(home, "living-fan") == Status.OFF
    assert home.devices["bedroom-ac"].backup_for == "living-ac"
    assert st(home, "bedroom-ac") == Status.ON


def test_queued_backup_counts_as_failed_and_leaves_queue(home):
    home.update_device("living-fan", {"deferrable": True})
    home.set_mode("away")
    home.set_external_load(3480)        # 20W left: the 60W fan can only be queued
    home.trigger_event("ac_failure")
    fan = home.devices["living-fan"]
    assert fan.status == Status.OFF and fan.backup_for is None
    assert codes(home)[-1] == "PET_BACKUP_FAILED"


def test_room_update_is_logged(home):
    home.update_room("living", {"name": "大客廳"})
    assert codes(home)[-1] == "CONFIG_ROOM_UPDATED"


def test_latest_critical_kept_beyond_log_page(home):
    home.trigger_event("ac_failure")
    for _ in range(250):
        home.set_external_load(0)        # many info entries after the critical one
    snap = home.snapshot(log_limit=200)
    assert all(l["level"] != "critical" for l in snap["logs"])
    assert snap["latest_critical"]["code"] == "FAULT"
