"""Four-way combat and civilian movement regressions."""
import os
os.environ.setdefault("SDL_VIDEODRIVER","dummy")
os.environ.setdefault("SDL_AUDIODRIVER","dummy")
from types import SimpleNamespace
import unittest
from pygame import Rect, Vector2
from nthu_adventure.survival import Actor, Run, FACING, body, simulate
from nthu_adventure.survival_game import Game
from nthu_adventure.story_combat import CampusBattle
from nthu_adventure.outbreak_run import Progress, FIELD, Shot
from nthu_adventure.vfx_and_ui import ALL

class DirectionTests(unittest.TestCase):
    def test_patrol(self):
        run = Run(72,(270,160))
        wall = Rect(143,60,32,170)
        people = {"passer_0":Actor("student",(112,120),status="passing"),
                  "stage_host":Actor("stage_host",(110,188),status="passing"),
                  "enc_test":Actor("worker",(200,150))}
        run.actors = people
        for i in range(360):
            simulate(run,1/60,Vector2(),False,wall.colliderect)
            for person in people.values():
                self.assertFalse(wall.colliderect(body(person.position)))
        for person in people.values():
            self.assertGreater(person.stride,132)
        p=people["stage_host"]
        run.position=p.position
        simulate(run,.1,Vector2(),False,wall.colliderect)
        self.assertFalse(p.moving)

    def test_direction(self):
        for heading, v in FACING.items():
            game = SimpleNamespace(movement_input=lambda:(Vector2(v),False,False))
            self.assertEqual(Game.attack_facing(game,"right"),heading)
            game.movement_input=lambda:(Vector2(),False,False)
            self.assertEqual(Game.attack_facing(game,heading),heading)

    def test_all_skills(self):
        for heading, v in FACING.items():
            d=Vector2(v)
            origin = Vector2(FIELD.center)
            for k in ALL:
                with self.subTest(heading=heading,skill=k):
                    b=CampusBattle(Run(18,tuple(origin)),"opening",Progress(),lambda _:False,origin)
                    b.position=origin.copy()
                    b.skill_order=[k]
                    b.skills={k:1}
                    b.wall_rebound=lambda p:-d
                    b.latch_door=lambda p:origin-d*55
                    if k in ("arc","relay"):
                        for offset in (-40,80):
                            b.new_enemy("wanderer",origin+d*offset)
                            b.enemies[-1].stunned=1
                    if k=="return":
                        b.shots.append(Shot(origin+d*60,-d*70,8,(255,0,0),1,friendly=False))
                    self.assertTrue(b.directed_action(heading,d,skill=0))
                    self.assertEqual(Vector2(b.pose["d"]),d)
                    self.assertEqual(b.look,d)
                    if k=="return":
                        self.assertEqual(b.shots[0].velocity.normalize(),d)
                    if k in ("fire","gravity"):
                        self.assertEqual((Vector2(b.zones[-1]["p"])-origin).normalize(),d)
                    if k in ("arc","relay"):
                        self.assertLess(b.enemies[1].hp,b.enemies[0].hp)

