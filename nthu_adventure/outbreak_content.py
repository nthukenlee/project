"""Names, encounter layouts and progression for the campus action campaign."""

from dataclasses import dataclass

# A content entry supplies a localized name and an explanation of the mechanic.
WEAPONS = {
    "bat": ("球棒", "Baseball bat", "重擊把感染者打向後排，倒地的敵人會連鎖撞擊。", "Heavy swings send infected crashing into others.", (255, 180, 84)),
    "knife": ("小刀", "Utility knife", "短距離快攻。重擊向前突進，擊倒後短暫獲得反擊加成。", "Fast close strikes. Heavy attacks lunge; kills grant a brief counter bonus.", (142, 228, 247)),
    "racket": ("球拍", "Racket", "輕擊發球，右鍵打出更強的反彈球。按 T 切換彈種。", "Launch balls, or hit a stronger bank shot. T changes the ball type.", (144, 241, 160)),
    "pole": ("練習長竿", "Practice pole", "直線掃過前後排。重擊撐竿位移後掃開落點。", "Thrust through a line. Vault and sweep with a heavy attack.", (241, 208, 126)),
    "cart": ("場務手推車", "Stage cart", "短推撞開敵人。重擊放手，手推車會沿路撞擊。", "Shove up close, or send the cart rolling with a heavy attack.", (235, 149, 84)),
    "flag": ("系旗長布", "Department banner", "輕擊把最近的敵人往你這邊拉；重擊向側面甩開。", "Hook a nearby enemy, then swing it sideways with a heavy attack.", (218, 151, 245)),
}

AMMO = {
    "bank": ("回彈訓練球", "Bank ball", "撞到場邊會反彈。", "Bounces off the arena edges."),
    "chalk": ("粉痕球", "Chalk ball", "命中撒出粉霧，揭露藏身的敵人。", "Impact dust reveals concealed targets."),
    "ribbon": ("繫帶球", "Ribbon ball", "將鄰近兩隻敵人連在一起，受擊會同時被拉扯。", "Links two enemies so hits can pull both."),
    "echo": ("回聲球", "Echo ball", "先停在落點引怪，再往原方向彈出。", "Pauses to draw enemies, then launches forward."),
}

TOOLS = {
    "chalk": ("粉筆袋", "Chalk bag", "朝游標撒粉。讓敵人現形，緩速並標記。標記期間多受 14% 傷害。", "Expose and slow targets. Marked enemies take 14% more damage."),
    "launcher": ("發球器", "Ball launcher", "持續朝前發球；高階會掃過多個角度。", "Repeatedly fire ahead; at top rank it sweeps several angles."),
    "projector": ("投影機", "Projector", "投出移動人影，吸引跟影與其他感染者。", "Project a moving decoy that draws nearby infected."),
    "confetti": ("彩帶筒", "Confetti cannon", "彩帶遮住視線並使範圍內的感染者減速。", "Break sight and slow infected caught in the confetti."),
    "bandage": ("繃帶", "Bandage", "處理外傷。主線中回復 30 點生命，降低 15 點感染。升階提高效果。", "Campaign: heal 30 HP and remove 15 infection. Stronger at higher ranks."),
    "mat": ("體育館地墊", "Gym mat", "讓高速撲進來的感染者滑倒，高階能波及鄰近敵人。", "Trip rushing infected; the highest rank can trip neighbors too."),
    "barricade": ("折疊路障", "Folding barrier", "立起實體路障承受撞擊，第三級能再部署一次。", "Put up a physical barrier. Rank three leaves a spare deployment."),
    "box": ("訓練跳箱", "Vault box", "跨過前排，從跳箱另一側落地打出衝擊。", "Vault over the front line and strike where you land."),
    "timer": ("場務定時器", "Stage timer", "放下延時聲源。第三級可再次按鍵提早觸發。", "Plant a delayed lure. At rank three, press again to trigger early."),
    "strap": ("器材繫帶", "Equipment strap", "回收飛球、手推車或路障。高階回收時會撞倒沿途敵人。", "Reel in balls, carts or barriers. Higher ranks hit along the return path."),
}

