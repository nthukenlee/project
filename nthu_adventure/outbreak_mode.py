"""Presentation and input for the campus action campaign."""

from dataclasses import asdict
import math
from random import Random

from . import graphics as pygame
from pygame import Vector2

from .constants import ROOT, WINDOW_SIZE, WORLD_HEIGHT, WORLD_WIDTH
from .game_theme import FILE_EDGE, contact_shadow
from .outbreak_content import (
    AMMO, BOSSES, ENDING_SCENES, EQUIPMENT, INTRO, MID_SCENES, QUALITY, ROUTES,
    SKILLS, SLOTS, STAGE_INTRO, TOOLS, TREE, TRUTH, WEAPONS,
)
from .outbreak_run import FIELD, LIGHT_CONTROL, MEDICAL_EXIT, OutbreakRun, Progress, aim_at, close, direction_name
from .survival import Actor, Run
from . import vfx_and_ui as ui
from .survival_ui import FIELD_MAP, campus_atlas, icon


BACK = (13, 20, 30)
PANEL = (21, 30, 42)
BORDER = (64, 83, 101)
INK = (238, 242, 237)
MUTED = (163, 183, 196)
GOLD = (249, 192, 112)
CYAN = (126, 226, 228)
DANGER = (245, 107, 102)
GREEN = (141, 224, 166)
COMBAT_PLATE = (25, 28, 29)
COMBAT_SEAM = (73, 76, 72)
PALETTES = {
    "green": ((47, 69, 59), (88, 107, 83), (113, 135, 95), (35, 44, 36)),
    "court": ((103, 76, 57), (139, 109, 79), (225, 188, 124), (51, 44, 43)),
    "store": ((54, 64, 79), (87, 101, 113), (157, 178, 185), (39, 47, 59)),
    "ward": ((55, 69, 70), (90, 108, 103), (126, 164, 151), (35, 47, 50)),
    "clinic": ((61, 73, 84), (92, 108, 120), (135, 194, 192), (36, 51, 57)),
    "gate": ((53, 62, 68), (88, 101, 105), (157, 163, 112), (40, 49, 53)),
    "stage": ((58, 49, 76), (98, 74, 113), (185, 137, 209), (40, 33, 55)),
}
ART_DIR = ROOT / "assets" / "outbreak"


