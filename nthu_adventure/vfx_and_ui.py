"""Effects use the Canvas-authored atlases and world-space hit volumes."""
from pygame import Vector2
from . import graphics as pg
from .outbreak_content import SKILLS
from .outbreak_run import aim_at

EXTRA={
    "arc":("連鎖閃電弧","Arc relay","朝前方放電，命中後連鎖。雨中額外彈跳兩次。","Fire ahead and chain on contact. Two extra jumps in rain."),
    "frost":("冰霜新星","Rime nova","震退並凍結近敵，解凍後仍減速。","Freeze nearby targets, then slow them."),
    "fire":("燃燒轟炸","Firestorm","朝面向前方標記落點，引爆後留下火場。","Mark a point ahead, then blast and burn."),
    "gravity":("重力奇點","Singularity","在前方牽引敵人，坍縮時爆炸。","Pull enemies in, then detonate."),
    "plasma":("電漿迴旋刃","Plasma orbit","三道刀光繞身擴散，連續切割。","Three expanding blades cut repeatedly."),
    "rush":("腎上腺素超頻","Overdrive","跑速提高 45%，普通攻擊間隔縮短 40%。","Move 45% faster. Attack delay reduced by 40%."),
}
ALL={**SKILLS,**EXTRA}
CD=dict(arc=4.8,frost=6.2,fire=7.8,gravity=8.4,plasma=5.8,rush=11.)
ICE=(134,224,249)
GOLD=(234,183,105)
MINT=(126,204,179)
RED=(233,114,88)
INK=(16,27,30,223)
TEXT=(242,235,215)
FAINT=(174,190,180)

def base_cooldown(k):
    return CD.get(k,5.5 if k in ("slam","pulse") else 4.1)

def cooldown(r,k):
    base=base_cooldown(k)
    return r.state.factor("cooldown")*(base-.44*(r.skills[k]-1))*.91**r.mods.get(k,{}).get("haste",0)*(1-.03*r.tree.get("skill",0))

def cast(r,key,point):
    orig=r.position.copy()
    d=aim_at(Vector2(point)-orig,r.look)
    rank=r.skills[key]
    mod=r.mods.get(key,{})
    scale=1+.12*(rank-1)+.11*mod.get("radius",0)
    power=(1+.24*(rank-1))*(1+r.stat("head")+.07*r.tree.get("skill",0))
    duration=1+.25*mod.get("duration",0)
    center=r.advance(orig,d,min(345,orig.distance_to(point)),6)
    def targets(pos,radius):
        return [e for e in r.enemies if e.hp>0 and e.position.distance_squared_to(pos)<radius**2
                and r.line_clear(pos,e.position)]
    if key=="arc":
        rain=r.state.area=="campus" and r.state.weather in ("rain","storm")
        z=dict(key="arc",age=0.,tick=.092,p=list(orig),used=[],power=power,
               hops=3+rank+mod.get("jumps",0)+round(2*r.state.factor("effects"))*rain)
        if jump(r,z,point):
            r.zones.append(z)
        else:
            # A short arc still reaches its first surface when there is no target.
            distance = r.clear_distance(orig,d,min(245,orig.distance_to(point)),6)
            end = orig+d*distance
            r.effect("skill_arc",orig+d*distance*.5,ICE,.24,max(18,distance*1.11),d)
            r.effect("sparks",end,ICE,.28,24,d)
    elif key=="frost":
        radius=151*scale
        for e in targets(orig,radius):
            r.hurt_enemy(e,34*power,aim_at(e.position-orig)*96,ICE)
            e.slow=3.4*duration
            if not e.boss:
                e.stunned=1.13*duration
                e.windup=0
        r.effect("skill_frost",orig,ICE,.81,radius*2.28)
        r.shock=(orig,d)
    elif key=="rush":
        r.rush=(3.3+.48*rank)*duration
        r.effect("skill_rush",orig,GOLD,.55,190,d)
    else:
        life={"fire":2.18,"gravity":1.46,"plasma":1.08}[key]
        radius={"fire":121,"gravity":158,"plasma":140}[key]*scale
        p=orig if key=="plasma" else center
        r.zones.append(dict(key=key,p=list(p),age=0,life=life,tick=0,r=radius,power=power))
        r.effect("skill_"+key,p,GOLD,life if key!="fire" else 1.2,2.46*radius)
    r.look=d
    r.skill_wait[key]=cooldown(r,key)
    return True

def jump(r,z,aim=None):
    pos=Vector2(z["p"])
    possible=[]
    for i,e in enumerate(r.enemies):
        if not e.uid:e.uid=f"{r.clock:.6f}/{i}"
        if e.hp<=0 or e.uid in z["used"] or e.position.distance_to(pos)>(324 if aim is not None else 213):continue
        if r.line_clear(pos,e.position):possible.append(e)
    if not possible:return False
    if aim is not None:
        heading=aim_at(Vector2(aim)-pos)
        possible=[e for e in possible if (e.position-pos).dot(heading)>=0]
        if not possible:return False
        target=min(possible,key=lambda e:e.position.distance_to(pos)+2*abs((e.position-pos).cross(heading)))
    else:
        target=min(possible,key=lambda e:e.position.distance_squared_to(pos))
    z["used"].append(target.uid)
    d=target.position-pos
    r.effect("skill_arc",pos+d*.5,ICE,.24,max(33,d.length()*1.11),aim_at(d))
    r.hurt_with_skill("arc",target,45*z["power"],aim_at(d)*64,ICE)
    target.stunned=max(target.stunned,.34)
    z["p"]=list(target.position)
    return True

