"""Default ("factory") configuration of the demo home.

Used to initialise the database the first time the server starts and by the
"factory reset" button of the simulation panel.
"""
import copy

DEFAULT_CONFIG = {
    "capacity": 3500,
    "start_time": 12 * 60,  # Day 1 12:00
    "start_mode": "home",
    "environment": {"outdoor_temperature": 30.0, "outdoor_humidity": 60.0},
    "rooms": [
        {"id": "living", "name": "客廳", "name_en": "Living room", "init_temperature": 28.0, "init_humidity": 60.0},
        {"id": "bedroom", "name": "臥室", "name_en": "Bedroom", "init_temperature": 28.0, "init_humidity": 60.0},
        {"id": "kitchen", "name": "廚房", "name_en": "Kitchen", "init_temperature": 29.0, "init_humidity": 60.0},
        {"id": "balcony", "name": "陽台", "name_en": "Balcony", "init_temperature": 30.0, "init_humidity": 60.0},
    ],
    "devices": [
        {"id": "living-ac", "name": "客廳冷氣", "name_en": "Living room AC", "room_id": "living", "type": "ac",
         "rated_power": 1200, "reduced_power": 600, "interruptible": True, "deferrable": False,
         "priority": 5, "pet_protected": True, "cycle_minutes": None, "backup_device_id": "living-fan"},
        {"id": "living-fan", "name": "客廳電風扇", "name_en": "Living room fan", "room_id": "living", "type": "fan",
         "rated_power": 60, "reduced_power": None, "interruptible": True, "deferrable": False,
         "priority": 2, "pet_protected": False, "cycle_minutes": None, "backup_device_id": None},
        {"id": "living-dehumidifier", "name": "除濕機", "name_en": "Dehumidifier", "room_id": "living",
         "type": "dehumidifier", "rated_power": 300, "reduced_power": 150, "interruptible": True,
         "deferrable": True, "priority": 2, "pet_protected": False, "cycle_minutes": None, "backup_device_id": None},
        {"id": "living-light", "name": "客廳電燈", "name_en": "Living room light", "room_id": "living",
         "type": "light", "rated_power": 40, "reduced_power": None, "interruptible": True, "deferrable": False,
         "priority": 4, "pet_protected": False, "cycle_minutes": None, "backup_device_id": None},
        {"id": "pet-feeder", "name": "寵物餵食器", "name_en": "Pet feeder", "room_id": "living", "type": "feeder",
         "rated_power": 20, "reduced_power": None, "interruptible": False, "deferrable": False,
         "priority": 5, "pet_protected": True, "cycle_minutes": 5, "backup_device_id": None},
        {"id": "bedroom-ac", "name": "臥室冷氣", "name_en": "Bedroom AC", "room_id": "bedroom", "type": "ac",
         "rated_power": 1000, "reduced_power": 500, "interruptible": True, "deferrable": False,
         "priority": 3, "pet_protected": False, "cycle_minutes": None, "backup_device_id": None},
        {"id": "bedroom-light", "name": "臥室電燈", "name_en": "Bedroom light", "room_id": "bedroom",
         "type": "light", "rated_power": 30, "reduced_power": None, "interruptible": True, "deferrable": False,
         "priority": 4, "pet_protected": False, "cycle_minutes": None, "backup_device_id": None},
        {"id": "rice-cooker", "name": "電鍋", "name_en": "Rice cooker", "room_id": "kitchen", "type": "rice_cooker",
         "rated_power": 800, "reduced_power": None, "interruptible": False, "deferrable": True,
         "priority": 3, "pet_protected": False, "cycle_minutes": 40, "backup_device_id": None},
        {"id": "microwave", "name": "微波爐", "name_en": "Microwave", "room_id": "kitchen", "type": "microwave",
         "rated_power": 1100, "reduced_power": None, "interruptible": False, "deferrable": False,
         "priority": 4, "pet_protected": False, "cycle_minutes": 5, "backup_device_id": None},
        {"id": "kitchen-light", "name": "廚房電燈", "name_en": "Kitchen light", "room_id": "kitchen",
         "type": "light", "rated_power": 40, "reduced_power": None, "interruptible": True, "deferrable": False,
         "priority": 4, "pet_protected": False, "cycle_minutes": None, "backup_device_id": None},
        {"id": "washer", "name": "洗衣機", "name_en": "Washing machine", "room_id": "balcony", "type": "washer",
         "rated_power": 500, "reduced_power": None, "interruptible": True, "deferrable": True,
         "priority": 1, "pet_protected": False, "cycle_minutes": 60, "backup_device_id": None},
    ],
    "modes": {
        "away": {"temp_on": 30.0, "temp_off": 27.0, "humid_on": 70.0, "humid_off": 60.0, "presets": {
            "living-ac": "auto", "bedroom-ac": "off", "living-dehumidifier": "auto", "living-fan": "off",
            "living-light": "off", "bedroom-light": "off", "kitchen-light": "off"}},
        "home": {"temp_on": 28.0, "temp_off": 25.0, "humid_on": 70.0, "humid_off": 60.0, "presets": {
            "living-ac": "auto", "bedroom-ac": "auto", "living-dehumidifier": "auto", "living-fan": "off",
            "living-light": "on", "bedroom-light": "off", "kitchen-light": "on"}},
        "sleep": {"temp_on": 27.0, "temp_off": 24.0, "humid_on": 70.0, "humid_off": 60.0, "presets": {
            "living-ac": "auto", "bedroom-ac": "auto", "living-dehumidifier": "auto", "living-fan": "off",
            "living-light": "off", "bedroom-light": "off", "kitchen-light": "off"}},
    },
    "schedules": [
        {"id": "sch-feed-am", "device_id": "pet-feeder", "time": "08:00", "action": "on"},
        {"id": "sch-feed-pm", "device_id": "pet-feeder", "time": "18:00", "action": "on"},
    ],
}


def default_config() -> dict:
    return copy.deepcopy(DEFAULT_CONFIG)
