"""Resolve once for the current narrative branch, never on each redraw."""
from random import Random
from pygame import Vector2, Rect
from .expedition import EVENTS, OUTDOOR_POINTS
from .constants import TILE
from .outbreak_content import BOSSES
from . import graphics as pg

ROSTER={
    "mimic":(("背著喇叭的人","The one with the speakers"),("錄音誘餌 · 雙側包抄","False call · surround")),
    "porter":(("拖推車的人","The one dragging the cart"),("器材橫掃 · 近身衝撞","Equipment sweep · charge")),
    "zhe":(("紅外套的男生","The boy in red"),("連續突進 · 擴散衝擊","Double lunge · impact")),
    "spore":(("背上長菇的人","The one covered in fungi"),("擴散孢霧 · 殘留毒池","Spore fog · toxic pools")),
}
CAMPAIGN_BOSSES=BOSSES.copy()
CAMPAIGN_BOSSES["spore"]=(*ROSTER["spore"][0],"brute",400,(169,211,94),ROSTER["spore"][1])
PATTERNS={
    "mimic":(("call","signal"),("signal","call","double")),
    "porter":(("rack","dash"),("rack","sweep","double")),
    "zhe":(("dash","double","ring"),("double","breach","ring")),
    "spore":(("pool","ring"),("pool","call","pool","ring"))
}

SIGHTINGS={
    "mimic":(("廣播裡的人","The voice on the radio"),("一直喊救命的人","The one calling for help")),
    "porter":(("推病床的人","The one pushing a bed"),("戴工地帽的人","The one in the hard hat")),
    "zhe":(("一直追車的男生","The boy chasing the van"),("掛著學生證的男生","The one with a student ID")),
    "spore":(("背上開花的人","The one with flowers on their back"),("躲在霧裡的人","The one hiding in the mist"))
}
TELLS={
    "pool":("地上有毒，離開霧圈","Leave the spore cloud"),
    "signal":("摀住耳朵，離開聲源","Move away from the sound"),
    "call":("有人循聲靠近","The call is drawing them in"),
    "rack":("避開推車的路線","Sidestep the carts"),
    "sweep":("推車橫過走道","Cart crossing the aisle"),
    "double":("連衝兩次，留好退路","Two lunges. Save a dodge"),
    "dash":("側身閃過衝撞","Sidestep the charge"),
    "ring":("拉開距離，穿過空隙","Step back and weave through"),
    "breach":("門後還有人","More infected behind the door")
}

