"""Campus field notebook layout. Shared ink, stock and spacing."""
from . import graphics as pg, vfx_and_ui as ui
from .campus_roguelike import MODES
from . import ink_hud

STOCK=(228,222,198)
PEN=(245,235,209)
GREY=(181,195,181)
STAMP=(236,188,114)
SEAL=(149,55,37)
OCHRE=(244,201,128)
WHITE=(246,239,218)
DIM=(176,192,179)
WASH=(16,29,29,204)
MODENAMES={"sandbox":("沙盒","Sandbox"),"normal":("普通","Normal"),"story":("劇情","Story"),"nightmare":("噩夢","Nightmare")}
DESC={
"sandbox":("自訂殭屍、生存、技能、首領與天氣。","Customize combat, survival, skills and weather."),
"normal":("標準補給與警戒速度，適合第一次探索。","Standard supplies and alert speed."),
"story":("降低傷害與敵人數量，補給較多，預警較長。","Fewer threats, more supplies and longer tells."),
"nightmare":("補給稀少，敵人更敏銳，首領會追加連招。","Scarce supplies, dense hordes and new combos.")}

def rule(g,x,y,w,c):
    pg.draw.line(g.canvas,c,(x,y),(x+w,y))

def corners(g,box,color):
    x,y,w,h=box
    for a,b,i,j in ((x+6,y+6,1,1),(x+w-7,y+6,-1,1),(x+6,y+h-7,1,-1),(x+w-7,y+h-7,-1,-1)):
        pg.draw.line(g.canvas,color,(a,b),(a+i*16,b))
        pg.draw.line(g.canvas,color,(a,b),(a,b+j*16))
        pg.draw.rect(g.canvas,color,(a+4*i-1,b+4*j-1,3,3))

def folio(g,rect):
    r=pg.Rect(rect)
    pg.draw.rect(g.canvas,(6,11,15,105),r.move(5,7))
    pg.draw.rect(g.canvas,(14,25,27,248),r)
    ink_hud.wash(g,(r.x,r.y,r.w,65),(36,59,54,176),2)
    pg.draw.rect(g.canvas,(120,108,81),r,1)
    corners(g,r,(215,173,110))
    pg.draw.rect(g.canvas,SEAL,(r.x+25,r.y,6,45))
    rule(g,r.x+22,r.y+63,r.w-44,(98,96,76))
    ink_hud.wash(g,(r.right-160,r.y+5,121,55),(*OCHRE,171),3)
    return r

def paper(g,rect):
    box=pg.Rect(rect)
    pg.draw.rect(g.canvas,(8,14,13,80),box.move(5,8))
    pg.draw.rect(g.canvas,(13,25,27,249),box)
    ink_hud.wash(g,(box.x+3,box.y+2,box.w-6,box.h-4),(37,56,54,163))
    pg.draw.rect(g.canvas,(121,106,76),box,1)
    pg.draw.rect(g.canvas,(161,134,84,87),box.inflate(-14,-14),1)
    corners(g,box,(215,173,110))
    return box

STRENGTHS = {
    "runner": ("田徑隊　移動速度 +10%", "Track team   Movement +10%"),
    "breath": ("長跑習慣　體力恢復 +25%", "Endurance   Stamina recovery +25%"),
    "fighter": ("拳擊社　造成傷害 +12%", "Boxing club   Damage +12%"),
    "light": ("步伐輕盈　閃避少耗 6 點體力", "Light feet   Dodge costs 6 less stamina"),
}
WEAKNESSES = {
    "thirsty": ("容易口渴　水分消耗 +20%", "Dry mouth   Water use +20%"),
    "hungry": ("容易餓　飽足消耗 +25%", "Fast metabolism   Hunger +25%"),
    "frail": ("怕痛　受到傷害 +10%", "Tender   Damage taken +10%"),
    "stiff": ("關節僵硬　閃避冷卻延長 0.3 秒", "Stiff joints   Dodge cooldown +0.3 s"),
}

def trait_list(g, traits, x, y, width):
    for i, key in enumerate(traits):
        good = key in STRENGTHS
        info = STRENGTHS[key] if good else WEAKNESSES[key]
        tone = ink_hud.JADE if good else (251,148,123)
        g.words("+" if good else "-",(x,y+32*i),22,tone,True,"midleft")
        g.fit_words(g.field.t(*info),(x+28,y+32*i),17,width-30,tone,True,"midleft")

