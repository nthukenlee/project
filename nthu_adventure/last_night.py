"""The dorm mate's story. Playback has its own clock, positions and controls."""
from pygame import Vector2
from . import graphics as pg
from .survival import Actor, FACING, ENDING, BREACH_ENDING, facing, move, visible
from .expedition import MINUTE_SECONDS, DEMO_STEPS
from .survival_ui import GOLD, PAPER, MUTED, RED, INK
from .vfx_and_ui import ALL

# (time, before, after). The primary decision at each stop is still mandatory.
LEADS = {
    "manifest": (2, ("幫研究生脫困，送她去救護站", "Free the trapped researcher"),
        ("你撬開變形的推車。林學姊抽出被壓住的腳，扶著校安員走了。「如果找到冷藏盒，送到北門找我！」",
         "You lift the cart off Lin's ankle. Campus security helps her to the gate. “Bring me the cooler if you find it!”")),
    "echo_log": (1, ("備份護腕的完整試驗紀錄", "Back up the full trial log"),
        ("讀卡機亮起綠燈。紀錄裡有一筆異常放電，時間是昨晚 23:48。登記人那欄被塗黑了。",
         "Backup complete. An unexplained discharge at 23:48 last night. The patient's name is blacked out.")),
    "lock_log": (2, ("接上備用電池，保住冷藏盒", "Restore power to the cooler"),
        ("溫度降下來了。你把貼著「慢性期」的冷藏盒交給往北門去的救護員。外殼有兩道深深的抓痕。",
         "Temperature stable. You send the cooler marked LATE STAGE to the gate with a medic. Two deep scratches mark its lid.")),
}
LABELS = {
    "manifest": ("林學姊已到救護站","Lin reached triage"),
    "echo_log": ("試驗紀錄已備份","Trial log backed up"),
    "lock_log": ("冷藏盒已送出","Cooler dispatched"),
}
CHOICES = {
    "self": ("把最後一劑打給自己", "Use the last dose on yourself"),
    "friend": ("把最後一劑留給 NDX5", "Give NDX5 the dose"),
    "stay": ("放棄上車，陪他留下", "Stay here together"),
    "both": ("請林學姊配出第二劑", "Ask Lin for a second dose"),
}
CODAS = {
    "self": (("空著的座位","An empty seat"),
        ("NDX5 幫你按住針孔。「你上車，我去把鐵門拉上。」你隔著後窗看見 NDX5 把鎖鍊繞了兩圈。車子轉過彎，你再也看不見他。","NDX5 holds gauze to your arm. “Go. I'll close the gate.” From the rear window you watch him loop the chain twice. The van rounds the corner.")),
    "friend": (("換我來","My turn"),
        ("趁 NDX5 低頭看時間，你把針打進了室友的手臂。從 NDX5 的座位望出去，你正拿球棒敲著欄杆，一下、兩下。追著車跑的人都轉過身，跟著你走進校園。","You give him the shot while he checks the time. From NDX5's seat you see a bat striking the rail. Once. Twice. The infected turn from the van and follow you back onto campus.")),
    "stay": (("兩張椅子","Two chairs"),
        ("你們把藥交給值班的醫師，請他分開看著你們，誰先失去意識就給誰用。車燈消失了。隔著觀察窗，NDX5 在玻璃上畫了一盤井字棋。","You leave the dose with the doctor for whoever slips first. The van disappears. Through the observation window, NDX5 draws a tic-tac-toe board on the glass.")),
    "both": (("明天見","See you tomorrow"),
        ("林學姊核對完兩份紀錄，從冷藏盒裡配出第二劑。天亮後，你們一起上了轉院的車。\n「欸，明天想幹嘛？」「睡覺吧。」NDX5 把外套蓋在你身上。「那明天見。」","Lin checks both records and prepares another dose from the cooler. At dawn you board the transfer van together. “Plans for tomorrow?” “Sleep.” He covers you with his jacket. “See you tomorrow.”")),
}
def story_choices(g, step):
    s = g.run_state
    if tuple(s.route) == DEMO_STEPS or step not in LEADS or not g.options:
        return
    if step not in s.event_progress.get("investigated", []):
        g.options += ("story_help_" + step,)

