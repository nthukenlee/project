"""In-game phone and local display preferences."""
import base64
import binascii
import io
import math
from pygame import Vector2
from . import graphics as pg
from . import last_night as story
from .expedition import START_MINUTE, MINUTE_SECONDS
from .survival import nearby_targets, distance
from .survival_ui import campus_atlas
from .paperworld import NDX5_LOOK

LIGHT=(242,242,231)
FAINT=(164,186,184)
AMBER=(245,191,118)
TEAL=(125,219,194)
RED=(255,138,115)
DARK=(16,29,35)
CELL=(31,49,55)
PHONE_SCREEN = (370, 636)
PREFERENCES_FILE = "phone-preferences"
APPS={
    "chat":("訊息","Messages"), "calls":("電話","Calls"), "map":("校園地圖","Campus"),
    "notes":("備忘錄","Notes"), "photos":("相簿","Album"), "forum":("清夜","Night feed"),
    "audio":("錄音","Audio"), "calendar":("行事曆","Calendar"), "settings":("設定","Settings"),
}
COLORS=[(50,141,126),(62,118,144),(151,104,67),(172,121,59),(122,102,144),(50,90,133),(160,77,68),(60,126,125),(78,99,110)]
CONTACTS={"ndx":("NDX5","NDX5"),"family":("家裡","Home"),"class":("系上班群","Class"),"safe":("校安中心","Security")}
MSG={
    "awake":("醒了嗎？我去拿個東西。你別一個人亂跑，醒了回我。","Awake? I went to get something. Don't wander off. Text me."),
    "dinner":("今晚回來吃飯嗎？湯幫你留著。","Home for dinner? I saved you some soup."),
    "class":("庭安　有人撿到一把綠傘嗎？明天考試前跟我說一下。","An    Anyone seen my green umbrella? Let me know before the exam."),
    "out":("先進室內，別往人群走。各館集合點暫停使用。","Take shelter. Avoid crowds. Assembly points closed."),
    "group":("小宇　校內有人在咬人。\n阿凱　別走那邊。\n阿凱 已收回一則訊息","Yu   Someone's biting people.\nKai   Stay back.\nKai unsent a message."),
    "manifest":("我請人把護腕留給你了。三個插槽，先試一片。別把功率開到底。","I left you a cuff. Three slots. Try one chip first. Don't run it at full power."),
    "echo_log":("你手上那條紅線還在嗎？昨晚你一直叫我不要剪。","Still wearing that red thread? Last night you kept asking me not to cut it."),
    "lock_log":("北門救護站見。別搭第一班車，等我。","Meet me at triage by the gate. Wait for me."),
    "worry":("看到回一個字就好。你爸去校門口了。","Just send a word. Dad's heading to the gate."),
    "exam":("今天 09:00　期末考。記得帶學生證。","09:00 today · Final exam. Bring your ID."),
    "ring":("家裡來電","Incoming call · Home"),
    "miss":("未接來電　家裡","Missed call · Home"),
    "scheduled":("排程訊息　「如果我沒回來，別在門口等。先走。」","Scheduled message · “Don't wait by the door. Go.”"),
    "sent":("我醒了。你在哪裡？","I'm awake. Where are you?"),
    "ask":("昨晚怎麼了？我怎麼回來的？","How did I get back last night?"),
    "pin":("別來找我。先去我傳的位置，找拿急救袋的人。","Don't come looking for me. Find the person with the first-aid bag at my pin."),
    "hide":("先別想昨晚的事。護腕戴好，有事就按側鍵。","Forget last night for now. Keep the cuff on. Use the side switch."),
    "reply":("我還在學校，晚一點到家。","Still on campus. I'll be home late."),
    "read":("知道了。到家前別關機。","OK. Keep your phone on."),
    "self":("車開了嗎？不用等我。\n最後上線　北校門","Did you leave? Don't wait.\nLast seen · North Gate"),
    "friend":("我出來了。\n你在哪？回一下。\n你不是說要一起回去嗎？\n未讀","I'm out. Where are you?\nYou promised we'd go home together.\nUnread"),
    "stay":("換你了。中間那格我先畫的。","Your turn. I had the middle square first."),
    "both":("起床。早餐吃什麼？這次換你請。","Wake up. What's for breakfast? Your treat this time."),
    "lost":("你有到北門嗎？我還在等。","Did you make it to the gate? I'm still waiting."),
    "low":("電量不足　已開啟省電模式","Battery low · Power saving on"),
    "old":("昨天 23:41　我被咬了。你別回來。\n23:43　NDX5　接電話！\n23:47　我好餓。\n23:48　我聽得到你在門外。","Yesterday 23:41   I got bitten. Stay away.\n23:43  NDX5   Pick up!\n23:47   So hungry.\n23:48   I hear you outside."),
    "backup":("雲端相簿　找回昨晚的照片","Cloud album · Recovered a photo from last night"),
}
def place(g,key):
    if key=="campus":return g.tr("ui.setting_campus")
    return g.tr("route.place."+key) if key in ("lake","lawn","clock","plaza") else g.campus_name(key)

