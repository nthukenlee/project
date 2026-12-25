"""Sandbox field notebook. The draft is separate from both presets and a live run."""
import pygame as pg
from . import graphics as art, ink_hud, field_notes as notes
from .sandbox import CHOICES, LIMITS, TABS, WEATHERS, ALL, validated

PAGES=(
    ("density","hp","damage","speed","vision","hearing"),
    ("hunger","thirst","infection","food","water","bandage","initial_food","initial_water","initial_bandage"),
    ("start","trial","xp","cooldown","skills"),
    ("boss_hp","boss_damage","tell","recovery"),
    ("sky","fixed","cycle","rate","light","effects","visual"),
)
LABELS={
    "density":("出現數量","Population"),"hp":("生命值","Health"),"damage":("攻擊傷害","Damage"),
    "speed":("移動速度","Movement speed"),"vision":("視野距離","Sight range"),"hearing":("腳步聽距","Footstep range"),
    "hunger":("飽足消耗","Hunger drain"),"thirst":("水分消耗","Thirst drain"),"infection":("玩家感染","Player infection"),
    "food":("食物補給","Food loot"),"water":("飲水補給","Water loot"),"bandage":("醫療補給","Medical loot"),
    "initial_food":("攜帶食物","Starting food"),"initial_water":("攜帶飲水","Starting water"),"initial_bandage":("背包繃帶","Reserve bandages"),
    "start":("取得方式","First skill"),"trial":("候選池","Skill pool"),"xp":("戰技經驗","Skill XP"),"cooldown":("冷卻時間","Cooldown time"),
    "boss_hp":("首領生命","Boss health"),"boss_damage":("招式傷害","Attack damage"),"tell":("預警時間","Warning duration"),
    "recovery":("招式間隔","Recovery time"),"sky":("天氣模式","Weather mode"),"fixed":("固定天氣","Fixed weather"),
    "cycle":("輪替清單","Rotation"),"rate":("輪替速度","Change speed"),"light":("時段光線","Time of day"),
    "effects":("天候影響","Gameplay effects"),"visual":("雨雪與霧量","Rain, snow and fog"),
}
VALUES={
    "infection":("開啟|關閉","On|Off"),"trial":("已解鎖|全 16 招試用","Unlocked|Try all 16"),
    "start":("劇情取得|自選起始技能","Story|Choose skills"),"sky":("原版動態|固定|自訂輪替","Dynamic|Fixed|Rotation"),
    "rate":("標準|慢速|快速","Standard|Slow|Fast"),"light":("隨劇情|白天|黃昏|夜晚","Story|Day|Dusk|Night"),
    "effects":("標準|加強|僅畫面與聲音","Standard|Stronger|Audiovisual only"),
    "visual":("標準|高|低","Standard|High|Low")
}
HINTS=(
    ("數量影響校園散兵和屍潮，任務必要角色保留。點百分比可直接輸入。","Population affects roaming infected and waves. Click a percentage to type."),
    ("傷害與感染可分開設定。補給調整地圖物資，攜帶數量只影響開局。","Infection is independent of damage. Loot and starting stock are separate."),
    ("選取順序對應 Q、E、C。重複點選升階，三級後移除。空欄從劇情取得。","Click in Q/E/C order. Click again to rank up, then remove. Empty starts with the story."),
    ("預警越長，閃避時間越多。招式間隔越短，首領越快再次出招。","Longer warnings give more time to dodge. Shorter recovery makes the boss attack sooner."),
    ("固定時段只改光線，任務時鐘照常前進。雨雪與霧量不影響戰鬥。","Lighting leaves the story clock running. Particle density does not change combat."),
)