SKILLS = {
    "counter": ("擦身反擊", "Slip counter", "側步避開攻擊，再向前反擊。", "Step aside, then counter forward."),
    "wall": ("踩牆回身", "Wall rebound", "向前滑步橫掃。靠牆時蹬牆加速，傷害更高。", "Dash and sweep. A nearby wall boosts reach and damage."),
    "brace": ("蓄勢拆招", "Brace and break", "招架 0.75 秒起，重擊並震退前方感染者。", "Brace briefly, then drive back the infected ahead."),
    "relay": ("接力一擊", "Follow-through", "向前突進重擊。前方有暈眩或被標記的敵人時，會追擊並加重傷害。", "Lunge and strike. Lock on and hit harder against staggered or marked foes ahead."),
    "pulse": ("繼電脈衝", "Relay pulse", "向四周釋放備援電力，中斷敵人動作。", "Pulse backup power around you to interrupt enemy actions."),
    "zigzag": ("折線衝刺", "Cutback dash", "先側切再折向前方，沿兩段路線攻擊。", "Dodge across your aim, then cut back through a second lane."),
    "slam": ("落地震擊", "Landing shock", "向前跳躍，三級追加向前裂光。", "Leap forward. Rank three adds a forward shockwave."),
    "return": ("拋接反擲", "Return throw", "朝前打出氣刃。附近有敵方飛物時，將飛物反擲並提高傷害。", "Launch a slicing wave or turn nearby hostile projectiles into stronger shots."),
    "latch": ("關門壓制", "Latch strike", "架住攻勢並掃開近敵。在門邊施放可提高威力和範圍。", "Brace and sweep. A nearby doorway boosts range and damage."),
    "stalk": ("伏步突進", "Low lunge", "放低重心快速突進，優先重創被標記的敵人。", "Lunge low and hit revealed enemies especially hard."),
}

SLOTS = ("head", "body", "feet", "hands")
EQUIPMENT = {
    "head": ("頭部｜運動護目鏡", "Head · Sport goggles", "技能威力", "Skill power", (4, 7, 10, 14)),
    "body": ("身體｜場務護背心", "Body · Stage vest", "減傷", "Damage reduction", (4, 6, 9, 12)),
    "feet": ("腳部｜室內止滑鞋", "Feet · Court shoes", "閃避距離", "Dodge reach", (4, 7, 10, 14)),
    "hands": ("手部｜握力手套", "Hands · Grip gloves", "武器威力", "Weapon power", (4, 7, 10, 14)),
}
QUALITY = (("普通", "Common", (211, 214, 213)), ("精良", "Fine", (109, 187, 251)),
           ("稀有", "Rare", (192, 139, 250)), ("傳奇", "Legendary", (255, 195, 100)))
TREE = {
    "weapon": ("武器專精", "Weapon mastery", "每級武器威力 +6%", "+6% weapon power each rank"),
    "skill": ("身法技巧", "Combat techniques", "每級技能威力 +7%，冷卻縮短 3%", "+7% skill power and 3% shorter cooldown each rank"),
    "gear": ("器材操作", "Equipment handling", "每級道具威力 +7%，部件改裝更省", "+7% tool power each rank, cheaper tool upgrades"),
}

@dataclass(frozen=True)
class Arena:
    name: tuple[str, str]
    campus: str
    style: str
    waves: tuple[int, ...]
    props: tuple[tuple[int, int, int, int], ...]
    boss: str = ""

