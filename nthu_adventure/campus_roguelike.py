"""Rules shared by the main story, persistent outdoor combat and boss instances."""
from dataclasses import dataclass, fields
from random import Random
from uuid import uuid4
from pygame import Vector2
from .outbreak_content import SKILLS
from .outbreak_run import Enemy, Shot, Drop, Device, Effect
from .vfx_and_ui import EXTRA, ALL

@dataclass(frozen=True)
class Rules:
    damage: float
    density: float
    supplies: float
    alert: float
    hearing: float
    evac: int
    tell: float
    recovery: float
    combos: bool=False

MODES={
    "normal":Rules(1,1,1,1,1,180,1,1),
    "story":Rules(.57,.62,1.55,.62,.81,300,1.46,1.24),
    "nightmare":Rules(1.26,1.48,.65,1.42,1.22,114,.86,.74,True)
}

class SkillUnlockManager:
    def __init__(self,store):
        self.store=store
        self.data=store.read("save_data",dict) or {}
        self.data.setdefault("unlocked",list(EXTRA)[:2])
        self.data.setdefault("clears",0)
        self.data.setdefault("awards",{})
        self.data.setdefault("known",["counter"])

    @property
    def available(self):
        return list(dict.fromkeys(self.data["known"]+self.data["unlocked"]))

    def remember(self,skills):
        added=[k for k in skills if k in SKILLS and k not in self.data["known"]]
        if added:
            self.data["known"].extend(added)
            self.store.write("save_data",self.data)

    def on_game_clear(self,run_id):
        awards=self.data["awards"]
        if run_id not in awards:
            remaining=[s for s in EXTRA if s not in self.data["unlocked"]]
            key=Random(run_id).choice(remaining) if remaining else ""
            if key: self.data["unlocked"].append(key)
            self.data["clears"]+=1
            awards[run_id]=key
            self.store.write("save_data",self.data)
        return awards[run_id]

def initialize(state,mode,loadout=()):
    state.run_id=uuid4().hex
    state.difficulty=mode
    rule=MODES[mode]
    rng=Random(f"stores/{state.seed}")
    food=("food","water","bandage")
    supplies=[c for c in state.caches if c.item in food]
    if rule.supplies<1:
        for c in rng.sample(supplies,round(len(supplies)*(1-rule.supplies))):
            c.item=""
    elif rule.supplies>1:
        empty=[c for c in state.caches if not c.item and c.area!="campus"]
        for c in rng.sample(empty,min(len(empty),round(len(supplies)*(rule.supplies-1)))):
            c.item=rng.choice(food)
    state.combat_build.update(hp=100.,skills=dict.fromkeys(loadout,1),skill_order=list(loadout))

def wave(game,source,size):
    from .survival import Actor,body,visible
    state=game.run_state
    rng=Random(f"{state.seed}/{source}")
    count=round(size*MODES[state.difficulty].density)
    first=Vector2(state.position)
    for i in range(count):
        key=f"wave_{source}_{i}"
        if key in state.actors: continue
        for attempt in range(120 if source=="trial" else 52):
            p=first+Vector2(rng.uniform(78,156) if source=="trial" else rng.uniform(118,302),0).rotate(rng.randrange(360))
            if game.collides(body(p)) or not visible(first,p,game.collides): continue
            elite=i==0 and source not in ("opening","trial")
            kind=rng.choice(("hunter","hunter","stalker","thrower"))
            state.actors[key]=Actor(kind,tuple(p),state.area,status="hostile",elite=elite,
                                    cooldown=.9+i*.14,alerted=5,linger=5,last_seen=tuple(first))
            break

def update_pressure(game,dt):
    state=game.run_state
    rules=MODES[state.difficulty]
    if state.evac_until and state.elapsed>=state.evac_until:
        state.evac_until=0
        state.alarm=100
        state.event_progress["late_evac"]=True
        game.field.message("撤離逾時，屍潮逼近！出口仍可通行","Horde incoming! The exit is still open.")
    noise=1.7 if game.running else .45 if game.crouching else 1
    state.alarm+=dt*rules.alert*noise*(1.9 if state.evac_until else 1.05)
    if state.alarm>=100:
        state.hordes+=1
        state.alarm=0
        wave(game,str(state.hordes),6)
        game.sound("warning")
        game.field.message("屍潮接近，留意退路","Horde approaching. Watch your escape route.")
    if state.area=="campus" and "road_supply" not in state.event_progress and state.elapsed-state.outbreak_at>25:
        from .survival import Cache
        p=game.slots.near(Vector2(state.position)+(104,-40))
        state.caches.append(Cache("road_supply","campus",tuple(p),"bandage",container="ground"))
        state.event_progress["road_supply"]="ready"
        game.field.message("附近有警報補給箱，開啟會引來殭屍","Alarmed supplies nearby. Opening attracts infected.")