def setup(g,mouse):
    t=g.field.t
    g.draw_menu_backdrop(pg.time.get_ticks())
    g.shade((13,24,25,152))
    paper(g,(160,65,960,588))
    ink_hud.wash(g,(185,86,264,49),(*SEAL,255),2)
    g.interface.mono(g.canvas,"NTHU   /   17:42",(206,110),15,WHITE,"midleft")
    ink_hud.image(g,2,(1004,133),104)
    g.words(t("竹","H"),(1004,133),26,STAMP,True,"center")
    pg.draw.line(g.canvas,(154,141,112),(618,213),(618,514))
    g.words(t("出發前","Before departure"),(204,137),31,PEN,True)
    g.words(t("本局難度","Difficulty"),(207,213),17,GREY,True)
    rule(g,207,191,865,GREY)
    rule(g,207,548,865,GREY)
    for i,k in enumerate((*MODES,"sandbox")):
        r=pg.Rect(206,244+74*i,393,70)
        active=g.mode==k
        if active or r.collidepoint(mouse):ink_hud.wash(g,r,(*SEAL,176) if active else (62,91,82,192),2)
        if active:pg.draw.rect(g.canvas,STAMP,(r.x,r.y,3,r.h))
        g.words(t(*MODENAMES[k]),(r.x+16,r.y+9),20,STAMP if active else PEN,True)
        g.words(t("調整規則  ›","Edit rules  ›") if k=="sandbox" else t("撤離 ","Evac ")+f"{MODES[k].evac} s",(r.right-17,r.y+11),15,GREY,False,"topright")
        g.fit_words(t(*DESC[k]),(r.x+16,r.y+39),15,362,PEN)
        g.buttons.append((r,"mode/"+k,True))
    ink_hud.item(g,"journal",(663,224),34)
    g.words(t("目擊紀錄","Witness report"),(693,213),17,GREY,True)
    g.words("17:42    /    "+t("新竹","HSINCHU"),(645,270),19,STAMP,True)
    g.fit_words(t("「我剛才還打得通他的手機。」","“I had him on the phone a minute ago.”"),(645,315),20,410,PEN,True)
    rule(g,645,368,405,(152,155,137))
    g.lines(t("停電後，沿著地圖上的記號去找目擊者。先用手邊的武器防身，留意沿路可以帶走的物資。",
              "After the blackout, find the witness on your map. Defend yourself with basic attacks and gather supplies."),(645,399),17,390,PEN)
    g.words(t("左鍵  揮擊     右鍵  重擊     空白鍵  閃避","LMB  Strike    RMB  Heavy    Space  Dodge"),(645,501),15,GREY)
    g.button((207,575,134,43),t("返回","Back"),"setup_back",mouse)
    g.words(t("1 – 4  選擇難度      Enter  出發","1 – 4  Difficulty      Enter  Set out"),(374,596),15,GREY,False,"midleft")
    g.button((879,575,193,43),t("進入校園","Depart"),"depart_run",mouse,accent=True)

def status(g,mouse,place):
    s,r=g.run_state,g.field.run
    t=g.field.t
    from . import ink_hud
    box=ink_hud.vitals(g.field)
    if box.collidepoint(mouse):
        ink_hud.wash(g,(-38,168,455,49),(5,12,15,195))
        g.fit_words(t(*MODENAMES[s.difficulty])+"  /  "+g.phase_text(),
                    (32,192),14,324,WHITE,anchor="midleft")
        box.height += 28
    if s.evac_until:
        g.words(t("撤離","EVAC")+f"   {max(0,int(s.evac_until-s.elapsed))} s",(641,134),22,OCHRE,True,"center")
    import math
    remaining=math.ceil(s.weather_until-s.elapsed)
    if 0<remaining<=12 and s.next_weather()!=s.weather and (s.elapsed>=s.storm_until or s.sandbox.get("sky")=="cycle"):
        pg.draw.rect(g.canvas,WASH,(22,box.bottom+3,274,25))
        g.fit_words(g.tr("ui.weather_forecast",weather=g.tr("weather."+s.next_weather()),seconds=remaining),
                    (36,box.bottom+16),14,248,WHITE,anchor="midleft")
        return box.bottom+33
    return box.bottom+9


def title(g,mouse):
    t=g.field.t
    g.interface.mono(g.canvas,"HSINCHU    /    17:42",(80,90),16,OCHRE)
    ink_hud.wash(g,(30,122,430,155),(*OCHRE,146),3)
    rule(g,82,124,344,(179,174,142))
    pg.draw.rect(g.canvas,SEAL,(407,89,20,26))
    pg.draw.rect(g.canvas,WHITE,(410,92,14,20),1)
    g.words(t("清","H"),(417,102),12,WHITE,True,"center")
    g.interface.heading(g.canvas,t("清華拾光","Last Report"),(73,143),82,516,g.localizer.language,WHITE)
    g.words(t("出口還開著","The exit is still open"),(83,263),24,WHITE)
    rule(g,82,316,344,(179,174,142))
    entries=[(t("新遊戲","New game"),"customize",True),(t("繼續遊戲","Continue"),"continue",bool(g.resume_run)),
             (t("技能樹","Skill tree"),"outbreak_tree",True),(t("技能百科","Skill codex"),"codex",True),
             (g.tr("ui.tutorial"),"tutorial",True),
             (g.tr("ui.settings"),"settings",True),(g.tr("ui.quit"),"quit",True)]
    for i,(label,action,enabled) in enumerate(entries):
        y=341+i*43
        r=pg.Rect(78,y,254,41)
        hover=r.collidepoint(mouse) and enabled
        if hover:
            ink_hud.wash(g,r,(*SEAL,168),2)
            pg.draw.rect(g.canvas,OCHRE,(78,y+6,3,28))
        g.interface.mono(g.canvas,f"0{i+1}",(93,y+21),14,OCHRE if enabled else GREY,"midleft")
        g.words(label,(143 if hover else 136,y+20),21,OCHRE if hover else WHITE if enabled else (128,137,123),hover,"midleft")
        g.buttons.append((r,action,enabled))
    g.fit_words(g.tr("ui.unofficial"),(1231,676),14,575,WHITE,anchor="midright")

