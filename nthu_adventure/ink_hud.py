"""Rain watch. Sprite atlas coordinates and screen-space UI only."""
from functools import lru_cache
from math import pi
from . import graphics as pg
from .constants import ROOT
from .survival import WEATHER_EFFECTS
from .outbreak_content import TOOLS
SKILLS="counter wall brace relay pulse zigzag slam return latch stalk arc frost fire gravity plasma rush".split()
ITEMS="food water bat key knife racket pole cart flag launcher projector confetti mat barricade box timer strap head body feet hands map journal id".split()
def item(g,k,center,w):
    image(g,{"chalk":7,"bandage":6,"pack":8}.get(k,k),center,w)

PAPER=(250,238,209)
GOLD=(243,198,121)
JADE=(151,220,194)
INK=(10,15,20,242)
RED=(243,98,69)
@lru_cache(None)
def atlas(name):
    return pg.image.load(ROOT/'assets/ui'/name).convert(32,pg.SRCALPHA)

@lru_cache(None)
def tile(key):
    if isinstance(key,int):
        im=atlas('afterdark.png')
        return im.subsurface((418*(key%3)+2,418*(key//3)+2,414,414))
    if key in ITEMS:
        im=atlas('field-kit.png')
        i=ITEMS.index(key)
        if i>=4:i+=1
        x,y=i%5,i//5
        # Hand-measured gutters on the hand-inked sheet.
        cols=(0,259,497,737,997,1245)
        rows=(0,263,506,750,993,1236)
        l,r=cols[x:x+2]
        top,b=rows[y:y+2]
        if i==4:l=985
        if i==16:r=485
        if i==21:r=471
        if i==22:l=477
        if i==17:l=497
        return im.subsurface((l,top,min(im.get_width(),r)-l,min(im.get_height(),b)-top))
    i=SKILLS.index(key)
    im=atlas('brush-skills.png')
    x,y=i%4,i//4
    return im.subsurface((round((x+.5)*im.get_width()/4)-150,round((y+.5)*im.get_height()/4)-150,300,300))

def image(g,key,center,w):
    c=g.canvas
    im=tile(key)
    if hasattr(c,'sprite'):
        if key in SKILLS:c.lens(center,w*.5)
        c.sprite(im,center,(w,w))
        if key in SKILLS:c.lens()
    else:
        pic=pg.transform.smoothscale(im,(w,w))
        c.blit(pic,pic.get_rect(center=center))

def wash(g,rect,col=INK,style=1):
    if hasattr(g.canvas,'ink'):
        g.canvas.ink(rect,col,style,pg.time.get_ticks()*.001)
    elif style!=3:
        pg.draw.rect(g.canvas,col,rect)

def keycap(g,x,y,key):
    pg.draw.polygon(g.canvas,(24,21,19),[(x-12,y-10),(x+12,y-10),(x+12,y+10),(x-12,y+10)])
    pg.draw.rect(g.canvas,(179,147,98),(x-11,y-9,23,19),1)
    g.interface.mono(g.canvas,key,(x+1,y+1),16,PAPER,"center")

def weather_line(g,s,r):
    t=g.field.t
    if s.area!='campus':
        live=any(a.effect=="power" and a.key in s.station_uses for a in g.stations[s.area].values())
        return t("室內供電中","Power on") if live else t("室內避雨  ·  不受天候影響","Sheltered · no outdoor effects")
    power=s.factor("effects")
    if not power:return t("天氣只影響畫面與聲音","Weather · visuals and sound only")
    w=s.climate
    def pc(n):return f"{round((n-1)*100):+d}%"
    if s.weather=="clear":return t("視距 ","Sight ")+pc(w.sighting_range)+t("   奔跑耗水 ","   Thirst ")+pc(w.sprint_thirst)
    if s.weather=="cloud":return t("衝刺消耗 ","Sprint cost ")+pc(w.sprint_cost)+t("   視距 ","   Sight ")+pc(w.sighting_range)
    if s.weather=="fog":return t("敵方視距 ","Enemy sight ")+pc(w.infected_vision)+t("   暴擊率 ","   Crit ")+f"+{round(20*power)}%"
    arc=t("   連鎖 ","   Arc ")+f"+{round(2*power)}" if s.weather in ("rain","storm") and "arc" in r.skills else ""
    return t("腳步聲 ","Noise ")+pc(w.noise_range)+t("   移速 ","   Speed ")+pc(w.movement)+arc

def vitals(c,boss=False):
    g,r=c.game,c.run
    s=r.state
    wash(g,(54,0,368,122),(5,12,15,159))
    wash(g,(-37,97,470,62),(5,12,15,173))
    image(g,int(bool(g.profile.appearance.get('gender'))),(68,62),100)
    t=pg.time.get_ticks()/1000
    hp=max(0,r.hp)
    g.interface.heading(g.canvas,f"{hp:.0f}",(127,14),27,67,'en',PAPER)
    g.interface.mono(g.canvas,"/ 100",(197,26),14,(217,195,164))
    g.words(s.clock,(357,35),16,PAPER,True,"midright")
    for y,h,f,tail,color in ((51,17,hp,r.last_hp,(220,58,39,255)),(73,7,s.stamina,r.last_stamina,(121,204,182,255))):
        wash(g,(124,y-1,239,h+2),(108,90,76,220),2)
        for v,clr in ((tail,(241,206,156,225)),(f,color)):
            if v>0:wash(g,(124,y,round(238*min(100,v)/100),h),clr,2)
    wash(g,(113,31,257,47),(255,123,62,210),3)
    g.words(g.tr("weather."+s.weather),(127,91),15,GOLD,True)
    if s.creator:
        g.words(c.t("創作者  ·  無敵","Creator  ·  Immune"),(359,101),14,GOLD,True,"midright")
    elif s.outbreak:
        g.fit_words(c.t(f"警戒 {int(s.alarm)}   感染 {int(r.infection)}%",f"Alert {int(s.alarm)}   INF {int(r.infection)}%"),(359,101),14,169,RED if s.alarm>70 or r.infection>60 else PAPER,anchor="midright")
    for dy,clr in ((2,(7,15,18)),(0,JADE)):
        g.fit_words(weather_line(g,s,r),(32,121+dy),15,337,clr,True)
    draw_needs(c)
    if s.outbreak:
        ready = s.stamina >= r.dodge_cost
        hint = f"{r.dodge_wait:.1f} s" if r.dodge_wait>0 else (
            c.t(f"體力 -{r.dodge_cost}",f"-{r.dodge_cost} STA") if ready else c.t("體力不足","Exhausted"))
        kind,end=r.cues.get("dodge",("",0))
        active=end>r.clock
        rejected=active and kind in ("tired","busy","blocked","wait")
        if active:
            hint={"blocked":c.t("前方受阻","Blocked"),"busy":c.t("重擊中","Winding up"),
                  "tired":c.t("體力不足","Exhausted"),"perfect":c.t("反擊強化","Counter ready"),
                  "evade":c.t("閃避成功","Dodged"),"ready":c.t("就緒","Ready")}.get(kind,hint)
        wash(g,(-16,172,273,45),(96,26,18,194) if rejected else (6,15,17,191))
        if r.dodge_wait:
            ratio=1-r.dodge_wait/(1.95 if "stiff" in s.traits else 1.65)
            pg.draw.line(g.canvas,GOLD,(32,205),(32+172*max(0,ratio),205),2)
        if r.cues.get("interrupt",("",0))[1]>r.clock:
            g.words(c.t("打斷","Interrupted"),(225,184),14,GOLD,True)
        g.words(c.t("空白  閃避","Space  Dodge")+"   "+hint,(32,184),14,
                RED if rejected else GOLD if r.dodge_wait>0 else JADE if ready else RED,True)
    return pg.Rect(12,10,362,201 if s.outbreak else 168)


def draw_needs(combat):
    game = combat.game
    state = combat.run.state
    wash(game, (-35,136,452,55), (6,15,17,191))
    indicators = (
        (32, "food", combat.t("飽足", "Food"), state.hunger, GOLD),
        (201, "water", combat.t("水分", "Water"), state.thirst, (135,211,239)),
    )
    for x, symbol, label, amount, tone in indicators:
        value = min(100, max(0, amount))
        color = RED if value < 25 else tone
        item(game, symbol, (x+11,159), 26)
        game.words(label,(x+31,156),14,PAPER,True,"midleft")
        game.words(f"{int(value)}%",(x+148,156),14,color,True,"midright")
        pg.draw.rect(game.canvas,(42,48,46),(x+31,168,117,4))
        if value:
            pg.draw.rect(game.canvas,color,(x+31,168,max(1,round(1.17*value)),4))


def mission(g,mouse):
    s=g.run_state
    place=g.campus_name(s.goal_area) if s.outbreak else g.tr("ui.setting_campus")
    if s.boss_plan.get("tracking"):
        place = g.field.t("校道追擊","Campus pursuit")
    text=g.route_hint()
    if g.localizer.language!="en":
        for prefix in ("到 "+place+" ","去 "+place+" "):
            if text.startswith(prefix) and not text.startswith(prefix+"的"):
                text=text[len(prefix):]
    lines=g.fonts.wrapped(text,17,303)
    for i in range(1,len(lines)):
        if lines[i].startswith(tuple("。，、！？：」,.!?")):
            lines[i-1],lines[i]=lines[i-1]+lines[i][0],lines[i][1:]
    lines=[line for line in lines if line]
    by=88+len(lines)*23
    wash(g,(671,-8,454,by+45),(5,10,15,151))
    g.interface.heading(g.canvas,place,(761,20),24,285,g.localizer.language,GOLD)
    pg.draw.polygon(g.canvas,GOLD,[(735,34),(741,26),(747,34),(741,42)],2)
    pg.draw.line(g.canvas,(171,129,78),(741,55),(1052,55))
    for i,line in enumerate(lines):
        g.fit_words(line,(741,67+i*23),17,311,(8,12,13),True)
        g.fit_words(line,(741,65+i*23),17,311,PAPER,True)
    for i,(key,cap,action) in enumerate((("M","map_short","map"),("J","journal_short","journal"))):
        x=757+i*123
        box=pg.Rect(x-20,by-16,112,32)
        keycap(g,x,by,key)
        item(g,"map" if i==0 else "journal",(x+37,by),29)
        g.fit_words(g.tr("ui."+cap),(x+54,by),14,56,GOLD if box.collidepoint(mouse) else PAPER,False,"midleft")
        g.buttons.append((box,action,True))

    g.mission_bottom=by+22

def skills(c):
    from .vfx_and_ui import cooldown
    g,r=c.game,c.run
    n=len(r.skill_order)
    if not n and not r.xp:return
    wash(g,(-22,678,340,45),(7,15,22,152))
    for i,k in enumerate(r.skill_order):
        x,y=63+i*85,638
        image(g,k,(x,y),72)

        wait=r.skill_wait.get(k,0)
        if wait:
            pg.draw.circle(g.canvas,(7,12,18,186),(x,y),32)
            p=min(1,wait/max(.01,cooldown(r,k)))
            pg.draw.arc(g.canvas,GOLD,(x-34,y-34,68,68),pi/2,pi/2+2*pi*(1-p),2)
            g.interface.mono(g.canvas,f"{wait:.1f}",(x,y),22,PAPER,"center")
        else:
            wash(g,(x-40,y-45,82,82),(255,198,96,215),3)
        kind,end=r.cues.get(k,("",0))
        if end>r.clock:
            life={"wait":.28,"cast":.23,"ready":.48}[kind]
            p=min(1,(end-r.clock)/life)
            tone={"wait":RED,"cast":GOLD,"ready":JADE}[kind]
            pg.draw.circle(g.canvas,(*tone,round(245*p)),(x,y),round(34+8*(1-p)),3)
        keycap(g,x,y+35,"QEC"[i])
    g.words(c.t("戰技經驗","Skill XP")+f"  {r.xp:g}/{r.xp_target}",(30,690),14,PAPER,True)
    for i in range(min(18,r.xp_target)):
        x=159+i*9
        pg.draw.line(g.canvas,GOLD if i<r.xp else (132,125,108),(x,704),(x+3,692),4)

def tools(c,keys):
    g,r=c.game,c.run
    wash(g,(821,612,468,99),(7,15,22,151))
    for i,k in enumerate(r.tool_order):
        x=893+i*151
        box=pg.Rect(x-31,621,145,76)

        item(g,k,(x,656),52)
        keycap(g,x-13,682,keys[i])
        g.fit_words(c.name(TOOLS[k])+f" ×{r.charges[k]}",(x+32,634),15,96,PAPER,True)
        hint={"chalk":("緩速  增傷","Slow / mark"),"bandage":("回血  降感染","Heal / cleanse")}.get(k,TOOLS[k][2:4])
        g.fit_words(c.t(*hint),(x+32,659),13,102,GOLD)
        if r.tool_wait:wash(g,(x+31,680,round(87*r.tool_wait/.66),4),(*JADE,255),2)
    for i,(key,action) in enumerate((("K","combat/bag"),("B","backpack"))):
        x=1192+48*i
        if i==0:image(g,8,(x,648),48)
        elif g.scene!="combat":g.words(c.t("物品","Bag"),(x,650),14,PAPER,True,"center")
        if g.scene=="combat":
            if i:continue
            key="B"
        keycap(g,x,682,key)
        g.buttons.append((pg.Rect(x-23,616,46,81),action,True))
    line,until=r.notice
    if until>r.clock:
        wash(g,(405,493,470,79))
        g.fit_words(c.t(*line),(640,533),16,347,GOLD,True,"center")

