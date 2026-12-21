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
            g.key(pg.K_RETURN)
            g.update(.3)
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


    def test_upgrade_selection_survives_resume_and_fades_once(self):
        g,s,r=self.start(5)
        self.stop_at_goal(s)
        g.key(pg.K_RETURN)
        self.assertFalse(r.skills)
        g.key(pg.K_1)
        g.draw((641,302))
        g.click((641,302),1)
        self.assertEqual(r.choice_index,1)
        wanted=r.choices[1][0]
        self.assertFalse(r.skills)
        s,r=self.reload()
        self.assertEqual(r.choice_index,1)
        g.draw((640,620))
        g.click((640,620),1)
        self.assertEqual(list(r.skills),[wanted])
        self.assertTrue(g.upgrade_fade)
        g.click((640,620),1)
        g.key(pg.K_SPACE)
        self.assertEqual(r.dodge_wait,0)
        g.update(.27)
        self.assertFalse(g.upgrade_fade)
        self.assertEqual(s.event_progress["first_skill"],wanted)

    def test_creator_and_traits_save(self):
        g=self.g
        g.action("customize")
        g.action("confirm")
        before=g.pending_traits
        g.action("roll_traits")
        pair=g.pending_traits
        self.assertNotEqual(before,pair)
        self.assertEqual(len(pair),2)
        g.action("start")
        g.action("settings")
        g.action("creator")
        g.action("settings_back")
        self.assertTrue(g.store.profile().creator)
        g,s,r=self.start(5)
        self.assertEqual(s.traits,pair)
        s.spend_time(10)
        self.assertEqual((s.hunger,s.thirst),(100,100))
        r.safe=0
        r.hurt_player(500,500)
        self.assertEqual((r.hp,r.infection),(100,0))
        self.assertFalse(s.expose_player("bite"))
        s,r=self.reload()
        self.assertTrue(s.creator)
        self.assertEqual(s.traits,pair)
        g.combat.start("echo_log","story_primary")
        b=g.combat.run
        b.safe=0
        b.hurt_player(200,400)
        self.assertEqual((b.hp,b.infection),(100,0))
        g.key(pg.K_ESCAPE)
        g.action("settings")
        g.action("creator")
        g.action("settings_back")
        self.assertEqual(g.scene,"combat")
        b.hurt_player(20,4)
        self.assertLess(b.hp,100)
        self.assertFalse(g.store.profile().creator)

    def test_dodge_lockout_and_cost(self):
        g,s,r=self.start(7)
        g.key(pg.K_SPACE)
        self.assertEqual(s.stamina,72)
        self.assertAlmostEqual(r.dodge_wait,1.65)
        for i in range(6):g.key(pg.K_SPACE)
        self.assertEqual(s.stamina,72)
        s,r=self.reload()
        self.assertFalse(r.dodge(V(1,0)))
        r.dodge_wait=0
        s.stamina=22
        self.assertFalse(r.dodge(V(1,0)))
        s.traits=["light","stiff"]
        self.assertTrue(r.dodge(V(1,0)))
        self.assertEqual((r.dodge_wait,s.stamina),(1.95,0))
        g.combat.start("echo_log","story_primary")
        b=g.combat.run
        s.stamina=100
        self.assertFalse(b.dodge(V(1,0)))
        b.dodge_wait=0
        g.key(pg.K_SPACE)
        self.assertEqual(s.stamina,78)

    def test_pursuit_locks_initial_choice_until_victory(self):
        g,s,r=self.start(5)
        self.stop_at_goal(s)
        g.key(pg.K_1)
        g.key(pg.K_RETURN)
        g.update(.3)
        self.assertEqual(s.goal,"echo_log")
        s.area=s.goal_area
        s.position=g.rooms[s.area].story_point
        r.sync(g)
        g.key(pg.K_f)
        g.key(pg.K_2)
        b=g.combat.run
        b.spawn_boss()
        e=b.enemies[-1]
        e.hp=e.max_hp*.42
        b.xp=b.xp_target
        g.update(.016)
        self.assertEqual(b.status,"upgrade")
        g.key(pg.K_2)
        s,b=self.reload()
        self.assertEqual(b.choice_index,1)
        g.key(pg.K_RETURN)
        g.update(.3)
        g.update(.016)
        self.assertTrue(s.boss_plan["tracking"])
        s,r=self.reload()
        self.assertFalse(g.fixture_is_available("echo_log"))
        self.assertIsNone(g.story_contact(()))
        for _ in range(3):
            g.read_story("echo_log")
            g.action("choice/story_primary")
            self.assertEqual(g.scene,"play")
        self.assertIn("出口",g.route_hint())
        s.area="campus"
        s.position=tuple(s.boss_plan["target"])
        self.assertTrue(g.director.follow())
        b=g.combat.run
        self.assertEqual(b.enemies[-1].phase,2)
        b.status="cleared"
        g.combat.finish()
        self.assertEqual(s.observations.count("echo_log"),1)
        self.assertNotEqual(s.goal,"echo_log")
        self.assertFalse(s.pending_fight)
        self.assertEqual(g.scene,"play")
        s,r=self.reload()
        self.assertEqual(s.observations.count("echo_log"),1)

    def test_trait_damage_and_needs(self):
        g,s,r=self.start(7)
        s.traits=["fighter","frail"]
        s.weather_kind="clear"
        s.actors={"a":Actor("hunter",tuple(V(s.position)+(40,0)),status="hostile")}
        r.sync(g)
        e=r.enemies[0]
        before=e.hp
        r.hurt_enemy(e,10,V(),(250,250,250))
        self.assertAlmostEqual(before-e.hp,11.2)
        r.safe=0
        r.hurt_player(10,0)
        self.assertAlmostEqual(100-r.hp,11)
        s.traits=["runner","hungry"]
        s.spend_time(10)
        self.assertAlmostEqual(s.hunger,100-1.55*1.25)
        self.assertAlmostEqual(s.movement_factor,1.1)
        s.traits=["breath","thirsty"]
        last=s.thirst
        s.spend_time(10)
        self.assertAlmostEqual(s.thirst,last-2.25*1.2)
        self.assertAlmostEqual(s.stamina_gain,1.25)
