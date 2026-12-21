import os
os.environ.setdefault("SDL_VIDEODRIVER","dummy")
os.environ.setdefault("SDL_AUDIODRIVER","dummy")
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from dataclasses import asdict
import pygame as p
from pygame import Vector2 as V
from nthu_adventure.survival_game import Game
from nthu_adventure.survival import Actor,Run,body
from nthu_adventure.campus_roguelike import MODES,SkillUnlockManager
from nthu_adventure.outbreak_run import Drop
from nthu_adventure.vfx_and_ui import EXTRA

class FieldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp=TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.addClassCleanup(p.quit)
        cls.g=Game(Path(temp.name))

    def start(self,mode="normal"):
        g=self.g
        g.mode=mode
        g.begin(735)
        g.finish_intro()
        s=g.run_state
        s.start_outbreak()
        g.combat.start("opening")
        return s,g.field.run

    def test_rules(self):
        results=[]
        for mode,rule in MODES.items():
            s,r=self.start(mode)
            r.hurt_player(10)
            self.g.start_cure_evacuation()
            self.g.store.save(s)
            saved=self.g.store.load()
            self.assertEqual(saved.difficulty,mode)
            self.assertEqual(saved.evac_until-saved.elapsed,rule.evac)
            self.assertAlmostEqual(saved.combat_build["hp"],100-10*rule.damage)
            results.append((sum(k.startswith("wave_") for k in s.actors),
                sum(c.item in ("water","food","bandage") for c in s.caches),rule.tell))
        normal,story,nightmare=results
        self.assertLess(story[0],normal[0])
        self.assertGreater(nightmare[0],normal[0])
        for i in (1,2): self.assertGreater(story[i],normal[i]);self.assertLess(nightmare[i],normal[i])
        print("Seed 735: waves, supplies, tell",results)

    def test_chase(self):
        g=self.g
        s,r=self.start()
        area=s.route["sealed"]
        room=g.rooms[area]
        door=g.slots.doors[area]
        s.position=tuple(door)
        a=s.actors["chaser"]=Actor("hunter",tuple(door),status="hostile",chasing=True,hp=43,max_hp=76)
        r.drops.append(Drop("scrap",V(door)))
        r.hp=81
        r.skill_wait["arc"]=2.2
        g.travel(area,door,room.entry,room.hit,area)
        self.assertEqual(a.area,area)
        self.assertEqual(a.hp,43)
        self.assertEqual(r.hp,81)
        self.assertEqual(r.skill_wait["arc"],2.2)
        self.assertFalse(r.drops)
        g.store.save(s)
        g.resume_run=g.store.load()
        g.resume()
        g.travel("campus",room.entry,door,g.world.collides,area)
        self.assertEqual(g.field.run.drops[0].kind,"scrap")
        self.assertEqual(g.run_state.actors["chaser"].hp,43)
        self.assertGreater(g.field.run.position.x,1280)

    def test_input_and_hits(self):
        g=self.g
        s,r=self.start()
        s.actors.clear()
        for k in ("counter","arc","frost"):r.learn("skill",k)
        x,y=s.position
        for i,dx in enumerate((46,82,480)):
            s.actors[str(i)]=Actor("hunter",(x+dx,y),status="hostile")
        g.key(p.K_c)
        a,b,c=s.actors.values()
        self.assertTrue(0<a.hp<a.max_hp)
        self.assertLess(b.hp,b.max_hp)
        self.assertEqual(c.hp,c.max_hp)
        self.assertGreater(a.slow,0)
        self.assertGreater(r.skill_wait["frost"],0)
        g.key(p.K_e)
        self.assertEqual(a.status,"gone")
        self.assertGreater(r.xp,0)
        g.key(p.K_q)
        self.assertGreater(r.skill_wait["counter"],0)
        self.assertFalse(g.collides(body(s.position)))

    def test_variants(self):
        s,r=self.start()
        r.learn("skill","counter")
        r.make_offer()
        expected=r.choices[:]
        g=self.g
        g.store.save(s)
        g.resume_run=g.store.load()
        g.resume()
        r=g.field.run
        self.assertEqual(expected,r.choices)
        g.key(p.K_3)
        g.key(p.K_RETURN)
        g.update(.3)
        self.assertTrue(r.mods)
        self.assertEqual(g.store.load().combat_build["mods"],r.mods)
        g.store.save(g.run_state)
        r.make_offer()
        g.resume_run=g.store.load()
        g.resume()
        g.field.run.make_offer()
        self.assertEqual(r.choices,g.field.run.choices)

    def test_extras(self):
        for k in EXTRA:
            s,r=self.start()
            r.skills={k:1}
            r.skill_order=[k]
            s.actors.clear()
            s.actors["target"]=Actor("hunter",tuple(V(s.position)+(54,0)),status="hostile")
            r.sync(self.g)
            self.assertTrue(r.use_skill(0,r.position+(54,0)),k)
            self.assertTrue(any(e.kind=="skill_"+k for e in r.effects))
            for _ in range(100):r.step(.02,(0,0),r.position+(54,0))
            r.commit()
            if k=="rush":self.assertGreater(r.rush,0)
            else:self.assertLess(s.actors["target"].hp,76,k)

    def test_legacy_and_unlock(self):
        g=self.g
        s,r=self.start()
        legacy=asdict(s)
        for k in ("difficulty","run_id","field_save","boss_plan","boss_save","unlocked"):legacy.pop(k)
        for a in legacy["actors"].values():
            for k in ("hp","max_hp","slow","marked","elite","hit_until"):a.pop(k)
        self.assertEqual(Run.read(legacy).difficulty,"normal")
        u=SkillUnlockManager(g.store)
        n=u.data["clears"]
        award=u.on_game_clear(s.run_id)
        again=SkillUnlockManager(g.store)
        self.assertEqual(again.on_game_clear(s.run_id),award)
        self.assertEqual(again.data["clears"],n+1)

    def test_boss_checkpoint_and_retreat(self):
        g=self.g
        s,r=self.start()
        s.area=s.route["echo_log"]
        s.position=g.rooms[s.area].story_point
        g.combat.start("echo_log","story_backup_alone")
        b=g.combat.run
        b.spawn_boss()
        e=b.enemies[-1]
        e.hp=e.max_hp*.44
        g.combat.update(.016)
        self.assertTrue(s.boss_plan["tracking"])
        g.resume_run=g.store.load()
        g.resume()
        s=g.run_state
        s.area="campus"
        s.position=s.boss_plan["target"]
        self.assertTrue(g.director.follow())
        e=g.combat.run.enemies[-1]
        self.assertEqual(e.phase,2)
        g.combat.run.prepare_boss(e)
        g.store.save(s)
        g.resume_run=g.store.load()
        g.resume()
        after=g.combat.run.enemies[-1]
        self.assertEqual((e.phase,e.hp,e.attack,e.windup),(after.phase,after.hp,after.attack,after.windup))
        self.assertEqual(g.run_state.fight_action,"story_backup_alone")

    def test_event_placement(self):
        s,r=self.start()
        outcomes=set()
        s.area="education"
        for enc in list(s.encounters.values()):
            s.encounters["education"]=enc
            s.boss_plan={}
            outcomes.add(self.g.director.plan(s,"lock_log","story_confront")["boss"])
        self.assertGreater(len(outcomes),1)
        self.assertEqual(len(outcomes),4)

