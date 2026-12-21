"""Playback of the JavaScript-authored effects in assets/boss_fx."""

from collections import OrderedDict

from . import graphics as pygame
from pygame import Vector2

from .constants import ROOT
from .vfx_and_ui import ALL as SKILLS

SIZE = 256
COLUMNS = 6
FRAMES = 24
STILLS = ("disk", "lane")
ANIMATIONS = ("deflect","chalk","mend","embers","skill_spores","player", "voice", "rack", "door", "dodge", "hit", *("skill_"+key for key in SKILLS))
DIRECTORY = ROOT / "assets" / "boss_fx"


class CombatAnimation:
    def __init__(self):
        self.textures = {}
        self.cues = {}
        self.transformed = OrderedDict()

    def load(self):
        if not self.cues:
            for name in STILLS:
                self.cues[name] = pygame.image.load(DIRECTORY / f"{name}.png").convert(32,pygame.SRCALPHA)

    def frames(self, name):
        if name not in self.textures:
            if name not in ANIMATIONS:
                raise ValueError(f"Unknown animation: {name}")
            sheet = pygame.image.load(DIRECTORY / f"{name}.png").convert(32,pygame.SRCALPHA)
            self.textures[name] = tuple(sheet.subsurface((i % COLUMNS * SIZE, i // COLUMNS * SIZE, SIZE, SIZE))
                                        for i in range(FRAMES))
        return self.textures[name]

    def frame(self, canvas, name, point, size, phase, direction=None):
        index = max(0, min(FRAMES - 1, round(phase * (FRAMES - 1))))
        angle = round(direction.as_polar()[1] / 5) * -5 if direction is not None else 0
        width = max(8, round(size / 4) * 4)
        if hasattr(canvas,"sprite"):
            return canvas.sprite(self.frames(name)[index],point,(width,width),-angle)
        key = name, index, angle, width
        if key not in self.transformed:
            image = pygame.transform.rotozoom(self.frames(name)[index], angle, width / SIZE)
            self.transformed[key] = image
            if len(self.transformed) > 128:
                self.transformed.popitem(last=False)
        self.transformed.move_to_end(key)
        image = self.transformed[key]
        canvas.blit(image, image.get_rect(center=point))

    def cue(self, canvas, name, start, size, color, direction=None):
        if hasattr(canvas,"sprite"):
            center=Vector2(start)
            if direction is not None: center+=direction*size[0]/2
            return canvas.sprite(self.cues[name],center,size,direction.as_polar()[1] if direction else 0,(*color,180))
        texture = pygame.transform.smoothscale(self.cues[name], size)
        texture.fill((*color, 180), special_flags=pygame.BLEND_RGBA_MULT)
        center = Vector2(start)
        if direction is not None:
            texture = pygame.transform.rotate(texture, -direction.as_polar()[1])
            center += direction * size[0] / 2
        canvas.blit(texture, texture.get_rect(center=center))

