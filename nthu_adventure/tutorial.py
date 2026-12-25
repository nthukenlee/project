"""Replayable field manual. No campaign actor, inventory, RNG or save is used."""
from pygame import Vector2 as V
from . import graphics as pg, ink_hud as ink, field_notes as notes, vfx_and_ui as fx
from .survival import Run, FACING, facing
from .story_combat import CampusBattle, PLAYBACK, danger_disk, tell_progress, BOSS_COLORS
from .outbreak_run import Enemy, Progress
from .constants import WORLD_WIDTH, WORLD_HEIGHT

STEPS=("movement","supplies","navigation","strike","tools","draft","skills","dodge")
TABS=(("移動","Move"),("物資","Supplies"),("尋路","Explore"),("近戰","Melee"),
      ("急救與標記","Tools"),("升級","Upgrade"),("戰技","Skills"),("首領","Boss"))
YARD=pg.Rect(567,198,591,303)
WALK=YARD.inflate(-32,-118).move(0,22)
START=V(796,371)
SKILLS=("arc","frost","fire")
LESSONS={
    "strike":(("面向敵人再出手","Face your target"),
              ("用 WASD 轉向，放開後仍朝著同一方向。靠近感染者再揮棒。重擊起手較慢，出手前不能閃避。",
               "Face the target with WASD. Get close and swing. Heavy hits take longer to wind up and lock your dodge."),
              (("LMB","light","左鍵揮擊，打中一次","Land a light hit"),
               ("RMB","heavy","按右鍵重擊，打中一次","Land a heavy hit"))),
    "tools":(("先止血，再反擊","Patch up and mark"),
             ("繃帶能回復生命並降低感染。滑鼠指向感染者再丟粉筆袋，讓牠減速。標記期間，牠會多受 14% 傷害。",
              "Bandages restore HP and reduce infection. Aim at an infected with the mouse and throw chalk. Marked targets slow down and take 14% more damage."),
             (("Z","heal","使用繃帶，觀察生命與感染","Use a bandage"),
              ("X","mark","將粉筆袋丟向感染者","Mark a target with chalk"),
              ("LMB","exploit","趁標記還在時揮擊命中","Strike a marked target"))),
    "draft":(("三張卡，只帶走一張","Pick one of three"),
             ("主線接應時取得第一招，之後靠擊殺累積戰技經驗。每局最多三招，滿額後只會抽到升階或強化。這裡選的招式會放進下一課的 Q 欄。",
              "Get your first skill through the story. Kills then earn skill XP. After three skills, only upgrades appear. Your pick here goes in the next lesson Q slot."),
             (("1-3","pick","按數字或點選一張卡","Preview a card"),
              ("Enter","confirm","確認後，再前往下一課","Confirm your choice"))),
    "skills":(("把握出招距離","Chain your skills"),
              ("WASD 決定方向。閃電會連鎖，雨天能多跳兩次。冰霜凍住身邊的敵人，轟炸則在前方延遲引爆。空放也會進入冷卻。",
               "Aim with WASD. Lightning chains twice more in rain. Frost freezes nearby enemies. Fire strikes ahead after a delay. Missing still starts the cooldown."),
              tuple((key,"cast"+key,"","") for key in "QEC")),
    "dodge":(("離開紅圈","Escape the blast"),
             ("首領鎖定你腳下的位置後，注意紅圈與倒數。按住方向再按空白鍵離開範圍。閃避會耗體力，冷卻結束才能再用。",
              "The boss locks onto your feet. Hold a direction and press Space to leave the circle before the blast. Dodge costs stamina and has a cooldown."),
             (("Space","roll","預警時朝空地閃避","Dodge during the warning"),
              ("WASD","escape","躲過一次衝擊，保持無傷","Avoid the blast without taking damage"))),
}
BASE={
    "movement":(("WASD","move"),("Shift","sprint"),("Ctrl","crouch")),
    "supplies":(("F","search"),("Space","use")),
    "navigation":(("M","map"),("J","journal")),
}
GOLD=notes.STAMP
WHITE=notes.PEN
DIM=notes.GREY
JADE=ink.JADE
DARK=(12,24,25)