def pack(obj):
    data={}
    for f in fields(obj):
        value=getattr(obj,f.name)
        if f.name in ("hit","linked") and (isinstance(value,set) or f.name=="linked"): continue
        data[f.name]=list(value) if isinstance(value,Vector2) else value
    return data

def unpack(cls,data):
    return cls(**{k:Vector2(v) if k in ("point","direction","position","force","target",
                  "dash_direction","velocity","origin") else v for k,v in data.items()})

BUILD=("hp infection level xp scrap weapon weapon_level ammo ammunition skills tools charges skill_order "
       "tool_order gear owned_gear skill_wait dodge_wait tool_wait attack_wait mods offers_seen rush kills").split()

def snapshot(run):
    return {**{k:getattr(run,k) for k in BUILD},"weapons":sorted(run.weapons)}

def migrate(state,build):
    # Older safe rooms granted the entire collection. Keep ranks outside the active run.
    skills=build.get("skills",{})
    order=list(dict.fromkeys(k for k in [*build.get("skill_order",[]),*skills] if k in skills and k in ALL))
    if len(skills)>3:
        state.event_progress.setdefault("archive_ranks",{}).update(skills)
    build.update(skill_order=order[:3],skills={k:skills[k] for k in order[:3]})

def recover(run,build):
    migrate(run.state,build)
    for k in BUILD:
        if k in build: setattr(run,k,build[k])
    run.weapons=set(build.get("weapons",[run.weapon]))
    run.weapons.add(run.weapon)

EXTRA_STATE=("wave pending spawn_wait break_time boss_started boss_defeated clock status offer "
             "choices safe heavy_windup bonus_counter chain chain_time").split()
TYPES=dict(enemies=Enemy,shots=Shot,devices=Device,drops=Drop,effects=Effect)
def checkpoint(run):
    data={k:getattr(run,k) for k in EXTRA_STATE}
    data.update(choice_index=run.choice_index,pose=run.pose,swing=run.swing,build=snapshot(run),position=list(run.position),look=list(run.look),
                committed_aim=list(run.committed_aim),rng=run.rng.getstate(),zones=run.zones)
    for k in TYPES:
        data[k]=[pack(o) for o in getattr(run,k)]
    data['contacts']=[[i for i,e in enumerate(run.enemies) if e in s.hit] for s in run.shots]
    return data

def restore(run,data):
    recover(run,data["build"])
    run.pose=data.get("pose",{})
    run.swing=data.get("swing",{})
    for k in EXTRA_STATE: setattr(run,k,data[k])
    for k in ("position","look","committed_aim"): setattr(run,k,Vector2(data[k]))
    for k,cls in TYPES.items(): setattr(run,k,[unpack(cls,d) for d in data[k]])
    for s,indices in zip(run.shots,data.get("contacts",())):
        s.hit.update(run.enemies[i] for i in indices)
    run.zones=data["zones"]
    run.choice_index=data.get("choice_index",-1)
    run.validate_offer()
    v,seq,g=data["rng"]
    run.rng.setstate((v,tuple(seq),g))

