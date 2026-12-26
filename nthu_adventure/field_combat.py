"""Attach the skill/weapon simulation to existing story actors in world coordinates.
Only survival.simulate moves the player and runs the regular infected AI.
"""
from pygame import Vector2
from . import graphics as pg, vfx_and_ui as ui
from .story_combat import CampusBattle, StoryCombat, PLAYBACK
from .campus_roguelike import snapshot, recover, pack, unpack, wave, update_pressure
from .outbreak_run import Enemy, Shot, Drop, Device, aim_at
from .survival import nearby_targets, Cache, visible, move, body

class FieldBattle(CampusBattle):
    def add_layout(self,entry):
        self.position=Vector2(entry)
        self.sources={}
        self.current_area=None
        self.regions={}

    def bound(self,point,margin=14): return Vector2(point)
    def move(self,position,motion,size=11):
        return move(position,motion,lambda rect:self.collision(rect) or any(o.colliderect(rect) for o in self.obstacles()))
    def wall_rebound(self,origin):
        for v in (Vector2(1,0),Vector2(-1,0),Vector2(0,1),Vector2(0,-1)):
            if self.blocked(origin+v*39,16):return -v
    def latch_door(self,origin):
        return min(self.doors,key=origin.distance_squared_to,default=None)
    def step_enemy(self,e,dt,crowd):
        if e.force.length_squared()>1:
            e.position=self.move(e.position,e.force*dt)
            e.force*=max(0,1-6*dt)
        e.slow=max(0,e.slow-dt)
        e.marked=max(0,e.marked-dt)
        e.hit=max(0,e.hit-dt)

    def stash(self):
        if self.current_area:
            self.regions[self.current_area]=dict(drops=[pack(d) for d in self.drops],
                devices=[pack(d) for d in self.devices],zones=self.zones)

    def sync(self,g):
        s=self.state
        self.position=Vector2(s.position)
        if s.area!=self.current_area:
            self.stash()
            self.current_area=s.area
            area=self.regions.get(s.area,{})
            self.drops=[unpack(Drop,d) for d in area.get("drops",())]
            self.devices=[unpack(Device,d) for d in area.get("devices",())]
            self.zones=area.get("zones",[])
            self.shots.clear()
            self.effects.clear()
            self.pickup=None
            self.heavy_windup=0
            self.swing={}
            self.pose={}
            self.queued=None
            self.incoming=None
            self.doors=[Vector2(p) for p in (g.slots.doors.values() if s.area=="campus" else
                [g.rooms[s.area].entry,*[r.approach for r in g.rooms[s.area].sections.values()]])]
        if s.sandbox:
            from .sandbox import scale_actors
            scale_actors(s)
        proxies={}
        for key,a in nearby_targets(s,s.area):
            if not a.infected or self.position.distance_squared_to(a.position)>700**2:continue
            if not a.max_hp:a.__post_init__()
            e=self.sources.get(key)
            if e is None:
                e=Enemy(a.kind,Vector2(),a.hp,0,0,a.max_hp,elite=a.elite)
            e.position=Vector2(a.position)
            e.uid=key
            for k in ("hp","stunned","windup","concealed","slow","marked"):
                setattr(e,k,getattr(a,k))
            proxies[key]=e
        self.sources=proxies
        self.enemies=list(proxies.values())
        self.case_carried=s.cure_carrier=="player"

    def commit(self):
        s=self.state
        s.position=tuple(self.position)
        for key,e in self.sources.items():
            a=s.actors.get(key)
            if not a or a.status=="gone": continue
            a.position=tuple(e.position)
            if e.hp<a.hp:
                a.hit_until=s.elapsed+2.35
                a.alerted=4
                a.windup=0
                a.throw_target=()
            a.hp=max(0,e.hp)
            a.stunned,a.slow,a.marked=e.stunned,e.slow,e.marked
            a.concealed=e.concealed
            if e.hp<=0:
                a.status="gone"
                if a.carried_key:
                    a.carried_key=False
                    s.caches.append(Cache(f"drop/{key}",s.area,a.position,"key",container="dropped_key"))
        if self.status=="result": s.death="bite" if self.reason=="infection" else "combat"

    def use_skill(self,index,point):
        if index<len(self.skill_order) and self.skill_order[index]=="return":
            for p in self.state.projectiles[:]:
                if p.area!=self.state.area or self.position.distance_to(p.position)>110+20*self.skills["return"]:continue
                if self.status!="battle" or self.skill_wait.get("return",0): return False
                if not self.line_clear(self.position,p.position):continue
                self.shots.append(Shot(Vector2(p.position),Vector2(p.velocity),14,ui.RED,p.remaining,"hostile",False))
                self.state.projectiles.remove(p)
        return super().use_skill(index,point)