class Drill(CampusBattle):
    """Use the real swing, cooldown, item and boss hit tests inside a fenced yard."""
    def __init__(self,manual):
        self.manual=manual
        state=Run(41,tuple(START),outbreak=True,weather_kind="rain")
        state.combat_build={"skills":{},"skill_order":[]}
        super().__init__(state,"practice",Progress(),lambda rect:not WALK.contains(rect),START)
        self.look=V(1,0)
        self.heading="right"
        self.respawn=0.
        self.dodged=False
        self.cycle=.65
        if manual.page=="tools":
            self.hp=self.last_hp=55
            self.infection=25
        if manual.page=="draft":
            self.choices=[[k,"learn",1] for k in SKILLS]
            self.status="upgrade"
            if manual.chosen:self.choose(SKILLS.index(manual.chosen))
        if manual.page=="skills":
            first=manual.chosen or SKILLS[0]
            for skill in dict.fromkeys((first,*SKILLS)):self.learn("skill",skill)
        if manual.page=="dodge":
            self.enemies=[Enemy("hunter",V(1060,355),265,0,0,265,boss="mimic",facing="left")]
        elif manual.page!="draft":self.targets()

    def add_layout(self,entry):
        self.position=entry.copy()

    def targets(self):
        self.position=START.copy()
        self.heading="right"
        self.look=V(1,0)
        spots=[(858,371),(942,306),(1000,396)] if self.manual.page=="skills" else [(858,371)]
        self.enemies=[Enemy("hunter",V(p),90,0,0,90,facing="left") for p in spots]
        self.drops.clear()

    def advance_level(self):
        pass  # Training kills never open an unscheduled draft.

    def hurt_enemy(self,enemy,damage,force,color):
        hp=enemy.hp
        marked=enemy.marked
        super().hurt_enemy(enemy,damage,force,color)
        if hp<=enemy.hp:return
        amount=round(hp-enemy.hp)
        if self.manual.page=="strike":
            self.manual.check("heavy" if self.power_swing else "light")
        if self.manual.page=="tools" and marked:self.manual.check("exploit")
        self.manual.say(f"命中  ·  {amount} 傷害",f"Hit  ·  {amount} damage")

    def attack(self,direction,heavy):
        before=sum(e.hp for e in self.enemies)
        super().attack(direction,heavy)
        if before==sum(e.hp for e in self.enemies):
            self.manual.say("揮空了，靠近並面向敵人。","Missed. Get closer and face the target.")

    def step_enemy(self,e,dt,crowd):
        if not e.boss:
            for key in ("marked","stunned","slow","hit"):
                setattr(e,key,max(0,getattr(e,key)-dt))
            e.force.update(0,0)
            return
        if not e.windup:
            self.cycle-=dt
            if self.cycle<=0:
                self.dodged=False
                e.attack="signal"
                e.target=self.position.copy()
                e.windup=e.tell_duration=1.55
                self.sfx.append("tell_mimic")
            return
        e.windup=max(0,e.windup-dt)
        if not e.windup:
            before=self.hp
            self.boss_attack(e)
            self.cycle=1.55
            if self.hp<before:
                self.manual.say("被擊中了！紅圈出現後再閃避。","Hit! Wait for the warning before dodging.")
                self.hp=100
                self.infection=0
            elif self.dodged:
                self.manual.check("escape")
                self.manual.say("避開了！趁首領收招時反擊。","Clear! This is your opening to counter.")
            else:
                self.manual.say("成功走出範圍。下次試試空白鍵。","Safe on foot. Try Space next time.")