def investigate(g, step):
    s = g.run_state
    if step not in LEADS or step != s.goal or not g.fixture_is_available(step):
        return
    done = s.event_progress.setdefault("investigated", [])
    if step not in done:
        done.append(step)
        s.spend_time(LEADS[step][0]*MINUTE_SECONDS)
        g.sound("quest")
    g.read_story(step)

def lead_text(g, step):
    t = g.field.t
    done = g.run_state.event_progress.get("investigated", [])
    if step not in LEADS or tuple(g.run_state.route) == DEMO_STEPS:
        return ""
    if step in done:
        return "\n"+t(*LEADS[step][2])
    return "\n"+t(*{
        "manifest": ("旁邊有輛翻倒的器材車。底下有人喊：「我的腳卡住了！」","A voice under an overturned cart calls out for help."),
        "echo_log": ("他打開讀卡機。「有人把昨晚的紀錄刪了一半。趁還有電，要不要先存一份？」","He powers up the reader. “Half of last night's data has been erased. Save a copy?”"),
        "lock_log": ("牆邊的冷藏盒正在嗶嗶響。插頭鬆了，溫度還在往上爬。","The cooler is beeping. Its power cord has come loose."),
    }[step])

def remember(g):
    s = g.run_state
    if s.sandbox.get("trial") or tuple(s.route)==DEMO_STEPS:
        return
    past = g.store.read("last-survivor", dict)
    if past and past.get("outcome")=="friend" and past.get("skills"):
        past["skills"]=[k for k in past["skills"] if k in ALL][:3]
        s.event_progress["previous_survivor"]=past

def can_play(s):
    return s.ending and s.ending not in (ENDING, BREACH_ENDING, "ward_lost") and tuple(s.route)!=DEMO_STEPS

def outcome_line(g):
    s = g.run_state
    t = g.field.t
    people = [g.story_name(k) for k in s.ward_rescued if k in s.actors]
    if s.cure_plan in ("stock","ward_stock"):
        line=t("你把整箱急救針交給北門的醫護人員。","You deliver the case of first-aid shots to the gate.")
    elif s.cure_plan=="rescue" and s.cured_companion in s.team:
        line=t("你扶著"+g.story_name(s.cured_companion)+"到了北門。","You help "+g.story_name(s.cured_companion)+" reach the gate.")
    elif s.cure_plan=="rescue":
        line=t("你把同伴最後出現的位置告訴了搜救隊。","You give the search team your companion's last location.")
    elif s.cure_plan=="sample":
        line=t("你把帶出來的那劑急救針交給救護員。","You hand over the emergency shot.")
    else:
        line=t("你跟著救護員抵達北門的隔離站。","You reach the isolation tent at the gate.")
    if people:
        line+=t("　平安抵達的有","  Also safe: ")+", ".join(people)
    elif s.cure_plan=="sample" and s.team:
        line+=" "+g.tr("ending.evacuation.with_team",person=g.story_name(s.team[0]))
    return line

