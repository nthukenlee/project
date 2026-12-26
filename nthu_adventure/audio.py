"""Original score loops and synthetic, non-verbal effects."""
from array import array
import math
from random import Random

import pygame

from .constants import ROOT

SCORE_RMS = 0.11
SCORE_PEAK = 0.78
PCM_SCALE = 32768

# Start pitch, end pitch, duration, noise mix, and resonance for each cast.
SKILL_SOUNDS = {
    "counter": (325, 116, .17, .44, 1.9),
    "wall": (158, 280, .24, .73, 2.0),
    "brace": (215, 87, .25, .40, 2.67),
    "relay": (252, 472, .22, .45, 1.79),
    "pulse": (542, 156, .29, .32, 1.50),
    "zigzag": (413, 293, .23, .70, 1.45),
    "slam": (174, 47, .32, .64, 2.70),
    "return": (622, 299, .26, .27, 1.67),
    "latch": (194, 102, .23, .62, 3.2),
    "stalk": (281, 109, .20, .76, 1.96),
    "arc": (1370, 651, .23, .62, 2.14),
    "frost": (921, 488, .30, .46, 2.39),
    "fire": (213, 126, .31, .61, 1.25),
    "gravity": (244, 68, .38, .32, 1.37),
    "plasma": (768, 424, .26, .33, 1.74),
    "rush": (104, 282, .31, .25, 1.84),
}


def skill_sound(profile, frequency, channels, stage, seed):
    start, end, duration, noise_mix, overtone = profile
    impact = stage == "impact"
    if impact:
        start, end = start * .65, end * .48
        duration, noise_mix = min(.155, duration * .63), min(.88, noise_mix + .18)
    elif stage == "release":
        start, end, duration = start * .66, end * .57, .34
    volume = {"cast": 3850, "impact": 4650, "release": 4050}[stage]
    rng = Random(seed)
    phase = 0.
    filtered = 0.
    values = array("h")
    for index in range(round(frequency * duration)):
        t = index / frequency
        progress = t / duration
        phase += math.tau * (start + (end-start)*progress) / frequency
        low = math.sin(phase)
        over = math.sin(phase * overtone + .22 * math.sin(phase * .5))
        raw = rng.uniform(-1, 1)
        filtered = .77 * filtered + .23 * raw
        air = (.65 * (raw-filtered) + .42 * filtered) * (1 - .75*progress)
        envelope = min(1., t * (530 if impact else 260)) * (1-progress)**1.85
        sample = (1-noise_mix)*(.74*low+.26*over) + noise_mix*air
        values.extend([round(volume*sample*envelope)]*channels)
    return pygame.mixer.Sound(buffer=values)


def load_loop(path, *, score):
    sound = pygame.mixer.Sound(path)
    if not score or pygame.mixer.get_init()[1] != -16:
        return sound
    samples = array("h", sound.get_raw())
    if not samples:
        return sound
    peak = max(map(abs, samples))
    if not peak:
        return sound
    rms = math.sqrt(sum(sample * sample for sample in samples) / len(samples))
    # Match the quiet score files before applying the scene crossfade.
    gain = min(SCORE_RMS * PCM_SCALE / rms, SCORE_PEAK * PCM_SCALE / peak)
    return pygame.mixer.Sound(buffer=array("h", (round(sample * gain) for sample in samples)))