def animate(r,dt):
    r.last_hp=max(r.hp,r.last_hp-dt*17)
    r.last_stamina=max(r.state.stamina,r.last_stamina-dt*12)
    if r.rush>0:
        r.rush=max(0,r.rush-dt)
        if int(r.clock*15)!=int((r.clock+dt)*15):
            r.effect("skill_rush",r.position,GOLD,.32,120,r.look)
    for z in r.zones[:]:
        k=z["key"]
        z["age"]+=dt
        t=z["age"]
        if k=="arc":
            if t>=z["tick"]:
                z["tick"]+=.092
                if len(z["used"])>=z["hops"] or not jump(r,z):r.zones.remove(z)
            continue
        center=r.position if k=="plasma" else Vector2(z["p"])
        radius=z["r"]
        power=z["power"]
        end=t>=z["life"]
        if k=="plasma":
            radius*=.46+.54*t/z["life"]
            for e in reversed(r.effects):
                if e.kind=="skill_plasma":
                    e.point=center.copy()
                    break
        if k=="fire" and t<.48: continue
        tick=t>=z["tick"]
        if tick and k in ("fire","spores") and not z["tick"]: r.shock=(center,r.look)
        for enemy in r.enemies:
            if enemy.hp<=0 or enemy.position.distance_to(center)>radius or not r.line_clear(center,enemy.position):
                continue
            d=aim_at(center-enemy.position)
            if k=="gravity":
                if not end:
                    if not enemy.boss and enemy.position.distance_to(center)>9:
                        enemy.position=r.advance(enemy.position,d,238*dt)
                        enemy.stunned=max(enemy.stunned,.1)
                else: r.hurt_with_skill(k,enemy,91*power,-d*242,(177,142,255))
            elif k=="fire" and tick:
                r.hurt_with_skill(k,enemy,(67 if not z["tick"] else 11)*power,-d*26,GOLD)
            elif k=="plasma" and tick:
                r.hurt_with_skill(k,enemy,24*power,-d*39,MINT)
        if k=="spores" and tick and center.distance_to(r.position)<radius:
            r.hurt_player(11,6,source=center,boss=True)
        if end and k=="gravity":
            r.shock=(center,r.look)
            r.effect("skill_slam",center,GOLD,.28,radius*2.14)
            r.sfx.append("release_gravity")
        if tick:
            z["tick"]=t+(.23 if k=="plasma" else .36)
            if k=="fire" and t<.62:r.sfx.append("release_fire")
        if end:r.zones.remove(z)

def feedback(game,r,project):
    origin=project(r.position)
    if r.incoming and r.incoming[1]>r.clock:
        offset,until=r.incoming
        d=aim_at(project(r.position+offset)-origin)
        pivot=origin-(0,32)
        side=d.rotate(90)
        tip=pivot+d*(49+8*(until-r.clock))
        a,b=tip-d*10+side*10,tip-d*10-side*10
        for color,width in ((INK,7),(RED,4),(TEXT,1)):
            pg.draw.line(game.canvas,color,a,tip,width)
            pg.draw.line(game.canvas,color,b,tip,width)
        if r.trauma and game.desktop:game.canvas.fx.kick(-d,5)
    if game.desktop:
        if r.trauma:game.canvas.fx.blood()
        elif r.impact:
            direction,power=r.impact
            game.canvas.fx.kick(project(r.position+direction)-origin,power)
        if r.shock: game.canvas.fx.shockwave(project(r.shock[0]),r.shock[1])
    r.shock=r.impact=None
    r.trauma=False

def bar(game,x,y,w,h,frac,color,ghost=0):
    screen=game.canvas
    pg.draw.rect(screen,(47,63,63),(x,y,w,h))
    for value,tone in ((ghost,TEXT),(frac,color)):
        if value>0: pg.draw.rect(screen,tone,(x,y,max(1,round(w*min(value,1))),h))

def vitals(c,x,y):
    from .ink_hud import vitals as render
    render(c,True)

def slots(c,x,y):
    from .ink_hud import skills
    skills(c)