ARENAS = {
    "lawn": Arena(("大草坪・停電後", "Campus Green · Blackout"), "lawn", "green", (14, 30, 44),
                  ((222, 258, 105, 26), (910, 425, 116, 28))),
    "gym": Arena(("體育館・接應傷者", "Gymnasium · Reach the wounded"), "gym", "court", (25, 41),
                 ((242, 285, 64, 24), (958, 415, 64, 24)), "coach"),
    "porter": Arena(("綜四・搬運通道", "General IV · Transfer hall"), "general_4", "store", (26, 39),
                    ((283, 252, 74, 36), (921, 405, 76, 38)), "porter"),
    "zhe": Arena(("臨時隔離區・雙走廊", "Isolation ward · Twin halls"), "education", "ward", (36,),
                 ((296, 246, 74, 102), (905, 381, 75, 105)), "zhe"),
    "clinic": Arena(("救護站・病床之間", "First aid station · Bed rows"), "general_4", "clinic", (38,),
                    ((244, 265, 128, 31), (844, 263, 128, 31), (520, 447, 153, 29)), "transfer"),
    "gate": Arena(("北校門・臨時集結區", "North Gate · Assembly area"), "gate", "gate", (40,),
                  ((236, 259, 92, 32), (959, 426, 92, 32)), "mimic"),
    "stage": Arena(("小吃部野台・最後一支舞", "Food court stage · Last dance"), "outdoor_stage", "stage", (16, 30, 43),
                   ((227, 265, 102, 34), (923, 373, 113, 47)), "spotlight"),
}

BOSSES = {
    "coach": ("攔截者", "The Interceptor", "hunter", 420, (240, 124, 77), ("二次飛撲", "Double pounce")),
    "porter": ("綜四搬運員", "The Porter", "brute", 445, (217, 155, 81), ("器材架橫移", "Equipment sweep")),
    "zhe": ("守門的阿哲", "Zhe at the door", "hunter", 630, (239, 126, 100), ("反撲 · 隔離門失守", "Counter-lunge · Ward breach")),
    "transfer": ("變異轉送員", "The Transfer Attendant", "brute", 655, (107, 202, 194), ("病床橫推", "Bed sweep")),
    "mimic": ("野台擬聲者", "The Stage Mimic", "mimic", 610, (212, 129, 240), ("呼救聲 · 雙側包圍", "False calls · Flanking horde")),
    "spotlight": ("追光者", "The Spotlight Chaser", "mimic", 530, (249, 199, 105), ("追光飛撲", "Spotlight lunge")),
}

ROUTES = {
    "zhe": ("折返接阿哲", "Go back for Zhe", "由維修通道進隔離區。", "Reach the ward by the service passage."),
    "clinic": ("把藥送到救護站", "Get medicine to the aid station", "搬運解藥，打通救護車前的路。", "Move the antidote case and clear the ambulance approach."),
    "gate": ("護送倖存者出校門", "Escort survivors to the gate", "守住人群撤離的通道。", "Hold the route open for the families leaving campus."),
}