class FieldCombat(StoryCombat):
    def __init__(self,g):
        super().__init__(g)
        self.animation=g.combat.animation
        self.page=""

    def bind(self,s):
        g=self.game
        self.page=""
        self.tab="skill"
        self.selection=""
        if not s.sandbox and not s.event_progress.get("pool_locked"):
            s.unlocked=list(dict.fromkeys([*s.unlocked,*g.unlocks.data["unlocked"]]))
            s.event_progress["pool_locked"]=True
        g.remember_skills(s,s.combat_build.get("skills",{}))
        if s.boss_save:g.remember_skills(s,s.boss_save["build"].get("skills",{}))
        self.run=r=FieldBattle(s,"field",g.outbreak.progress,g.collides,Vector2(s.position))
        data=s.field_save
        r.regions=data.get("regions",{})
        r.clock=data.get("clock",0.)
        r.choice_index=data.get("choice_index",-1)
        r.choices=data.get("choices",[])
        if r.choices:
            r.status="upgrade"
            r.offer=[("skill",k) for k,_,_ in r.choices]
        if "rng" in data:
            v,seq,gauss=data["rng"]
            r.rng.setstate((v,tuple(seq),gauss))
        r.sync(g)
        r.pose=data.get("pose",{})
        r.swing=data.get("swing",{})
        r.validate_offer()
        if not r.skills and not r.choices and not s.pending_fight and "manifest" in s.observations:
            self.handoff(s.goal_area,legacy=True)

    def handoff(self,place,legacy=False):
        r=self.run
        if r.skills or r.choices:return
        s=r.state
        r.sync(self.game)
        s.event_progress["handoff"]=dict(place=place,area=s.area,position=list(s.position),
            sent=s.event_progress.get("bandage_sent",False),legacy=legacy)
        r.make_offer()
        self.game.sound("quest")

    def safe_room(self):
        s=self.run.state
        return s.area!="campus" and not any(a.infected for _,a in nearby_targets(s,s.area))

    def save(self,state):
        if self.run is None or state is not self.run.state:return
        r=self.run
        r.stash()
        state.combat_build=snapshot(r)
        state.field_save=dict(regions=r.regions,clock=r.clock,pose=r.pose,swing=r.swing,choices=r.choices,choice_index=r.choice_index,rng=r.rng.getstate())

    def encounter(self,key):
        s=self.game.run_state
        if s.pending_fight==key:s.pending_fight=""
        if key in s.cleared_fights:return
        s.cleared_fights.append(key)
        if s.outbreak:wave(self.game,key,5 if key=="opening" else 3)
        self.run.sync(self.game)
        self.game.scene="play"
        if key=="opening":
            self.game.announce_infection_phase()
            self.message("左鍵揮擊　右鍵重擊　空白鍵閃避　先找到目擊者","LMB swing · RMB heavy · Space dodge · Find the witness")
        self.game.store.save(s)

    def message(self,zh,en):
        self.game.toast=self.t(zh,en)
        self.game.toast_until=pg.time.get_ticks()+4800

    def aim(self,mouse):
        g=self.game
        s=g.run_state
        floor=g.first_floors.get(s.area)
        if floor:return floor.move_direction(Vector2(mouse)-floor.origin)/floor.scale
        if s.area!="campus":return Vector2(mouse)
        return Vector2(mouse)+g.world.camera_for(*s.position).topleft

    def directed(self, **action):
        s = self.run.state
        s.facing = self.game.attack_facing(s.facing)
        return self.run.directed_action(s.facing, self.game.attack_vector(s.facing), **action)

    def attack(self,mouse,button,tap=True):
        r=self.run
        if self.page or r.status!="battle" or r.state.riding:return
        if r.state.cure_carrier=="player":
            self.game.notify("event.drop_cure_first")
            return
        if tap:r.sync(self.game)
        if self.directed(heavy=button==3,tap=tap):
            r.state.alarm+=1.7
            r.commit()


    def choose(self,index):
        r=self.run
        first=not r.skills
        r.choose(index)
        if first and r.skills:
            s=r.state
            s.event_progress["first_skill"]=r.skill_order[0]
            s.event_progress["trial_until"]=r.clock+5
            wave(self.game,"trial",3)
            r.sync(self.game)
            r.safe=max(r.safe,1.5)
            self.message("按 Q 試用「"+self.name(ui.ALL[r.skill_order[0]])+"」　WASD 控制方向","Face with WASD, then press Q to try your new skill.")
        self.game.remember_skills(self.run.state,self.run.skills)
        self.game.store.save(self.run.state)

    def key(self,key):
        g,r=self.game,self.run
        s=r.state
        nums=(pg.K_1,pg.K_2,pg.K_3)
        if self.page:
            if key in (pg.K_ESCAPE,pg.K_k,pg.K_b):self.page=""
            return True
        if r.status=="upgrade":
            if key in nums:self.select_upgrade(nums.index(key))
            elif key in (pg.K_RETURN,pg.K_KP_ENTER):self.confirm_upgrade()
            return True
        if key==pg.K_k:
            self.page="bag"
            return True
        if not s.outbreak or s.infection_until:return False
        r.sync(g)
        if key in (pg.K_f,pg.K_RETURN) and r.pickup and r.pickup in r.drops:
            target = g.nearest()
            if target and g.is_story_target(*target[:2]):
                return False
            r.collect(r.pickup)
            return True
        if s.riding:return False
        nums=(pg.K_q,pg.K_e,pg.K_c)
        if key in nums:
            if nums.index(key)>=len(r.skill_order):return True
            if s.cure_carrier=="player":
                g.notify("event.drop_cure_first")
                return True
            if self.directed(skill=nums.index(key)):
                ui.audio(g,r)
                s.alarm+=3
            # The cooling slot flashes without covering the mission text.
        elif key==pg.K_SPACE:
            d=g.movement_input()[0]
            floor=g.first_floors.get(s.area)
            if floor:d=floor.move_direction(d)
            r.dodge(d or g.attack_vector(s.facing))
        elif key in (pg.K_z,pg.K_x):
            r.use_tool(int(key==pg.K_x),self.aim(g.mouse()))
        elif key==pg.K_t:
            super().key(key)
        else:return False
        r.commit()
        ui.audio(g,r)
        return True

    def tick(self,dt):
        r,g=self.run,self.game
        s=r.state
        r.sync(g)
        if s.infection_until: return
        if g.director.follow():return
        if g.desktop and not g.phone.app and any(g.desktop.buttons):
            mouse=g.mouse()
            if g.canvas.get_rect().collidepoint(mouse) and not any(rect.collidepoint(mouse) for rect in g.attack_blockers) and not any(rect.collidepoint(mouse) for rect,_,_ in g.buttons):
                self.attack(mouse,3 if g.desktop.buttons[2] else 1,tap=False)
        update_pressure(g,dt)
        r.step(dt,(0,0),r.position+g.attack_vector(s.facing)*225)
        r.commit()
        ui.audio(g,r)
        if r.status=="upgrade":g.store.save(s)

    def paint(self,project,mouse):
        r=self.run
        s=r.state
        if s.area!=r.current_area:r.sync(self.game)
        for d in r.drops:
            p=project(d.point)
            if not self.canvas.get_rect().collidepoint(p):continue
            pg.draw.polygon(self.canvas,ui.GOLD,[p+(0,-9),p+(5,-3),p+(0,3),p+(-5,-3)])
        for d in r.devices:
            p=project(d.point)
            pg.draw.rect(self.canvas,ui.MINT,(p.x-18,p.y-7,36,9))
        for shot in r.shots:
            point = project(shot.point)
            if not self.canvas.get_rect().inflate(100,100).collidepoint(point):
                continue
            if shot.style == "deflect":
                ui.draw_deflect(self.animation,self.canvas,point,project(shot.point+shot.velocity)-point)
            else:
                pg.draw.circle(self.canvas,shot.tint,point,5)
        for e in r.effects:
            if e.kind in ("skill_frost","skill_slam","skill_pulse","skill_gravity","chalk","mend","skill_spores","ring"):continue
            p=project(e.point)
            if not self.canvas.get_rect().inflate(440,440).collidepoint(p):continue
            t=1-e.lifetime/e.duration
            d=project(e.point+e.direction)-p
            scale=d.length()
            if e.kind in ("slash","sparks","skill_arc"):p.y-=26
            if e.kind=="number":self.game.words(e.text,p-(0,66+26*t),17,e.color,True,"center")
            elif e.kind.startswith("skill_"):
                self.animation.frame(self.canvas,e.kind,p,e.size*scale,t,d if e.kind not in ("skill_fire","skill_plasma") else None)
            elif e.kind in PLAYBACK:
                name,mult=PLAYBACK[e.kind]
                self.animation.frame(self.canvas,name,p,e.size*mult*scale,t,d)
        ui.feedback(self.game,r,project)

    def hud(self,mouse):
        g,r=self.game,self.run
        s=r.state
        if s.outbreak and not self.page and r.status!="upgrade":
            ui.slots(self,20,638)
            ui.tools(self,("Z","X"))
            if r.pickup:g.words(self.t("F  拾取","F  Take"),(640,542),17,ui.GOLD,True,"center")
            if s.boss_plan.get("tracking"):
                pos=s.boss_plan["target"] if s.area=="campus" else g.rooms[s.area].entry
                floor=g.first_floors.get(s.area)
                if floor:
                    p=floor.point(pos)
                    d=aim_at(p-floor.point(s.position))
                elif s.area != "campus":
                    p=Vector2(pos)
                    d=aim_at(p-s.position)
                else:
                    camera=g.world.camera_for(*s.position)
                    origin=Vector2(s.position)-camera.topleft
                    delta=Vector2(pos)-s.position
                    d=aim_at(delta)
                    p=origin+d*min(241,delta.length())
                pg.draw.polygon(self.canvas,ui.RED,[p+d*16,p+d.rotate(120)*10,p+d.rotate(-120)*10])
                g.words(self.t("追蹤","Track"),p+(0,20),15,ui.TEXT,True,"center")
        if self.page=="bag":
            g.buttons.clear()
            self.draw_bag(mouse)
        elif r.status=="upgrade":self.draw_upgrade(mouse)