def upgrade(c,mouse,preview=None):
    from .field_notes import paper,PEN,GREY,STAMP,rule
    g,r=c.game,preview or c.run
    g.buttons.clear()
    g.shade((6,14,18,207))
    from .ink_hud import wash
    wash(g,(42,21,1196,162),(14,29,30,239),2)
    for left in (125,923):
        wash(g,(left,44,211,75),(250,202,118,165),3)
    scene=r.state.event_progress.get("handoff")
    if scene and not r.skills:
        place=g.campus_name(scene["place"])
        g.words(place+"   /   "+c.t("急救袋的底層","Inside the first aid bag"),(640,69),25,TEXT,True,"center")
        if scene["legacy"]:
            line=c.t("你在隨身物資裡翻出接應組留下的護腕。紙條上寫著「裝一片，按側鍵」。","You find a rescue cuff in your supplies. Insert one chip and press the side switch.")
        else:
            lead=c.t("你把繃帶遞了出去。","You hand over the bandage. ") if scene["sent"] else c.t("你收起最後一卷繃帶。","You pocket the last bandage. ")
            line=lead+c.t("「NDX5 託我把救援護腕給你。戴好，先裝一片。」螢幕跳出兩組脈搏。他愣了一下。「你有被咬嗎？」","“NDX5 left you this rescue cuff. Fit a chip.” Two pulses appear. “Were you bitten?”")
        g.fit_words(line,(640,113),18,1090,TEXT,False,"center")
        g.words(c.t("裝入第一片   /   1    2    3","Install a chip   /   1    2    3"),(640,155),16,GOLD,True,"center")
    else:
        g.words(c.t("護腕校正","Cuff calibration"),(640,86),30,TEXT,True,"center")
        g.words(c.t("兩組脈搏愈來愈接近。每次提高輸出，耳鳴就更久。","The two pulses converge. With each boost the ringing lasts longer."),(640,120),16,TEXT,False,"center")
        g.words(c.t("選擇一項強化","Select an upgrade")+f"     /     {len(r.skills)}  ·  3",(640,147),16,FAINT,False,"center")
    for i,(k,kind,tier) in enumerate(r.choices):
        x=173+i*318
        hover=pg.Rect(x,177,298,386).collidepoint(mouse)
        chosen=i==r.choice_index
        y=180 if chosen else 188 if hover else 195
        color=(MINT,ICE,GOLD)[tier-1]
        tag=(c.t("一般","STANDARD"),c.t("稀有","RARE"),c.t("史詩","EPIC"))[tier-1]
        detail={"learn":c.t("習得技能","Learn skill"),"rank":f"LV {r.skills.get(k,0)}  →  LV {r.skills.get(k,0)+1}",
                "haste":c.t("冷卻縮短","Cooldown")+f"  -{round(100*(1-.91**tier))}%",
                "jumps":c.t("額外彈跳","Extra jumps")+f"  +{tier}",
                "radius":c.t("基礎半徑","Base radius")+f"  +{11*tier}%",
                "duration":c.t("效果時間","Base duration")+f"  +{tier*25}%"}[kind]
        paper(g,(x,y,298,368))
        ink=color
        if hover or chosen:
            pg.draw.rect(g.canvas,(248,192,88) if chosen else (234,198,132),(x-3,y-3,304,374),3 if chosen else 1)
        wash(g,(x+20,y+38,258,113),(*ink,62),2)
        if chosen:wash(g,(x+21,y+37,256,127),(*GOLD,246),3)
        pg.draw.rect(g.canvas,ink,(x+19,y,58,4))
        g.words(tag,(x+20,y+17),14,ink,True)
        g.interface.mono(g.canvas,f"0{i+1}",(x+275,y+28),16,GREY,"midright")
        pg.draw.circle(g.canvas,(9,16,19),(x+149,y+93),57)
        pg.draw.circle(g.canvas,ink,(x+149,y+93),61,1)
        from .ink_hud import image
        image(g,k,(x+149,y+93),114)
        g.words(c.name(ALL[k]),(x+149,y+177),21,PEN,True,"center")
        g.words(detail,(x+149,y+207),16,ink,True,"center")
        rule(g,x+22,y+227,254,(107,99,74))
        g.lines(c.t(*ALL[k][2:4]),(x+22,y+239),15,253,PEN)
        c.button((x+20,y+310,258,40),f"{i+1}   "+(c.t("已選取","Selected") if chosen else c.t("選擇","Select")),f"pick/{i}",mouse,accent=chosen)
        g.buttons.append((pg.Rect(x,y,298,368),f"combat/pick/{i}",True))

    valid=0<=r.choice_index<len(r.choices)
    label=c.t("確認選擇","Confirm") if valid else c.t("請先選一張卡","Select a card")
    c.button((480,594,320,50),label,"confirm_pick",mouse,accent=valid,enabled=valid,keycap="Enter")
    g.words(c.t("按 1／2／3 或點選卡片，可重新選擇","Use 1 / 2 / 3 or click a card to change your choice"),(640,671),15,FAINT,False,"center")

def draw_deflect(animation, canvas, point, velocity):
    animation.frame(canvas,"deflect",Vector2(point)-(0,20),70,.35,aim_at(Vector2(velocity)))

def audio(game,r):
    for name in dict.fromkeys(r.sfx):game.sound(name)
    r.sfx.clear()

def tools(c,keys):
    from .ink_hud import tools as render
    render(c,keys)

def mark(g,point,remaining,boss=False):
    x,y=point
    y-=108 if boss else 80
    pg.draw.rect(g.canvas,INK,(x-29,y-10,58,20))
    g.interface.mono(g.canvas,f"+14% {int(remaining+.99)}",(x,y),12,GOLD,"center")