class BossDirector:
    def __init__(self,game):
        self.game=game

    def identity(self,state):
        p=state.boss_plan
        if p.get("echo"):return p["name"]
        boss=p["boss"]
        if boss=="zhe" and "empty_case" in state.observations and "echo_log" in state.observations:
            p["recognized"]=True
            p["name"]=["阿哲","A-Zhe"]
        return p.get("name",ROSTER[boss][0])

    def plan(self,state,stage,action):
        if state.boss_plan and state.boss_plan["stage"]==stage:
            return state.boss_plan
        outside=state.area=="campus"
        place=state.goal_area if outside else state.area
        record=state.encounters.get(place)
        if outside and record is None:
            choices=[(Vector2(pos)*TILE-Vector2(state.position),state.encounters[k])
                     for k,pos in OUTDOOR_POINTS.items() if k in state.encounters]
            if choices: record=min(choices,key=lambda pair:pair[0].length_squared())[1]
        event=record.event if record else stage
        outcome=record.outcome if record else ""
        activity=EVENTS.get(event,{}).get("activity","")
        rng=Random(f"{state.seed}/{stage}/{place}/{state.area}/{event}/{action}/{outcome}/{state.team}")
        weights=[2,1 if outside else 3,3 if outside else 1,2]
        if activity in ("verify","list_check","sound_decoy","recruit"): weights[0]+=4
        if activity in ("barricade","work","seal_door","parcel"): weights[1]+=4
        if activity in ("escort","evacuate","divert","rescue_bat"): weights[2]+=4
        if activity in ("bite_leave","shelter","storm","first_aid"): weights[3]+=4
        if action=="story_confront": weights[0]+=3
        if action=="story_skip_exit": weights[2]+=3
        for i,k in enumerate(ROSTER):
            if k in state.boss_history: weights[i]=0
        boss=rng.choices(list(ROSTER),weights if any(weights) else None)[0]
        state.boss_plan=dict(stage=stage,event=event,place=place,action=action,boss=boss,
            start_area=state.area,start=list(state.position),pattern=rng.randrange(3),
            seed=rng.randrange(2**30),pursuit=stage=="echo_log" and action!="story_primary",
            phase=1,tracking=False,second=False)
        p=state.boss_plan
        p["activity"]=activity
        p["witness"]=record.actor_id if record else ""
        p["outcome"]=outcome
        p["origin_place"]=place
        p["name"]=list(ROSTER[boss][0])
        if activity in ("verify","sound_decoy","rescue_bat","evacuate","first_aid","list_check"):
            p["name"]=list(SIGHTINGS[boss][0])
        elif activity in ("barricade","escort","seal_door","work","recruit","shelter") and boss!="spore":
            p["name"]=list(SIGHTINGS[boss][1])
        if boss=="spore" and outside and state.weather=="fog":p["name"]=list(SIGHTINGS[boss][1])
        if boss=="spore" and p["name"]==list(ROSTER[boss][0]) and outside:p["name"]=list(SIGHTINGS[boss][0])
        previous=state.event_progress.get("previous_survivor")
        if stage=="lock_log" and previous and previous["skills"]:
            p.update(echo=previous,name=[previous["name"]]*2,boss="mimic",pursuit=False)
        self.identity(state)
        p["supply"]="bandage" if activity in ("first_aid","shelter","rescue_bat") or action=="story_prepare_exit" else "chalk" if outside else "bandage"
        return p

    def terrain(self,plan,entry,collision):
        if "cover" in plan: return plan["cover"]
        if self.game.run_state.area != "campus" and plan.get("furniture"):
            plan.update(cover=[], material="cabinet")
            return plan["cover"]
        rng=Random(plan["seed"]+int(plan["second"]))
        outside=self.game.run_state.area=="campus"
        covers=[]
        doors=self.game.combat
        plan["material"]="timber" if outside and plan["place"] in ("trail_lake","trail_lawn","trail_south_walk") else "road" if outside else "cabinet"
        for attempt in range(270):
            w=78 if outside else 40 if attempt<120 else 30
            r=Rect(rng.randint(135,1085),rng.randint(186,538),w,21 if outside else 16)
            if r.inflate(190,136).collidepoint(entry): continue
            if any(r.inflate(196,142).colliderect(o) for o in covers):continue
            if collision(r.inflate(44,36) if outside else r.inflate(120,120)): continue
            if not outside and r.inflate(94,80).collidepoint(doors.to_screen(self.game.rooms[self.game.run_state.area].entry)):continue
            covers.append(list(r))
            if len(covers)>=(4 if outside else 1):break
        plan["cover"]=covers
        return covers

    def retreat(self,battle,boss):
        g=self.game
        s=g.run_state
        plan=s.boss_plan
        if not plan["pursuit"] or plan["second"]: return False
        start=g.slots.doors.get(s.area,s.position)
        point=g.slots.near(Vector2(start)+(240,175))
        plan.update(target=list(point),tracking=True,phase=2,hp=boss.hp,maximum=boss.max_hp)
        plan.pop("cover",None)
        plan.pop("furniture",None)
        plan.pop("kit",None)
        from .campus_roguelike import snapshot
        s.combat_build=snapshot(battle)
        s.boss_save={}
        s.pending_fight=""
        g.combat.run=None
        g.buttons.clear()
        g.field.bind(s)
        g.field.message("牠逃往校道，沿紅色標記追蹤","Follow the red marker to the campus road.")
        g.scene="play"
        g.store.save(s)
        return True

    def follow(self):
        g=self.game
        s=g.run_state
        plan=s.boss_plan
        if not plan.get("tracking") or s.area!="campus":return False
        if Vector2(s.position).distance_to(plan["target"])>86:return False
        plan.update(tracking=False,second=True,place="campus")
        return g.combat.start(plan["stage"],plan["action"])

def draw_cover(surface,props,indoor=False,material="road"):
    for r in props:
        x,y,w,h=r
        pg.draw.ellipse(surface,(17,23,22,111),(x-4,y+h-8,w+16,14))
        if indoor:
            # Cabinets fallen across the oblique corridor.
            a=Vector2(x+9,y-10)
            b=a+(w-9,14)
            c=b+(-9,12)
            d=a+(-9,12)
            pg.draw.polygon(surface,(86,77,61),(d,c,c+(0,13),d+(0,13)))
            pg.draw.polygon(surface,(101,94,79),(c,b,b+(0,13),c+(0,13)))
            pg.draw.polygon(surface,(158,143,113),(a,b,c,d))
            pg.draw.line(surface,(190,174,138),d,c)
            for j in range(4):
                p=d.lerp(c,.18+j*.2)
                pg.draw.line(surface,(51,50,41),p+(0,3),p+(0,10),2)
            continue
        if material=="timber":
            for dx in (4,w-13):
                pg.draw.rect(surface,(50,42,37),(x+dx,y-4,7,24))
            for j in range(4):
                pg.draw.rect(surface,(98+j*13,75+j*11,55+j*9),(x+2*j,y+6-j*5,w,4))
                pg.draw.line(surface,(195,165,119),(x+3,y+6-j*5),(x+w,y+6-j*5))
            continue
        for px in (x+5,x+w-9):
            pg.draw.rect(surface,(55,57,49),(px,y-8,5,h+8))
            pg.draw.line(surface,(162,151,128),(px,y-8),(px,y+h-2))
        pg.draw.rect(surface,(78,69,55),(x,y-12,w,19))
        pg.draw.rect(surface,(179,139,79),(x,y-14,w,14))
        for i in range(0,w-10,16):
            pg.draw.polygon(surface,(57,53,44),((x+i,y),(x+i+6,y-14),(x+i+12,y-14),(x+i+6,y)))
        pg.draw.line(surface,(226,203,150),(x,y-14),(x+w-1,y-14))

