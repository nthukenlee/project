"""Exercise actual story interaction, three-skill rule, save replay and combat inputs."""
import os
os.environ.setdefault("SDL_VIDEODRIVER","dummy")
os.environ.setdefault("SDL_AUDIODRIVER","dummy")
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import pygame as pg
from pygame import Vector2 as V
from nthu_adventure.survival_game import Game
from nthu_adventure.survival import Actor
from nthu_adventure.ink_hud import weather_line
from nthu_adventure.vfx_and_ui import ALL

class Watch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.addClassCleanup(pg.quit)
        cls.g=Game(Path(tmp.name))
    def start(self,seed=7):
        g=self.g
        g.begin(seed)
        g.finish_intro()
        s=g.run_state
        s.start_outbreak()
        g.combat.start('opening')
        self.assertFalse(g.field.run.skills)
        return g,s,g.field.run
    def stop_at_goal(self,s):
        g=self.g
        k=s.goal_area
        s.area=k if k in g.rooms else "campus"
        s.position=g.rooms[k].story_point if k in g.rooms else g.slots.outdoor_clues[k]
        g.field.run.sync(g)
        g.key(pg.K_f)
        if g.scene=="card":g.key(pg.K_1)
    def reload(self):
        g=self.g
        g.store.save(g.run_state)
        g.resume_run=g.store.load()
        g.resume()
        return g.run_state,g.combat.run or g.field.run

    def test_first_reward_and_boss(self):
        results=[]
        for seed in (5,7):
            g,s,r=self.start(seed)
            r.xp=r.xp_target+1
            r.advance_level()
            self.assertFalse(r.choices)
            self.stop_at_goal(s)
            self.assertEqual(len(set(a[0] for a in r.choices)),3)
            old=r.choices
            s,r=self.reload()
            self.assertEqual(r.choices,old)
            self.assertFalse(r.skills)
            g.key(pg.K_1)
            self.assertEqual(len(r.skills),1)
            self.assertTrue(any(k.startswith("wave_trial_") and a.area==s.area for k,a in s.actors.items()))
            first=s.area
            self.stop_at_goal(s)
            self.assertEqual(g.scene,"combat")
            plan=s.boss_plan.copy()
            b=g.combat.run
            b.spawn_boss()
            e=b.enemies[-1]
            b.prepare_boss(e)
            results.append((first,s.area,plan["event"],plan["boss"],plan["name"][0],e.attack))
            s,b=self.reload()
            self.assertEqual(s.boss_plan,plan)
            self.assertEqual(b.enemies[-1].attack,e.attack)
            for _ in range(250):
                if b.status=="upgrade":b.choose(0)
                for enemy in b.enemies:b.hurt_enemy(enemy,2000,V(),(255,250,230))
                b.step(.4,(0,0),b.position)
                if b.status=="cleared":break
            self.assertEqual(b.status,"cleared")
            g.combat.finish()
            self.assertIn("echo_log",s.observations)
            self.assertEqual(s.area,plan["start_area"])
            self.assertEqual(g.scene,"play")
        self.assertTrue(all(a!=b for a,b in zip(*results)),results)
        print("Routes",results)

    def test_capacity_and_legacy(self):
        g,s,r=self.start()
        for _ in range(3):
            r.make_offer()
            r.choose(0)
        self.assertEqual(len(r.skills),3)
        owned=set(r.skills)
        for _ in range(29):
            r.make_offer()
            self.assertTrue(all(k in owned and kind!="learn" for k,kind,_ in r.choices))
            r.choose(1)
        s,r=self.reload()
        self.assertEqual(owned,set(r.skills))
        r.skills.update(dict.fromkeys(ALL,2))
        r.skill_order=["frost","arc","rush"]
        r.choices=[["slam","learn",1],["wall","rank",1],["brace","haste",1]]
        s,r=self.reload()
        self.assertEqual(len(s.event_progress["archive_ranks"]),16)
        self.assertEqual(r.skill_order,["frost","arc","rush"])
        self.assertEqual(len(r.skills),3)
        self.assertTrue(all(c[0] in r.skills for c in r.choices))

    def test_tools_hotkeys_and_frames(self):
        g,s,r=self.start()
        s.actors.clear()
        r.sync(g)
        g.key(pg.K_z)
        g.key(pg.K_x)
        self.assertEqual(r.charges,{"chalk":3,"bandage":3})
        for k in ("arc","frost","counter"):r.learn("skill",k)
        s.weather_kind="rain"
        s.weather_until=90
        self.assertIn("-30%",weather_line(g,s,r))
        self.assertIn("+2",weather_line(g,s,r))
        s.actors.update({str(i):Actor("hunter",tuple(V(s.position)+(x,0)),status="hostile") for i,x in enumerate((42,83))})
        r.sync(g)
        a,b=s.actors.values()
        world=r.position+(50,0)
        mouse=world-g.world.camera_for(*s.position).topleft
        from unittest.mock import patch
        with patch.object(g,'mouse',return_value=mouse):
            g.key(pg.K_x)
            self.assertGreater(a.marked,0)
            self.assertGreater(b.slow,0)
            r.hp=60
            r.infection=26
            r.tool_wait=0
            g.key(pg.K_z)
            self.assertEqual((r.hp,r.infection),(90,11))
            g.key(pg.K_q)
            self.assertLess(a.hp,b.hp)
            self.assertEqual(b.hp,b.max_hp)
            for _ in range(8):g.field.tick(.016)
            self.assertLess(b.hp,b.max_hp)
            g.key(pg.K_e)
            g.key(pg.K_c)
            self.assertEqual(set(r.skill_wait),set(r.skill_order))
            self.assertEqual(g.scene,"play")
        g.key(pg.K_j)
        self.assertEqual(g.scene,"journal")

    def test_hit_frame(self):
        g,s,r=self.start()
        s.actors={"a":Actor("hunter",tuple(V(s.position)+(40,0)),status="hostile")}
        r.sync(g)
        e=r.enemies[0]
        point=r.position+(50,0)
        self.assertTrue(r.start_attack(point,False))
        r.step(.04,(0,0),point)
        self.assertEqual(e.hp,e.max_hp)
        r.step(.06,(0,0),point)
        self.assertLess(e.hp,e.max_hp)
        self.assertIn('outbreak_hit',r.sfx)

