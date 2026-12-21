"""Exercise the real pyglet window and ModernGL pipeline with isolated saves."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

def verify(destination):
    os.environ["SDL_AUDIODRIVER"]="dummy"
    from nthu_adventure.survival_game import Game
    from nthu_adventure.campus_roguelike import wave
    from nthu_adventure.survival import Actor
    from nthu_adventure.vfx_and_ui import EXTRA
    import pygame
    from pyglet.window import key
    with TemporaryDirectory() as root:
        g=Game(Path(root),gpu=True,hidden=True)
        w=g.desktop.window
        ctx=g.canvas.ctx
        result={"renderer":ctx.info["GL_RENDERER"],"resolution":w.get_framebuffer_size(),
                "runs":{},"hidden":True,"seed":735}
        w.set_size(1024,768)
        w.dispatch_events()
        g.desktop.on_mouse_motion(512,384)
        assert g.mouse()==(640.,360.),g.mouse()
        w.set_size(1280,720)
        w.dispatch_events()
        g.draw(g.mouse())
        g.present()
        rect=next(rect for rect,action,enabled in g.buttons if enabled and action=="customize")
        x,y=rect.center
        g.desktop.on_mouse_press(x,w.height-y,1,0)
        g.desktop.on_mouse_release(x,w.height-y,1,0)
        assert g.scene=="profile",g.scene
        g.action("start")
        assert g.scene=="setup"
        g.desktop.on_key_press(key._3,0)
        assert g.mode=="nightmare"
        g.begin(735)
        g.finish_intro()
        s=g.run_state
        s.start_outbreak()
        g.combat.start("opening")
        s.weather_kind="storm"
        s.weather_until=90
        r=g.field.run
        wave(g,"load_test",7)
        r.sync(g)
        r.skills=dict.fromkeys(("arc","plasma","frost"),1)
        r.skill_order=["arc","plasma","frost"]
        g.desktop.cursor=(675,386)
        def measure(name,frames=240):
            spans=[]
            start=perf_counter()
            for i in range(frames+40):
                if i==40:
                    ctx.finish()
                    start=perf_counter()
                before=perf_counter()
                w.dispatch_events()
                battle=g.combat.run or g.field.run
                battle.safe=5
                if i in (44,84,134):
                    g.desktop.on_key_press((key.Q,key.E,key.C)[(44,84,134).index(i)],0)
                if battle.status=="upgrade":
                    g.key(pygame.K_1)
                    g.key(pygame.K_RETURN)
                g.update(1/60)
                g.update_audio(1/60)
                g.draw(g.mouse())
                g.present()
                if i>=40:spans.append(perf_counter()-before)
                if g.scene not in ("combat","play"):raise RuntimeError(g.scene)
            ctx.finish()
            assert ctx.error=="GL_NO_ERROR"
            result["runs"][name]=dict(fps=round(frames/(perf_counter()-start),1),
                p95_ms=round(sorted(spans)[int(.95*frames)]*1000,2),frames=frames)
        result["starting_enemies"]=len(r.enemies)
        measure("campus_storm")
        s.area=s.route["sealed"]
        s.position=g.rooms[s.area].story_point
        g.combat.start("sealed")
        b=g.combat.run
        b.spawn_boss()
        g.combat.cutin_phase=1
        b.skill_wait.clear()
        result["boss"]=b.boss
        measure("indoor_boss")
        w.close()
        destination=Path(destination)
        destination.parent.mkdir(exist_ok=True,parents=True)
        destination.write_text(json.dumps(result,indent=2),encoding="utf8")
        print(result)

if __name__=="__main__":
    verify("outputs/gpu-report.json")
