import argparse
import json
import os
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke-test", type=Path, metavar="REPORT")
    args = parser.parse_args()
    if args.smoke_test:
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        os.environ["SDL_AUDIODRIVER"] = "dummy"
    import pygame
    from nthu_adventure.survival_game import Game
    if not args.smoke_test:
        Game().run()
        return
    report = args.smoke_test.resolve()
    report.parent.mkdir(parents=True, exist_ok=True)
    game = Game(report.parent / "survival-smoke-save",gpu=True,hidden=True)
    game.begin(415)
    scenes = []
    for language in ("zh_TW", "en"):
        game.begin(415)
        game.localizer.set_language(language)
        game.run_state.area = "campus"
        game.run_state.position = game.slots.start
        for scene in ("title", "setup", "profile", "tutorial", "intro", "incident", "map", "journal", "clue_log", "event_log", "pause", "settings"):
            game.scene = scene
            game.draw((0, 0))
            game.present()
            name = f"{language}-{scene}"
            game.canvas.capture(report.parent / f"{name}.png")
            scenes.append(name)
        game.scene = "play"
        campus_point = next(actor.position for actor in game.run_state.actors.values() if actor.infected)
        for area, point in [("campus", campus_point), *((key, room.entry) for key, room in game.rooms.items())]:
            game.run_state.area, game.run_state.position = area, point
            game.draw((0, 0))
            game.present()
            name = f"{language}-{area}"
            game.canvas.capture(report.parent / f"{name}.png")
            scenes.append(name)
        game.outbreak.start(seed=415)
        for view in ("intro", "battle", "bag", "tree", "teacher"):
            if view == "battle":
                game.outbreak.run.begin()
            elif view == "bag":
                game.outbreak.page = "bag"
            elif view == "tree":
                game.outbreak.show_tree()
            elif view == "teacher":
                game.outbreak.start(external=True, seed=415)
            game.draw((0, 0))
            game.present()
            name = f"{language}-outbreak-{view}"
            game.canvas.capture(report.parent / f"{name}.png")
            scenes.append(name)
        game.run_state.area = "campus"
        game.run_state.position = game.slots.lake
        game.combat.start("echo_log")
        run = game.combat.run
        run.spawn_boss()
        game.combat.cutin, game.combat.cutin_phase = .91, 1
        game.draw((640, 350))
        game.present()
        name = f"{language}-campaign-boss"
        game.canvas.capture(report.parent / f"{name}.png")
        scenes.append(name)
        game.combat.cutin = 0
        from nthu_adventure.vfx_and_ui import ALL as SKILLS
        for skill in SKILLS:
            assert game.combat.animation.frames("skill_" + skill)[9].get_bounding_rect().width > 0
        run.make_offer()
        game.draw((640, 350))
        game.present()
        name = f"{language}-campaign-upgrade"
        game.canvas.capture(report.parent / f"{name}.png")
        scenes.append(name)
    game.store.save(game.run_state)
    assert game.store.load().seed == 415
    report.write_text(json.dumps({"ok": True, "scenes": scenes}), encoding="utf-8")
    game.desktop.window.close()
    pygame.quit()


if __name__ == "__main__":
    main()