def read_sheet(filename, keys):
    path = ART_DIR / filename
    if not path.is_file():
        return {}
    sheet = pygame.image.load(path).convert(32,pygame.SRCALPHA)
    width, height = sheet.get_width()//3, sheet.get_height()//2
    sprites = {}
    for index, name in enumerate(keys):
        cell = sheet.subsurface((index%3*width, index//3*height, width, height))
        visible = cell.get_bounding_rect(min_alpha=70)
        if visible:
            sprites[name] = cell.subsurface(visible).copy()
    return sprites


class OutbreakMode:
    def __init__(self, game):
        self.game = game
        self.progress = game.store.read("outbreak-progression", Progress.read) or Progress()
        self.run = None
        self.weather_state = None
        self.page = ""
        self.resume_page = ""
        self.inspect = None
        self.bag_tab = "weapons"
        self.backgrounds = {}
        self.scaled_bosses = {}
        self.boss_art = read_sheet("bosses.png", BOSSES)
        self.prop_art = read_sheet("props.png", ("bench", "bed", "vertical_bed", "mat", "case", "speakers"))
        self.scaled_props = {}
        self.layer = pygame.Surface(WINDOW_SIZE, pygame.SRCALPHA)
        self.notice = ""
        self.notice_timer = 0.
        self.start_weapon = "bat"
        self.route_sheet = None

    @property
    def canvas(self):
        return self.game.canvas

    @property
    def english(self):
        return self.game.localizer.language == "en"

    def t(self, chinese, english):
        return english if self.english else chinese

    def name(self, record):
        return record[1] if self.english else record[0]

    def detail(self, record):
        return record[3] if self.english else record[2]

    def skill_record(self, key):
        if self.run.external and key == "zigzag":
            return ("換步", "Dance step", "側滑避開攻擊，接旋身掃擊。第三級的擊退會連帶撞倒後排。",
                    "Slip sideways and sweep in a spin. Rank three knocks enemies into the next row.")
        return SKILLS[key]

    def save(self):
        self.game.store.write("outbreak-progression", asdict(self.progress))

    def start(self, external=False, seed=None):
        seed = seed if seed is not None else Random().getrandbits(64)
        weapon = "flag" if external else self.start_weapon
        self.run = OutbreakRun(seed, self.progress, external, weapon)
        self.run.creator = self.game.profile.creator
        self.weather_state = Run(seed, tuple(self.game.slots.start), blackout=True, weather_kind="rain")
        self.run.status = "intro"
        self.game.scene = "outbreak"
        self.page = ""
        self.inspect = None
        self.notice = ""
        self.notice_timer = 0.
        if external:
            self.run.learn("skill", "zigzag")
            self.run.learn("tool", "confetti")

    def show_tree(self):
        self.resume_page = self.page if self.game.scene == "outbreak" else "title"
        self.game.scene = "outbreak"
        self.page = "tree"

    def leave(self):
        self.run = None
        self.weather_state = None
        self.page = ""
        self.game.scene = "title"

    def tell(self, line):
        self.notice = line
        self.notice_timer = 2.1

    def input(self, key, aim):
        run = self.run
        choices = (pygame.K_1, pygame.K_2, pygame.K_3)
        if self.page:
            if key in (pygame.K_ESCAPE, pygame.K_b):
                return self.action("close")
            return
        if run is None:
            return
        if key == pygame.K_ESCAPE:
            self.page = "pause"
        elif run.status == "intro":
            if key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_1, pygame.K_2):
                self.action("begin/2" if key == pygame.K_2 else "begin/1")
        elif run.status == "upgrade":
            if key in choices:
                self.action("pick/"+str(choices.index(key)))
        elif run.status == "route":
            if key in choices:
                self.action("route/"+tuple(ROUTES)[choices.index(key)])
        elif run.status in ("decision", "boss_choice"):
            if key in choices[:2]:
                self.action(("share/" if run.status == "decision" else "end/")+str(int(key == pygame.K_1)))
        elif run.status == "battle":
            if key in (pygame.K_SPACE, pygame.K_LALT, pygame.K_RALT):
                movement, _, _ = self.game.movement_input()
                if run.dodge(movement or (Vector2(aim)-run.position)):
                    self.game.sound("evade")
                else:self.game.sound("denied")
            elif key in (pygame.K_e, pygame.K_RETURN):
                if run.interact():
                    self.game.sound("quest")
            elif key == pygame.K_b:
                self.page = "bag"
            elif key == pygame.K_g and run.drop_case():
                self.game.sound("select")
            elif key in choices:
                if not run.use_skill(choices.index(key), self.forward_point()):
                    self.tell(self.t("技能冷卻中", "Skill on cooldown"))
                else:
                    ui.audio(self.game, run)
            elif key in (pygame.K_q, pygame.K_f):
                if not run.use_tool(int(key == pygame.K_f), aim):
                    self.tell(self.t("道具用完，或目前沒有可作用的目標", "Tool empty or no valid target"))
                else:
                    self.game.sound("outbreak_skill")
            elif key == pygame.K_t:
                options = tuple(AMMO)
                run.ammo = options[(options.index(run.ammo)+1) % len(options)]
                self.tell(self.name(AMMO[run.ammo]))
            elif key == pygame.K_r:
                options = [weapon for weapon in WEAPONS if weapon in run.weapons]
                run.equip(options[(options.index(run.weapon)+1) % len(options)])
                self.tell(self.name(WEAPONS[run.weapon]))

    def action(self, command):
        run = self.run
        verb, _, argument = command.partition("/")
        if verb == "close":
            if self.page == "tree":
                if self.resume_page == "title":
                    self.leave()
                else:
                    self.page = self.resume_page
            else:
                self.page = ""
            return
        if verb == "leave":
            self.leave()
            return
        if verb == "buy":
            if self.progress.buy(argument):
                self.save()
                self.game.sound("quest")
            return
        if verb == "tree":
            self.show_tree()
            return
        if verb == "bag":
            self.page = "bag"
            return
        if not run:
            return
        if verb == "begin":
            run.begin(argument)
            self.game.sound("power")
        elif verb == "weapon_start":
            run.weapon = self.start_weapon = argument
            run.weapons = {argument}
        elif verb == "pick":
            run.choose(int(argument))
            self.game.sound("quest")
        elif verb == "route":
            run.take_route(argument)
            self.game.sound("power")
        elif verb == "share":
            run.help_wounded(argument == "1")
        elif verb == "end":
            run.complete(argument == "1")
            self.reward()
        elif verb == "retry":
            self.start(run.external)
        elif verb == "tab":
            self.bag_tab = argument
            self.inspect = None
        elif verb == "inspect":
            self.inspect = argument
        elif verb == "equip":
            run.equip(argument)
        elif verb == "assign" and self.inspect:
            kind = "skill" if self.bag_tab == "skills" else "tool"
            run.assign(kind, int(argument), self.inspect)
        elif verb == "spend" and self.inspect:
            kind = "weapon" if self.bag_tab == "weapons" else "tool"
            if not run.spend(kind, self.inspect):
                self.tell(self.t("零件不足，或強化已滿", "Not enough parts, or already at maximum rank"))

    def forward_point(self):
        from .survival import FACING
        facing = self.game.attack_facing(direction_name(self.run.look))
        return self.run.position + Vector2(FACING[facing]) * 225

    def mouse_attack(self, point, button):
        if not self.page and self.run and FIELD.inflate(35, 35).collidepoint(point):
            self.run.start_attack(self.forward_point(), button == 3)

    def reward(self):
        run = self.run
        if run.status != "result" or run.result == "death" or run.awarded:
            return
        run.awarded = True
        self.progress.points += 1
        self.progress.victories += 1
        if run.external:
            self.progress.teacher = run.result
        self.save()
        self.game.sound("quest")

    def update(self, dt, mouse):
        self.notice_timer = max(0., self.notice_timer-dt)
        if self.page or not self.run:
            return
        run = self.run
        if run.status != "battle":
            self.reward()
            return
        before = run.freeze
        health = run.hp
        status = run.status
        movement, sprint, crouch = self.game.movement_input()
        buttons = self.game.desktop.buttons if self.game.desktop else pygame.mouse.get_pressed()
        if FIELD.collidepoint(mouse) and (buttons[0] or buttons[2]):
            run.start_attack(self.forward_point(), buttons[2])
        run.step(dt, movement, self.forward_point(), sprint, crouch)
        self.weather_state.elapsed = run.clock
        self.weather_state.advance_weather()
        if run.freeze > before + .01 and not any(name.startswith("impact_") for name in run.sfx):
            self.game.sound("outbreak_hit")
        ui.audio(self.game, run)
        if run.hp < health:
            self.game.sound("wound")
        if status != run.status and run.status in ("upgrade", "route", "decision", "boss_choice"):
            self.game.sound("quest")
        self.reward()

    def music(self, dt):
        run = self.run
        cue = "dusk" if run is None or run.status == "intro" else (
            "arrival" if run.status == "result" else "pursuit" if run.enemies else "night")
        outdoor = run is None or run.arena.style in ("green", "gate", "stage") or run.status == "intro"
        self.game.audio.mix(cue if self.game.profile.sound else None, outdoor and self.game.profile.sound, dt)

    def word(self, value, position, size=18, color=INK, bold=False, anchor="topleft"):
        return self.game.words(value, position, size, color, bold, anchor)

    def paragraph(self, value, position, width, size=19, color=INK):
        return self.game.lines(value, position, size, width, color)

    def panel(self, rect, color=PANEL, border=BORDER, radius=12):
        self.game.panel(rect, color, border, radius)

    def button(self, rect, title, verb, mouse, *, accent=False, enabled=True, keycap=None):
        self.game.button(rect, title, "outbreak/"+verb, mouse, accent=accent, enabled=enabled, keycap=keycap)

    def backdrop(self, key):
        if key in self.backgrounds:
            return self.backgrounds[key]
        plate = ART_DIR / f"{key}.png"
        if plate.is_file():
            source = pygame.image.load(plate).convert(32)
            width, height = WINDOW_SIZE
            ratio = max(width/source.get_width(), height/source.get_height())
            scaled = pygame.transform.smoothscale(source, (math.ceil(source.get_width()*ratio),
                                                            math.ceil(source.get_height()*ratio)))
            image = pygame.Surface(WINDOW_SIZE).convert(32)
            image.blit(scaled, scaled.get_rect(center=image.get_rect().center))
            # Floor markings stay close to the actual playable edges.
            for x in (FIELD.left+8, FIELD.right-8):
                for y in (FIELD.top+9, FIELD.bottom-9):
                    pygame.draw.circle(image, (193, 156, 111), (x,y), 3)
            self.backgrounds[key] = image
            return image
        point = self.game.map_points[self.run.arena.campus]
        camera = self.game.world.camera_for(*point)
        image = self.game.world.ground.subsurface(camera).copy()
        self.backgrounds[key] = image
        return image

    def draw_scene(self):
        run = self.run
        canvas = self.canvas
        border = PALETTES[run.arena.style][2]
        tick = pygame.time.get_ticks()
        if run.status == "intro":
            point = self.game.map_points["outdoor_stage" if run.external else "gate"]
            camera = self.game.world.camera_for(*point)
            teacher = (Actor("stage_host", tuple(point), status="passing", moving=True),) if run.external else ()
            actor = self.game.paper_actor(Vector2(point)+(54,36) if run.external else point)
            self.game.world.draw_view(canvas, camera, (), actor, False, tick,
                                      survivors=teacher, rain_strength=2)
            self.game.weather_fx("storm", False, tick, intro=True)
            return
        self.canvas.blit(self.backdrop(run.arena_key), (0, 0))
        shake = (math.sin(tick*.05)*run.shake*.22, math.cos(tick*.061)*run.shake*.14)
        play = canvas if self.game.desktop else self.layer
        if not self.game.desktop:play.fill((0, 0, 0, 0))
        for rect in run.props:
            self.draw_prop(play, rect, run.arena.style, border)
        if run.arena.style == "stage":
            self.draw_stage_lights(play, tick)
        if run.case_point is not None:
            pygame.draw.circle(play, (*GREEN, 45), MEDICAL_EXIT, 39)
            pygame.draw.circle(play, GREEN, MEDICAL_EXIT, 39, 2)
            if not run.case_delivered and not run.case_carried:
                self.draw_medicine(play, run.case_point)
        for device in run.devices:
            self.draw_device(play, device)
        for enemy in run.enemies:
            if enemy.windup > 0:
                self.draw_warning(play, enemy)
        for drop in run.drops:
            self.draw_drop(play, drop, tick)
        for shot in run.shots:
            self.draw_shot(play, shot)
        for ally in run.rescues:
            if not ally.saved:
                self.draw_ally(play, ally, tick)
        units = [(run.position.y, None)] + [(enemy.position.y, enemy) for enemy in run.enemies]
        for _, enemy in sorted(units, key=lambda entry: entry[0]):
            if enemy is None:
                self.draw_player(play, tick)
            elif enemy.boss:
                self.draw_boss(play, enemy, tick)
            else:
                self.draw_mob(play, enemy, tick)
        for effect in run.effects:
            self.draw_effect(play, effect)
        if play is not canvas:canvas.blit(play, Vector2(shake)*(0.,.4,1.)[self.game.profile.shake])
        elif run.shake>getattr(self,"previous_shake",0):canvas.fx.kick(run.look,min(5,run.shake*.38))
        self.previous_shake=run.shake
        weather = self.weather_state
        self.game.weather_fx(weather.weather, weather.night, tick, blackout=weather.blackout,
                             indoors=run.arena.style not in ("green", "gate", "stage"),
                             focus=run.position)

    def draw_stage_lights(self, surface, tick):
        run = self.run
        color = (240, 190, 111)
        for x, direction in ((241, 1), (1035, -1)):
            beam = x+direction*(112+math.sin(tick*.00056)*43)
            pygame.draw.polygon(surface, (*color, 25), ((x,FIELD.top+38),(beam-84,431),(beam+96,449)))
            pygame.draw.ellipse(surface, (*color, 40), (beam-78,414,160,43))
        pygame.draw.rect(surface, (36,38,53), (LIGHT_CONTROL.x-20,LIGHT_CONTROL.y-13,40,26), border_radius=4)
        pygame.draw.rect(surface, color, (LIGHT_CONTROL.x-20,LIGHT_CONTROL.y-13,40,26), 2, border_radius=4)
        for i in range(3):
            pygame.draw.circle(surface, CYAN if run.light_shift > 0 else color,
                               (LIGHT_CONTROL.x-11+i*11,LIGHT_CONTROL.y+1), 2)

    def prop_sprite(self, key, width, height):
        if key not in self.prop_art:
            return None
        cache_key = (key,width,height)
        if cache_key not in self.scaled_props:
            self.scaled_props[cache_key] = pygame.transform.smoothscale(self.prop_art[key], (width,height))
        return self.scaled_props[cache_key]

    def draw_prop(self, surface, rect, style, border):
        pygame.draw.rect(surface, (18,24,28,143), rect.move(7,10), border_radius=6)
        keys = {"green":"bench", "gate":"bench", "court":"mat", "stage":"speakers", "store":"case"}
        prop = keys.get(style, "vertical_bed" if rect.height>rect.width else "bed")
        sprite = self.prop_sprite(prop, rect.width+8, rect.height+(20 if prop != "vertical_bed" else 10))
        if sprite:
            surface.blit(sprite, sprite.get_rect(midbottom=(rect.centerx,rect.bottom+5)))
            return
        if style in ("green", "gate"):
            pygame.draw.rect(surface, (33,41,34), rect, border_radius=5)
            for i in range(3):
                pygame.draw.line(surface, (130-i*14,112-i*13,76-i*12),
                                 (rect.left+5, rect.top+5+i*7), (rect.right-5,rect.top+5+i*7), 4)
            for x in (rect.left+10,rect.right-12):
                pygame.draw.line(surface, (61,73,68), (x,rect.top), (x,rect.bottom+5), 4)
        elif style in ("ward", "clinic"):
            pygame.draw.rect(surface, (45,57,62), rect, border_radius=5)
            pygame.draw.rect(surface, (124,143,144), rect.inflate(-7,-7), border_radius=4)
            if rect.width > rect.height:
                pillow = pygame.Rect(rect.left+8,rect.top+7,rect.width//4,rect.height-14)
            else:
                pillow = pygame.Rect(rect.left+7,rect.top+8,rect.width-14,rect.height//4)
            pygame.draw.rect(surface, (185,199,192), pillow, border_radius=3)
            pygame.draw.rect(surface, border, rect, 2, border_radius=5)
        else:
            pygame.draw.rect(surface, (45,47,57), rect, border_radius=5)
            pygame.draw.rect(surface, border, rect.inflate(-5,-6), 2, border_radius=4)
            for index in range(2):
                inside = pygame.Rect(rect.left+7+index*(rect.width//2-1),rect.top+7,rect.width//2-12,rect.height-14)
                pygame.draw.rect(surface, (75,78,88), inside, border_radius=3)
                pygame.draw.line(surface, border, inside.topleft, inside.midtop, 2)

    def draw_player(self, play, tick):
        run = self.run
        art = self.game.world.characters
        center = run.position
        if run.safe > 0:
            pygame.draw.arc(play, CYAN, (center.x-25, center.y-51, 50, 57), 0.1, 3.1, 2)
        pygame.draw.line(play, WEAPONS[run.weapon][-1], center+run.look*20, center+run.look*35, 2)
        if run.external:
            teacher = Actor("stage_host", tuple(center), moving=run.moving, facing=direction_name(run.look))
            art.draw_stage_host(play, center, tick, teacher)
        else:
            art.draw(play, center, direction_name(run.look), run.moving, self.game.profile.appearance,
                     tick, running=run.moving)
        if run.case_carried:
            self.draw_medicine(play, center-Vector2(0, 19))

    @staticmethod
    def draw_medicine(surface, point):
        x, y = point
        contact_shadow(surface, point, (51, 17))
        pygame.draw.rect(surface, (75,122,119), (x-20,y-25,40,30), border_radius=4)
        pygame.draw.rect(surface, (184,216,202), (x-20,y-25,40,30), 2, border_radius=4)
        pygame.draw.line(surface, INK, (x-6,y-10), (x+6,y-10), 3)
        pygame.draw.line(surface, INK, (x,y-16), (x,y-4), 3)

    def draw_mob(self, play, enemy, tick):
        art = self.game.world.characters
        if enemy.marked > 0:
            mark = enemy.position - (0, 69)
            pygame.draw.lines(play, GOLD, False, (mark+(-6,-3),mark+(0,3),mark+(6,-3)), 2)
            if enemy.marked > 6.9 and enemy.moving:
                for i in range(3):
                    foot = enemy.position + (i%2*6-3, 9+i*7)
                    pygame.draw.ellipse(play, (*GOLD, 150-i*40), (foot.x,foot.y,5,3))
        art.draw_zombie(play, enemy.position, enemy, tick)
        if enemy.elite:
            y = enemy.position.y-76
            pygame.draw.rect(play, (35, 24, 34), (enemy.position.x-22,y,44,6))
            pygame.draw.rect(play, (211, 117, 222), (enemy.position.x-22,y,44*enemy.hp/enemy.max_hp,6))

    def draw_boss(self, play, enemy, tick):
        name = enemy.boss
        color = BOSSES[name][-2]
        variant = self.boss_art.get(name)
        if variant:
            key = (name, enemy.facing == "right")
            if key not in self.scaled_bosses:
                height = {"coach":114, "porter":127, "zhe":120, "transfer":124, "mimic":131, "spotlight":113}[name]
                scaled = pygame.transform.smoothscale(variant, (round(height*variant.get_width()/variant.get_height()), height))
                self.scaled_bosses[key] = pygame.transform.flip(scaled, True, False) if key[1] else scaled
        else:
            key = (name, enemy.facing, tick//128%4 if enemy.moving else 0, bool(enemy.windup))
            if key not in self.scaled_bosses:
                portrait = self.game.world.characters.zombie_sprite(enemy.kind, enemy.facing, key[2], key[3])
                self.scaled_bosses[key] = pygame.transform.smoothscale_by(portrait, 1.75)
        sprite = self.scaled_bosses[key]
        x, y = enemy.position
        contact_shadow(play, (x,y), (90, 27), strength=157)
        stride = round(abs(math.sin(tick*.013))*4) if enemy.moving else 0
        if enemy.hit:
            stride += 3
        play.blit(sprite, sprite.get_rect(midbottom=(x, y-stride)))
        if enemy.rest:
            self.word_on(play, self.t("露出破綻", "OPEN"), (x,y-111), 13, GOLD)

    def draw_ally(self, play, ally, tick):
        name = {"一號組": "Group 1", "二號組": "Group 2", "柏廷": "Bo-Ting",
                "傷者": "Injured student", "野台組": "Stage group"}
        art = self.game.world.characters
        x, y = ally.point
        if ally.down:
            art.draw_collapsed_student(play, ally.point)
        else:
            art.draw(play, ally.point, "down", ally.active, {"shirt": 3, "hair_color": 1}, tick)
        self.word_on(play, self.t(ally.name, name.get(ally.name, "Survivor")), (x,y-81), 13, GREEN)
        if ally.active:
            pygame.draw.rect(play, (42,46,44), (x-21,y-67,42,4))
            pygame.draw.rect(play, GREEN, (x-21,y-67,42*max(0.,min(1.,ally.hp/75)),4))

    def word_on(self, surface, label, center, size, color):
        self.game.fonts.draw(surface, label, center, size, color, True, "center")

    def draw_warning(self, surface, enemy):
        point = enemy.position
        target = enemy.target
        if enemy.boss:
            direction = aim_at(target-point)
            if enemy.attack in ("sweep", "beds"):
                for offset in ((-80,80) if enemy.attack == "beds" else (0,)):
                    y = round(target.y+offset)
                    pygame.draw.rect(surface, (*DANGER, 53), (FIELD.left,y-15,FIELD.width,30))
                    pygame.draw.line(surface, DANGER, (FIELD.left,y), (FIELD.right,y), 2)
            elif enemy.attack in ("dash", "double", "spot"):
                pygame.draw.line(surface, (*DANGER, 90), point, point+direction*317, 29)
                pygame.draw.line(surface, DANGER, point, point+direction*317, 3)
                if enemy.attack == "spot":
                    pygame.draw.circle(surface, (*GOLD, 90), target, 58)
                    pygame.draw.circle(surface, GOLD, target, 58, 2)
            else:
                center = target if enemy.attack in ("breach", "call") else point
                pygame.draw.circle(surface, (*DANGER, 54), center, 77)
                pygame.draw.circle(surface, DANGER, center, 77, 2)
        else:
            if enemy.kind != "thrower":
                direction = aim_at(target-point)
                tip = point+direction*29
                cross = direction.rotate(90)*7
                pygame.draw.lines(surface, DANGER, False, (tip-direction*9+cross,tip,tip-direction*9-cross), 2)
            if enemy.kind == "thrower":
                pygame.draw.line(surface, (*DANGER, 150), point, target, 1)

    def draw_drop(self, surface, drop, tick):
        point = drop.point + (0, math.sin(tick*.006+drop.point.x*.03)*3)
        if drop.kind in ("xp", "scrap"):
            color = CYAN if drop.kind == "xp" else GOLD
            x, y = point
            pygame.draw.polygon(surface, color, ((x,y-6),(x+5,y),(x,y+6),(x-5,y)))
            return
        color = QUALITY[drop.value][-1] if drop.kind == "gear" else (164, 228, 162) if drop.kind == "tool" else GOLD
        if drop.kind == "gear" and drop.value >= 2:
            pygame.draw.line(surface, (*color, 117), point, point-(0, 27), 2)
        pygame.draw.circle(surface, (22,28,29), point, 11)
        pygame.draw.circle(surface, color, point, 11, 1)
        pygame.draw.polygon(surface, color, [point+(0,-5), point+(5,0), point+(0,5), point+(-5,0)])

    def draw_shot(self, surface, shot):
        direction = aim_at(shot.velocity)
        color = shot.tint
        if shot.style == "deflect":
            ui.draw_deflect(self.game.combat.animation,surface,shot.point,shot.velocity)
        elif shot.style in ("bed", "cart"):
            x, y = shot.point
            sprite = self.prop_sprite("bed" if shot.style == "bed" else "mat", 79, 40)
            if sprite:
                surface.blit(sprite, sprite.get_rect(center=shot.point))
                pygame.draw.line(surface, (*color, 155), shot.point-direction*15, shot.point-direction*51, 4)
                return
            pygame.draw.rect(surface, (39,47,53), (x-24,y-15,48,30), border_radius=5)
            pygame.draw.rect(surface, color, (x-24,y-15,48,30), 3, border_radius=5)
            pygame.draw.line(surface, color, shot.point, shot.point-direction*34, 3)
        else:
            pygame.draw.line(surface, (*color, 125), shot.point, shot.point-direction*20, 7)
            pygame.draw.circle(surface, color, shot.point, 6 if shot.friendly else 9)
            pygame.draw.circle(surface, INK, shot.point, 2)

    def draw_device(self, surface, device):
        hues = {"chalk": GOLD, "launcher": (176,236,160), "projector": (177,165,246),
                "confetti": (245,166,201), "barricade": GOLD, "timer": GOLD, "pulse": CYAN, "mat": GREEN}
        color = hues.get(device.kind, CYAN)
        point = device.point
        if device.kind == "barricade":
            pygame.draw.rect(surface, (55,51,42), device.rect, border_radius=3)
            pygame.draw.rect(surface, color, device.rect, 2, border_radius=3)
        elif device.kind == "mat":
            pygame.draw.ellipse(surface, (*color, 67), (point.x-79,point.y-35,158,70))
            pygame.draw.ellipse(surface, color, (point.x-78,point.y-34,156,68), 2)
        elif device.kind in ("confetti", "projector"):
            pygame.draw.circle(surface, (*color, 46), point, 62)
            pygame.draw.circle(surface, color, point, 62, 1)
            for index in range(12):
                ray = Vector2(54,0).rotate(index*30+device.life*9)
                pygame.draw.circle(surface, (*color, 185), point+ray, 2+index%3)
        else:
            pygame.draw.circle(surface, (29,43,52), point, 17)
            pygame.draw.circle(surface, color, point, 17, 2)
            if device.kind == "timer":
                self.word_on(surface, str(max(0, math.ceil(device.wait))), point, 13, color)

    def draw_effect(self, surface, effect):
        progress = 1-effect.lifetime/effect.duration
        point, direction = effect.point, effect.direction
        alpha = max(15, round(245*(1-progress)))
        color = (*effect.color, alpha)
        if effect.kind.startswith("skill_"):
            self.game.combat.animation.frame(surface,effect.kind,point,effect.size,progress,direction)
        elif effect.kind == "number":
            self.word_on(surface, effect.text, point-(0,30+progress*24), 17, effect.color)
        elif effect.kind == "line":
            end = point+direction*effect.size
            pygame.draw.line(surface, (*effect.color, alpha//3), point, end, max(2, round(14*(1-progress))))
            pygame.draw.line(surface, color, point, end, 3)
            pygame.draw.circle(surface, (*INK, alpha), end, 3)
        elif effect.kind == "slash":
            radius = effect.size*(.65+.35*progress)
            heading = direction.angle_to(Vector2(1, 0))
            for offset, width, fraction in ((0, 10, .25), (4, 5, .58), (8, 2, 1.)):
                rect = pygame.Rect(point.x-radius+offset,point.y-radius+offset,(radius-offset)*2,(radius-offset)*2)
                start = math.radians(heading-65)
                pygame.draw.arc(surface, (*effect.color, round(alpha*fraction)), rect, start, start+2.3, width)
        elif effect.kind == "ring":
            radius = max(2, round(effect.size*(.25+.75*progress)))
            pygame.draw.circle(surface, (*effect.color, alpha//5), point, radius, 8)
            pygame.draw.circle(surface, color, point, radius, 2)
        else:
            for i in range(8):
                ray = direction.rotate(i*27-77)
                unit = point+ray * (8+effect.size*progress*(1+i%3*.16))
                pygame.draw.line(surface, color, unit-ray*8, unit, 2)

    def hud_panel(self, rect, accent=COMBAT_SEAM, *, base=COMBAT_PLATE):
        frame = pygame.Rect(rect)
        self.panel(frame, base, COMBAT_SEAM, 7)
        if accent != COMBAT_SEAM:
            pygame.draw.line(self.canvas, accent, (frame.x+11,frame.y+1), (frame.x+30,frame.y+1), 2)
        return frame

    def draw_hud(self, mouse):
        r = self.run
        self.hud_panel((39,20,326,96))
        self.game.fit_words(self.name(r.arena.name), (55,30), 22, 294, INK, True)
        self.hud_stat((110,67,187,8), r.hp, 100, DANGER, self.t("生命", "HEALTH"))
        self.hud_stat((110,94,187,6), r.infection, 100, (208,156,244), self.t("感染", "BITE"))

        self.hud_panel((930,20,309,96))
        self.word(f"LV {r.level:02d}", (946,32), 21, CYAN, True)
        self.word(self.t(f"{r.scrap} 零件", f"{r.scrap} parts"), (1109,45), 15, GOLD, True, "midright")
        self.meter((947,66,161,8), r.xp/r.xp_target, CYAN)
        self.word(f"XP   {r.xp}/{r.xp_target}", (947,83), 13, MUTED, True)
        self.button((1120,41,100,53), self.t("背包", "Bag"), "bag", mouse, keycap="B")

        boss = next((enemy for enemy in r.enemies if enemy.boss), None)
        if boss:
            color = BOSSES[boss.boss][-2]
            self.hud_panel((390,20,500,89), color, base=(34,27,28))
            self.game.fit_words(self.name(BOSSES[boss.boss]), (408,31), 22, 348, INK, True)
            self.word(self.t(f"階段 {boss.phase}", f"PHASE {boss.phase}"), (873,46), 15, color, True, "midright")
            self.meter((409,68,462,11), boss.hp/boss.max_hp, color)
            pygame.draw.line(self.canvas, (46,32,43), (640,68), (640,79), 2)
            self.game.fit_words(self.name(BOSSES[boss.boss][-1]), (640,93), 13, 460, MUTED, anchor="center")
        else:
            self.hud_panel((479,21,322,48))
            progress = self.t(f"波次 {r.wave}/{len(r.arena.waves)}     擊倒 {r.kills}",
                              f"WAVE {r.wave}/{len(r.arena.waves)}     {r.kills} DEFEATS")
            self.game.fit_words(progress, (640,44), 17, 302, INK, True, "center")
        if r.chain_time and r.chain >= 2:
            self.word(f"{r.chain}×", (1218,148), 35, GOLD, True, "midright")
            self.word(self.t("連擊", "COMBO"), (1216,177), 13, INK, True, "midright")

        self.panel((31,605,1214,79), (18,23,24), COMBAT_SEAM, 10)
        for i, slot in enumerate(SLOTS):
            rank = r.gear.get(slot)
            x = 844+i*100
            tint = QUALITY[rank][-1] if rank is not None else MUTED
            self.hud_panel((x,613,93,63), tint if rank is not None else COMBAT_SEAM)
            self.gear_symbol(self.canvas, slot, (x+21,641), tint)
            label = self.t(("頭","身體","腳","手")[i], ("Head","Body","Feet","Hands")[i])
            self.game.fit_words(label, (x+39,623), 15, 47, INK, True)
            self.game.fit_words(self.t("空", "Empty") if rank is None else self.name(QUALITY[rank]),
                                (x+39,648), 12, 47, tint, rank is not None)

        tone = WEAPONS[r.weapon][-1]
        self.hud_panel((39,613,220,63), tone)
        pygame.draw.circle(self.canvas, (44,47,50), (69,645), 18)
        self.weapon_symbol(self.canvas, r.weapon, (69,645), tone)
        self.word(self.name(WEAPONS[r.weapon]), (95,622), 17, INK, True)
        detail = (self.name(AMMO[r.ammo])+f"   {int(r.ammunition)}/6" if r.weapon == "racket"
                  else self.t("左鍵輕擊 · 右鍵重擊", "LMB strike · RMB heavy"))
        self.game.fit_words(detail, (95,651), 13, 151, MUTED, anchor="midleft")
        for index in range(3):
            key = r.skill_order[index] if index < len(r.skill_order) else None
            cooldown = r.skill_wait.get(key, 0)
            line = f"{cooldown:.1f}s" if cooldown else f"Lv.{r.skills[key]}" if key else ""
            self.draw_slot((269+113*index,613,105,63), str(index+1),
                           self.name(self.skill_record(key)) if key else self.t("空技能槽", "Empty skill"), line,
                           CYAN if key else COMBAT_SEAM, cooldown)
        for index in range(2):
            key = r.tool_order[index] if index < len(r.tool_order) else None
            self.draw_slot((608+113*index,613,105,63), ("Q","F")[index],
                           self.name(TOOLS[key]) if key else self.t("空道具槽", "Empty tool"),
                           f"Lv.{r.tools[key]} · {r.charges.get(key,0)}" if key else "", GREEN if key else COMBAT_SEAM)

        nearby = next((ally for ally in r.rescues if not (ally.active or ally.down or ally.saved)
                       and close(r.position, ally.point, 62)), None)
        if r.case_carried:
            message = (self.t("E  把藥交給救護員", "E  Hand the case to the medics")
                       if close(r.position, MEDICAL_EXIT, 57) else
                       self.t("把藥箱帶到綠色出口 · G 放下", "Take the case to the green exit · G Drop"))
            self.banner(message, GREEN, 570)
        elif r.case_point is not None and not r.case_delivered and close(r.position, r.case_point, 63):
            self.banner(self.t("E  搬運解藥箱", "E  Carry the antidote case"), GREEN, 570)
        elif r.light_switch_available():
            self.banner(self.t("E  切換追光燈方向", "E  Redirect the spotlight"), GOLD, 570)
        elif nearby:
            self.banner(self.t("E  帶人撤離", "E  Get them moving"), GREEN, 570)
        elif r.pickup:
            loot = r.pickup
            catalog = {"weapon": WEAPONS, "tool": TOOLS, "gear": EQUIPMENT}[loot.kind]
            title = self.name(catalog[loot.key])
            tint = GOLD
            if loot.kind == "gear":
                title = self.name(QUALITY[loot.value])+" · "+title
                tint = QUALITY[loot.value][-1]
            self.banner(f"E  {title}", tint, 570)
        if self.notice_timer:
            self.banner(self.notice, GOLD, 208)
        elif r.boss_defeated and r.case_point is not None and not r.case_delivered:
            self.banner(self.t("救護站可通行 · 把解藥帶到綠色出口", "Route clear · Take the medicine to the green exit"),
                        GREEN, 213)
        elif r.boss_defeated and r.recovery_time > 0 and any(not (ally.saved or ally.down) for ally in r.rescues):
            self.banner(self.t(f"Boss 已倒下 · 接應傷者 {math.ceil(r.recovery_time)} 秒",
                               f"Boss defeated · {math.ceil(r.recovery_time)}s to reach survivors"), GREEN, 213)
        self.word(self.t("WASD 移動   SPACE 閃避   E 互動   R 換武器   T 換彈種   ESC 暫停",
                         "WASD Move   SPACE Dodge   E Interact   R Weapon   T Ammo   ESC Pause"),
                  (640,699), 14, INK, anchor="center")

    def hud_stat(self, rect, value, maximum, color, label):
        x,y,w,h = rect
        self.word(label, (x-11,y+h/2), 13, MUTED, True, "midright")
        self.meter(rect, value/maximum, color)
        self.word(str(math.ceil(max(0, value))), (346,y+h/2), 14, color, True, "midright")

    def draw_slot(self, rect, key, label, line, color, cooldown=0.):
        x,y,w,h = rect
        self.hud_panel(rect, COMBAT_SEAM if cooldown else color)
        pygame.draw.rect(self.canvas, (44,48,47), (x+9,y+10,24,21), border_radius=4)
        self.word(key, (x+21,y+20), 13, color, True, "center")
        self.game.fit_words(label, (x+37,y+21), 15, w-44, INK if line else MUTED, True, "midleft")
        self.word(line, (x+w/2,y+48), 13, color if line else MUTED, True, "center")

    @staticmethod
    def gear_symbol(surface, slot, center, color):
        x,y = center
        if slot == "head":
            pygame.draw.arc(surface, color, (x-10,y-10,20,17), 0, math.pi, 2)
            pygame.draw.line(surface, color, (x-10,y-1),(x+10,y-1), 2)
            pygame.draw.lines(surface, color, False, ((x-8,y+1),(x-6,y+7),(x+6,y+7),(x+8,y+1)), 2)
        elif slot == "body":
            points = ((x-5,y-10),(x-1,y-6),(x+2,y-6),(x+5,y-10),(x+10,y-6),
                      (x+8,y+10),(x-8,y+10),(x-10,y-6))
            pygame.draw.polygon(surface, color, points, 2)
            pygame.draw.line(surface, color, (x-5,y+3),(x+5,y+3), 2)
        elif slot == "feet":
            pygame.draw.lines(surface, color, True, ((x-6,y-10),(x+1,y-10),(x+2,y),
                              (x+10,y+3),(x+10,y+7),(x-8,y+7),(x-8,y-4)),2)
        else:
            pygame.draw.lines(surface, color, True, ((x-5,y+9),(x-8,y+1),(x-8,y-4),(x-4,y-4),
                              (x-2,y-9),(x+5,y-9),(x+8,y-6),(x+5,y+9)),2)

    @staticmethod
    def weapon_symbol(surface, name, center, color):
        x,y = center
        if name == "racket":
            pygame.draw.ellipse(surface, color, (x-1,y-14,13,16), 2)
            pygame.draw.line(surface, color, (x+2,y),(x-8,y+11), 3)
            pygame.draw.line(surface, color, (x+5,y-11),(x+5,y-2), 1)
        elif name == "cart":
            pygame.draw.rect(surface, color, (x-10,y-7,20,12),2,border_radius=2)
            for offset in (-6, 6):
                pygame.draw.circle(surface, color, (x+offset,y+9), 2)
        elif name == "flag":
            pygame.draw.line(surface, color, (x-7,y+11),(x-7,y-12), 2)
            pygame.draw.polygon(surface, color, ((x-6,y-11),(x+11,y-7),(x-6,y-2)))
        elif name == "knife":
            pygame.draw.polygon(surface, color, ((x-5,y+4),(x+5,y-11),(x+9,y-11),(x+2,y+6)))
            pygame.draw.line(surface, color, (x-7,y+9),(x-3,y+4), 3)
        else:
            pygame.draw.line(surface, color, (x-10,y+10),(x+10,y-10), 3 if name == "pole" else 6)
            pygame.draw.line(surface, INK, (x-12,y+12),(x-7,y+7), 2)

    def meter(self, rect, amount, color):
        x,y,w,h = rect
        pygame.draw.rect(self.canvas, (55,58,55), rect, border_radius=3)
        if amount > 0:
            length = max(1, min(w, round(w*amount)))
            pygame.draw.rect(self.canvas, color, (x,y,length,h), border_radius=3)
            shine = tuple(min(255, c+46) for c in color)
            if length > 7:
                pygame.draw.line(self.canvas, shine, (x+4,y+1), (x+length-4,y+1))

    def banner(self, text, color, y):
        width = min(780, self.game.fonts.get(16).size(text)[0]+37)
        self.hud_panel((640-width//2,y-18,width,35), color)
        self.game.fit_words(text, (640,y), 16, width-20, color, True, "center")

    def window(self, name, subtitle="", rect=(179,119,922,484)):
        self.game.shade((11,18,29,177))
        self.game.theme.file_panel(self.canvas, rect)
        x,y,w,_ = rect
        pygame.draw.line(self.canvas, GOLD, (x+28,y+17), (x+116,y+17), 3)
        self.game.fit_words(name, (x+31,y+32), 31, w-64, INK, True)
        if subtitle:
            self.word(subtitle, (x+33,y+82), 16, MUTED)

    def draw_intro(self, mouse):
        r = self.run
        title = self.t("最後一支舞","The last dance") if r.external else self.t("出口還開著","The exit is still open")
        hint = self.t("方便麵老師外傳 · 兩隊觀眾等待接應", "Teacher's story · Bring both groups home") if r.external else (
            self.t("清華拾光 · 屍潮篇", "NTHU · Outbreak campaign"))
        self.window(title, hint)
        self.paragraph(self.name(STAGE_INTRO if r.external else INTRO), (212,247), 851, 23)
        if r.external:
            self.button((212,456,410,51), self.t("1 號 · 先接近場邊", "1 · Reach the first group"), "begin/1", mouse, accent=True)
            self.button((650,456,414,51), self.t("2 號 · 先接近後台", "2 · Reach backstage first"), "begin/2", mouse)
        else:
            for index, key in enumerate(("bat", "knife", "racket")):
                self.button((212+215*index,420,202,50), self.name(WEAPONS[key]), "weapon_start/"+key, mouse,
                            accent=r.weapon == key)
            self.paragraph(self.detail(WEAPONS[r.weapon]), (212,486), 823, 16, MUTED)
            self.button((741,528,324,53), self.t("開始第一波屍潮","Enter the first horde"), "begin/1", mouse,
                        accent=True, keycap="Enter")
        self.button((212,528,216,51), self.t("回到首頁","Back to title"), "leave", mouse)

    def map_sheet(self, sheet):
        if self.route_sheet is None:
            keys = ("lawn", "gym", "education", "general_4", "gate")
            points = {key: Vector2(self.game.map_points[key]) for key in keys}
            left, right = min(p.x for p in points.values()), max(p.x for p in points.values())
            top, bottom = min(p.y for p in points.values()), max(p.y for p in points.values())
            bounds = pygame.Rect(left-540, top-440, right-left+1080, bottom-top+880)
            bounds.clamp_ip(pygame.Rect(0,0,WORLD_WIDTH,WORLD_HEIGHT))
            scale = min((sheet.width-14)/bounds.width, (sheet.height-14)/bounds.height)
            dimension = round(bounds.width*scale),round(bounds.height*scale)
            image = campus_atlas(bounds, dimension, scale, FIELD_MAP)
            origin = Vector2(image.get_rect(center=sheet.center).topleft)-Vector2(bounds.topleft)*scale
            pins = {key: origin+point*scale for key,point in points.items()}
            self.route_sheet = image, pins
        return self.route_sheet

    def draw_route_map(self, mouse):
        self.window(self.t("北校門還開著", "The gate is still open"),
                    self.t("你現在要先去接誰？","Who are you going back for?"), (91,85,1098,552))
        theme = self.game.theme
        sheet = pygame.Rect(121,200,681,401)
        image, pins = self.map_sheet(sheet)
        theme.paper(self.canvas, sheet, image)
        traces = {"zhe": ("lawn","gym","education"), "clinic": ("lawn","general_4"), "gate": ("lawn","gym","gate")}
        rows = {key: pygame.Rect(825,202+index*132,333,118) for index,key in enumerate(ROUTES)}
        targets = {"zhe":"education", "clinic":"general_4", "gate":"gate"}
        selected = next((key for key,row in rows.items() if row.collidepoint(mouse)), None)
        if selected is None:
            selected = next((key for key,node in targets.items() if close(pins[node], Vector2(mouse), 18)), None)
        for key, nodes in sorted(traces.items(), key=lambda entry: entry[0] == selected):
            stroke = (125,55,46) if key == selected else (143,101,74)
            for start, end in zip(nodes,nodes[1:]):
                theme.route_stroke(self.canvas, pins[start], pins[end], stroke, width=3 if key == selected else 2)
        glyphs = {"lawn":"player","gym":"campus","education":"goal","general_4":"start","gate":"side"}
        points = sorted(pins.items(), key=lambda pair: pair[0] == targets.get(selected))
        label_bounds = sheet.inflate(-10,-10)
        pin_bounds = [pygame.Rect(round(point.x)-12, round(point.y)-12, 24, 24) for point in pins.values()]
        labels = []
        for key,point in points:
            active = key == targets.get(selected)
            theme.map_pin(self.canvas, point, size=27 if active else 22, selected=active)
            icon(self.canvas,glyphs[key],point,GOLD if active or key == "lawn" else (232,218,188),16)
        for key,point in points:
            active = key == targets.get(selected)
            label = self.game.landmark_name(key)
            width = min(218,self.game.fonts.get(14,True).size(label)[0]+14)
            x,y = map(round, point)
            candidates = (pygame.Rect(x-width//2,y-37,width,22), pygame.Rect(x-width//2,y+16,width,22),
                          pygame.Rect(x+17,y-11,width,22), pygame.Rect(x-width-17,y-11,width,22))
            positions = [rect.clamp(label_bounds) for rect in candidates]
            tag = next((rect for rect in positions if rect.inflate(4,4).collidelist(labels+pin_bounds) < 0),
                       positions[0])
            labels.append(tag)
            theme.file_panel(self.canvas, tag, selected=active)
            self.game.fit_words(label, tag.center,14,tag.width-8,INK,True,"center")
        for index, (key, rect) in enumerate(rows.items()):
            entry = ROUTES[key]
            theme.file_panel(self.canvas, rect, hover=key == selected)
            self.game.fit_words(self.name(entry),(rect.x+16,rect.y+12),20,rect.width-32,INK,True)
            self.paragraph(self.detail(entry),(rect.x+16,rect.y+37),rect.width-32,13,MUTED)
            self.button((rect.x+14,rect.bottom-38,rect.width-28,30),self.t("出發", "Depart"),
                        "route/"+key,mouse,accent=key == selected,keycap=str(index+1))

    def draw_choices(self, mouse):
        run = self.run
        if run.status == "route":
            self.draw_route_map(mouse)
            return
        title = self.t(f"強化  LV {run.level}", f"Upgrade  LV {run.level}")
        subtitle = self.t("挑一個強化，下一波立刻用得上。","Choose one upgrade for the next wave.")
        self.window(title, subtitle, (108,137,1064,429))
        sources = {"skill": (SKILLS, CYAN, run.skills), "tool": (TOOLS, GREEN, run.tools),
                   "weapon": (WEAPONS, GOLD, run.weapon_level)}
        for index, (kind, key) in enumerate(run.offer):
            x = 141+337*index
            card = pygame.Rect(x,256,319,241)
            if kind == "heal":
                name = self.t("急救休整","First aid")
                detail = self.t("回復 24 生命並壓低 14 感染。", "Restore 24 health and reduce infection by 14.")
                color = GREEN
            else:
                catalog, color, ranks = sources[kind]
                entry = self.skill_record(key) if kind == "skill" else catalog[key]
                name = f"{self.name(entry)}  Lv.{ranks.get(key,0)+1}"
                detail = self.detail(entry)
            self.game.theme.file_panel(self.canvas, card, hover=card.collidepoint(mouse))
            pygame.draw.line(self.canvas, color, (x+17,271), (x+66,271), 2)
            self.game.fit_words(name, (x+18,288), 23, 283, INK, True)
            self.paragraph(detail, (x+18,343), 278, 17, MUTED)
            self.button((x+17,431,286,49), self.t("選擇", "Select"), f"pick/{index}", mouse,
                        accent=index == 0, keycap=str(index+1))

    def draw_story_choice(self, mouse):
        r = self.run
        is_boss = r.status == "boss_choice"
        title = self.t("隔離門旁", "At the isolation door") if is_boss else self.t("最後一劑急救藥", "One emergency dose")
        self.window(title)
        chapter = (self.t("阿哲已經站不起來。兩個傷者在門後等你。這一針能讓阿哲清醒一會兒；你也可以先接其他人出去。",
                         "Zhe can no longer stand. The wounded are behind the door. The dose can bring him around, or you can get the others out first.")
                   if is_boss else self.name(MID_SCENES[r.route]))
        if not is_boss and r.route == "gate" and r.previous_teacher:
            chapter += self.t(" 從野台撤出的候選人趕上你，指給你看老師留下的側門。",
                              " A candidate from the stage catches up and points out the side gate the teacher left open.")
        self.paragraph(chapter, (214,245), 846, 23)
        if is_boss:
            labels = (self.t("用藥救阿哲", "Use the dose on Zhe"), self.t("先帶傷者撤離", "Evacuate the wounded"))
        else:
            labels = (self.t("先用在眼前的傷者身上", "Treat the wounded now"), self.t("留到關底再使用", "Save the dose"))
        for index, title in enumerate(labels):
            self.button((213+443*index,454,407,58), title, ("end/" if is_boss else "share/")+str(1-index),
                        mouse, accent=index == 0, keycap=str(index+1))

    def draw_result(self, mouse):
        r = self.run
        dead = r.result == "death"
        title = (self.t("這一晚沒能走出去","You didn't make it out") if dead else
                 self.t("最後一支舞 · 完成","The last dance · Complete") if r.external else
                 self.t("校門口的清點","At the gate"))
        summary = (self.t("感染發作", "Infection took hold") if r.reason == "infection" else
                   self.t("生命耗盡", "You were overwhelmed")) if dead else (
            self.t("取得 1 點永久角色技能點","Earned one permanent skill point"))
        self.window(title, summary, (142,67,996,585))
        story = (self.t("可以重開這次出擊，換一把武器或選另一個方向。從上一場完整通關取得的技能點可在技能樹使用。",
                        "Retry with a different weapon or take another route. Skill points from earlier clears can be spent in the tree.")
                 if dead else self.name(ENDING_SCENES[r.result]))
        y = self.paragraph(story, (178,191), 909, 21)
        if not dead and not r.external:
            self.word(self.t("這一晚的真相", "What happened that night"), (177,y+18), 19, GOLD, True)
            y = self.paragraph(self.name(TRUTH), (177,y+50), 909, 19, MUTED)
        rescued = sum(ally.saved for ally in r.rescues)
        stats = self.t(f"擊倒 {r.kills}   ·   連擊 {r.best}   ·   等級 {r.level}   ·   接應 {rescued}/{len(r.rescues)}",
                       f"{r.kills} defeats   ·   Best chain {r.best}   ·   Level {r.level}   ·   Escorted {rescued}/{len(r.rescues)}")
        self.word(stats, (178, min(517,y+25)), 17, GOLD, True)
        for index, (label, action) in enumerate(((self.t("再打一場","Run again"),"retry"),
                                                   (self.t("永久技能樹","Skill tree"),"tree"),
                                                   (self.t("回到首頁","Title"),"leave"))):
            self.button((178+312*index,566,295,58), label, action, mouse, accent=index==0)

    def draw_tree(self, mouse):
        self.game.shade((11,18,23,170))
        self.game.frame((85,65,1110,593),self.t("角色技能樹","Character skill tree"))
        self.word(self.t(f"可用點數 {self.progress.points}   ·   已完成 {self.progress.victories} 場",
                         f"{self.progress.points} points available   ·   {self.progress.victories} clears"),
                  (126,150),16,MUTED)
        theme = self.game.theme
        root = pygame.Rect(548,173,184,40)
        theme.route_stroke(self.canvas, root.midbottom, (640,232), FILE_EDGE)
        theme.file_panel(self.canvas, root, selected=True)
        self.word(self.t("角色","Character"),root.center,17,GOLD,True,"center")
        pygame.draw.line(self.canvas, FILE_EDGE, (291,232), (989,232))
        for index, (key, record) in enumerate(TREE.items()):
            x = (291,640,989)[index]
            tint = (GOLD,CYAN,GREEN)[index]
            current = self.progress.tree.get(key, 0)
            unlocked = current < 5 and self.progress.points > 0
            theme.route_stroke(self.canvas, (x,232), (x,252), FILE_EDGE)
            branch = pygame.Rect(x-146,252,292,70)
            self.game.panel(branch,(28,45,43),tint)
            self.game.fit_words(self.name(record),(x,273),21,272,tint,True,"center")
            self.game.fit_words(self.detail(record),(x,301),15,272,MUTED,anchor="center")
            previous = branch.midbottom
            for rank in range(1,6):
                center = (x,348+(rank-1)*42)
                hue = tint if rank <= current else FILE_EDGE
                theme.route_stroke(self.canvas, previous, center, hue, width=1)
                node = pygame.Rect(0,0,114,29)
                node.center = center
                ready = rank == current+1 and unlocked
                theme.file_panel(self.canvas, node, hover=ready and node.collidepoint(mouse),
                                 selected=rank <= current)
                self.word(f"LV {rank}", center, 14, tint if rank <= current or ready else MUTED, True, "center")
                if ready:
                    self.game.buttons.append((node, "outbreak/buy/"+key, True))
                previous = node.midbottom
            label = self.t(f"升級 {current}/5 · 1 點", f"Upgrade {current}/5 · 1 point")
            self.button((x-125,545,250,43), label, "buy/"+key, mouse, accent=unlocked, enabled=unlocked)
        self.button((119,606,184,37), self.t("返回", "Back"), "close", mouse)

    def draw_bag(self, mouse):
        r = self.run
        self.window(self.t("出擊背包","Run loadout"), self.t(f"改裝零件 {r.scrap}",f"Upgrade parts: {r.scrap}"),
                    (136,101,1008,525))
        tabs = (("weapons",self.t("武器","Weapons")),("skills",self.t("技能","Skills")),
                ("tools",self.t("道具","Tools")),("gear",self.t("裝備","Equipment")))
        for i, (key,title) in enumerate(tabs):
            self.button((168+238*i,212,220,41),title,"tab/"+key,mouse,accent=self.bag_tab==key)
        entries, catalog = {
            "weapons":(r.weapons,WEAPONS), "skills":(r.skills,SKILLS),
            "tools":(r.tools,TOOLS), "gear":(SLOTS,EQUIPMENT),
        }[self.bag_tab]
        if self.bag_tab == "skills":
            catalog = {key: self.skill_record(key) for key in catalog}
        keys = [key for key in catalog if key in entries]
        for i,key in enumerate(keys):
            x,y = 170+218*(i%2), 276+51*(i//2)
            self.button((x,y,204,44),self.name(catalog[key]),"inspect/"+key,mouse,accent=self.inspect==key)
        if self.inspect in keys:
            entry = catalog[self.inspect]
            x = 627
            self.word(self.name(entry),(x,276),22,INK,True)
            if self.bag_tab == "gear":
                slot = self.inspect
                if slot in r.owned_gear:
                    quality = r.owned_gear[slot]
                    self.paragraph(self.name(QUALITY[quality])+" · "+self.detail(entry)+f" +{entry[-1][quality]}%",
                                   (x,321),464,18,QUALITY[quality][-1])
                    self.button((x,403,206,48),self.t("裝備","Equip"),"equip/"+slot,mouse,accent=True)
                else:
                    self.word(self.t("目前沒有這個欄位的裝備","Nothing equipped in this slot"),(x,322),17,MUTED)
            else:
                name = self.inspect
                ranks = {"weapons":r.weapon_level,"skills":r.skills,"tools":r.tools}
                rank = ranks[self.bag_tab].get(name,1)
                self.word(f"Lv.{rank}/3",(x+427,291),16,GOLD,True,"midright")
                self.paragraph(self.detail(entry),(x,321),456,17,MUTED)
                if self.bag_tab == "weapons":
                    self.button((x,402,203,43),self.t("換上武器","Equip weapon"),"equip/"+name,mouse,accent=True)
                else:
                    keys = ("1","2","3") if self.bag_tab=="skills" else ("Q","F")
                    assigned = r.skill_order if self.bag_tab=="skills" else r.tool_order
                    for i,slot in enumerate(keys):
                        self.button((x+i*139,402,124,43),self.t(f"放到 {slot}",f"Slot {slot}"),
                                    f"assign/{i}",mouse,accent=i<len(assigned) and assigned[i]==name,
                                    enabled=i<=len(assigned))
                if self.bag_tab in ("weapons","tools"):
                    cost = 3 if self.bag_tab=="weapons" else max(2,4-r.tree.get("gear",0)//2)
                    self.button((x,468,274,44),self.t(f"改裝 · {cost} 零件",f"Modify · {cost} parts"),
                                "spend",mouse,enabled=rank<3 and r.scrap>=cost)
        self.button((167,566,231,43),self.t("回到戰鬥","Back to battle"),"close",mouse)
        if self.notice_timer:
            self.banner(self.notice, GOLD, 547)

    def draw_pause(self, mouse):
        self.window(self.t("暫停","Paused"), rect=(371,176,538,362))
        self.button((407,273,466,53),self.t("繼續","Resume"),"close",mouse,accent=True)
        self.button((407,340,466,53),self.t("角色技能樹","Skill tree"),"tree",mouse)
        self.button((407,408,466,53),self.t("回到首頁 · 結束本局","End this run and return"),"leave",mouse)

    def draw(self, mouse):
        run = self.run
        if run:
            self.draw_scene()
        else:
            self.game.draw_menu_backdrop(pygame.time.get_ticks())
        if self.page == "tree":
            self.draw_tree(mouse)
        elif self.page == "bag":
            self.draw_bag(mouse)
        elif self.page == "pause":
            self.draw_pause(mouse)
        elif run is None:
            return
        elif run.status == "intro":
            self.draw_intro(mouse)
        elif run.status == "battle":
            self.draw_hud(mouse)
        elif run.status in ("upgrade", "route"):
            self.draw_choices(mouse)
        elif run.status in ("decision", "boss_choice"):
            self.draw_story_choice(mouse)
        elif run.status == "result":
            self.draw_result(mouse)