class Growth:
    def prepare(self,state):
        self.state=state
        self.rules=MODES.get(state.difficulty,MODES["normal"])
        self.mods={}
        self.offers_seen=0
        self.choice_index=-1
        self.choices=[]
        self.zones=[]
        self.rush=0.
        self.shock=None
        self.trauma=False
        self.pool=list(dict.fromkeys([*SKILLS,*(k for k in state.unlocked if k in ALL)]))
        self.last_hp=100.
        self.last_stamina=state.stamina

    @property
    def xp_target(self): return min(22,5+2*self.level)

    @property
    def dodge_cost(self):
        return 22 if "light" in self.state.traits else 28

    def dodge(self, direction):
        if self.state.stamina < self.dodge_cost or self.heavy_windup or self.swing.get("heavy"):
            return False
        if not super().dodge(direction):
            return False
        self.state.stamina -= self.dodge_cost
        if "stiff" in self.state.traits:
            self.dodge_wait += .30
        return True

    def hurt_player(self,damage,bite=0):
        if self.state.creator:
            return
        old=self.hp
        if "frail" in self.state.traits:
            damage *= 1.10
        super().hurt_player(damage*self.rules.damage,0 if self.state.patient_zero else bite*self.rules.damage)
        if self.hp<old: self.trauma=True

    def hurt_enemy(self,enemy,damage,force,color):
        alive=enemy.hp>0
        if "fighter" in self.state.traits:
            damage *= 1.12
        if self.state.weather=="fog" and self.state.area=="campus" and self.rng.random()<.2:
            damage*=1.55
        if enemy.boss=="porter" and enemy.phase==1: damage*=.82
        super().hurt_enemy(enemy,damage,force,color)
        if alive and damage>0:
            self.freeze=max(self.freeze,.024)
            if not self.active_skill and "outbreak_hit" not in self.sfx:self.sfx.append("outbreak_hit")
        if alive and enemy.hp<=0:
            xp=next((d for d in reversed(self.drops) if d.kind=="xp"),None)
            if xp:
                self.xp+=xp.value
                self.drops.remove(xp)
            if enemy.boss: self.shock=(enemy.position.copy(),self.look.copy())

    def advance_level(self):
        if (self.arena.boss or self.skills and self.clock>=self.state.event_progress.get("trial_until",0)):
            super().advance_level()

    def learn(self,kind,key):
        if kind=="skill" and key not in self.skills and len(self.skills)>=3:return
        super().learn(kind,key)

    def make_offer(self):
        rng=Random(f"{self.state.seed}/draft/{self.offers_seen}/{self.level}")
        self.offers_seen+=1
        owned=sorted(self.skills)
        new=sorted(set(self.pool)-set(owned)) if len(owned)<3 else []
        if not owned:
            # The first choice must work on an ordinary infected in open space.
            new=[k for k in new if k not in ("wall","latch","return","relay")]
        rank=[k for k in owned if self.skills[k]<3]
        self.choice_index=-1
        self.choices=[]
        for i in range(3):
            rarity=rng.choices([1,2,3],[64,29,7])[0]
            if new and (i==0 or not owned):
                key=rng.choice(new)
                new.remove(key)
                kind="learn"
            elif rank and i==1:
                key=rng.choice(rank)
                kind="rank"
            else:
                key=rng.choice(owned)
                allowed=["haste"]
                if key in ("frost","fire","gravity","plasma"): allowed+=["radius"]*3
                if key=="arc": allowed+=["jumps"]*3
                if key in ("frost","rush"): allowed+=["duration"]*3
                kind=rng.choice(allowed)
                used={(a,b) for a,b,_ in self.choices}
                if (key,kind) in used:
                    key,kind=rng.choice([(a,"haste") for a in owned if (a,"haste") not in used] or [(key,kind)])
                    if [key,kind,rarity] in self.choices:
                        rarity=next(n for n in (1,2,3) if [key,kind,n] not in self.choices)
            self.choices.append([key,kind,rarity])
        self.offer=[("skill",k) for k,_,_ in self.choices]
        self.status="upgrade"

    def validate_offer(self):
        for i,choice in enumerate(self.choices):
            k,kind,tier=choice
            if k not in self.skills and self.skills and (kind!="learn" or len(self.skills)>=3):
                k=self.skill_order[i%len(self.skill_order)]
                self.choices[i]=[k,"rank" if self.skills[k]<3 else "haste",tier]
        if self.choices:self.offer=[("skill",k) for k,_,_ in self.choices]

    def choose(self,index):
        if self.status!="upgrade" or not 0<=index<len(self.choices): return
        key,kind,tier=self.choices[index]
        if key not in self.skills and len(self.skills)>=3:
            key=self.skill_order[index%3]
            kind="rank" if self.skills[key]<3 else "haste"
        if kind in ("learn","rank"): self.learn("skill",key)
        else:
            mods=self.mods.setdefault(key,{})
            mods[kind]=mods.get(kind,0)+tier
        self.status="battle"
        self.choice_index=-1
        self.choices=[]
        self.offer=[]

    def advance_waves(self,dt):
        if self.arena.boss: super().advance_waves(dt)

