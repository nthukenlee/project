"""Per-expedition settings. Only validated plain values enter saves."""
from random import Random
from dataclasses import replace
from .vfx_and_ui import ALL

WEATHERS = ("clear","cloud","rain","storm","fog","snow")
TABS = (("殭屍","Infected"),("生存","Survival"),("配裝","Loadout"),("首領","Boss"),("天氣","Weather"))
LIMITS = {
    "density": (25,300), "hp": (25,300), "damage": (0,250), "speed": (50,175),
    "vision": (25,200), "hearing": (25,200), "xp": (0,300), "cooldown": (25,200),
    "boss_hp": (25,300), "boss_damage": (0,250), "tell": (50,300), "recovery": (50,200),
}
CHOICES = {
    "hunger": (100,150,200,0,50), "thirst": (100,150,200,0,50), "infection": (True,False),
    "trial": (False,True), "start": ("story","custom"),
    "sky": ("auto","fixed","cycle"), "fixed": WEATHERS,
    "rate": (100,50,200), "light": ("auto","day","dusk","night"),
    "effects": (100,150,0), "visual": (100,140,55),
}
ITEMS = ("food","water","bandage")
for item in ITEMS:
    CHOICES[item] = (100,150,50)
    CHOICES["initial_"+item] = (0,1,2,3)

def validated(data=None):
    data = data if isinstance(data,dict) else {}
    cfg = {}
    for key,(low,high) in LIMITS.items():
        value = data.get(key,100)
        cfg[key] = max(low,min(high,value)) if type(value) is int else 100
    for key,values in CHOICES.items():
        value = data.get(key)
        cfg[key] = value if value in values else values[0]
    cycle = data.get("cycle")
    cfg["cycle"] = [w for w in WEATHERS if isinstance(cycle,list) and w in cycle] or list(WEATHERS)
    ranks = data.get("skills")
    cfg["skills"] = dict([(k,v) for k,v in ranks.items() if k in ALL and type(v) is int and 1<=v<=3][:3]) if isinstance(ranks,dict) else {}
    return cfg

def configure(state, data, slots, available):
    cfg = state.sandbox = validated(data)
    state.unlocked = list(ALL) if cfg["trial"] else [k for k in available if k in ALL]
    if cfg["start"]=="custom":
        ranks = {k:v for k,v in cfg["skills"].items() if k in state.unlocked}
        state.combat_build.update(skills=ranks,skill_order=list(ranks))
    rng = Random(f"sandbox/{state.seed}")
    for item in ITEMS:
        state.pack[item] = cfg["initial_"+item]
        stores = [c for c in state.caches if c.item==item]
        change = round(len(stores)*(cfg[item]-100)/100)
        if change < 0:
            for cache in rng.sample(stores,-change):
                cache.item = ""
        elif change:
            empty = [c for c in state.caches if not c.item and c.area!="campus"]
            for cache in rng.sample(empty,min(change,len(empty))):
                cache.item = item
    # Keep plot characters, key carriers, gate guards and scripted mutations intact.
    base = [k for k,a in state.actors.items() if k.startswith("enemy_") and not a.carried_key and not a.guard_door]
    extra = round(len(base)*cfg["density"]/100)-len(base)
    if extra<0:
        for key in rng.sample(base,-extra):
            del state.actors[key]
    elif extra and slots and base:
        points = list(slots.reachable)
        rng.shuffle(points)
        occupied = [a.position for a in state.actors.values() if a.area=="campus"]+[state.position]
        for point in points:
            x,y = point
            if any((x-u)**2+(y-v)**2<68**2 for u,v in occupied):
                continue
            src=state.actors[rng.choice(base)]
            state.actors[f"extra_{extra}"]=replace(src,position=tuple(point),home=tuple(point))
            occupied.append(point)
            extra-=1
            if not extra:break
    if cfg["sky"]=="fixed":
        state.weather_kind = cfg["fixed"]
    if cfg["sky"]=="cycle" and state.weather_kind not in cfg["cycle"]:
        state.weather_kind = cfg["cycle"][0]
    state.weather_until = state.elapsed + state.weather_duration()
    scale_actors(state)

def scale_actors(state):
    if not state.sandbox:return
    for a in state.actors.values():
        if a.infected and not a.scaled:
            if not a.max_hp:a.__post_init__()
            a.max_hp *= state.factor("hp")
            a.hp *= state.factor("hp")
            a.scaled = True
