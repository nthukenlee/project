"""Seeded campus encounters and their bilingual character pool."""
from collections import Counter
from dataclasses import dataclass
import json
from random import Random

from .constants import DATA_DIR
from .content import BUILDINGS, CONSTRUCTION_SITES

DATA = json.loads((DATA_DIR / "expedition_events.json").read_text(encoding="utf-8"))
DECISIONS = json.loads((DATA_DIR / "campus_decisions.json").read_text(encoding="utf-8"))
ROOM_EVENTS = {key: tuple(events) for key, events in DECISIONS["rooms"].items()
               if key not in CONSTRUCTION_SITES}
OUTDOOR_POINTS = DECISIONS["outdoor"]
OUTDOOR_CLUES = DATA["outdoor_clues"]
EVENTS = {**DATA["events"], **DECISIONS["events"]}
MAIN_STEPS = ("manifest", "echo_log", "lock_log", "sealed")
DEMO_STEPS = ("manifest", "echo_log", "sealed")
DEMO_ROOMS = ("education", "main_library", "xin_hall")
EXTRA_CLUES = ("marked_map", "arrival_times", "relay_tags", "empty_case", "torn_route", "return_tally")
STORY_STEPS = MAIN_STEPS + EXTRA_CLUES
MIN_ROUTE_STOPS, MAX_ROUTE_STOPS = 5, 8
MIN_OUTDOOR_EVENTS, MAX_OUTDOOR_EVENTS = 8, 12
OUTBREAK_SITES = ("lake", "lawn", "clock", "plaza")
EVENT_POSITIONS = {
    **{building["id"]: (building["rect"].x, building["rect"].y) for building in BUILDINGS},
    **OUTDOOR_POINTS,
}
ACTIVITY_FAMILIES = {
    "rest_cost": "shelter",
    "list_check": "verify",
    "verify_route": "verify",
}


def main_route(seed):
    rng = Random("refuge-route-expanded/" + str(seed))
    count = rng.randint(MIN_ROUTE_STOPS, MAX_ROUTE_STOPS)
    extras = rng.sample(EXTRA_CLUES, count - len(MAIN_STEPS))
    steps = (*MAIN_STEPS[:2], *extras, *MAIN_STEPS[2:])
    interior = rng.choice(sorted(ROOM_EVENTS))
    exterior = rng.choice(sorted(OUTDOOR_CLUES))
    available = sorted((set(ROOM_EVENTS) | set(OUTDOOR_CLUES)) - {interior, exterior})
    stops = [exterior, *rng.sample(available, count - 2)]
    rng.shuffle(stops)
    return dict(zip(steps, [*stops, interior], strict=True))


def demo_route():
    return dict(zip(DEMO_STEPS, DEMO_ROOMS, strict=True))


def valid_route(route):
    if not isinstance(route, dict):
        return False
    steps = tuple(route)
    places = tuple(route.values())
    if not set(steps) <= set(STORY_STEPS) or any(not isinstance(place, str) for place in places):
        return False
    if steps == DEMO_STEPS:
        return len(set(places)) == len(steps) and all(place in ROOM_EVENTS for place in places)
    if steps == MAIN_STEPS:
        # Keep a route already started on the four-stop release.
        return len(set(places)) == len(steps) and all(place in ROOM_EVENTS for place in places)
    return (
        MIN_ROUTE_STOPS <= len(steps) <= MAX_ROUTE_STOPS
        and steps[:2] == MAIN_STEPS[:2] and steps[-2:] == MAIN_STEPS[2:]
        and len(set(places)) == len(steps) and places[-1] in ROOM_EVENTS
        and any(place in OUTDOOR_CLUES for place in places)
        and all(place in ROOM_EVENTS or place in OUTDOOR_CLUES for place in places)
    )


def outbreak_site(seed):
    return Random("outbreak-site/" + str(seed)).choice(OUTBREAK_SITES)


def to_minutes(stamp):
    hour, minute = stamp.split(":")
    return int(hour) * 60 + int(minute)


EVENT_WINDOWS = {
    key: (to_minutes(item.get("after", "00:00")), to_minutes(item.get("before", "99:59")))
    for key, item in EVENTS.items()
}

