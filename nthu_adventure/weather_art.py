"""Outdoor lighting, mist and precipitation for the campus renderer."""

import math
from random import Random

from . import graphics as pygame


RAIN_STRENGTH = {"rain": 1, "storm": 2}


def soft_oval(size, color, opacity):
    sample = pygame.Surface((64, 32), pygame.SRCALPHA)
    for y in range(sample.get_height()):
        vertical = (y / (sample.get_height() - 1) * 2 - 1) ** 2
        for x in range(sample.get_width()):
            horizontal = (x / (sample.get_width() - 1) * 2 - 1) ** 2
            alpha = round(opacity * max(0, 1 - horizontal - vertical) ** 2)
            sample.set_at((x, y), (*color, alpha))
    return pygame.transform.smoothscale(sample, size)


class WeatherArt:
    def __init__(self, overlay):
        self.overlay = overlay
        rng = Random(714)
        self.drops = [(rng.random(), rng.random(), i % 3, rng.uniform(.78, 1.22)) for i in range(278)]
        self.flakes = [(rng.random(), rng.random(), i % 3, rng.uniform(.1, .24)) for i in range(218)]
        self.sunlight = soft_oval((1830, 1120), (255, 228, 164), 48)
        self.clouds = soft_oval((780, 340), (28, 44, 55), 53)
        self.mist = soft_oval((840, 180), (187, 209, 202), 48)
        self.visibility = soft_oval((960, 650), (0, 0, 0), 75)
        self.lightning = soft_oval((1620, 1040), (196, 218, 247), 54)

    def draw(self, target, weather, night, tick, *, focus=None, cinematic=False):
        """Paint airborne precipitation and atmospheric highlights over the world."""
        if weather == "clear" and not night:
            target.blit(self.sunlight, self.sunlight.get_rect(center=(246, 35)))
        elif weather == "cloud":
            for i in range(4):
                x = (i * 571 + tick // 41) % (target.get_width() + 780) - 390
                y = 65 + i * 179
                target.blit(self.clouds, self.clouds.get_rect(center=(x, y)))
        elif weather in RAIN_STRENGTH:
            heavy = weather == "storm" or cinematic
            if heavy and not cinematic:
                self.draw_lightning(target, tick)
            self.draw_rain(target, tick, heavy=heavy)
        elif weather == "fog":
            self.draw_fog(target, tick, focus if focus is not None else target.get_rect().center, night)
        elif weather == "snow":
            self.draw_snow(target, tick)

    def draw_lightning(self, target, tick):
        cycle, moment = divmod(tick, 11300)
        start = 2100 + (cycle * 1747) % 4900
        pulse = 1 - abs(moment - start - 100) / 100
        if pulse > 0:
            self.lightning.set_alpha(round(255 * pulse))
            x = 100 + (cycle * 307) % (target.get_width() - 200)
            target.blit(self.lightning, self.lightning.get_rect(center=(x, 70)))

    def draw_rain(self, target, tick, *, heavy=False):
        rain_target=target if hasattr(target,"fx") else self.overlay
        if rain_target is not target:rain_target.fill((0, 0, 0, 0))
        width, height = target.get_size()
        wind = .39 if heavy else .12
        for start_x, start_y, layer, variation in self.drops[:278 if heavy else 109]:
            speed = (.66 + layer * .27 if heavy else .36 + layer * .16) * variation
            x = (start_x * (width + 88) - tick * speed * wind) % (width + 88) - 18
            y = (start_y * (height + 66) + tick * speed) % (height + 66) - 40
            length = ((20 if heavy else 10) + layer * (12 if heavy else 7)) * variation
            color = (198, 224, 239, 83 + layer * 30) if heavy else (195, 223, 228, 64 + layer * 27)
            pygame.draw.aaline(rain_target, color, (x, y), (x - length * wind, y + length))
            if heavy and layer == 2:
                pygame.draw.aaline(rain_target, (198, 224, 239, 61),
                                   (x + 1, y), (x + 1 - length * wind, y + length))
        if rain_target is not target:target.blit(self.overlay, (0, 0))

    def draw_fog(self, target, tick, focus, night):
        self.overlay.fill((133, 158, 160, 66) if night else (157, 178, 174, 88))
        for i in range(7):
            x = (i * 563 + tick // (20 + i % 3 * 7)) % (target.get_width() + 840) - 420
            y = i * 111 + round(math.sin(tick / 3800 + i) * 26)
            self.overlay.blit(self.mist, self.mist.get_rect(center=(x, y)))
        self.overlay.blit(self.visibility, self.visibility.get_rect(center=focus),
                          special_flags=pygame.BLEND_RGBA_SUB)
        target.blit(self.overlay, (0, 0))

    def draw_snow(self, target, tick):
        self.overlay.fill((0, 0, 0, 0))
        width, height = target.get_size()
        for start_x, start_y, layer, speed in self.flakes:
            sway = math.sin(tick / 900 + start_y * math.tau) * (7 + layer * 3)
            x = (start_x * width + sway - tick * .037 * (layer + 1)) % width
            y = (start_y * height + tick * speed * (.36 + layer * .27)) % height
            pygame.draw.circle(self.overlay, (225, 239, 248, 84 + layer * 61),
                               (round(x), round(y)), layer + 1)
        target.blit(self.overlay, (0, 0))


def draw_rain_impacts(target, camera, water, tick, strength):
    """Ground contact belongs behind buildings, trees and characters."""
    cell = 53
    gpu=hasattr(target,"fx")
    if gpu:
        target.flush()
        target.program["ink"].value=8
    lifetime=round(1700/max(.1,strength**.88))
    for row in range(camera.top // cell, camera.bottom // cell + 1):
        for col in range(camera.left // cell, camera.right // cell + 1):
            seed = col * 173 + row * 323 + col * row * 19
            period, age = divmod(tick + seed * 13, lifetime)
            if age >= 240:
                continue
            x = col * cell + (seed + period * 29) % cell
            y = row * cell + (seed * 7 + period * 37) % cell
            if not camera.collidepoint(x, y):
                continue
            point = x - camera.x, y - camera.y
            wet = water.get_at((x, y))
            radius = 2 + age // (27 if wet else 42)
            alpha=(1-age/240)*(.68 if wet else .52)
            if gpu:
                target.quad(target.white,point[0]-radius,point[1]-3,radius*2+1,6,c=(183,216,222,round(255*alpha)))
            else:
                glint=target.get_at(point).lerp((183,216,222),alpha)
                pygame.draw.ellipse(target,glint,(point[0]-radius,point[1]-2,radius*2+1,4),1)
    if gpu:
        target.flush()
        target.program["ink"].value=0