class Editor:
    def __init__(self,g):
        self.g=g
        self.tab=self.slot=0
        self.cfg=validated()
        self.edit=self.text=self.note=self.drag=""
        self.saved=g.store.read("sandbox_presets",dict) or {}

    def finish(self,apply=True):
        if self.edit:
            if apply and self.text.strip():
                if self.edit=="name":self.name=self.text.strip()
                else:
                    lo,hi=LIMITS[self.edit]
                    self.cfg[self.edit]=max(lo,min(hi,int(self.text)))
            self.g.focus_name(False)
            self.edit=self.text=""

    def append(self,text):
        if self.edit=="name":
            self.text=(self.text+"".join(c for c in text if c.isprintable()))[:12]
        elif self.edit:self.text=(self.text+"".join(c for c in text if c in "0123456789"))[:3]

    @property
    def title(self):
        return getattr(self,"name","") or self.saved.get(str(self.slot),{}).get("name") or self.g.field.t("方案 ","Preset ")+str(self.slot+1)

    def key(self,key):
        if self.edit:
            if key==pg.K_BACKSPACE:self.text=self.text[:-1]
            elif key in (pg.K_RETURN,pg.K_KP_ENTER,pg.K_ESCAPE):self.finish(key!=pg.K_ESCAPE)
        elif key==pg.K_ESCAPE:self.action("back")
        elif key in (pg.K_RETURN,pg.K_KP_ENTER):self.action("go")
        elif key in (pg.K_LEFT,pg.K_RIGHT,pg.K_TAB):self.action("tab/"+str((self.tab+(-1 if key==pg.K_LEFT else 1))%5))

    def slide(self,x):
        if not self.drag:return
        lo,hi=LIMITS[self.drag]
        value=lo+(hi-lo)*max(0,min(1,(x-516)/388))
        self.cfg[self.drag]=max(lo,min(hi,round(value/5)*5))

    def action(self,cmd):
        g,c=self.g,self.cfg
        t=g.field.t
        self.finish()
        self.note=self.drag=""
        op,_,k=cmd.partition("/")
        if op=="tab":self.tab=int(k)
        elif op=="reset":
            defaults=validated()
            for key in PAGES[self.tab]:c[key]=defaults[key]
        elif op=="slot":
            self.slot=(self.slot+1)%5
            self.name=""
        elif op=="save":
            self.saved[str(self.slot)]={"name":self.title,"cfg":validated(c)}
            g.store.write("sandbox_presets",self.saved)
            self.note=t("已儲存方案","Preset saved")
        elif op=="load":
            item=self.saved.get(str(self.slot))
            if item:
                self.cfg=validated(item["cfg"])
                self.name=item["name"]
                self.note=t("已載入方案","Preset loaded")
        elif op=="edit":
            self.edit=k
            self.text=""
            g.focus_name(True)
        elif op=="slide":
            self.drag=k
            self.slide(g.mouse()[0])
        elif op in ("plus","minus"):
            lo,hi=LIMITS[k]
            c[k]=min(hi,max(lo,c[k]+(5 if op=="plus" else -5)))
        elif op=="set":
            key,i=k.split("/")
            c[key]=CHOICES[key][int(i)]
            if key=="trial" and not c[key]:
                c["skills"]={a:b for a,b in c["skills"].items() if a in g.unlocks.available}
        elif op=="weather":
            if k in c["cycle"]:
                if len(c["cycle"])>1:c["cycle"].remove(k)
            else:c["cycle"].append(k)
        elif op=="skill":
            ranks=c["skills"]
            if k in ranks and ranks[k]==3:del ranks[k]
            elif k in ranks or len(ranks)<3:ranks[k]=ranks.get(k,0)+1
            else:self.note=t("已滿三招，點選原技能至移除後再選。","Three equipped. Cycle a selected skill to remove it.")
        elif op=="back":g.scene="setup"
        elif op=="go":g.action("depart_run")

    def draw(self,mouse):
        g,c=self.g,self.cfg
        t=g.field.t
        paper,gold,dim=notes.PEN,notes.STAMP,notes.GREY
        g.draw_menu_backdrop(pg.time.get_ticks())
        g.shade((9,15,19,135))
        notes.paper(g,(80,26,1120,668))
        def button(x,y,w,h,text,cmd,active=False,enabled=True):
            g.button((x,y,w,h),text,"sb/"+cmd,mouse,accent=active,enabled=enabled)
        g.words(t("沙盒設定","Sandbox"),(122,55),29,paper,True)
        g.interface.mono(g.canvas,"NTHU   /   04",(303,68),14,gold,"midleft")
        button(531,52,80,38,f"{self.slot+1} / 5 >","slot")
        title=(self.text+g.name_composition+"|") if self.edit=="name" else self.title
        button(617,52,225,38,title,"edit/name",self.edit=="name")
        button(850,52,140,38,t("儲存方案","Save preset"),"save")
        button(997,52,158,38,t("載入方案","Load preset"),"load",False,str(self.slot) in self.saved)
        for i,tab in enumerate(TABS):
            button(122+i*208,111,201,44,t(*tab),"tab/"+str(i),self.tab==i)
        keys=list(PAGES[self.tab])
        if self.tab==4:
            keys=[k for k in keys if k not in ("fixed","cycle") or k==c["sky"]]
            if c["sky"]=="fixed":keys.remove("rate")
        if self.tab==2:keys.remove("skills")
        step=min(70,390//len(keys)) if self.tab!=2 else 44
        for j,key in enumerate(keys):
            y=172+j*step
            notes.rule(g,125,y+step-3,1027,(61,78,72))
            mid=y+step//2-2
            g.fit_words(t(*LABELS[key]),(141,mid),18,228,paper,True,"midleft")
            if key in LIMITS:
                lo,hi=LIMITS[key]
                button(442,mid-17,51,34,"-","minus/"+key)
                button(928,mid-17,51,34,"+","plus/"+key)
                x=round(516+388*(c[key]-lo)/(hi-lo))
                art.draw.line(g.canvas,(84,99,88),(516,mid),(904,mid),4)
                art.draw.line(g.canvas,gold,(516,mid),(x,mid),4)
                base=round(516+388*(100-lo)/(hi-lo))
                art.draw.line(g.canvas,paper,(base,mid-7),(base,mid+7),1)
                art.draw.circle(g.canvas,gold,(x,mid),7)
                g.buttons.append((pg.Rect(504,mid-17,414,34),"sb/slide/"+key,True))
                value=self.text+"|" if self.edit==key else str(c[key])+"%"
                button(1003,mid-17,130,34,value,"edit/"+key,self.edit==key)
            else:
                options=WEATHERS if key=="cycle" else CHOICES[key]
                if key in VALUES:labels=t(*VALUES[key]).split("|")
                elif key in ("fixed","cycle"):labels=[g.tr("weather."+w) for w in options]
                elif key in ("food","water","bandage"):labels=t("普通|充足|稀少","Normal|Plenty|Scarce").split("|")
                else:labels=[str(v) if key.startswith("initial") else str(v)+"%" if v else t("關閉","Off") for v in options]
                width=700//len(options)
                for i,opt in enumerate(options):
                    cmd="weather/"+opt if key=="cycle" else f"set/{key}/{i}"
                    on=opt in c[key] if key=="cycle" else opt==c[key]
                    button(442+i*width,mid-17,width-7,34,labels[i],cmd,on)
        if self.tab==2:
            if c["start"]=="custom":
                for i,k in enumerate(ink_hud.SKILLS):
                    x,y=129+i%4*257,353+i//4*53
                    ranks=c["skills"]
                    enabled=c["trial"] or k in g.unlocks.available
                    button(x,y,249,48,"","skill/"+k,k in ranks,enabled)
                    ink_hud.image(g,k,(x+26,y+24),39)
                    g.fit_words(g.field.name(ALL[k]),(x+49,y+24),15,133,paper if enabled else dim,True,"midleft")
                    caption=("QEC"[list(ranks).index(k)]+" Lv."+str(ranks[k])) if k in ranks else "" if enabled else t("未解鎖","Locked")
                    g.words(caption,(x+238,y+24),13,gold,True,"midright")
            else:
                ink_hud.item(g,"journal",(242,444),85)
                g.words(t("跟著目擊者的線索，取得第一招。","Follow the witness to acquire your first skill."),(337,402),22,gold,True)
                g.words(t("試用技能只在這局有效，百科保留原有解鎖進度。","Trial skills do not change your permanent collection."),(337,453),17,paper)
        hint=t(*HINTS[self.tab])
        if self.tab==2 and c["trial"]:
            hint=t("試用局不計永久進度。依序選 Q、E、C，連點升階，三級再點一次移除。","No permanent progress in trial runs. Choose Q/E/C in order. Click again to rank up or remove after Lv.3.")
        if 52<=mouse[1]<91 and 531<=mouse[0]<1155:
            hint=t("點編號切換存檔格，點名稱可改名。儲存時會更新目前選取的方案。","Click the number to switch slots or the name to rename. Save updates the selected slot.")
        g.fit_words(self.note or hint,(133,585),16,1010,gold if self.note else dim,anchor="midleft")
        notes.rule(g,124,606,1029,(105,106,82))
        button(125,622,134,44,t("返回","Back"),"back")
        button(273,622,176,44,t("重設此頁","Reset page"),"reset")
        g.words(t("← →  切換分頁","← →  Change tab"),(527,644),15,dim,False,"midleft")
        button(913,622,240,44,t("進入校園","Enter campus"),"go",True)