def skill_records(g):
    known = set(g.unlocks.available)
    # Older saves may contain a skill acquired before the first permanent record.
    if g.resume_run and not g.resume_run.sandbox.get("trial"):
        known.update(g.resume_run.combat_build.get("skills",{}))
        known.update((g.resume_run.boss_save or {}).get("build",{}).get("skills",{}))
    return known.intersection(ui.ALL)


def codex(g, mouse):
    from .survival_ui import icon
    t = g.field.t
    owned = skill_records(g)
    keys = ink_hud.SKILLS
    g.shade((6,14,17,139))
    paper(g,(101,46,1078,628))
    ink_hud.wash(g,(130,64,187,57),(*SEAL,210),2)
    g.words(t("技能百科","Skill codex"),(222,91),26,PEN,True,"center")
    g.interface.mono(g.canvas,"NTHU   /   FIELD NOTES",(337,93),15,DIM,"midleft")
    g.words(t("已解鎖","Unlocked"),(887,93),17,ink_hud.JADE,True,"midright")
    g.interface.mono(g.canvas,f"{len(owned):02} / {len(keys)}",(914,94),20,OCHRE,"midleft")
    g.button((1017,73,122,39),t("返回","Back"),"codex_back",mouse,keycap="Esc")
    rule(g,142,131,997,(143,129,93))
    pg.draw.line(g.canvas,(101,98,76),(715,155),(715,579))
    for i,k in enumerate(keys):
        x,y=205+139*(i%4),192+112*(i//4)
        r=pg.Rect(x-65,y-46,130,107)
        enabled=k in owned
        chosen=i==g.codex_index
        if chosen:
            ink_hud.wash(g,r,(*SEAL,193),2)
            corners(g,r,OCHRE)
        elif r.collidepoint(mouse):
            ink_hud.wash(g,r,(66,101,92,125),2)
        if enabled:
            ink_hud.image(g,k,(x,y-4),73)
        else:
            pg.draw.circle(g.canvas,(78,91,83),(x,y-4),26,1)
            icon(g.canvas,"lock",(x,y-4),(154,164,145),24)
        label=t(*ui.ALL[k][:2]) if enabled else t("未解鎖","Locked")
        g.fit_words(label,(x,y+43),16,127,OCHRE if chosen else PEN if enabled else (148,162,151),enabled,"center")
        g.buttons.append((r,"codex/"+str(i),True))
    k=keys[g.codex_index]
    center=929
    g.interface.mono(g.canvas,f"NO.  {g.codex_index+1:02}",(759,171),16,OCHRE,"midleft")
    enabled=k in owned
    g.words(t("已解鎖","Unlocked") if enabled else t("未解鎖","Locked"),(1112,171),16,
            ink_hud.JADE if enabled else GREY,True,"midright")
    if enabled:
        ink_hud.wash(g,(768,183,322,208),(*OCHRE,161),3)
        ink_hud.image(g,k,(center,281),179)
        g.fit_words(t(*ui.ALL[k][:2]),(center,402),30,360,WHITE,True,"center")
        base=ui.base_cooldown(k)
        g.words(t(f"基礎冷卻　{base:g} 秒",f"Base cooldown   {base:g} s"),(center,448),17,OCHRE,True,"center")
        text=t(*ui.ALL[k][2:4])
    else:
        pg.draw.circle(g.canvas,(72,92,83),(center,281),75,1)
        pg.draw.circle(g.canvas,(92,100,84),(center,281),69,1)
        icon(g.canvas,"lock",(center,281),GREY,58)
        g.words(t("未解鎖","Locked"),(center,402),29,GREY,True,"center")
        text=(t("通關一次，永久解鎖一招新進階技能。","Clear the story to unlock one new advanced skill.")
              if k in ui.EXTRA else t("在劇情或升級時取得後，可查看能力。","Choose this skill during the story or a level-up to reveal it."))
    rule(g,763,477,335,(110,109,84))
    if g.localizer.language != "en" and len(text) <= 23:
        g.fit_words(text,(center,517),18,362,PEN,False,"center")
    else:
        g.lines(text,(755,497),18,355,PEN)
    rule(g,142,606,997,(143,129,93))
    g.words(t("點選圖示或用方向鍵翻閱","Click an icon or use the arrow keys"),(148,634),16,DIM,False,"midleft")
    g.words(t("WASD  決定方向      Q / E / C  施放技能","WASD  Face    Q / E / C  Cast"),(1127,634),16,STAMP,True,"midright")
