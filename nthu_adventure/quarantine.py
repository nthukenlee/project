"""Quarantine rescue, service access, and the companion's promise."""

from .survival import (
    Actor, BREACH_ENDING, WARD_ENDING, WARD_STOCK_ENDING, distance, regroup_companion, visible,
)


WARD_PLANS = ("ward", "ward_stock")
TING_AN = "enc_hidden_bite"
WARD_ACTIONS = {
    "story_service_rescue": "service",
    "story_full_evacuation": "service",
    "story_helper_ward": "helper",
    "story_zero_ward": "immune",
    "story_open_front": "front",
}


class Quarantine:
    def __init__(self, game):
        self.game = game

    @property
    def state(self):
        return self.game.run_state

    @property
    def finale_available(self):
        state = self.state
        return state.outbreak and state.goal == "sealed" and not state.ending

    @property
    def ting_an_lives(self):
        encounter = self.state.encounters.get("xin_hall")
        return encounter is not None and encounter.outcome == "bite_treated"

    @property
    def has_trolley(self):
        delivery = self.state.encounters.get("general_4")
        return delivery is not None and delivery.outcome == "parcel_delivered"

    @property
    def gym_helper(self):
        state = self.state
        rescue = state.encounters.get("gym")
        if rescue and rescue.outcome == "rescue_done" and rescue.actor_id in state.team:
            actor = state.actors[rescue.actor_id]
            if actor.status == "joined" and actor.area == state.area:
                return rescue.actor_id
        return ""

    @property
    def helper(self):
        state = self.state
        key = state.guard_companion
        if state.guard_state == "kept" and key in state.team:
            actor = state.actors[key]
            if actor.status == "joined" and actor.area == state.area:
                return key
        return self.gym_helper

    def targets(self):
        state = self.state
        slots = self.game.slots
        if not self.finale_available:
            return
        if state.area == "campus":
            yield "fixture", "service_hatch", slots.service_exits[state.goal_area]
        elif state.area == state.goal_area:
            if state.service_verified:
                yield "fixture", "service_escape", slots.service_entries[state.area]
            if state.cure_plan in WARD_PLANS and not state.ward_open:
                yield "fixture", "ward_release", slots.quarantine_doors[state.area]

    def waypoint(self):
        state = self.state
        if state.guard_state == "away":
            actor = state.actors.get(state.guard_companion)
            if actor and actor.status == "holding":
                return (actor.area, actor.position), "fixture.guard_return"
        if self.finale_available and not state.cure_plan and not state.service_exit_open:
            return ("campus", self.game.slots.service_exits[state.goal_area]), "fixture.service_hatch"
        return None, ""

    def service_hatch(self, point):
        game, state = self.game, self.state
        if not state.service_exit_open:
            if not state.pack["key"]:
                game.notify("event.ward_need_key")
                return
            state.service_exit_open = True
            state.service_verified = True
            game.notify("event.service_verified")
            game.sound("quest")
            return
        area = state.goal_area
        game.travel(area, point, game.slots.service_entries[area], game.rooms[area].hit, area + "/service")

    def toggle_service_door(self):
        game, state = self.game, self.state
        if not self.finale_available or not state.service_verified or state.area not in ("campus", state.goal_area):
            return False
        slots = game.slots
        points = slots.service_exits if state.area == "campus" else slots.service_entries
        point = points[state.goal_area]
        if distance(state.position, point) > 46 or not visible(state.position, point, game.collides):
            return False
        state.service_exit_open = not state.service_exit_open
        game.notify("event.gate_opened" if state.service_exit_open else "event.gate_closed")
        return True

    def guard_option(self, key):
        state = self.state
        actor = state.actors[key]
        if key == state.guard_companion and actor.status == "holding":
            return ("guard_return/"+key,) if state.guard_state == "away" else ()
        if (not state.guard_companion and not state.cure_encounter_started and state.outbreak
                and actor.status == "joined" and actor.choice in ("join", "trust")
                and state.area in self.game.rooms
                and distance(state.position, self.game.rooms[state.area].entry) <= 128):
            return ("guard_wait/"+key,)
        return ()

    def crossing(self, origin, destination):
        state = self.state
        if state.guard_state == "waiting" and origin != destination:
            guard = state.actors.get(state.guard_companion)
            if guard and guard.area == origin:
                state.guard_state = "away"

    def assign_guard(self, action, key):
        game, state = self.game, self.state
        actor = state.actors[key]
        if (actor.area != state.area or distance(actor.position, state.position) > 64
                or action + "/" + key not in self.guard_option(key)):
            return
        if action == "guard_wait":
            state.guard_companion, state.guard_state = key, "waiting"
            actor.status = "holding"
            state.latched[state.area] = max(state.latched.get(state.area, 0), state.elapsed + 18)
            game.notify("event.guard_promise", person=game.actor_name(key))
        elif len(state.team) >= 2:
            game.notify("event.team_full")
        else:
            state.guard_state = "kept"
            actor.status, actor.choice = "joined", "join"
            actor.betrayal_checked = True
            game.notify("event.guard_kept", person=game.actor_name(key))

    def options(self):
        state = self.state
        options = []
        if state.service_exit_open:
            options.append("story_service_rescue")
        if state.service_exit_open and (self.helper or state.patient_zero or self.has_trolley):
            options.append("story_full_evacuation")
        if self.helper and not state.service_exit_open:
            options.append("story_helper_ward")
        if state.patient_zero:
            options.append("story_zero_ward")
            if state.cure_candidate:
                options.append("story_zero_rescue")
        else:
            options.append("story_open_front")
        return (*options, "story_back_to_cure", "leave")

    def start(self, action):
        game, state = self.game, self.state
        if state.cure_plan or action not in self.options():
            return
        if action == "story_full_evacuation":
            if "carrying_parcel" in state.event_progress:
                game.notify("event.drop_parcel_first")
                return
            state.use_cure()
            state.cure_carrier = self.helper or "player"
            state.cure_plan = "ward_stock"
        else:
            state.cure_plan = "ward"
        state.ward_route = WARD_ACTIONS[action]
        state.cure_protected_route = state.ward_route == "immune"
        if state.ward_route == "immune":
            game.start_cure_evacuation()
        game.notify("event.ward_reach_gate")

    def open_ward(self, point, *, force=False):
        game, state = self.game, self.state
        if state.ward_open:
            return
        if state.ward_route == "helper" and not self.helper:
            if not force:
                game.show("fixture.ward_release", "route.ward.helper_gone", ("story_force_ward", "leave"))
                return
            state.ward_route = "front"
        if state.ward_route == "service" and not state.service_exit_open:
            game.notify("event.service_closed")
            return
        support = self.helper or self.ting_an_lives or state.event_progress.get("bandage_sent")
        state.ward_open = True
        survivors = [("ward_guard", "guard")]
        if self.ting_an_lives:
            survivors.append((TING_AN, "resident"))
        if support:
            survivors.append(("ward_injured", "aide"))
        for index, (key, kind) in enumerate(survivors):
            actor = state.actors.get(key)
            identity = actor.identity if actor else index + 9
            state.actors[key] = Actor(kind, tuple(point), state.area, status="joined", choice="ward",
                                     identity=identity, betrayal_checked=True)
            regroup_companion(state.actors[key], point, index, game.collides)
        state.ward_survivors = [key for key, _ in survivors]
        if not support:
            state.actors["ward_injured"] = Actor("aide", tuple(point), state.area, status="sheltered")
        if state.ward_route == "front":
            room = game.rooms[state.area]
            cells = game.slots.walkable_cells(point, 18, game.collides)
            approaches = sorted((cell for cell in cells if 80 < distance(cell, point) < 205),
                                key=lambda cell: distance(cell, room.entry))
            selected = []
            for cell in approaches:
                if all(distance(cell, previous) > 39 for previous in selected):
                    selected.append(cell)
                if len(selected) == 4:
                    break
            for index, cell in enumerate(selected):
                state.actors[f"ward_chase_{index}"] = Actor("hunter", cell, state.area, status="hostile",
                                                           alerted=8, target="player", chasing=True)
        message = "event.ward_all_follow" if support else "event.ward_injured_stays"
        game.notify(message)

    def ending_at_exit(self):
        game, state = self.game, self.state
        if not state.ward_open:
            game.notify("event.ward_reach_gate")
            return None
        living = [key for key in state.ward_survivors if state.actors[key].status == "joined"]
        if any(state.actors[key].area != state.area or distance(state.actors[key].position, state.position) > 135
               for key in living):
            game.notify("event.wait_for_ward")
            return None
        if state.cure_plan == "ward_stock":
            if not state.cure_carrier:
                game.notify("event.need_cure_box")
                return None
            carrier = state.actors.get(state.cure_carrier)
            if carrier and (carrier.status != "joined" or carrier.area != state.area
                            or distance(carrier.position, state.position) > 120):
                game.notify("event.wait_for_carrier")
                return None
        state.ward_rescued = living
        if state.ward_route == "front":
            return BREACH_ENDING
        if not living:
            return "ward_lost"
        return WARD_STOCK_ENDING if state.cure_plan == "ward_stock" else WARD_ENDING