class AudioManager:
    def __init__(self):
        self.sounds = {}
        self.last_impact = {}
        self.tracks = {}
        self.channels = {}
        self.levels = {}
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=512)
            frequency, _, channels = pygame.mixer.get_init()
            for key, freq, duration in (
                ("tinnitus",2210,.32),("spark",1190,.074),("select", 440, .055), ("photo", 780, .10), ("quest", 520, .24),
                ("warning", 315, .12), ("call", 125, .48), ("bat", 95, .11), ("power", 63, .33), ("scare", 77, .32),
            ):
                samples = array("h")
                for i in range(round(frequency * duration)):
                    t = i / frequency
                    envelope = min(1, i / 140) * (1 - t / duration)
                    signal = math.sin(math.tau * (freq + 25 * math.sin(t * 17)) * t)
                    samples.extend([round(signal * envelope * 2600)] * channels)
                self.sounds[key] = pygame.mixer.Sound(buffer=samples)
            rng = Random(42)
            step = []
            for i in range(round(frequency * .085)):
                t = i / frequency
                thud = math.sin(math.tau * 105 * t) * math.exp(-57 * t)
                scrape = rng.uniform(-1, 1) * math.exp(-95 * t)
                step.append((thud * .68 + scrape * .32) * min(1., t * 350))
            for key, level in (("step_crouch", 480), ("step_walk", 1100), ("step_run", 2350)):
                samples = array("h", (round(value * level) for value in step for _ in range(channels)))
                self.sounds[key] = pygame.mixer.Sound(buffer=samples)
            for key, duration, pitch, level in (("outbreak_hit", .14, 112, 4600),
                                               ("outbreak_skill", .27, 465, 2900)):
                samples = array("h")
                for index in range(round(frequency * duration)):
                    t = index / frequency
                    body = math.sin(math.tau * pitch * t * (1-.64*t/duration))
                    crack = rng.uniform(-1, 1)*math.exp(-42*t)
                    envelope = min(1., t*390) * (1-t/duration)**2
                    samples.extend([round((body*.68+crack*.32)*envelope*level)] * channels)
                self.sounds[key] = pygame.mixer.Sound(buffer=samples)
            # Short one-shots. A filtered noise transient, skin/wood resonance and air
            # have different envelopes, so a missed swing has no impact thud.
            for name, length, hz, tone, air, attack, decay in (
                ("swing",.125,206,750,5000,.040,21),("swing_heavy",.185,151,1270,7400,.048,16),
                ("blade",.100,912,710,4100,.014,37),("evade",.215,138,880,5600,.026,14),
                ("impact_heavy",.216,102,8150,9700,.002,24),("down",.22,66,3700,2700,.009,20),
                ("wound",.185,81,6300,7900,.005,21),("boss_strike",.30,76,6500,10000,.003,15),
                ("break_guard",.15,687,2360,8700,.002,31),("ready",.115,1287,1450,570,.005,30),
                ("denied",.082,172,2000,3100,.002,48),("splash",.118,311,530,4300,.013,26),
                ("tile",.102,288,1730,1950,.003,48),("scuff",.124,91,610,2460,.014,27),
            ):
                samples=array("h")
                noise=0.
                for i in range(round(frequency*length)):
                    t=i/frequency
                    noise+= (.17 if attack>.02 else .57)*(rng.uniform(-1,1)-noise)
                    body=math.sin(math.tau*hz*t*(1-.30*t/length))
                    env=min(t/attack,1.)*math.exp(-decay*max(0,t-attack))*(1-t/length)
                    value=env*(body*tone+noise*air)
                    samples.extend([round(value)]*channels)
                self.sounds[name]=pygame.mixer.Sound(buffer=samples)
            # Four audible tells: radio flutter, trolley rattle, a double step, a leaking canister.
            for name,pitch,length,rate in (("mimic",658,.51,12),("porter",126,.57,9),("zhe",81,.34,6),("spore",317,.65,3)):
                samples=array("h")
                lp=0.
                for i in range(round(length*frequency)):
                    t=i/frequency
                    u=t/length
                    lp=.75*lp+.25*rng.uniform(-1,1)
                    envelope=min(1,t*160)*(1-u)**.65
                    tone=math.sin(math.tau*pitch*t*(1-.37*u))
                    beat=math.exp(-5*((t*rate)%1))
                    signal={"mimic":tone*(.32+.29*math.sin(76*t))+.18*lp,
                            "porter":(tone+lp*1.45)*beat+.14*math.sin(2009*t),
                            "zhe":(tone+.9*lp)*beat,
                            "spore":lp*1.45+.18*tone*math.sin(30*t)}[name]
                    samples.extend([int(5700*envelope*signal)]*channels)
                self.sounds["tell_"+name]=pygame.mixer.Sound(buffer=samples)
            for seed, (name, profile) in enumerate(SKILL_SOUNDS.items(), 101):
                for stage in ("cast", "impact"):
                    self.sounds[f"{stage}_{name}"] = skill_sound(profile,frequency,channels,stage,seed)
                if name in ("fire", "gravity"):
                    self.sounds[f"release_{name}"] = skill_sound(profile,frequency,channels,"release",seed)
            for name in ("wake","memo","stop"):
                path=ROOT / "assets" / "ndx5" / (name+".wav")
                if path.exists():
                    self.sounds["ndx_"+name]=pygame.mixer.Sound(str(path))
            names = ("dusk", "night", "pursuit", "arrival", "rain")
            pygame.mixer.set_num_channels(max(18, pygame.mixer.get_num_channels()))
            pygame.mixer.set_reserved(len(names))
            for index, name in enumerate(names):
                path = ROOT / "assets" / "score" / f"{name}.wav"
                try:
                    self.tracks[name] = load_loop(path, score=name != "rain")
                except (OSError, pygame.error):
                    continue
                self.channels[name] = pygame.mixer.Channel(index)
                self.levels[name] = 0.
        except pygame.error:
            pass

    def play(self, key):
        if key not in self.sounds or not pygame.mixer.get_init():
            return
        if key.startswith("impact_") or key in ("ready","denied","down","outbreak_hit","wound","break_guard"):
            now = pygame.time.get_ticks()
            if now-self.last_impact.get(key, -100) < 74:
                return
            self.last_impact[key] = now
        self.sounds[key].play()

    def mix(self, cue, raining, dt):
        """Keep continuous loops running and crossfade their levels."""
        if not self.channels or not pygame.mixer.get_init():
            return
        if cue and cue not in self.channels:
            cue = next((name for name in self.channels if name != "rain"), None)
        blend = min(1., max(0., dt) * 3.5)
        for name, channel in self.channels.items():
            target = .28 if name == "rain" and raining else .62 if name == cue else 0.
            if not channel.get_busy():
                channel.set_volume(0.)
                channel.play(self.tracks[name], loops=-1)
            level = self.levels[name] + (target - self.levels[name]) * blend
            self.levels[name] = level
            channel.set_volume(level)

    def close(self):
        if pygame.mixer.get_init():
            for channel in self.channels.values():
                channel.stop()
