"""The remaining campus buildings, with individually authored first-floor plans."""
import json

import pygame

from .constants import DATA_DIR
from .interiors import Room


def additional_interiors():
    plans = json.loads((DATA_DIR / "additional_floors.json").read_text(encoding="utf-8"))
    for key, plan in plans.items():
        labels = [(f"room.floor_{key}_{i}", tuple(point)) for i, point in enumerate(plan["labels"])]
        room = Room(key, plan["outline"], tuple(plan["entry"]), (), labels)
        room.story_point = tuple(plan["story"])
        room.event_point = tuple(plan["event"])
        room.paint_floor(plan["floor"], 8, wood=plan.get("wood", False))
        for x,y,w,h,color in plan.get("zones", ()):
            rect = pygame.Rect(x,y,w,h)
            wash = pygame.Surface(rect.size,pygame.SRCALPHA)
            wash.fill((*color,117))
            room.surface.blit(wash,rect)
            pygame.draw.rect(room.surface,color,rect,2,border_radius=3)
        for x,y,w,h,style in plan["walls"]:
            room.wall((x,y,w,h), plan["trim"], finish=style)
        palette = {"desk": plan["trim"], "books": (116,95,74), "table": (147,123,91),
                   "sofa": plan["seat"], "round": (170,150,115)}
        for x,y,w,h,kind in plan["furniture"]:
            room.fixture((x,y,w,h),palette[kind],kind)
        for x,y in plan.get("plants", ()):
            room.plant(x,y)
        room.door_trim(room.entry[0],room.entry[1]+12)
        yield room.finish()