# Each ending conveys the shared truth through a different witness in the route.
TRUTH = (
    "首批病患從校外失守的隔離站轉來。急救藥只暫時壓住症狀。停電後隔離門扣不上，阿哲只能用手頂住。哥哥答應接手，卻先去推父親的病床。現在隔離區的人還在守門，讓傷者有時間從另一側出去。",
    "The first patients came from an isolation station that had already fallen. The emergency dose only suppressed the symptoms. The blackout disabled the latch. Zhe held the door by hand. His brother promised to take over, then went to move their father's bed. The people in the ward held the door so the injured could escape out the back.",
)
INTRO = (
    "北校門，17:38。家人傳來訊息：「你今晚回來吃飯嗎？」你回：「會，晚一點到家。」訊息一直停在傳送中。校園一停電，一個穿工作背心的人扶著阿哲往外走。學生伸手去扶，阿哲突然咬了下去。有人喊快跑，你從地上抓起一件器材。",
    "North Gate, 17:38. A text from home: “Will you be back for dinner?” You reply, “Yeah, I'll be home a little late.” It is still sending when the lights go out. A man in a work vest is holding up Zhe. A student reaches out to help. Zhe bites down. Someone yells to run. You grab the nearest piece of equipment.",
)
STAGE_INTRO = (
    "小吃部野台。一號、二號還在等開票，方便麵老師繼續跳舞。燈一熄，有人跌倒。一號翻過欄杆去拉人，二號跑去後台開側門。老師把幾個同學拉進後台，左手被咬了一口。台旁還有兩群人等著出去。",
    "Food court stage. The two candidates are waiting for the count as the teacher dances. The lights go out and someone falls. Candidate 1 goes over the rail to help; Candidate 2 runs backstage to open the exit. The teacher is bitten while pulling people backstage. Two groups are still trying to get out.",
)
MID_SCENES = {
    "zhe": ("體育館教練把傷者留在看台，自己擋在出口。撐過屍潮後，傷者拿出一劑還沒用的急救藥。", "The coach kept the exit clear for the wounded until he turned. After the fight, a survivor hands you an unused emergency dose."),
    "clinic": ("綜四的搬運員原本在搬病床。轉角有一箱完整的藥，救護站仍在等這批補給。", "The porter at General IV was moving beds when he turned. A full case of medicine is waiting around the corner. The aid station still needs it."),
    "gate": ("體育館裡的傷者願意跟你走。北校門有人一直呼喊，但隊伍裡有人覺得那聲音不對。", "The wounded at the gym are ready to move. Someone keeps calling for help at the North Gate, but a survivor says the voice is wrong."),
}
ENDING_SCENES = {
    "zhe_saved": ("阿哲清醒過來，問的第一句是：「爸那張床推出去了嗎？」你扶住他，醫護人員在維修門外接手。", "Zhe comes around. “Did Dad's bed get through?” You steady him until the medics meet you at the service door."),
    "zhe_left": ("傷者出了校園。技術員到了校門才往你身後看。「阿哲有跟上嗎？」你把用空的針盒放在他手上。", "The wounded make it out. At the gate, the technician looks behind you. “Did Zhe follow?” You put the empty dose case in his hand."),
    "clinic": ("你把藥箱交到救護員手上。最後一張病床終於轉進救護站，工作人員開始清點還能救治的人。", "You put the case in a medic's hands. The last bed reaches the aid station and the staff begin counting who can still be treated."),
    "clinic_wait": ("你把藥箱交給救護員。他朝你身後看了一眼，問還有誰沒出來。你帶他認路。", "You hand the case to a medic. She looks behind you and asks who is still inside. You show her the way."),
    "gate": ("最後一批人穿過拒馬。你的手機亮起來。家人回了訊息：「好，我幫你留飯。」你轉過身，替下一隊指出校園裡還能走的路。", "The last group clears the barricade. Your phone lights up: “Okay. We'll save you dinner.” You turn back to point the next crew toward the route that is still open."),
    "gate_wait": ("校門的人問你，剛才還有誰在裡面。你說完名字，手機才亮起來。家人回了訊息：「好，我幫你留飯。」", "At the gate, someone asks who is still inside. You finish saying their names. Your phone lights up: “Okay. We'll save you dinner.”"),
    "stage_saved": ("兩群人都走出了側門。老師坐在地上拉起袖子。一號問：「老師，你還走得動嗎？」老師伸出手。「扶我一下。」", "Both groups clear the side door. The teacher sits and rolls up his sleeve. “Can you still walk?” Candidate 1 asks. The teacher holds out a hand. “Help me up.”"),
    "stage_wait": ("你送走眼前這群人，再回台邊等另一隊。側門還開著。等主線的倖存者路過，他們會從留下的候選人口中知道是誰替他們留了這扇門。", "You get this group out and wait at the stage for the other. The side door stays open. Later survivors learn who left it open from the candidate who stayed behind."),
}
