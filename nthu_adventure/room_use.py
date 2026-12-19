"""Fixed-purpose equipment and service points for the playable first floors."""
from dataclasses import dataclass
import json

from .constants import DATA_DIR
from .survival import distance


@dataclass(frozen=True)
class Station:
    key: str
    point: tuple
    effect: str
    value: str = ""

    def text(self, field):
        return f"station.{self.key}.{field}"


def place_stations(rooms, slots):
    specs = json.loads((DATA_DIR / "room_stations.json").read_text(encoding="utf-8"))
    stations = {}
    for area, room in rooms.items():
        reserved = [room.story_point, room.event_point, *(fixture.point for fixture in room.fixtures)]
        if area in slots.side_entries:
            reserved.append(slots.side_entries[area])
        if area in slots.window_entries:
            reserved.append(slots.window_entries[area])
        reserved.extend((slots.quarantine_doors[area], slots.service_entries[area]))
        containers = [point for point, _ in slots.containers[area]]
        cells = slots.walkable_cells(room.entry, 12, room.hit)
        stations[area] = {}
        for key, spec in specs[area].items():
            anchor = spec["point"]
            point = min((cell for cell in cells if all(distance(cell,p) >= 35 for p in reserved)
                         and all(distance(cell,p) >= 18 for p in containers)),
                        key=lambda cell: distance(cell, anchor))
            reserved.append(point)
            stations[area][key] = Station(key, point, spec["effect"], spec.get("value", ""))
    return stations


def use_station(run, station):
    """Apply one interaction, returning its localized result field."""
    effect = station.effect
    if station.key in run.station_uses:
        return "used"
    if effect in ("power", "latch") and not run.blackout:
        return "standby"
    if effect == "refill":
        if run.thirst >= 92:
            return "hydrated"
        run.thirst = min(100, run.thirst+38)
    elif effect == "rest":
        if run.stamina >= 92:
            return "rested"
        run.stamina = min(100, run.stamina+40)
        run.spend_time(4)
    elif effect == "gear":
        run.add_gear(station.value)
    elif effect == "latch":
        door = run.area + ("/side" if station.value == "side" else "")
        run.latched[door] = max(run.latched.get(door,0), run.elapsed+40)
    run.station_uses.append(station.key)
    return "result"