class Manual:
    def __init__(self,g):
        self.g=g
        self.chosen=""
        self.map_view="map"
        self.enter(0)

    @property
    def page(self):return STEPS[self.g.tutorial_page]

    def enter(self,index):
        self.g.tutorial_page=index
        self.message=None
        self.battle=Drill(self) if self.page in LESSONS else None
        if self.battle:self.g.combat.animation.load()
        self.g.buttons.clear()

    def check(self,key):
        if key not in self.g.tutorial_checks:
            self.g.tutorial_checks.add(key)
            self.g.sound("select")

    def say(self,zh,en):
        self.message=((zh,en),self.battle.clock+1.45)

    def choose(self,i):
        if self.battle.status!="upgrade":return
        self.battle.choice_index=i
        self.check("pick")
        self.g.tutorial_checks.discard("confirm")
        self.chosen=""

    def confirm(self):
        r=self.battle
        if r.status!="upgrade":return
        if r.choice_index<0:
            self.say("先按 1、2、3 或點選卡片。","Select a card first.")
            return
        r.choose(r.choice_index)
        self.chosen=r.skill_order[0]
        self.check("confirm")
        self.g.sound("quest")

    def retry(self):
        self.g.tutorial_checks.difference_update(row[1] for row in LESSONS[self.page][2])
        if self.page=="draft":self.chosen=""
        self.enter(self.g.tutorial_page)

    def key(self,key):
        g,r=self.g,self.battle
        if key==pg.K_r:
            self.retry()
            return
        if self.page=="draft":
            keys=(pg.K_1,pg.K_2,pg.K_3)
            if key in keys and r.status=="upgrade":self.choose(keys.index(key))
            return
        if self.page=="skills" and key in (pg.K_q,pg.K_e,pg.K_c):
            i=(pg.K_q,pg.K_e,pg.K_c).index(key)
            r.heading=g.attack_facing(r.heading)
            if r.directed_action(r.heading,V(FACING[r.heading]),skill=i):
                self.check("cast"+"QEC"[i])
            else:self.say("還在冷卻，先試另一招。","Cooling down. Try another slot.")
        elif self.page=="tools" and key in (pg.K_z,pg.K_x):
            i=int(key==pg.K_x)
            if r.use_tool(i,V(g.mouse())):
                self.check("mark" if i else "heal")
                if i:r.charges["chalk"]=3
            text,end=r.notice
            self.message=(tuple(line.replace("−","-") for line in text),end)
        elif self.page=="dodge" and key==pg.K_SPACE:
            direction=g.movement_input()[0] or V(FACING[r.heading])
            if r.dodge(direction):
                if r.enemies[0].windup:
                    self.check("roll")
                    r.dodged=True
                else:self.say("等紅圈出現再閃避。","Wait for the red circle.")
            else:self.say("確認體力和閃避冷卻。","Check stamina and dodge cooldown.")
        fx.audio(g,r)

    def click(self,mouse,button):
        if self.page in ("strike","tools") and YARD.collidepoint(mouse):
            r=self.battle
            r.heading=self.g.attack_facing(r.heading)
            r.directed_action(r.heading,V(FACING[r.heading]),heavy=button==3)

    def update(self,dt):
        r=self.battle
        if not r:return
        if self.page=="draft":
            r.clock+=dt
            return
        move,_,_=self.g.movement_input()
        if move:r.heading=facing(move)
        if r.dodge_wait<=.85:r.state.stamina=min(100,r.state.stamina+dt*11)
        r.step(dt,move,r.position+V(FACING[r.heading])*200)
        fx.audio(self.g,r)
        if not r.enemies:
            r.respawn+=dt
            if r.respawn>.85:
                r.targets()
                r.respawn=0.

    def draw(self,mouse):
        g,r=self.g,self.battle
        t=g.field.t
        tick=pg.time.get_ticks()
        g.draw_menu_backdrop(tick)
        g.shade((8,15,15,142))
        notes.paper(g,(65,35,1150,650))
        g.words(g.tr("ui.tutorial"),(110,61),30,WHITE,True)
        g.interface.mono(g.canvas,"NTHU   /   17:42",(337,82),14,GOLD,"midleft")
        g.words(t("練習不消耗物資，也不會改變存檔。","Practice uses no supplies and leaves your run untouched."),
                (1160,81),16,DIM,False,"midright")
        for i,(label,page) in enumerate(zip(TABS,STEPS)):
            x=108+i*134
            g.button((x,118,127,43),t(*label),"lesson/"+str(i),mouse,accent=i==g.tutorial_page)
            if self.complete(page):pg.draw.rect(g.canvas,JADE,(x+8,158,111,3))
        if self.page in BASE:
            title=g.tr("tutorial."+self.page+".title")
            text=g.tr("tutorial."+self.page+".text")
            exercises=[(k,name,g.tr("tutorial.practice."+name)) for k,name in BASE[self.page]]
        else:
            title,text,actions=LESSONS[self.page]
            title,text=t(*title),t(*text)
            exercises=[(k,name,t(zh,en)) for k,name,zh,en in actions]
            if self.page=="skills":
                exercises=[(k,name,g.field.name(fx.ALL[skill])) for (k,name,_),skill in zip(exercises,r.skill_order)]
        g.fit_words(title,(116,201),28,418,GOLD,True)
        g.lines(text,(116,254),17,416,WHITE)
        for i,(key,name,caption) in enumerate(exercises):
            y=414+i*49
            done=name in g.tutorial_checks
            g.interface.keycap(g.canvas,key,(116,y,68,31),selected=done)
            g.fit_words(caption,(201,y+15),17,290,JADE if done else WHITE,True,"midleft")
            if done:
                pg.draw.lines(g.canvas,JADE,False,[(507,y+15),(513,y+21),(524,y+9)],3)
        pg.draw.rect(g.canvas,DARK,YARD)
        if self.page=="draft":self.cards(mouse)
        elif self.page=="supplies":self.supplies()
        elif self.page=="navigation":self.navigation()
        else:self.yard(tick)
        pg.draw.rect(g.canvas,(134,120,88),YARD,1)
        captions={
            "movement":t("按住 Ctrl 蹲走，降低腳步聲。","Hold Ctrl to quiet your footsteps."),
            "supplies":g.tr("tutorial.supplies."+("used" if "use" in g.tutorial_checks else "found" if "search" in g.tutorial_checks else "closed")),
            "navigation":t("M 查看地圖     /     J 查看任務","M  Campus map     /     J  Task list"),
            "strike":t("在右側練習區按滑鼠左鍵或右鍵。","Click inside the practice area to swing."),
            "tools":t("滑鼠指向敵人後按 X，接著按左鍵揮擊。","Aim at the infected, press X, then left-click."),
            "draft":t("按 Enter 確認，再按一次前往試招。","Enter confirms. Press it again to practice."),
            "skills":t("練習用三招已裝備，冷卻數字以秒計。","Three practice skills equipped. Cooldowns are in seconds."),
            "dodge":t("預警出現時，按住 A 或 D 再按空白鍵。","Hold A or D and press Space during the warning."),
        }
        status=captions[self.page]
        if self.complete(self.page):status=t("本課完成，按 Enter 繼續。","Lesson complete. Press Enter to continue.")
        if self.page=="dodge" and self.complete("dodge"):status=t("已避開衝擊。按 Enter 結束教學。","Blast avoided. Press Enter to finish.")
        if r and self.message and self.message[1]>r.clock:status=t(*self.message[0])
        g.fit_words(status,(YARD.centerx,537),17,YARD.width,JADE if self.complete(self.page) else GOLD,True,"center")
        notes.rule(g,110,576,1050,(113,103,79))
        g.button_key((110,600,126,45),"back","tutorial_previous",mouse,enabled=g.tutorial_page>0)
        g.button_key((248,600,179,45),"tutorial_skip","tutorial_close",mouse,keycap="Esc")
        g.interface.mono(g.canvas,f"0{g.tutorial_page+1}  /  0{len(STEPS)}",(544,622),18,DIM,"center")
        if r:g.button((676,600,182,45),t("重新練習","Retry"),"lesson/reset",mouse,keycap="R")
        if self.page=="draft" and r.status=="upgrade":
            picked=r.choice_index>=0
            caption=t("確認技能","Confirm skill") if picked else t("先選一張卡","Pick a card")
            g.button((880,600,278,45),caption,"lesson/confirm",mouse,accent=picked,enabled=picked,keycap="Enter")
        else:
            g.button_key((880,600,278,45),"tutorial_done" if self.page==STEPS[-1] else "tutorial_next",
                         "tutorial_next",mouse,accent=True,keycap="Enter")

    def complete(self,page):
        checks=BASE[page] if page in BASE else LESSONS[page][2]
        return all(item[1] in self.g.tutorial_checks for item in checks)

    def cards(self,mouse):
        g,r=self.g,self.battle
        for i,k in enumerate(SKILLS):
            box=pg.Rect(582+i*190,214,180,269)
            selected=(r.choice_index==i or self.chosen==k)
            tone=GOLD if selected else JADE if box.collidepoint(mouse) else DIM
            if selected:pg.draw.rect(g.canvas,(82,48,38),box)
            pg.draw.rect(g.canvas,tone,box,2 if selected else 1)
            ink.keycap(g,box.x+23,box.y+21,str(i+1))
            ink.image(g,k,(box.centerx,292),91)
            g.fit_words(g.field.name(fx.ALL[k]),(box.centerx,358),18,159,tone,True,"center")
            g.lines(g.field.t(*fx.ALL[k][2:4]),(box.x+12,385),14,156,WHITE)
            if r.status=="upgrade":g.buttons.append((box,"lesson/pick/"+str(i),True))

    def supplies(self):
        g=self.g
        for i,key in enumerate(("food","water")):
            box=pg.Rect(620+i*262,245,223,196)
            selected=g.tutorial_item==i
            if selected:ink.wash(g,box,(76,90,67,184),2)
            pg.draw.rect(g.canvas,GOLD if selected else DIM,box,2 if selected else 1)
            ink.keycap(g,box.x+25,box.y+25,str(i+1))
            ink.item(g,key,(box.centerx,321),86)
            g.words(g.tr("gear."+key),(box.centerx,388),19,WHITE,True,"center")
            fill=.95 if i and "use" in g.tutorial_checks else .49 if i else .8
            fx.bar(g,box.left+25,416,173,7,fill,fx.ICE if i else GOLD)

    def navigation(self):
        g=self.g
        m=g.world.minimap
        # Same coordinates as the geographic map, independent of any campaign save.
        center=g.slots.start
        x=round(m.get_width()*center[0]/WORLD_WIDTH)
        y=round(m.get_height()*center[1]/WORLD_HEIGHT)
        crop=pg.Rect(0,0,214,261)
        crop.center=(x,y)
        crop.clamp_ip(m.get_rect())
        g.canvas.blit(m,(589,218),crop)
        p=(589+x-crop.x,218+y-crop.y)
        pg.draw.circle(g.canvas,DARK,p,9)
        pg.draw.circle(g.canvas,GOLD,p,6)
        for i,(key,name) in enumerate((("M","map"),("J","journal"))):
            pos=235+i*118
            g.interface.keycap(g.canvas,key,(830,pos,33,30),selected=name==self.map_view)
            g.words(g.tr("tutorial."+name+".label"),(879,pos),19,GOLD if name==self.map_view else WHITE,True)
            g.lines(g.tr("tutorial."+name+".detail"),(830,pos+40),15,299,DIM)

    def yard(self,tick):
        g,r=self.g,self.battle
        canvas=g.canvas
        t=g.field.t
        clip=canvas.get_clip()
        chars=g.world.characters
        previous=chars.player_run
        canvas.set_clip(YARD)
        try:
            area=pg.Rect((0,0),YARD.size)
            area.center=g.slots.start
            area.clamp_ip(g.world.ground.get_rect())
            canvas.blit(g.world.ground,YARD.topleft,area)
            if g.desktop:pg.draw.rect(canvas,(12,24,24,75),YARD)
            chars.player_run=r
            if not r:
                chars.draw(canvas,g.tutorial_position,g.tutorial_facing,g.tutorial_moving,g.profile.appearance,
                           tick,player=True,crouching=g.tutorial_crouching)
                return
            for e in r.enemies:
                if e.boss and e.windup:
                    center,radius=danger_disk(e)
                    if g.desktop:canvas.warning(5,center,(2*radius,2*radius),BOSS_COLORS[e.boss],tell_progress(e))
                    else:g.combat.animation.cue(canvas,"disk",center,(2*radius,2*radius),fx.RED)
            self.effects(True)
            for e in sorted([*r.enemies,r],key=lambda a:a.position.y):
                if e is r:
                    chars.draw(canvas,r.position,r.heading,r.moving,g.profile.appearance,tick,player=True)
                else:
                    chars.draw_zombie(canvas,e.position,e,tick)
                    if not e.boss:
                        fx.bar(g,e.position.x-29,e.position.y-71,58,6,e.hp/e.max_hp,fx.RED)
                        if e.marked:fx.mark(g,e.position,e.marked)
            self.effects(False)
            if self.page=="tools":
                pg.draw.rect(canvas,DARK,(583,210,270,40))
                ink.item(g,"bandage",(609,230),30)
                g.words(t(f"生命 {r.hp:.0f}    感染 {r.infection:.0f}%",f"HP {r.hp:.0f}    INF {r.infection:.0f}%"),(634,230),17,WHITE,True,"midleft")
            if self.page=="dodge":
                e=r.enemies[0]
                pg.draw.rect(canvas,DARK,(580,207,554,39))
                ready=t("閃避就緒","Dodge ready") if r.state.stamina>=r.dodge_cost else t("體力不足","Exhausted")
                hint=f"{r.dodge_wait:.1f} s" if r.dodge_wait else ready
                g.words(t("體力 ","STA ")+f"{r.state.stamina:.0f}   /   "+hint,(595,226),16,JADE,True,"midleft")
                if e.windup:
                    g.words(t("衝擊 ","Blast ")+f"{e.windup:.1f} s",(1119,226),16,fx.RED,True,"midright")
                    fx.bar(g,841,222,164,7,tell_progress(e),fx.RED)
            if self.page=="skills":
                for i,k in enumerate(r.skill_order):
                    x=713+i*140
                    pg.draw.rect(canvas,DARK,(x-58,444,116,50))
                    ink.keycap(g,x-37,469,"QEC"[i])
                    ink.image(g,k,(x-1,469),40)
                    wait=r.skill_wait.get(k,0)
                    g.words(f"{wait:.1f}" if wait else "OK",(x+36,469),13,GOLD if wait else JADE,True,"center")
        finally:
            chars.player_run=previous
            canvas.set_clip(clip)

    def effects(self,ground):
        g=self.g
        for e in self.battle.effects:
            if ground!=(e.kind in ("skill_frost","skill_fire","mend","chalk","ring","impact")):continue
            age=1-e.lifetime/e.duration
            p=e.point
            # The caption reports final damage, including the chalk modifier.
            if e.kind=="impact" and g.desktop:
                g.canvas.warning(7,p,(e.size,e.size),e.color,age)
            elif e.kind.startswith("skill_") or e.kind in PLAYBACK:
                name,size=PLAYBACK.get(e.kind,(e.kind,1))
                if e.kind in ("slash","sparks","skill_arc"):p=p-(0,26)
                g.combat.animation.frame(g.canvas,name,p,e.size*size,age,None if ground or name=="skill_fire" else e.direction)
