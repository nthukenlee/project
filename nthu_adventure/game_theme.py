"""Shared atmospheric lighting, field maps, archive panels and finishing passes."""
from functools import lru_cache
import math
from random import Random

from . import graphics as pygame
from pygame import Vector2


FILE_FILL = (18, 22, 24, 225)
FILE_EDGE = (90, 78, 68)
FILE_INSET = (113, 103, 88, 76)
FILE_HOVER = (170, 123, 74)
FILE_PICKED = (130, 101, 72)
PAPER_LIGHT = (214, 199, 169)
PAPER_DARK = (63, 66, 62)
INK_ROUTE = (146, 66, 53)
NODE_EDGE = (103, 87, 68)
NODE_GOLD = (228, 188, 126)

DAY_AMBIENT = {
    "clear": (255, 248, 230),
    "cloud": (219, 207, 189),
    "rain": (184, 198, 204),
    "storm": (170, 184, 190),
    "fog": (196, 201, 194),
    "snow": (219, 228, 235),
}
NIGHT_AMBIENT = {
    "clear": (177, 188, 200),
    "cloud": (173, 177, 182),
    "rain": (155, 175, 170),
    "storm": (146, 163, 170),
    "fog": (163, 177, 174),
    "snow": (177, 193, 210),
}


def mix_color(a, b, amount):
    return tuple(round(left + (right-left)*amount) for left,right in zip(a, b, strict=True))


def ambient_color(weather, night=False, *, blackout=False, indoors=False, powered=False, dusk=False):
    """Use the live weather palette, with different light for covered spaces."""
    palette = NIGHT_AMBIENT if night or blackout else DAY_AMBIENT
    weather_color = palette.get(weather, palette["cloud"])
    if dusk and not (night or blackout):
        weather_color = mix_color(weather_color, (220, 189, 160), .25)
    if indoors:
        room = (145, 155, 171) if blackout and not powered else (238, 228, 211)
        return mix_color(room, weather_color, .28 if blackout and not powered else .19)
    return weather_color


def _oval(size, color, strength):
    mask = pygame.Surface((48, 24), pygame.SRCALPHA)
    for y in range(24):
        dy = ((y-11.5)/11.5)**2
        for x in range(48):
            dx = ((x-23.5)/23.5)**2
            opacity = round(strength*max(0., 1-dx-dy)**1.75)
            mask.set_at((x,y), (*color, opacity))
    return pygame.transform.smoothscale(mask, size)


@lru_cache(maxsize=64)
def _contact_shadow(size, strength):
    return _oval(size, (8, 10, 12), strength)


def contact_shadow(target, point, size=(44, 16), *, strength=112):
    """Paint the soft ground contact beneath a sprite's feet."""
    sprite = _contact_shadow(tuple(size), strength)
    target.blit(sprite, sprite.get_rect(center=(round(point[0]), round(point[1]+2))))


@lru_cache(maxsize=12)
def _vignette(size):
    sample = pygame.Surface((128, 72), pygame.SRCALPHA)
    for y in range(72):
        y2 = ((y-35.5)/35.5)**2
        for x in range(128):
            distance = math.sqrt(((x-63.5)/63.5)**2+y2)
            weight = max(0., min(1., (distance-.43)/.98))
            sample.set_at((x,y), (8, 11, 15, round(73*weight**2.05)))
    return pygame.transform.smoothscale(sample, size)


@lru_cache(maxsize=3)
def _grain(phase):
    rng = Random(8985+phase)
    tile = pygame.Surface((128, 128), pygame.SRCALPHA)
    for y in range(128):
        for x in range(128):
            shade = rng.choice((3, 13, 216, 232))
            tile.set_at((x,y), (shade, shade, shade, rng.randrange(1,8)))
    return tile


@lru_cache(maxsize=9)
def _grain_layer(size, phase):
    tile = _grain(phase)
    layer = pygame.Surface(size, pygame.SRCALPHA)
    for y in range(0, size[1], tile.get_height()):
        for x in range(0, size[0], tile.get_width()):
            layer.blit(tile, (x,y))
    return layer