class LastNight:
    def __init__(self, game):
        self.g=game

    @property
    def data(self):
        return self.g.run_state.event_progress.get("reel",{})

    @property
    def active(self):
        return self.g.scene=="ending" and bool(self.data)

    def start(self):
        g=self.g
        s=g.run_state
        if not can_play(s):
            return
        anchor=Vector2(g.slots.incidents[s.incident_site])
        # Pick an actual open sight line through the incident location.
        directions=[Vector2(1,0).rotate(i*45) for i in range(8)]
        axis=max(directions,key=lambda d:sum(visible(anchor,anchor+d*n,g.world.collides) for n in (60,110,170,230)))
        friends=[list(move(anchor,axis.rotate(a)*n,g.world.collides)) for a,n in [(0,170),(-28,135),(24,183)]]
        s.event_progress["reel"]=dict(page="gate",age=0.,p=list(anchor),home=list(anchor),
            facing=facing(axis),targets=friends,friend=list(move(anchor,axis*110,g.world.collides)),
            cast="",flash=0.,distance=0.,selected="",hold=0.,moving=False,
            name=g.profile.name or g.tr("ui.default_name"),look=dict(g.profile.appearance))
        g.resume_run=s
        g.buttons.clear()
        g.store.save(s)

    def turn(self,page):
        g=self.g
        for k in ("memo","stop"):
            clip=g.audio.sounds.get("ndx_"+k)
            if clip and pg.mixer.get_init():clip.stop()
        if page=="reverse":g.sound("ndx_stop")
        if page=="audio":g.sound("ndx_memo")
        self.data.update(page=page,age=0.,moving=False)
        g.buttons.clear()
        g.sound("power" if page=="reverse" else "photo" if page=="chase" else "select")
        g.store.save(g.run_state)

    def offers(self):
        return list(CHOICES)[:4 if set(LEADS).issubset(self.g.run_state.event_progress.get("investigated",())) else 3]

    def action(self,key):
        if not self.active:return
        g,d=self.g,self.data
        page=d["page"]
        if key=="title":
            for k in ("memo","stop"):
                clip=g.audio.sounds.get("ndx_"+k)
                if clip and pg.mixer.get_init():clip.stop()
            g.action("title")
        elif key=="next":
            next_page={"gate":"audio","audio":"chase","reverse":"bite","bite":"dose","dose":"choice"}
            if page in next_page:self.turn(next_page[page])
        elif page=="choice" and key in self.offers():
            d["selected"]=key
            self.turn("confirm")
        elif page=="confirm":
            if key=="back":self.turn("choice")
            elif key=="confirm":self.finish()

    def finish(self):
        g=self.g
        s=g.run_state
        d=self.data
        choice=d["selected"]
        if choice not in self.offers():return
        s.event_progress["fate"]=choice
        if not s.sandbox.get("trial"):
            g.store.write("last-survivor",dict(name=d["name"],look=d["look"],outcome=choice,
                          skills=list(g.field.run.skill_order),run=s.run_id))
        s.event_progress.pop("reel")
        g.phone.final_message(choice)
        g.buttons.clear()
        g.resume_run=None
        g.end_time=0
        g.sound("quest")
        g.store.save(s)

    def key(self,key):
        d=self.data
        page=d["page"]
        if key==pg.K_ESCAPE:
            self.action("back" if page=="confirm" else "title")
        elif page=="choice" and key in (pg.K_1,pg.K_2,pg.K_3,pg.K_4):
            self.action(list(CHOICES)[key-pg.K_1])
        elif page=="chase" and key in (pg.K_q,pg.K_e,pg.K_c,pg.K_SPACE):
            self.cast((pg.K_q,pg.K_e,pg.K_c,pg.K_SPACE).index(key))
        elif key in (pg.K_RETURN,pg.K_f,pg.K_SPACE) and not (key==pg.K_f and page=="reverse"):
            self.action("confirm" if page=="confirm" else "next")

    def cast(self,i):
        g,d=self.g,self.data
        order=g.field.run.skill_order
        if d["flash"]>0 or (i!=3 and i>=len(order)):return
        k=order[i] if i!=3 else "pulse"
        d.update(flash=.67,cast=k,origin=d["p"],aim=list(FACING[d["facing"]]))
        g.sound("cast_"+k)
        for j,p in enumerate(d["targets"]):
            delta=Vector2(p)-d["p"]
            if delta.length()<=226 and (delta.dot(d["aim"])>=0 or k in ("pulse","frost","slam","plasma")):
                d["targets"][j]=list(move(p,delta*.25,g.world.collides))
        d["distance"]+=85

    def update(self,dt):
        g,d=self.g,self.data
        d["age"]+=dt
        d["flash"]=max(0.,d["flash"]-dt)
        if d["page"] not in ("chase","reverse"):return
        step=g.movement_input()[0]
        if step: step=step.normalize()
        old=Vector2(d["p"])
        p=move(old,step*dt*144,g.world.collides)
        if p.distance_to(d["home"])>235:p=old
        d.update(p=list(p),moving=p!=old)
        if step:d["facing"]=facing(step)
        d["distance"]+=old.distance_to(p)
        if d["page"]=="chase":
            for i,point in enumerate(d["targets"]):
                diff=Vector2(point)-p
                if 1<diff.length()<245:
                    d["targets"][i]=list(move(point,diff.normalize()*dt*(36+10*i),g.world.collides))
            if d["age"]>1.7 and (d["distance"]>80 or d["age"]>9):
                self.turn("reverse")
        else:
            keys=g.desktop.keys if g.desktop else pg.key.get_pressed()
            d["hold"]=min(1.,d["hold"]+dt) if keys[pg.K_f] or d.get("listen") else 0.
            if d["hold"]>=1.:
                self.turn("bite")

    def film(self):
        g,d=self.g,self.data
        tick=pg.time.get_ticks()
        p=Vector2(d["p"])
        camera=g.world.camera_for(*p)
        offset=Vector2(camera.topleft)
        hidden=d["page"]=="chase"
        humans=[]
        enemies=[]
        for i,q in enumerate(d["targets"]):
            actor=Actor("hunter" if hidden else "student",tuple(q),identity=(4, 2, 3)[i],moving=hidden,
                        facing=facing(Vector2(q)-p),stride=tick*.045)
            (enemies if hidden else humans).append(actor)
        if not hidden:
            friend = Vector2(d["friend"])
            humans.append(Actor("ndx5", tuple(friend), facing=facing(p-friend)))
        hero=g.paper_actor(p,d["facing"])
        hero.appearance=d["look"]
        g.world.draw_view(g.canvas,camera,(),hero,d["moving"],tick,enemies=enemies,survivors=humans,clear_view=True)
        if d["flash"]:
            v=Vector2(d["aim"])
            g.field.animation.frame(g.canvas,"skill_"+d["cast"],Vector2(d["origin"])-offset+v*48,210,1-d["flash"]/.67,v)
        g.weather_fx("cloud",True,tick,focus=p-offset)
        if not hidden:
            g.words("NDX5",Vector2(d["friend"])-offset-(0,88),17,GOLD,True,"center")
        if not hidden and d["age"]<.42:g.shade((231,241,229,round(195*(1-d["age"]/.42))))
        g.panel((29,27,276,43),INK)
        pg.draw.circle(g.canvas,RED,(50,48),5)
        g.words("    REC    /    23:48:%02d"%min(59,int(d["age"])+(9 if not hidden else 0)),(45,38),17,RED,True)
        if not hidden:
            g.panel((342,26,596,86),INK)
            g.fit_words(d["name"],(640,56),25,530,PAPER,True,"center")
            pg.draw.rect(g.canvas,RED,(372,83,536,7))
            pg.draw.rect(g.canvas,GOLD,(372,95,int(536*d["hold"]),3))

    def draw(self,mouse):
        g,d=self.g,self.data
        t=g.field.t
        page=d["page"]
        s=g.run_state
        if page in ("chase","reverse"):
            self.film()
            g.panel((94,556,1092,124),INK)
            if page=="chase":
                g.words(t("他們在跑。你認得這條路。","They're running. You know this road."),(640,592),24,PAPER,True,"center")
                keys="  ".join("QEC"[i]+" "+t(*ALL[k][:2]) for i,k in enumerate(g.field.run.skill_order))
                g.fit_words("WASD   "+t("移動     空白鍵  衝擊","Move     Space  Pulse")+"     "+keys,(640,638),18,1000,GOLD,True,"center")
            else:
                g.fit_words(t("NDX5　「是我啦！你看著我！你到底還認不認得我？」","NDX5    “It's me! Look at me! Do you know who I am?”"),(640,591),24,1030,PAPER,True,"center")
                g.button((472,618,336,43),t("按住 F 或點此，停下來聽","Hold F or click to listen"),"reel/listen",mouse,accent=True)
            return
        g.draw_play(mouse,False)
        g.shade((5,12,16,204))
        g.panel((155,105,970,520),INK)
        title,body={
            "gate":(t("北校門　／　隔離帳篷","North Gate  /  Triage"),outcome_line(g)+"\n"+t("有人抓住你的袖子。是 NDX5。室友把一支摔裂的手機塞給你。「先聽完。你想不起來的那段，我有拍到。」","NDX5 catches your sleeve and hands you a cracked phone. “Listen first. I recorded the part you can't remember.”")),
            "audio":(t("NDX5 的語音備份　／　今天 16:52","NDX5  /  Voice memo · 16:52"),t("「林學姊，他醒了。他什麼都不記得了。妳說的藥還有嗎？」\n畫面裡，NDX5 正背著一個滿身是血的人。那人手腕上，繫著你從沒摘過的紅線。","“Lin, they're awake. They remember nothing. Do you have any doses left?”\nThe person on his back wears a familiar red thread. You look at your wrist.")),
            "bite":(t("昨晚 23:49　／　另一支鏡頭","23:49 last night  /  Camera two"),t("剛才那三個感染者，原來是逃命的學生。畫面裡，追人的那個是你。\nNDX5 撲上來，把第一劑抑制劑打進你肩膀。你一口咬住那隻手臂。NDX5 痛得跪下去，手卻一直沒鬆開。","Three students were running for their lives. The one chasing them was you.\nNDX5 grabbed you and injected the first suppressant. You bit his arm. He fell to his knees but never let go.")),
            "dose":(t("北校門　／　現在","North Gate  /  Now"),t("「白天那批急救針，只對剛被咬的人有用。我們兩個都太晚了。」NDX5 捲起袖子。「能壓住變異的，只剩這一支。」\n「你怎麼不早說？」\n「我說了，你還會讓我出去幫你找藥嗎？」","“Those first-aid shots only work on fresh bites. We're both past that.” NDX5 rolls up his sleeve. “One late-stage dose left.”\n“Why didn't you tell me?”\n“Would you have let me go looking for yours?”")),
            "choice":(t("最後一劑","The last dose"),t("轉院車只接症狀穩定的人。醫師在等你回答。","The van can only take stable patients. The doctor waits.")),
            "confirm":(t("確定了嗎？","Are you sure?"),t(*CHOICES.get(d["selected"],CHOICES["stay"]))),
        }[page]
        g.words(title,(211,161),29,GOLD,True)
        pg.draw.line(g.canvas,(76,97,96),(211,217),(1064,217))
        g.lines(body,(213,244),22,840)
        if page=="choice":
            for i,k in enumerate(self.offers()):
                g.button((212,308+59*i,850,48),t(*CHOICES[k]),"reel/"+k,mouse,keycap=str(i+1))
            missing=[t(*LEADS[k][1]) for k in LEADS if k not in s.event_progress.get("investigated",())]
            if missing:g.fit_words(t("缺少的支援　","Missing   ")+"  /  ".join(missing),(213,540),16,832,MUTED)
        elif page=="confirm":
            g.button((211,480,380,58),t("再想想","Go back"),"reel/back",mouse)
            g.button((680,480,380,58),t("確定選擇","Confirm"),"reel/confirm",mouse,accent=True)
        else:
            g.button((730,480,330,56),t("繼續","Continue"),"reel/next",mouse,accent=True,keycap="Enter")
        g.words(t("Esc　儲存並回首頁","Esc  Save and return to title"),(212,570),15,MUTED)