class Phone:
    def __init__(self,g):
        self.g=g
        self.preferences = g.store.read(PREFERENCES_FILE, dict) or {}
        self.custom_background = self.load_background()
        self.wall=None
        self.wallpaper_preview = None
        self.atlas=None
        self.reset()

    def reset(self):
        self.app=""
        self.scan_at=0
        self.parent=""
        self.age=self.notice_time=self.buzz=self.flash=0.
        self.notice=self.status=""
        self.page=self.limit=0
        self.photo_cache={}
        self.take=False
        self.hit=[]
        self.mini=None
        self.audio_time=-1.
        self.recording="wake"
        self.wall=None
        if self.call and self.notifications_enabled and not self.state.ending and self.data["power"]:
            self.notice = "ring"
            self.notice_time = min(4., self.data["call_remaining"])

    @property
    def state(self):return self.g.run_state

    @property
    def data(self):
        progress=self.state.event_progress
        if "phone" not in progress:
            progress["phone"]=dict(power=92.,mode=1,brightness=2,save=False,seen=[],logs=[
                ["class","class","15:09"],["family","dinner","16:45"],["ndx","awake","17:34"]],
                queue=[],flags=[],missed=0,photos=[],banks=0,cable=False,loot=[],crack=False)
        return progress["phone"]

    @property
    def call(self):
        if self.state and self.state.event_progress.get("phone", {}).get("call_remaining", 0) > 0:
            return "family"
        return ""

    @property
    def signal(self):
        s=self.state
        if s.ending:return 3
        if s.area=="campus":return 2 if s.weather=="storm" else 4
        if self.powered():return 2
        return 1 if distance(s.position,self.g.rooms[s.area].entry)<115 else 0

    def powered(self):
        s=self.state
        return s.area!="campus" and (not s.blackout or any(k.effect=="power" and k.key in s.station_uses
            for k in self.g.stations[s.area].values()))

    def once(self,key):
        flags=self.data["flags"]
        if key in flags:return False
        flags.append(key)
        return True

    @property
    def notifications_enabled(self):
        return self.preferences.get("notifications", True)

    def save_preferences(self, **changes):
        updated = {**self.preferences, **changes}
        self.g.store.write(PREFERENCES_FILE, updated)
        self.preferences = updated

    def ping(self,key,ring=False):
        g,s,p=self.g,self.state,self.data
        if not self.notifications_enabled or p["power"]<=0 or s.ending:return
        self.notice,self.notice_time=key,4.
        if p["mode"]==1:self.buzz=.4
        if p["mode"]==2:
            g.sound("call" if ring else "spark")
            if s.outbreak:
                s.alarm+=6 if ring else 1
                s.lure_area,s.lure_point,s.lure_until=s.area,tuple(s.position),s.elapsed+(6 if ring else 2)
                for _,a in nearby_targets(s,s.area):
                    if a.infected and distance(a.position,s.position)<(290 if ring else 110):
                        a.alerted,a.last_seen=4,tuple(s.position)

    def send(self,who,key,local=False):
        p=self.data
        if not self.once("msg."+key):return
        record=[who,key,self.state.clock]
        if not local and (not self.signal or p["power"]<=0):
            p["queue"].append(record)
        else:
            p["logs"].append(record)
            self.ping(key)
            if who=="ndx" and key in ("pin","hide","lock_log","echo_log"):
                self.pin(key)

    def pin(self,key):
        s=self.state
        self.data["pin"]="gate" if "lock_log" in s.observations else s.route["echo_log"] if "manifest" in s.observations else s.route["manifest"]

    def final_message(self,choice):
        p=self.data
        p["power"]=max(p["power"],12)
        if choice=="friend":
            # The final exchange is read on the phone that left in the van.
            p["owner"]="NDX5"
        p["endtime"]="07:16" if choice=="both" else self.state.clock
        p.pop("call_remaining", None)
        self.send("ndx",choice,True)
        p["logs"][-1][2]=p["endtime"]

    def tick(self,dt):
        g,s=self.g,self.state
        self.notice_time=max(0,self.notice_time-dt)
        self.buzz=max(0,self.buzz-dt)
        self.flash=max(0,self.flash-dt)
        if self.app:self.age+=dt
        if self.audio_time>=0:
            self.audio_time+=dt
            if self.audio_time>=self.duration:self.audio_time=-1
        if s.ending:return
        p=self.data
        old=p["power"]
        cost=(.004 if not self.app else .095*p["brightness"])*(.52 if p["save"] else 1)
        p["power"]=max(0.,old-cost*dt)
        if old>15>=p["power"]:
            p["save"]=True
            self.ping("low")
        if not p["power"] and self.app and self.app!="power":self.open("power")
        if g.field.run.hp<=30:p["crack"]=True
        if self.signal and p["power"] and p["queue"]:
            for entry in p["queue"]:
                p["logs"].append(entry)
                if entry[1] in ("pin","hide","lock_log","echo_log"):self.pin(entry[1])
            self.ping(p["queue"][-1][1])
            p["queue"].clear()
        if s.outbreak:
            self.send("safe","out")
            if s.elapsed-s.outbreak_at>11:self.send("class","group")
            if s.elapsed-s.outbreak_at>42:self.send("family","worry")
            for step in story.LEADS:
                if step in s.observations:self.send("ndx",step)
            if "echo_log" in s.observations:self.send("safe","backup")
            if "lock_log" in s.observations:self.send("ndx","old",True)
            for k in ("student","clerk","stranger"):
                actor=s.actors.get(k)
                if actor and actor.status=="turned" and "delayed" not in p:
                    p["delayed"]=[s.elapsed+24,k]
            if p.get("delayed") and s.elapsed>=p["delayed"][0]:self.send("class","scheduled")
            if self.call:
                remaining = p["call_remaining"] - dt
                if remaining > 0:
                    p["call_remaining"] = remaining
                else:
                    p.pop("call_remaining")
                    p["missed"] += 1
                    self.ping("miss")
            n=p.get("rings",0)
            if n<15 and s.elapsed-s.outbreak_at>22+n*78 and self.signal and p["power"] and not self.call:
                p["rings"]=n+1
                p["last_call"]=s.clock
                p["call_remaining"] = 11.
                self.ping("ring",True)
        if s.minute>=1440:self.send("safe","exam",True)
        # Searchable containers yield the two parts of a portable charger.
        if self.once("start"):self.ping("awake")
        if len(p["loot"])<4 and s.elapsed>=getattr(self,"scan_at",0):
            self.scan_at=s.elapsed+.35
            for c in s.caches:
                if c.taken and c.area==s.area and c.id not in p["loot"] and distance(c.position,s.position)<80:
                    p["loot"].append(c.id)
                    if len(p["loot"])==1:
                        p["cable"]=True
                        g.field.message("夾層裡有手機充電線","Found a charging cable")
                    elif len(p["loot"]) in (2,4):
                        p["banks"]+=1
                        g.field.message("找到行動電源，手機設定內可使用","Power bank found · open phone settings")
                    break

    @property
    def duration(self):
        return 6.82 if self.recording=="memo" else 5.74

    def stop_audio(self):
        if self.audio_time>=0 and pg.mixer.get_init():
            clip=self.g.audio.sounds.get("ndx_"+self.recording)
            if clip:clip.stop()
        self.audio_time=-1.

    def close(self):
        self.stop_audio()
        self.app=self.status=""
        self.hit.clear()
        self.take=False
        self.audio_time=-1.

    def open(self,app="lock"):
        self.stop_audio()
        g=self.g
        if app=="audio":self.recording="memo" if "echo_log" in self.state.observations else "wake"
        if not self.app:
            self.age=0.
            g.buttons.clear()
            if g.desktop:g.desktop.buttons[:]=[False]*3
        if not self.data["power"] and not self.state.ending:app="power"
        self.app,self.page,self.status=app,0,""
        self.limit=0
        self.audio_time=-1.
        self.hit.clear()
        if app in CONTACTS:
            entries=[a for a in self.data["logs"] if a[0]==app]
            self.page=max(0,(len(entries)-1)//3)
            self.data["seen"]=list(set(self.data["seen"])|{a[1] for a in entries})
        g.sound("select")

    def key(self,key):
        if key==pg.K_TAB:self.close()
        elif key in (pg.K_ESCAPE,pg.K_BACKSPACE):
            if self.app in ("lock","home","power"):self.close()
            else:
                parent = "chat" if self.app in CONTACTS else "settings" if self.app == "wallpaper" else "home"
                self.open(parent)
        elif key in (pg.K_f,pg.K_RETURN,pg.K_SPACE) and self.app=="lock":
            self.open("calls" if self.notifications_enabled and self.call else "home")
        elif key==pg.K_m:self.open("map")
        elif key==pg.K_j:self.open("notes")
        elif key in (pg.K_RIGHT,pg.K_PAGEDOWN):self.page=min(self.limit,self.page+1)
        elif key in (pg.K_LEFT,pg.K_PAGEUP):self.page=max(0,self.page-1)
        elif key in range(pg.K_1,pg.K_9+1) and self.app=="home":self.open(list(APPS)[key-pg.K_1])
        return True

    def click(self,mouse,button):
        if button==3:self.key(pg.K_ESCAPE)
        elif button==1:
            for r,op in reversed(self.hit):
                if r.collidepoint(mouse):
                    self.act(op)
                    break

    def act(self,op):
        p,g,s,t=self.data,self.g,self.state,self.g.field.t
        if op=="close":self.close()
        elif op=="back":self.key(pg.K_ESCAPE)
        elif op in ("prev","next"):self.page=max(0,min(self.limit,self.page+(1 if op=="next" else -1)))
        elif op in ("sent","ask","reply"):
            who="family" if op=="reply" else "ndx"
            self.send(who,op,True)
            self.send(who,{"sent":"pin","ask":"hide","reply":"read"}[op])
            self.open(who)
        elif op=="answer":
            p.pop("call_remaining", None)
            self.notice_time=0.
            p["answered"]=True
            self.status=t("「聽得到嗎？我跟爸爸在一起。別走車道，救護車還在進出。」","“Can you hear me? I'm with Dad. Stay off the road. Ambulances are coming in.”")
        elif op.startswith("dial/"):
            if not self.signal:
                self.status=t("無訊號。到館舍入口再試。","No signal. Try the entrance.")
                return
            who=op.split("/")[1]
            g.sound("call")
            p["dialed"]=[who,s.clock]
            if who=="family":
                self.act("answer")
            elif who=="safe":
                self.status=(g.route_hint() if s.outbreak else t("校安室忙線中。請稍後再撥。","Campus security is busy."))
            elif who=="ndx":
                self.status=t("無人接聽。最後定位已存到地圖。","No answer. Last location saved.")
                if "pin" not in p:self.pin("pin")
                self.beacon(p["pin"])
            else:
                actor=s.actors.get(who)
                if actor and actor.status=="joined":
                    self.status=g.story_name(who)+t("「我在這裡！」","  “Over here!”")
                    if actor.area==s.area:self.ring_at(actor.position)
                else:self.status=t("您撥的電話暫時無法接聽。","That number is unavailable.")
        elif op=="record":
            self.stop_audio()
            self.audio_time=0.
            g.sound("ndx_"+self.recording)
        elif op=="switch_record":
            self.stop_audio()
            self.recording="wake" if self.recording=="memo" else "memo"
        elif op=="photo":self.take=True
        elif op in ("save","torch"):p[op]=not p.get(op)
        elif op=="notifications":
            self.save_preferences(notifications=not self.notifications_enabled)
            self.notice = ""
            self.notice_time = self.buzz = 0.
        elif op=="mode":p["mode"]=(p["mode"]+1)%3
        elif op=="wallpaper_import":
            self.import_background()
        elif op=="wallpaper_album" and self.page < len(p["photos"]):
            try:
                encoded = base64.b64decode(p["photos"][self.page][2], validate=True)
                self.set_background(io.BytesIO(encoded))
            except (OSError, ValueError, pg.error):
                self.background_error()
        elif op=="wallpaper_default":
            self.save_preferences(wallpaper=None)
            self.custom_background = None
            self.status = ""
        elif op=="brightness":p["brightness"]=p["brightness"]%3+1
        elif op=="bank" and p["banks"] and p["power"]<100:
            p["banks"]-=1
            p["power"]=min(100.,p["power"]+55)
            self.open("settings")
        elif op=="plug":
            if p["power"] >= 100:
                self.status = t("電量已滿。", "Battery is already full.")
            elif not p["cable"]:self.status=t("翻找物資取得充電線。","Search containers for a cable.")
            elif not self.powered():self.status=t("需要有電的室內插座。","Find a powered room.")
            elif not self.near_plug():self.status=t("靠近入口或設備站再充電。","Move near the entrance or station.")
            else:
                p["power"]=min(100.,p["power"]+35)
                s.spend_time(MINUTE_SECONDS)
                self.open("settings")
                self.status=t("已充電 1 分鐘","Charged for 1 min")
        elif op=="detail":
            app=self.app
            self.close()
            if app=="map":g.open_map()
            else:g.scene="journal"
        else:self.open(op)

    def near_plug(self):
        s=self.state
        return self.powered() and any(distance(s.position,p)<90 for p in
            [self.g.rooms[s.area].entry,*[k.point for k in self.g.stations[s.area].values()]])

    def ring_at(self,point):
        s=self.state
        s.lure_area,s.lure_point,s.lure_until=s.area,tuple(point),s.elapsed+8
        self.data["beacon"]=[s.area,list(point),s.elapsed+8]
        self.g.sound("call")

    def beacon(self,key):
        s,g=self.state,self.g
        if key==s.area:self.ring_at(g.rooms[key].story_point)
        elif s.area=="campus":
            point=g.slots.outdoor_clues.get(key,g.map_points.get(key))
            if point and distance(point,s.position)<450:self.ring_at(point)

    def photograph(self):
        g,p=self.g,self.data
        if g.desktop:
            g.canvas.flush()
            image=pg.image.frombytes(g.canvas.target.read(components=3),(1280,720),"RGB",True)
        else:image=g.canvas.copy()
        photo=pg.transform.smoothscale(image,(336,189))
        buf=io.BytesIO()
        pg.image.save(photo,buf,"shot.jpg")
        p["photos"].append([self.state.clock,self.state.area,base64.b64encode(buf.getvalue()).decode("ascii")])
        p["photos"]=p["photos"][-6:]
        self.page=len(p["photos"])-1
        self.take=False
        if s_key:=next((k for k in ("manifest","echo_log","lock_log","sealed") if k==self.state.goal and g.fixture_is_available(k)),None):
            target=g.slots.outdoor_clues.get(self.state.goal_area) if self.state.area=="campus" else g.rooms[self.state.area].story_point
            if target and distance(target,self.state.position)<220:
                self.state.event_progress.setdefault("photos_of",{})[s_key]=self.state.goal_area
        g.sound("photo")
        if p.get("torch"):
            self.flash=.16
            self.ring_at(self.state.position)
            self.state.alarm+=6
        self.status=self.g.field.t("已儲存到相簿","Saved to album")


    def load_background(self):
        raw = self.preferences.get("wallpaper")
        if not isinstance(raw, str):
            return None
        try:
            return pg.image.load(io.BytesIO(base64.b64decode(raw, validate=True)), "wallpaper.jpg")
        except (binascii.Error, pg.error, OSError, ValueError):
            return None

    def set_background(self, source):
        from PIL import Image, ImageOps

        with Image.open(source) as original:
            if original.width * original.height > 40_000_000:
                raise ValueError("Wallpaper image exceeds 40 megapixels")
            photo = ImageOps.exif_transpose(original).convert("RGB")
            fitted = ImageOps.fit(photo, PHONE_SCREEN, Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        fitted.save(buffer, "JPEG", quality=91)
        encoded = buffer.getvalue()
        surface = pg.image.load(io.BytesIO(encoded), "wallpaper.jpg")
        self.save_preferences(wallpaper=base64.b64encode(encoded).decode("ascii"))
        self.custom_background = surface
        self.open("wallpaper")

    def background_error(self):
        self.status = self.g.field.t(
            "無法載入照片。請選擇 4000 萬像素以內的 JPG、PNG 或 WebP。",
            "Couldn't load the photo. Select a JPG, PNG or WebP under 40 megapixels.",
        )

    def import_background(self):
        try:
            import tkinter as tk
            from tkinter import filedialog
        except ImportError:
            self.status = self.g.field.t("請從遊戲相簿選照片。", "Choose a photo from the in-game album.")
            return

        picker = None
        try:
            picker = tk.Tk()
            picker.withdraw()
            picker.attributes("-topmost", True)
            filename = filedialog.askopenfilename(
                parent=picker,
                title=self.g.field.t("選擇手機桌布", "Choose phone wallpaper"),
                filetypes=[
                    (self.g.field.t("照片", "Photos"), ("*.jpg", "*.jpeg", "*.png", "*.webp")),
                ],
            )
        except tk.TclError:
            self.status = self.g.field.t("無法開啟選檔視窗，請從遊戲相簿選照片。", "Photo picker unavailable. Choose a photo from the album.")
            return
        finally:
            if picker is not None:
                picker.destroy()

        if filename:
            from PIL import Image

            try:
                self.set_background(filename)
            except (OSError, ValueError, Image.DecompressionBombError, pg.error):
                self.background_error()

    def wallpaper(self):
        if self.wall is None:
            g=self.g
            r=pg.Rect(0,0,370,636)
            r.center=g.slots.lake
            r.clamp_ip(g.world.ground.get_rect())
            self.wall=g.world.ground.subsurface(r).copy()
        return self.wall

    def rect(self,x,y,w,h,c,r=0):
        box=pg.Rect(self.x+x,self.y+y,w,h)
        dst=self.g.canvas
        if r:
            # Cache rounded masks as static textures for the GL target.
            cache=getattr(self,"masks",{})
            self.masks=cache
            k=(w,h,r,c)
            if k not in cache:
                image=pg.Surface((w,h),pg.SRCALPHA)
                pg.draw.rect(image,c,(0,0,w,h),border_radius=r)
                cache[k]=image
            dst.blit(cache[k],box)
        else:pg.draw.rect(dst,c,box)
        return box

    def label(self,msg,x,y,size=16,col=LIGHT,w=325,center=False,bold=False):
        self.g.fit_words(msg,(self.x+x,self.y+y),size,w,col,bold,"center" if center else "midleft")

    def button(self,op,msg,x,y,w=326,h=42,c=CELL,ink=LIGHT,*,enabled=True):
        box=self.rect(x,y,w,h,c if enabled else (23,39,43),12)
        if enabled:
            if box.collidepoint(self.mouse):self.rect(x,y,w,h,(255,255,255,23),12)
            self.hit.append((box,op))
        self.label(msg,x+w//2,y+h//2,16,ink if enabled else FAINT,w-14,True,True)

    def body(self,msg,x,y,width=310,size=16,col=LIGHT):
        return self.g.lines(msg,(self.x+x,self.y+y),size,width,col)-self.y

    def pages(self,n):
        self.limit=max(0,n-1)
        self.page=min(self.limit,self.page)
        if n>1:
            self.button("prev","‹",23,545,78,36)
            self.button("next","›",269,545,78,36)
            self.label(f"{self.page+1}   /   {n}",185,563,15,FAINT,130,True)

    def photo_pair(self,y,scale):
        g=self.g
        chars=g.world.characters
        old=chars.player_run
        chars.player_run=None
        chars.draw(g.canvas,(self.x+185-22*scale,self.y+y),"right",False,g.profile.appearance,0,scale,player=True)
        chars.draw(g.canvas,(self.x+185+22*scale,self.y+y),"left",False,NDX5_LOOK,0,scale)
        chars.player_run=old

    def icon(self,i,x,y):
        g=self.g
        x+=self.x
        y+=self.y
        v=g.canvas
        def line(*pts):pg.draw.lines(v,LIGHT,False,[(x+a,y+b) for a,b in pts],3)
        def oval(a,b,n,w=2):pg.draw.circle(v,LIGHT,(x+a,y+b),n,w)
        if i==0:
            pg.draw.ellipse(v,LIGHT,(x-15,y-12,30,23),2)
            line((-8,9),(-11,14),(-2,10))
            for j in (-6,0,6):oval(j,0,1,0)
        elif i==1:
            line((-14,-9),(-8,-14),(-3,-6),(-7,-2),(2,7),(6,3),(14,8),(9,14),(1,11),(-11,-1),(-14,-9))
        elif i==2:
            oval(0,-5,9)
            oval(0,-5,3,0)
            line((-7,1),(0,14),(7,1))
        elif i==3:
            pg.draw.rect(v,LIGHT,(x-11,y-14,22,28),2)
            for a in (-6,0,6):line((-6,a),(6,a))
        elif i==4:
            pg.draw.rect(v,LIGHT,(x-15,y-9,30,21),2)
            oval(0,1,6)
            line((-6,-9),(-4,-13),(4,-13),(6,-9))
        elif i==5:
            oval(0,0,14)
            line((-9,3),(-3,-4),(4,4),(10,-1))
        elif i==6:
            for j,a in enumerate((4,10,6,14,8,5,2)):line((j*4-12,-a),(j*4-12,a))
        elif i==7:
            pg.draw.rect(v,LIGHT,(x-13,y-10,26,23),2)
            line((-12,-3),(12,-3))
            for a in (-6,6):line((a,-14),(a,-7))
        else:
            oval(0,0,11)
            oval(0,0,4)
            for a in range(0,360,45):
                d=Vector2(1,0).rotate(a)
                line(d*11,d*16)

    def draw(self,mouse):
        g,s=self.g,self.state
        t=g.field.t
        p=self.data
        self.mouse=mouse
        self.hit.clear()
        now=pg.time.get_ticks()*.001
        if not self.app:
            if self.notifications_enabled and self.notice_time>0 and not s.ending and p["power"]:
                x=round(640+math.sin(now*90)*4*(self.buzz>0))
                g.panel((x-211,112,422,56),DARK)
                g.fit_words("Tab    "+t(*MSG[self.notice]).splitlines()[0],(x,140),17,392,LIGHT,True,"center")
            return
        g.buttons.clear()
        g.hotbar.clear()
        g.attack_blockers.clear()
        self.x=862+round(4*math.sin(now*90)*(self.buzz>0))
        self.y=42+int(682*(1-min(1,self.age/.23))**3)
        self.rect(-10,-10,390,656,(87,101,102),42)
        self.rect(-8,-8,386,652,(6,11,15),40)
        self.rect(0,0,370,636,DARK,34)
        screen=pg.Rect(self.x,self.y,370,636)
        if self.y>=720:return
        g.canvas.set_clip(screen)
        self.limit=0
        app=self.app
        if app in ("lock","home"):
            background = self.custom_background or self.wallpaper()
            g.canvas.blit(background, (self.x, self.y))
            contrast = 65 if self.custom_background else 115 if app == "lock" else 188
            self.rect(0, 0, *PHONE_SCREEN, (9, 27, 34, contrast))
            if self.custom_background is None:
                self.photo_pair(416 if app=="lock" else 277,2.7 if app=="lock" else 1.9)
            self.rect(0,0,370,181 if app=="lock" else 147,(7,21,26,105))
        self.label(p.get("endtime",s.clock),24,24,15,LIGHT,90,bold=True)
        self.rect(143,11,84,22,(5,10,13),11)
        for i in range(4):
            self.rect(268+5*i,29-3*(i+1),3,3*(i+1),LIGHT if i<self.signal else (67,85,91))
        self.label(str(math.ceil(p["power"]))+"%",303,24,14,RED if p["power"]<15 else LIGHT,46)
        if app=="lock":
            self.label(p.get("endtime",s.clock),185,109,60,LIGHT,330,True,True)
            self.label(t("期末考週   ·   清華大學","Finals week   ·   NTHU"),185,162,17,LIGHT,320,True)
            if self.notifications_enabled:
                self.rect(19,444,332,97,(12,28,34,226),17)
                self.label("NDX5" if not self.call else t(*MSG["ring"]),36,467,17,AMBER,bold=True)
                if self.call:
                    preview = t("解鎖後可接聽", "Unlock to answer")
                else:
                    latest = next((k for who,k,_ in reversed(p["logs"]) if who=="ndx"), "awake")
                    preview = t(*MSG[latest]).splitlines()[0]
                self.label(preview,36,507,16,LIGHT,298)
            target = "calls" if self.notifications_enabled and self.call else "home"
            self.button(target,t("解鎖   F","Unlock   F"),70,556,230,41,(41,78,79))
        elif app=="home":
            self.label("NDX5" if p.get("owner") else g.profile.name or g.tr("ui.default_name"),26,76,26,LIGHT,295,bold=True)
            if self.custom_background is None:
                self.label(t("成功湖   /   上個星期六","Lake Success   /   Last Saturday"),27,110,15,FAINT)
            self.rect(12,295,346,288,(9,21,26,196),24)
            for i,(k,n) in enumerate(APPS.items()):
                x,y=76+i%3*109,335+i//3*91
                self.rect(x-26,y-26,52,52,COLORS[i],15)
                self.icon(i,x,y)
                self.label(t(*n),x,y+40,15,LIGHT,105,True)
                self.hit.append((pg.Rect(self.x+x-51,self.y+y-30,102,85),k))
                has_alert = (i==0 and any(a[1] not in p["seen"] for a in p["logs"])) or (i==1 and self.call)
                if self.notifications_enabled and has_alert:
                    pg.draw.circle(g.canvas,RED,(self.x+x+22,self.y+y-22),6)
        else:
            self.button("back","‹",19,54,40,39)
            additional = {"wallpaper": ("桌布", "Wallpaper"), "power": ("電量耗盡", "Battery empty")}
            title = APPS.get(app) or CONTACTS.get(app) or additional.get(app, additional["power"])
            if app=="ndx" and p.get("owner"):title=[g.profile.name or g.tr("ui.default_name")]*2
            self.label(t(*title),76,73,23,LIGHT,268,bold=True)
            self.page_content(t,p,s)
        if self.status:
            self.rect(16,437,338,101,(25,59,62),16)
            self.body(self.status,29,448,304,15)
        if s.weather in ("rain","storm") and s.area=="campus" and not s.ending:
            for i in range(12):
                x,y=self.x+(59*i+17)%360,self.y+int((97*i+now*(4+i))%620)
                pg.draw.ellipse(g.canvas,(190,227,236,90),(x,y,3+i%4,7+i%4),1)
        if p["crack"] and not p.get("owner"):
            for pts in ([(0,173),(27,202),(20,219),(67,265)],[(27,202),(46,197),(86,213)],[(369,405),(342,457),(294,484),(278,540)],[(342,457),(349,497),(329,516)]):
                pg.draw.lines(g.canvas,(230,239,245,128),False,[(self.x+x,self.y+y) for x,y in pts],1)
        if p["brightness"]<3 or p["save"]:
            self.rect(0,0,370,636,(4,12,15,22*(3-p["brightness"])+15*p["save"]))
        self.label("Tab   "+t("收起","Close"),28,612,14,FAINT,120)
        self.rect(135,613,100,4,LIGHT,2)
        self.hit.append((pg.Rect(self.x+120,self.y+591,130,43),"home"))
        self.hit.append((pg.Rect(self.x,self.y+590,117,45),"close"))
        g.canvas.set_clip(None)
        if self.flash:g.shade((241,242,222,int(130*self.flash/.16)))


    def page_content(self,t,p,s):
        g=self.g
        app=self.app
        if app=="chat":
            for i,(k,n) in enumerate(CONTACTS.items()):
                y=116+100*i
                box=self.rect(20,y,330,89,CELL,15)
                self.hit.append((box,k))
                self.label(t(*n),36,y+25,17,TEAL,bold=True)
                log=next((a for a in reversed(p["logs"]) if a[0]==k),None)
                if log:
                    self.label(log[2],277,y+25,14,AMBER if log[1] not in p["seen"] else FAINT,65)
                    self.label(t(*MSG[log[1]]).splitlines()[0],36,y+59,15,LIGHT,295)
            if p["queue"]:self.label(t("等待連線","Waiting for signal"),26,547,15,AMBER)
        elif app in CONTACTS:
            items=[v for v in p["logs"] if v[0]==app]
            self.pages((len(items)+2)//3)
            y=107
            for who,k,at in items[3*self.page:3*self.page+3]:
                mine=k in ("sent","ask","reply","friend")
                if app=="ndx" and p.get("owner"):mine=k not in ("sent","ask")
                text=t(*MSG[k])
                if k=="scheduled":text=g.story_name(p["delayed"][1])+"  "+text
                h=43+23*len(g.fonts.wrapped(text,15,286))
                x=43 if mine else 19
                self.rect(x,y,308,h,(32,79,72) if mine else CELL,14)
                label=(t("我","Me") if mine else t(*CONTACTS[who]))+"    "+at
                if k=="old":label=t("復原的對話　／　昨天","Recovered chat · Yesterday")
                elif p.get("owner") and who=="ndx":label=("NDX5" if mine else g.profile.name or g.tr("ui.default_name"))+"    "+at
                if mine and not s.ending:label+="   "+(t("傳送中","Sending") if p["queue"] else t("已送出","Sent"))
                self.label(label,x+12,y+17,13,AMBER)
                self.body(text,x+12,y+32,286,15)
                y+=h+9
            if not items:self.label(t("暫無訊息","No messages yet"),26,149)
            if not s.ending and "lock_log" not in s.observations and app=="ndx" and not any(x in p["flags"] for x in ("msg.sent","msg.ask")):
                self.button("sent",t("我醒了，你在哪？","Where are you?"),20,487,158)
                self.button("ask",t("昨晚怎麼了？","Last night?"),191,487,158)
            if not s.ending and app=="family" and "msg.reply" not in p["flags"]:
                self.button("reply",t("回覆　晚一點到家","Reply · Home later"),22,487)
        elif app=="calls":
            self.label(t("家裡　未接來電 ","Home · Missed   ")+str(p["missed"])+"     "+p.get("last_call",""),25,124,17,AMBER)
            if self.call and not s.ending:self.button("answer",t("接聽家裡來電","Answer Home"),22,149,326,46,(31,103,84))
            if not s.ending:
                for i,k in enumerate(["ndx","family","safe",*s.team[:1]]):
                    name=t(*CONTACTS[k]) if k in CONTACTS else g.story_name(k)
                    self.button("dial/"+k,t("撥給　","Call   ")+name,22,209+i*54)
            if p.get("dialed"):
                who,when=p["dialed"]
                self.label(t("上次撥出　","Last call   ")+when+"  "+(t(*CONTACTS[who]) if who in CONTACTS else g.story_name(who)),23,561,14,FAINT)
        elif app=="map":
            bounds=g.world_map_bounds
            if self.atlas is None:
                self.scale=min(330/bounds.w,235/bounds.h)
                self.atlas=campus_atlas(bounds,(round(bounds.w*self.scale),round(bounds.h*self.scale)),self.scale,g.map_colors())
            at=Vector2(self.x+185-self.atlas.get_width()/2,self.y+112)
            g.canvas.blit(self.atlas,at)
            pin=p.get("pin")
            for pos,col in [(g.map_goal_point(),AMBER),(g.slots.start if s.event_progress.get("fate") else g.map_player_point(),TEAL),(g.slots.outdoor_clues.get(pin,g.map_points.get(pin)),RED)]:
                if pos:
                    point=at+Vector2(pos)*self.scale
                    pg.draw.circle(g.canvas,DARK,point,7)
                    pg.draw.circle(g.canvas,col,point,5)
            self.label(t("我的位置　","You    ")+place(g,"gate" if s.ending and s.event_progress.get("fate") else s.area),23,362,16,TEAL)
            self.label(t("目標　","Goal   ")+(place(g,s.goal_area) if s.outbreak and not s.ending else "—"),23,394,16,AMBER)
            self.label("NDX5   "+t("最後定位　","Last pin   ")+(place(g,pin) if pin else "—"),23,426,16,RED)
            self.label(t("離線地圖","Offline map") if not self.signal else t("校園導覽","Campus guide"),23,467,15,FAINT)
            if not s.ending:self.button("detail",t("展開地圖   M","Full map   M"),22,520)
        elif app=="notes":
            notes=list(g.clue_entries())
            self.pages(1+len(notes))
            if self.page:
                title,body=notes[self.page-1]
                self.label(title,24,141,20,AMBER,bold=True)
                self.body(body,24,177)
            else:
                self.label(t("目前任務","Objective"),24,126,18,AMBER,bold=True)
                self.body(g.route_hint() if not s.ending else story.outcome_line(g),24,155)
                self.label(t("支援紀錄","Support"),24,269,17,TEAL)
                for i,k in enumerate(story.LEADS):
                    yes=k in s.event_progress.get("investigated",[])
                    self.label(("+ " if yes else "— ")+t(*(story.LABELS[k] if yes else story.LEADS[k][1])),24,302+32*i,15,TEAL if yes else FAINT)
                waypoint=g.active_waypoint()
                if waypoint:self.body(g.map_waypoint_description(waypoint),24,411,315,14,AMBER)
            if not s.ending:self.button("detail",t("全部任務與事件   J","All tasks   J"),22,487)
        elif app=="photos":
            n=len(p["photos"])
            self.pages(n+1+int("msg.backup" in p["flags"]))
            if self.page<n:
                at,area,raw=p["photos"][self.page]
                if raw not in self.photo_cache:
                    if len(self.photo_cache)>6:self.photo_cache.clear()
                    self.photo_cache[raw]=pg.image.load(io.BytesIO(base64.b64decode(raw)),"shot.jpg")
                g.canvas.blit(self.photo_cache[raw],(self.x+17,self.y+128))
                self.label(at+"    "+place(g,area),23,349,16,FAINT)
            elif self.page==n:
                g.canvas.blit(self.wallpaper(),(self.x+17,self.y+126),(17,189,336,210))
                self.photo_pair(325,2.4)
                self.label(t("上週六　成功湖　和 NDX5","Last Saturday · With NDX5"),23,365,16)
            else:
                g.canvas.blit(self.wallpaper(),(self.x+17,self.y+126),(17,45,336,210))
                self.rect(17,126,336,210,(17,30,42,165))
                g.world.characters.draw(g.canvas,(self.x+187,self.y+320),"down",False,g.profile.appearance,0,2.4,player=True)
                for i in range(8):self.rect(17,131+i*25,336,2,(144,184,196,45))
                self.label(t("昨天 23:48　玻璃裡的人戴著你的紅線。","23:48 · Your red thread in the reflection."),22,363)
            if not s.ending:
                self.button("photo",t("拍攝現場","Take photo"),22,402,157)
                self.button("torch",t("閃光燈","Flash")+(" ON" if p.get("torch") else " OFF"),191,402,157)
                if self.page < n:
                    self.button("wallpaper_album", t("設為桌布", "Set as wallpaper"), 22, 452)
                self.label(t("保留最近六張。閃光會引來感染者。","Last 6 photos. Flash attracts infected."),23,518,14,FAINT)
        elif app=="forum":
            feed=[("15:17",t("二餐今天的雞腿也太小","That was one tiny chicken leg.")),("16:48",t("為什麼學校突然一堆救護車？","What's with all the ambulances?"))]
            if s.outbreak and self.signal:p["feed"]=max(p.get("feed",0),1+int(s.elapsed-s.outbreak_at>60)+int(s.elapsed-s.outbreak_at>165)+int(s.elapsed-s.outbreak_at>270))
            feed.extend([(t("目擊","Seen"),t("有人在","Trouble at ")+place(g,s.incident_site)+t("咬人，快跑！","! Run!")),(t("未證實","Rumor"),t("北門已經封死了，別去。","The gate is sealed.")),(t("校安","Security"),t("更正，封閉的是車道。行人可到北門檢傷。","Only the vehicle lane is closed. Walk to triage.")),("…",t("有人還在嗎？","Anyone left?"))][:p.get("feed",0)])
            for i,(at,text) in enumerate(reversed(feed[-5:])):
                self.label(at,24,121+i*86,13,AMBER)
                self.body(text,24,138+i*86,316,16)
            if not self.signal:self.label(t("離線快取","Offline"),24,555,14,FAINT)
        elif app=="audio":
            recovered=self.recording=="memo"
            self.label("NDX5   /   "+("16:52" if recovered else "17:34"),23,135,19,AMBER)
            clips=(("林學姊，他醒了。","Lin, they're awake."),("他什麼都不記得了。","They don't remember a thing."),("妳說的藥還有嗎？","Do you have any doses left?")) if recovered else (("喂，你醒了沒？","Hey, are you awake?"),("門我幫你帶上了。","I closed your door."),("等我回來。","Wait for me."))
            for i in range(63):
                a=6+int(33*abs(math.sin(i*.46)*math.cos(i*.23)))
                self.rect(27+5*i,225-a,3,2*a,TEAL if i/63<self.audio_time/self.duration else FAINT)
            index=sum(self.audio_time>=t0 for t0 in ((2.94,4.92) if recovered else (2.36,4.32)))
            self.body(t(*clips[index]) if self.audio_time>=0 else t("語音留言　／　同步字幕","Voice memo  /  Captions"),24,298)
            self.button("record",t("播放紀錄","Play recording"),22,383)
            if "echo_log" in s.observations:
                self.button("switch_record",t("切換留言","Switch recording"),22,446)
        elif app=="calendar":
            for i,(at,info) in enumerate([("09:00",t("明天　期末考","Final exam tomorrow") if s.minute<1440 else t("今天　期末考","Final exam today")),("12:30",t("跟 NDX5 吃午餐","Lunch with NDX5")),("17:00",t("還圖書館的書","Return library books"))]):
                self.rect(25,135+i*94,3,57,TEAL)
                self.label(at,43,145+i*94,16,FAINT)
                self.label(info,43,174+i*94,19,LIGHT)
        elif app=="wallpaper":
            preview = pg.Rect(self.x+116, self.y+106, 138, 237)
            background = self.custom_background or self.wallpaper()
            if self.wallpaper_preview is None or self.wallpaper_preview[0] is not background:
                self.wallpaper_preview = (background, pg.transform.smoothscale(background, preview.size))
            g.canvas.blit(self.wallpaper_preview[1], preview)
            if self.custom_background is None:
                self.photo_pair(284, .85)
            pg.draw.rect(g.canvas, FAINT, preview, 1)
            self.button("wallpaper_import", t("從電腦選照片", "Choose photo from computer"), 22, 365)
            self.button("photos", t("從遊戲相簿選照片", "Open in-game album"), 22, 418)
            if self.custom_background is not None:
                self.button("wallpaper_default", t("還原 NDX5 合照", "Restore NDX5 wallpaper"), 22, 539)
        elif app in ("settings","power"):
            if s.ending:
                self.body(t("已封存。可查看這一局的紀錄。","Archived. You can browse this run."),24,130)
                return
            if app=="settings":
                enabled = self.notifications_enabled
                self.button("notifications", t("通知　","Notifications   ")+(t("開啟","On") if enabled else t("關閉","Off")),22,108)
                if enabled:
                    mode = t(*[("靜音","Silent"),("震動","Vibrate"),("鈴聲","Ring")][p["mode"]])
                    self.button("mode",t("提示方式　","Alert style   ")+mode,22,157)
                    self.label(t("鈴聲可能引來附近的感染者","Audible alerts can attract infected"),24,215,14,AMBER)
                else:
                    self.label(t("訊息與通話仍會留在手機裡","Messages and calls still appear in their apps"),24,180,14,FAINT)
                self.button("wallpaper",t("桌布","Wallpaper"),22,240)
                self.button("brightness",t("亮度　","Brightness   ")+str(p["brightness"])+"/3",22,289)
                self.button("save",t("省電模式","Power saving")+(" ON" if p["save"] else " OFF"),22,338)
            else:self.body(t("手機沒電了。地圖與任務仍可用 M、J 查看。","Battery flat. Press M or J outside the phone."),24,131)
            self.button("bank",t("使用行動電源　","Power bank   ")+str(p["banks"]),22,392 if app=="settings" else 322)
            can_charge = p["power"] < 100
            outlet = t("使用插座　／　1 分鐘","Charge at outlet · 1 min") if can_charge else t("電量已滿","Battery full")
            self.button("plug",outlet,22,448 if app=="settings" else 378,enabled=can_charge)
            self.label(t("充電線","Cable")+("  OK" if p["cable"] else "  —"),24,561,15,FAINT)