# Each role has more than one possible name and voice. Motives belong to roles.
ROLE_MOTIVE = {
    "student": "helpful", "aide": "helpful", "worker": "helpful", "reader": "guarded",
    "resident": "helpful", "stranded": "panicked", "teammate": "helpful", "guard": "guarded",
    "guide": "helpful", "graduate": "guarded", "group": "guarded",
    "caretaker": "helpful", "hoarder": "selfish", "mimic": "mimic",
}
NAMES = (
    ("亭儀", "Ting-Yi", "female"), ("品妤", "Pin-Yu", "female"), ("艾晴", "Ai-Ching", "female"),
    ("若芸", "Jo-Yun", "female"), ("文倩", "Wen-Chien", "female"), ("安禾", "An-Ho", "female"),
    ("怡秋", "Yi-Chiu", "female"), ("宛真", "Wan-Chen", "female"), ("雅珊", "Ya-Shan", "female"),
    ("語柔", "Yu-Jou", "female"), ("展睿", "Chan-Rui", "male"), ("以辰", "Yi-Chen", "male"),
    ("明修", "Ming-Hsiu", "male"), ("承佑", "Cheng-Yu", "male"), ("睿安", "Rui-An", "male"),
    ("子皓", "Tzu-Hao", "male"), ("昱庭", "Yu-Ting", "male"), ("冠廷", "Kuan-Ting", "male"),
    ("朔民", "Shuo-Min", "male"), ("立洋", "Li-Yang", "male"),
    ("佳穎", "Chia-Ying", "female"), ("怡寧", "Yi-Ning", "female"), ("舒恩", "Shu-En", "female"),
    ("亦庭", "Yi-Ting", "female"), ("志齊", "Chih-Chi", "male"), ("景維", "Ching-Wei", "male"),
    ("哲倫", "Che-Lun", "male"), ("允成", "Yun-Cheng", "male"),
    ("思妍", "Szu-Yen", "female"), ("昀庭", "Yun-Ting", "female"), ("沛岑", "Pei-Tsen", "female"),
    ("品珊", "Pin-Shan", "female"), ("宇捷", "Yu-Chieh", "male"), ("宥真", "You-Chen", "female"),
    ("逸翔", "Yi-Hsiang", "male"), ("秉文", "Ping-Wen", "male"),
    ("昭寧", "Chao-Ning", "female"), ("思涵", "Szu-Han", "female"), ("以晴", "Yi-Ching", "female"),
    ("采薇", "Tsai-Wei", "female"), ("沛慈", "Pei-Tzu", "female"), ("欣穎", "Hsin-Ying", "female"),
    ("宛瑜", "Wan-Yu", "female"), ("庭安", "Ting-An", "female"), ("若昕", "Jo-Hsin", "female"),
    ("紹恩", "Shao-En", "male"), ("思遠", "Szu-Yuan", "male"), ("彥廷", "Yen-Ting", "male"),
    ("皓宇", "Hao-Yu", "male"), ("承禮", "Cheng-Li", "male"), ("博元", "Po-Yuan", "male"),
    ("敬謙", "Ching-Chien", "male"), ("弘毅", "Hung-Yi", "male"), ("宜修", "Yi-Hsiu", "male"),
)
STOP_MINUTE = 17 * 60 + 45
SIGNAL_MINUTE = 17 * 60 + 47
DARK_MINUTE = 18 * 60
START_MINUTE = 17 * 60 + 42
MINUTE_SECONDS = 9
ENEMY_SPEED = .72


@dataclass
class Encounter:
    event: str
    role: str
    person: int
    status: str = "unseen"
    clock: int = 0
    outcome: str = ""

    @property
    def motive(self):
        return ROLE_MOTIVE[self.role]

    @property
    def activity(self):
        return EVENTS[self.event]["activity"]

    @property
    def actor_id(self):
        return "enc_" + self.event

    def available(self, run):
        if not run.outbreak or self.status == "resolved":
            return False
        if self.clock:
            return True
        starts, ends = EVENT_WINDOWS[self.event]
        delay = EVENTS[self.event].get("delay")
        if delay:
            starts = max(starts, START_MINUTE + int(run.outbreak_at / MINUTE_SECONDS) + self.delay(run.seed))
        return starts <= run.minute <= ends

    def delay(self, seed):
        span = EVENTS[self.event].get("delay")
        return Random(f"encounter-time/{seed}/{self.event}").randint(*span) if span else 0

    def name(self, language):
        if self.event == "hidden_bite":
            return "Ting-An" if language == "en" else "庭安"
        return NAMES[self.person][int(language == "en")]

    @property
    def voice(self):
        return NAMES[self.person][2]


def choose_events(seed, previous=None):
    rng = Random("campus-events/" + str(seed))
    existing = {
        key: event for key, event in (previous or {}).items()
        if key not in CONSTRUCTION_SITES
        and (event.event in DECISIONS["events"] or event.status == "resolved")
        and (event.status != "unseen" or key not in ROOM_EVENTS or event.event in ROOM_EVENTS[key])
    }
    assignments = {key: event.event for key, event in existing.items()}
    for area, variants in ROOM_EVENTS.items():
        if len(variants) == 1:
            assignments.setdefault(area, variants[0])

    def family(event):
        activity = EVENTS.get(event, {}).get("activity", event)
        return ACTIVITY_FAMILIES.get(activity, activity)

    counts = Counter(map(family, assignments.values()))

    def weight(area, event):
        activity = family(event)
        x, y = EVENT_POSITIONS[area]
        nearby = 0
        for place, assigned in assignments.items():
            if place not in EVENT_POSITIONS or family(assigned) != activity:
                continue
            other_x, other_y = EVENT_POSITIONS[place]
            nearby += (x - other_x)**2 + (y - other_y)**2 <= 26**2
        return 1 / ((1 + counts[activity]) * (1 + nearby))

    rooms = [area for area in ROOM_EVENTS if area not in assignments]
    rng.shuffle(rooms)
    for area in rooms:
        variants = ROOM_EVENTS[area]
        event = rng.choices(variants, weights=[weight(area, item) for item in variants])[0]
        assignments[area] = event
        counts[family(event)] += 1
    outdoor_count = Random(f"outdoor-count/{seed}").randint(MIN_OUTDOOR_EVENTS, MAX_OUTDOOR_EVENTS)
    remaining = [key for key in OUTDOOR_POINTS if key not in assignments]
    existing_outdoors = len(OUTDOOR_POINTS) - len(remaining)
    for _ in range(outdoor_count - existing_outdoors):
        event = rng.choices(remaining, weights=[weight(key, key) for key in remaining])[0]
        remaining.remove(event)
        assignments[event] = event
        counts[family(event)] += 1
    used = {event.person for event in existing.values()}
    available = [person for person in range(len(NAMES)) if person not in used]
    rng.shuffle(available)
    for key, event in assignments.items():
        if key not in existing:
            person = available.pop() if available else rng.randrange(len(NAMES))
            existing[key] = Encounter(event, rng.choice(EVENTS[event]["roles"]), person)
    return existing
