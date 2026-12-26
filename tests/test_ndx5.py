import os
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory
os.environ.setdefault("SDL_VIDEODRIVER","dummy")
os.environ.setdefault("SDL_AUDIODRIVER","dummy")
from nthu_adventure.survival_game import Game, EVACUATION_ENDING
from nthu_adventure.last_night import LEADS
from nthu_adventure import graphics as pg
from nthu_adventure.vfx_and_ui import ALL

class PhoneStory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=TemporaryDirectory()
        cls.g=Game(Path(cls.tmp.name))
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.addClassCleanup(pg.quit)

    def setUp(self):
        self.g.profile.demo_mode=False
        self.g.profile.name="安"
        self.g.mode="sandbox"
        self.g.begin(735)
        self.g.finish_intro()

    def test_apps_save_power(self):
        g=self.g
        s,p=g.run_state,g.phone
        g.key(pg.K_TAB)
        g.update(.25)
        self.assertAlmostEqual(s.elapsed,.05)
        for k in ["home","chat","calls","notes","map","settings","ndx","photos","audio","forum","calendar"]:
            p.open(k)
            g.draw((1,1))
        s.area="education"
        s.blackout=True
        s.position=g.rooms[s.area].story_point
        self.assertFalse(p.signal)
        p.act("sent")
        self.assertTrue(p.data["queue"])
        s.position=g.rooms[s.area].entry
        p.tick(.03)
        self.assertFalse(p.data["queue"])
        p.data["power"]=0
        p.open()
        self.assertEqual(p.app,"power")
        p.data.update(banks=1,cable=True)
        p.act("bank")
        self.assertEqual(p.data["power"],55)
        s.blackout=False
        p.act("plug")
        self.assertEqual(p.data["power"],90)
        s.elapsed=(1440-1062)*9
        p.tick(.01)
        self.assertIn("msg.exam",p.data["flags"])
        p.open("photos")
        p.act("photo")
        g.draw((-1,-1))
        g.store.save(s)
        loaded=g.store.load()
        self.assertEqual(loaded.event_progress["phone"]["photos"],p.data["photos"])
        self.assertEqual(len(p.data["photos"]),1)

    def test_all_choices_and_echo(self):
        g=self.g
        for choice in ("self","both","stay","friend"):
            g.begin(107)
            g.finish_intro()
            s=g.run_state
            s.start_outbreak()
            g.field.run.skills={"frost":1,"arc":2}
            g.field.run.skill_order=["frost","arc"]
            if choice=="both":s.event_progress["investigated"]=list(LEADS)
            g.finish_cure_ending(EVACUATION_ENDING)
            self.assertEqual("both" in g.reel.offers(),choice=="both")
            g.key(pg.K_RETURN)
            g.key(pg.K_RETURN)
            g.key(pg.K_q)
            g.update(2)
            self.assertEqual(g.reel.data["page"],"reverse")
            g.action("title")
            g.resume_run=g.store.load()
            g.resume()
            g.action("reel/listen")
            g.update(1.1)
            g.key(pg.K_RETURN)
            g.key(pg.K_RETURN)
            g.reel.action(choice)
            g.key(pg.K_RETURN)
            self.assertEqual(g.run_state.event_progress["fate"],choice)
            self.assertEqual(g.phone.data["logs"][-1][1],choice)
            self.assertIsNone(g.store.load())
            g.draw((-1,-1))
        g.profile.name="另一個人"
        g.begin(932)
        g.finish_intro()
        s=g.run_state
        s.start_outbreak()
        for step in s.route:
            if step=="lock_log":break
            s.observe(step)
        a=s.goal_area
        s.area=a if a in g.rooms else "campus"
        s.position=g.rooms[a].story_point if a in g.rooms else g.slots.outdoor_clues[a]
        self.assertTrue(g.combat.start("lock_log","story_prepare_exit"))
        self.assertEqual(s.boss_plan["name"][0],"安")
        r=g.combat.run
        r.spawn_boss()
        e=r.enemies[-1]
        self.assertEqual(s.boss_plan["echo"]["skills"],["frost","arc"])
        for k in ALL:
            s.boss_plan["echo"]["skills"]=[k]
            r.prepare_boss(e)
            self.assertEqual(e.attack,"echo_"+k)
            r.boss_attack(e)
        s.boss_plan["echo"]["skills"]=["frost","arc"]
        g.draw((0,0))
        g.store.save(s)
        g.combat.action("title")
        g.resume_run=g.store.load()
        g.resume()
        r=g.combat.run
        self.assertEqual(g.run_state.boss_plan["echo"]["name"],"安")
        e=next(a for a in r.enemies if a.boss)
        e.position=r.position.copy()
        e.phase=2
        g.combat.cutin=0
        g.key(pg.K_f)
        self.assertTrue(g.run_state.event_progress["old_rescue"])
        self.assertTrue(r.boss_defeated)

    def test_messages_and_calls(self):
        g=self.g
        p,s=g.phone,g.run_state
        s.start_outbreak()
        s.elapsed+=25
        p.data["mode"]=2
        p.tick(.01)
        self.assertTrue(p.call)
        self.assertGreater(s.lure_until,s.elapsed)
        p.act("answer")
        self.assertFalse(p.call)
        self.assertTrue(p.data["answered"])
        p.act("dial/ndx")
        self.assertIn("pin",p.data)
        g.field.run.hp=15
        p.tick(.01)
        self.assertTrue(p.data["crack"])
        g.profile.demo_mode=True
        g.begin(737)
        g.finish_intro()
        g.finish_cure_ending(EVACUATION_ENDING)
        self.assertFalse(g.reel.active)

    def test_pending_call_survives_reload_once(self):
        game = self.g
        phone = game.phone
        run = game.run_state
        run.start_outbreak()
        run.elapsed += 25
        phone.data["mode"] = 2
        phone.tick(.01)
        phone.tick(4.)
        self.assertEqual(phone.call, "family")
        self.assertEqual(phone.data["call_remaining"], 7.)
        alarm = run.alarm
        game.action("title")
        game.resume_run = game.store.load()
        game.resume()
        self.assertEqual(phone.call, "family")
        self.assertEqual(phone.data["call_remaining"], 7.)
        self.assertEqual(phone.data["rings"], 1)
        self.assertEqual(game.run_state.alarm, alarm)
        phone.tick(8.)
        self.assertEqual(phone.call, "")
        self.assertEqual(phone.data["missed"], 1)
        game.action("title")
        game.resume_run = game.store.load()
        game.resume()
        phone.tick(8.)
        self.assertEqual(phone.data["missed"], 1)

    def test_answer_resumed_call_clears_timer(self):
        game = self.g
        phone = game.phone
        game.run_state.start_outbreak()
        game.run_state.elapsed += 25
        phone.tick(.01)
        game.action("title")
        game.resume_run = game.store.load()
        game.resume()
        phone.act("answer")
        phone.tick(12.)
        self.assertFalse(phone.call)
        self.assertEqual(phone.data["missed"], 0)
        self.assertTrue(phone.data["answered"])

    def test_full_battery_does_not_use_time(self):
        game = self.g
        phone = game.phone
        run = game.run_state
        run.area = "education"
        run.position = game.rooms[run.area].entry
        phone.data.update(cable=True, power=100.)
        phone.open("settings")
        phone.age = 1.
        game.draw((-1,-1))
        self.assertNotIn("plug", [action for _, action in phone.hit])
        before = (run.elapsed, run.hunger, run.thirst)
        phone.act("plug")
        self.assertEqual((run.elapsed, run.hunger, run.thirst), before)
        phone.data["power"] = 76.
        game.draw((-1,-1))
        outlet = next(rect for rect, action in phone.hit if action == "plug")
        game.click(outlet.center, 1)
        self.assertEqual(phone.data["power"], 100.)
        self.assertEqual(run.elapsed, before[0] + 9.)
