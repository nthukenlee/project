"""Regression coverage for the shared combat loop and per-save sandbox."""
import os
os.environ.setdefault("SDL_VIDEODRIVER","dummy")
os.environ.setdefault("SDL_AUDIODRIVER","dummy")
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import pygame as pg
from pygame import Vector2 as V
from nthu_adventure.survival_game import Game
from nthu_adventure.survival import Actor, Run, INDOOR_WEATHER
from nthu_adventure.sandbox import validated
from nthu_adventure.campus_roguelike import MODES
from nthu_adventure.vfx_and_ui import ALL, cooldown
from nthu_adventure.field_notes import skill_records

class SandboxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder=TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.addClassCleanup(pg.quit)
        cls.g=Game(Path(folder.name))

    def start(self,mode="sandbox",demo=False,**options):
        g=self.g
        g.mode=mode
        g.sandbox.cfg=validated(options)
        g.profile.demo_mode=demo
        g.profile.creator=False
        g.begin(735)
        g.finish_intro()
        s=g.run_state
        s.start_outbreak()
        g.combat.start("opening")
        return s,g.field.run

    def test_editor(self):
        g=self.g
        g.setup_run()
        g.key(pg.K_4)
        self.assertEqual(g.scene,"sandbox")
        e=g.sandbox
        e.cfg=validated()
        e.tab=0
        e.action("edit/hp")
        g.append_name("172")
        g.key(pg.K_RETURN)
        self.assertEqual(e.cfg["hp"],172)
        e.action("edit/name")
        g.append_name("夜行")
        e.action("save")
        e.action("reset")
        self.assertEqual(e.cfg["hp"],100)
        e.action("load")
        self.assertEqual((e.cfg["hp"],e.title),(172,"夜行"))
        for i in range(5):
            e.action("tab/"+str(i))
            g.draw((100,200))
            self.assertTrue(all(pg.Rect(0,0,1280,720).contains(rect) for rect,_,_ in g.buttons))
        e.action("back")
        self.assertEqual(g.scene,"setup")

    def test_weather_snapshot(self):
        s,r=self.start(sky="cycle",cycle=["snow","fog"],rate=200,effects=0,light="day")
        self.assertIn(s.weather,("snow","fog"))
        self.assertFalse(s.night)
        self.assertEqual(s.climate,INDOOR_WEATHER)
        forecast=s.next_weather()
        self.g.store.save(s)
        self.g.sandbox.cfg["cycle"].clear()
        loaded=self.g.store.load()
        loaded.elapsed=loaded.weather_until
        loaded.advance_weather()
        self.assertEqual(loaded.weather,forecast)
        self.assertNotEqual(loaded.weather,s.weather)
        s,r=self.start(sky="fixed",fixed="clear",light="night")
        s.storm_until=10000
        self.assertTrue(s.night)
        self.assertEqual(s.weather,"clear")

    def test_stores_and_spawns(self):
        s,r=self.start(density=25,food=50,initial_food=2,initial_bandage=1,hunger=0,thirst=200)
        count=lambda state:sum(a.infected for a in state.actors.values())
        self.assertEqual((s.pack["food"],s.pack["bandage"]),(2,1))
        s.drain_needs(10)
        self.assertEqual(s.hunger,100)
        self.assertAlmostEqual(s.thirst,95.5)
        high,r=self.start(density=300,hp=175,food=150)
        self.assertGreater(count(high),count(s))
        self.assertGreater(sum(c.item=="food" for c in high.caches),sum(c.item=="food" for c in s.caches))
        hunter=next(a for a in high.actors.values() if a.kind=="hunter" and not a.elite)
        self.assertEqual(hunter.max_hp,76*1.75)
        self.g.store.save(high)
        self.g.resume_run=self.g.store.load()
        self.g.resume()
        self.assertEqual(hunter.max_hp,next(a.max_hp for a in self.g.run_state.actors.values() if a.kind=="hunter" and not a.elite))
        regular,r=self.start("normal",hp=250)
        self.assertFalse(regular.sandbox)
        self.assertFalse(r.skills)

    def test_starting_skills_and_cooldowns(self):
        g=self.g
        before=set(g.unlocks.available)
        s,r=self.start(trial=True,start="custom",skills=dict(fire=2,arc=1,plasma=3,rush=2),cooldown=25,xp=50)
        self.assertEqual(r.skill_order,["fire","arc","plasma"])
        self.assertEqual(set(r.pool),set(ALL))
        g.key(pg.K_q)
        self.assertAlmostEqual(r.skill_wait["fire"],cooldown(r,"fire"))
        self.assertLess(r.skill_wait["fire"],2)
        g.key(pg.K_q)
        self.assertEqual(r.cues["fire"][0],"wait")
        r.skill_wait["fire"]=.01
        r.step(.02,V(),r.position+V(1,0))
        self.assertEqual(r.cues["fire"][0],"ready")
        r.new_enemy("hunter",r.position+V(42,0))
        r.hurt_enemy(r.enemies[-1],999,V(1,0),(255,200,80))
        self.assertEqual(r.xp,.5)
        r.make_offer()
        self.assertTrue(all(k in r.skills and kind!="learn" for k,kind,_ in r.choices))
        g.store.save(s)
        g.resume_run=g.store.load()
        g.resume()
        self.assertEqual(g.field.run.choices,r.choices)
        self.assertEqual(set(g.unlocks.available),before)
        self.assertNotIn("fire",skill_records(g))

    def test_sandbox_story_first_choice_and_damage(self):
        s,r=self.start(damage=0)
        s.patient_zero=False
        r.hurt_player(10,8)
        self.assertEqual((r.hp,r.infection),(100,8))
        self.g.field.handoff(s.goal_area)
        self.assertEqual(len({k for k,_,_ in r.choices}),3)
        self.assertTrue(all(k in s.unlocked for k,_,_ in r.choices))
        s,r=self.start(infection=False,damage=125)
        s.patient_zero=False
        r.hurt_player(10,8)
        self.assertEqual((r.hp,r.infection),(87.5,0))

    def test_boss_snapshot(self):
        g=self.g
        s,r=self.start(boss_hp=200,boss_damage=50,damage=200,tell=150,recovery=50)
        g.combat.start("echo_log")
        b=g.combat.run
        b.spawn_boss()
        e=b.enemies[-1]
        self.assertEqual(e.max_hp,2*dict(porter=340,mimic=265,spore=355,zhe=435)[e.boss])
        b.prepare_boss(e)
        self.assertGreaterEqual(e.windup,.98)
        b.hurt_player(20,0,boss=True,source=e.position)
        self.assertEqual(b.hp,90)
        g.store.save(s)
        g.resume_run=g.store.load()
        g.resume()
        self.assertEqual(g.combat.run.enemies[-1].windup,e.windup)
        self.assertEqual(g.combat.run.rules.recovery,.5)

    def test_contact_and_early_press_all_modes(self):
        for mode in (*MODES,"sandbox"):
            for demo in (False,True):
                with self.subTest(mode=mode,demo=demo):
                    s,r=self.start(mode,demo=demo)
                    s.actors={"target":Actor("hunter",tuple(r.position+(38,0)),status="hostile")}
                    r.sync(self.g)
                    e=r.enemies[0]
                    r.directed_action("right",V(1,0),heavy=True)
                    r.step(.04,V(),r.position+V(1,0))
                    self.assertEqual(e.hp,e.max_hp)
                    self.assertFalse(r.dodge(V(1,0)))
                    self.assertEqual(r.cues["dodge"][0],"busy")
                    for _ in range(6):r.step(.04,V(),r.position+V(1,0))
                    self.assertLess(e.hp,e.max_hp)
                    self.assertIn("impact_heavy",r.sfx)
                    self.assertIsNotNone(r.impact)
                    r.attack_wait=.06
                    r.directed_action("up",V(0,-1))
                    for _ in range(4):r.step(.02,V(),r.position+V(1,0))
                    self.assertEqual(r.swing["d"],[0,-1])
                    self.assertIsNone(r.queued)