def _chamfer(rect, corner=8):
    l,t,r,b = rect.left,rect.top,rect.right-1,rect.bottom-1
    corner = min(corner, rect.width//4, rect.height//4)
    return ((l+corner,t),(r-corner,t),(r,t+corner),(r,b-corner),
            (r-corner,b),(l+corner,b),(l,b-corner),(l,t+corner))


@lru_cache(maxsize=128)
def _file_plate(size, hover, selected):
    panel = pygame.Surface(size, pygame.SRCALPHA)
    frame = panel.get_rect()
    fill = (96, 46, 33, 247) if hover else (15, 27, 29, 248)
    edge = (231,189,118) if hover or selected else (121,113,90)
    pygame.draw.polygon(panel, fill, _chamfer(frame))
    pygame.draw.lines(panel, edge, True, _chamfer(frame), 1)
    pygame.draw.lines(panel, FILE_INSET, True, _chamfer(frame.inflate(-2,-2), 7), 1)
    if size[0] > 56 and size[1] > 28:
        for px,py in ((10,8),(size[0]-11,size[1]-9)):
            pygame.draw.line(panel, (62,55,49,210), (px-2,py), (px+2,py), 1)
            pygame.draw.line(panel, (105,91,71,155), (px-1,py+1), (px+1,py+1), 1)
    return panel


@lru_cache(maxsize=16)
def _paper_wear(size):
    rng = Random(364 + size[0]*7 + size[1])
    width, height = size
    stains = pygame.Surface((117, 79), pygame.SRCALPHA)
    for y in range(stains.get_height()):
        for x in range(stains.get_width()):
            cloudy = .5+.5*math.sin(x*.09+math.cos(y*.18)*1.4)*math.cos(y*.16)
            edge = max(abs(x-58)/58, abs(y-39)/39)
            stains.set_at((x,y), (83, 61, 42, round(5+24*cloudy+16*edge**7)+rng.randrange(4)))
    finish = pygame.transform.smoothscale(stains, size)
    for _ in range((width*height)//120):
        x,y = rng.randrange(width),rng.randrange(height)
        c = (106, 79, 54) if rng.random() < .7 else (246,225,174)
        pygame.draw.line(finish, (*c, rng.randrange(8,32)), (x,y), (x+rng.randrange(1,4),y), 1)
    for _ in range(max(4,width//55)):
        x,y = rng.randrange(width),rng.randrange(height)
        pygame.draw.line(finish, (226,205,157,23), (x,y), (x+rng.randrange(8,42),y+rng.randrange(-2,3)))
    return finish


@lru_cache(maxsize=12)
def _pin_glow(size):
    return _oval((size+29,size+29), (227, 164, 88), 91)


class GameTheme:
    def __init__(self, size):
        self.size = tuple(size)
        self.vignette = _vignette(self.size)
        self.grain_frames = tuple(_grain_layer(self.size, phase) for phase in range(3))

    def world_light(self, target, weather_art, weather, night, tick, *,
                    blackout=False, indoors=False, powered=False, dusk=False, focus=None, cinematic=False):
        color = ambient_color(weather, night, blackout=blackout, indoors=indoors, powered=powered, dusk=dusk)
        target.fill(color, special_flags=pygame.BLEND_RGB_MULT)
        if not indoors:
            weather_art.draw(target, weather, night or blackout, tick, focus=focus, cinematic=cinematic)

    def post_process(self, target, tick):
        target.blit(self.vignette, (0,0))
        target.blit(self.grain_frames[(tick//137) % len(self.grain_frames)], (0,0))

    @staticmethod
    def file_panel(target, rect, *, hover=False, selected=False):
        rect = pygame.Rect(rect)
        target.blit(_file_plate(rect.size, bool(hover), bool(selected)), rect)
        return rect

    @staticmethod
    def paper(target, rect, artwork=None, *, dark=False):
        rect = pygame.Rect(rect)
        pygame.draw.rect(target, PAPER_DARK if dark else PAPER_LIGHT, rect)
        if artwork is not None:
            target.blit(artwork, artwork.get_rect(center=rect.center))
        target.blit(_paper_wear(rect.size), rect)
        pygame.draw.rect(target, (113, 101, 80), rect, 1)

    @staticmethod
    def route_stroke(target, start, end, color=INK_ROUTE, *, width=2):
        start, end = Vector2(start), Vector2(end)
        delta = end-start
        length = delta.length()
        if not length:
            return
        direction = delta/length
        normal = direction.rotate(90)
        for index, offset in enumerate(range(0, math.ceil(length), 13 if width > 1 else 10)):
            mark = min(length, offset+8)
            shift = math.sin(index*1.7+start.x*.13)*.82
            a = start+direction*offset+normal*shift
            b = start+direction*mark+normal*(shift*.55)
            pygame.draw.line(target, color, a, b, width)
            if width > 1 and index % 3 == 0:
                pygame.draw.aaline(target, mix_color(color, (199,146,105), .38), a+normal, b+normal)

    @staticmethod
    def map_pin(target, center, *, size=20, selected=False, tint=NODE_GOLD):
        center = round(center[0]),round(center[1])
        if selected:
            glow = _pin_glow(size)
            target.blit(glow, glow.get_rect(center=center))
        rect = pygame.Rect(0,0,size,size)
        rect.center = center
        pygame.draw.polygon(target, (32, 34, 31), _chamfer(rect, size//4))
        pygame.draw.lines(target, FILE_HOVER if selected else NODE_EDGE, True, _chamfer(rect, size//4))
        if size >= 14:
            pygame.draw.line(target, (136,119,93), (rect.left+4,rect.top+1),(rect.right-5,rect.top+1), 1)
        elif size >= 6:
            pygame.draw.line(target, tint, (center[0]-1,center[1]), (center[0]+1,center[1]), 1)
        return rect
