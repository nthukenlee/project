"""2.5D first-floor renderer. Simulation and saves still use room coordinates."""
import math

from . import graphics as pygame
from pygame import Vector2

from .constants import WINDOW_SIZE


REAR_WALL_COLORS = {
    "general_4": (157,152,131), "engineering_1": (145,151,139),
    "computer_science": (139,151,149), "ren_hall": (153,156,134),
    "student_center": (159,165,145), "admin_hall": (165,159,141),
    "general_2": (152,151,145), "general_3": (139,150,144),
    "physics": (132,148,152), "chemistry": (166,160,139),
    "gym": (135,147,142), "dining_hall": (154,146,121),
    "shi_hall": (157,156,139), "li_hall": (141,135,125), "yi_hall": (145,156,143),
    "engineering_2": (134,149,150), "humanities_building": (146,142,128),
    "auditorium": (145,113,102), "museum": (147,165,144),
    "natural_science": (155,165,148), "life_science_2": (141,155,151),
    "biomedical": (159,174,165), "south_lab": (130,153,156),
    "tsmc_hall": (163,155,135), "chemical_engineering": (157,146,121),
    "clinic": (157,172,158), "old_incubator": (155,142,125),
    "mechanical_chemistry": (161,151,134), "materials_tech": (130,150,148),
    "materials_lab": (168,152,128), "faculty_housing": (161,140,116), "alloy_lab": (138,149,145),
}


def draw_entry_gate(target, left, right, status):
    """Draw the entrance frame and the two door leaves at their threshold."""
    up = Vector2(0, -33)
    span = right - left
    pygame.draw.polygon(target, (34, 45, 47), (left, left+up, right+up, right))
    pygame.draw.line(target, (135, 150, 145), left+up, right+up, 3)
    for jamb, sign in ((left, 1), (right, -1)):
        end = jamb + span * (.5 * sign) if status != "open" else jamb + span * (.17 * sign) + (0, 9)
        leaf = jamb, jamb+up, end+up, end
        pygame.draw.polygon(target, (100, 121, 121) if status == "open" else (124, 145, 139), leaf)
        pygame.draw.lines(target, (53, 68, 66), True, leaf, 2)
        pygame.draw.aaline(target, (177, 193, 180), jamb+up*.82, end+up*.82)
        pygame.draw.circle(target, (198, 188, 147), jamb.lerp(end,.77)+up*.43, 2)
    if status == "locked":
        pygame.draw.line(target, (173, 123, 82), left+up*.52, right+up*.52, 3)


FACADES = {
    "delta_hall": ((195,196,183),(141,134,126),8),
    "education": ((175,165,137),(139,125,104),3),
    "main_library": ((214,205,177),(117,144,138),5),
    "xin_hall": ((170,143,121),(134,108,93),4),
    "general_4": ((198,185,159),(148,136,119),4),
    "engineering_1": ((186,174,151),(132,139,131),4),
    "computer_science": ((188,192,176),(126,147,145),6),
    "ren_hall": ((165,155,136),(129,123,101),4),
    "student_center": ((195,188,162),(123,145,134),4),
    "admin_hall": ((178,168,142),(134,132,114),4),
    "general_2": ((183,179,157),(112,143,137),5),
    "general_3": ((196,187,165),(137,142,130),5),
    "physics": ((194,194,180),(116,144,150),6),
    "chemistry": ((170,149,124),(132,114,96),5),
    "gym": ((182,184,162),(122,146,131),2),
    "dining_hall": ((185,167,139),(135,122,101),2),
    "shi_hall": ((174,161,143),(133,131,114),4),
    "li_hall": ((164,150,137),(132,114,103),4),
    "yi_hall": ((192,181,160),(131,127,111),4),
    "engineering_2": ((197,191,171),(125,148,146),4),
    "humanities_building": ((185,167,140),(133,124,102),5),
    "auditorium": ((169,135,107),(134,102,83),2),
    "museum": ((178,194,165),(112,150,128),5),
    "natural_science": ((188,175,149),(147,134,114),6),
    "life_science_2": ((190,187,170),(116,144,144),6),
    "biomedical": ((189,188,171),(127,146,139),6),
    "south_lab": ((189,194,180),(121,150,150),6),
    "tsmc_hall": ((185,168,139),(146,120,97),6),
    "chemical_engineering": ((175,151,123),(136,109,88),4),
    "clinic": ((189,184,162),(131,149,135),3),
    "old_incubator": ((192,172,148),(142,124,105),2),
    "mechanical_chemistry": ((180,163,145),(139,125,109),3),
    "materials_tech": ((194,186,167),(129,149,145),4),
    "materials_lab": ((173,151,126),(127,116,99),2),
    "faculty_housing": ((175,149,123),(136,112,91),2),
    "alloy_lab": ((175,180,160),(112,137,131),2),
}
FIRST_FLOORS = tuple(FACADES)
ANGLE = 27
SQUASH = .73
SINE = math.sin(math.radians(ANGLE))
COSINE = math.cos(math.radians(ANGLE))
HEIGHTS = {"books": 29, "desk": 16, "table": 14, "sofa": 16, "round": 12}


def tint(color, amount):
    return tuple(max(0, min(255, value + amount)) for value in color)


def bounds(points):
    xs, ys = zip(*points)
    left, top = math.floor(min(xs)), math.floor(min(ys))
    return pygame.Rect(left, top, math.ceil(max(xs))-left+1, math.ceil(max(ys))-top+1)


def draw_wall_window(target, left, right, status, height=18):
    """Draw a window in the wall plane defined by its sill."""
    left, right = Vector2(left), Vector2(right)
    rise = Vector2(0, -height)
    frame = (left, right, right+rise, left+rise)
    pygame.draw.polygon(target, (36, 44, 42), frame)
    if status == "closed":
        inside_left, inside_right = left.lerp(right, .13), right.lerp(left, .13)
        pygame.draw.polygon(target, (92, 128, 134),
                            (inside_left+(0,-2), inside_right+(0,-2),
                             inside_right+rise+(0,2), inside_left+rise+(0,2)))
        middle = left.lerp(right, .5)
        pygame.draw.line(target, (190, 187, 160), middle, middle+rise, 1)
        pygame.draw.line(target, (190, 187, 160), left+rise*.52, right+rise*.52, 1)
    elif status == "open":
        hinge = left.lerp(right, .47) + Vector2(-8, 3)
        pygame.draw.polygon(target, (87, 119, 123), (left, hinge, hinge+rise, left+rise))
        pygame.draw.line(target, (187, 185, 157), hinge, hinge+rise, 2)
    else:
        pygame.draw.lines(target, (145, 194, 205), False,
                          (left+rise*.46, left.lerp(right, .32)+rise*.29,
                           left.lerp(right, .58)+rise*.64, right+rise*.38), 2)
    pygame.draw.lines(target, (198, 193, 164), True, frame, 2)
    pygame.draw.line(target, (84, 77, 62), left+(0,2), right+(0,2), 2)


def exterior(key, front, size):
    width, height = size
    roof, wall, levels = FACADES[key]
    side = max(12, round(width*.115))
    roof_depth = max(10, round(height*.112))
    canvas = pygame.Surface(size, pygame.SRCALPHA)
    elevation = pygame.transform.smoothscale(front, (width-side,height-roof_depth))
    front_width, front_height = elevation.get_size()
    opaque = pygame.mask.from_surface(elevation, 111)
    offset = Vector2(0, roof_depth)
    vanishing = Vector2(side-1, -roof_depth+1)
    # Follow the actual stepped silhouette so the roof meets each wing of the facade.
    right_edge = [
        next((Vector2(x,y)+offset for x in range(front_width-1,-1,-1) if opaque.get_at((x,y))), None)
        for y in range(front_height)
    ]
    roof_edge = [
        next((Vector2(x,y)+offset for y in range(front_height) if opaque.get_at((x,y))), None)
        for x in range(front_width)
    ]
    for edge, color in ((right_edge,wall),(roof_edge,roof)):
        for a,b in zip(edge,edge[1:]):
            if a is not None and b is not None:
                pygame.draw.polygon(canvas,color,(a,b,b+vanishing,a+vanishing))
    for row in range(levels):
        y = int((row+.45)*front_height/levels)
        a = right_edge[y]
        b = right_edge[min(y+5,front_height-1)]
        if a is not None and b is not None:
            pygame.draw.polygon(canvas,tint(wall,-43),
                                (a+vanishing*.2,a+vanishing*.8,b+vanishing*.8,b+vanishing*.2))
    for a,b in zip(roof_edge,roof_edge[1:]):
        if a is not None and b is not None:
            pygame.draw.aaline(canvas,tint(roof,23),a+vanishing,b+vanishing)
    for row in range(1,levels):
        y=int(row*front_height/levels)
        a=right_edge[y]
        if a is None:continue
        pygame.draw.line(canvas,tint(wall,-25),a,a+vanishing,2)
        pygame.draw.aaline(canvas,tint(wall,14),a+(0,1),a+vanishing+(0,1))
        for f in (.32,.67):
            u=a+vanishing*f
            pygame.draw.line(canvas,tint(wall,-29),u,u+(0,front_height/levels*.77),2)
    for i in range(11,front_width-1,14):
        a=roof_edge[i]
        if a is not None:pygame.draw.aaline(canvas,tint(roof,-13),a,a+vanishing*.9)
    canvas.blit(elevation,offset)
    return canvas


class FirstFloor:
    def __init__(self, room):
        plan = bounds(room.outline).inflate(12, 12).clip(room.surface.get_rect())
        projected = bounds([self.axes(point) for point in room.outline])
        self.scale = min(1.07, 1152/projected.width, 458/projected.height)
        self.origin = Vector2(640, 365) - Vector2(projected.center) * self.scale
        outline = [self.point(p) for p in room.outline]
        crop = room.surface.subsurface(plan).copy().convert(32,pygame.SRCALPHA)
        mask = pygame.Surface(plan.size, pygame.SRCALPHA)
        pygame.draw.polygon(mask, (255, 255, 255), [Vector2(p)-plan.topleft for p in room.outline])
        crop.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        floor = pygame.transform.rotozoom(crop, -ANGLE, self.scale)
        floor = pygame.transform.smoothscale(floor, (floor.get_width(), round(floor.get_height()*SQUASH)))
        texture = pygame.Surface(WINDOW_SIZE, pygame.SRCALPHA)
        texture.blit(floor, floor.get_rect(center=self.point(plan.center)))
        self.base = pygame.Surface(WINDOW_SIZE)
        self.base.fill((25,33,36))
        # Receding service corridors and columns behind the active cutaway.
        for i in range(-5,6):
            origin=self.point((550,315+i*170))
            axis=self.axes((1950,0))
            pygame.draw.line(self.base,(32,43,46),origin-axis,origin+axis,25)
            for y in (-10,11):
                pygame.draw.line(self.base,(52,61,60),origin-axis+(0,y),origin+axis+(0,y))
            for j in range(-6,7):
                p=self.point((550+j*187,315+i*170))
                pygame.draw.line(self.base,(13,22,27),p,p+(27,11),13)
                pygame.draw.line(self.base,(56,63,60),p,p-(0,18),10)
                pygame.draw.line(self.base,(31,41,44),p+(4,0),p+(4,-18),5)
        for k in range(6):
            p=self.point((115+k*178,388))
            axis=self.axes((0,1510))
            pygame.draw.line(self.base,(41,52,52),p-axis,p+axis,3)
        pygame.draw.polygon(self.base,(15,21,22),[p+(25,34) for p in outline])
        for depth, fill in ((27,(16,21,22)), (14,(35,43,42)), (6,(71,76,66))):
            pygame.draw.polygon(self.base,fill,[p+(0,depth) for p in outline])
        self.base.blit(texture, (0, 0))
        # Window reveals along the actual rear walls. Oblique light follows the same axes as furniture.
        shade=pygame.Surface(WINDOW_SIZE,pygame.SRCALPHA)
        for (x,y),(xx,yy) in zip(room.outline,room.outline[1:]+room.outline[:1]):
            if xx-x<64 or yy!=y:continue
            a,b=self.point((x,y)),self.point((xx,y))
            up=Vector2(0,-46)
            pygame.draw.polygon(self.base,(68,79,80),(a,b,b+up,a+up))
            pygame.draw.line(self.base,(169,157,127),a+up,b+up,3)
            for j in range(int(x+15),int(xx-44),63):
                l,r=self.point((j,y)),self.point((j+44,y))
                pygame.draw.polygon(self.base,(26,41,47),(l-(0,12),r-(0,12),r-(0,41),l-(0,41)))
                for m in range(3):
                    v=l.lerp(r,.04+m*.32)
                    w=l.lerp(r,.31+m*.32)
                    pygame.draw.polygon(self.base,(125,164,169),(v-(0,15),w-(0,15),w-(0,37),v-(0,37)))
                    d=Vector2(34,85)
                    pygame.draw.polygon(shade,(228,231,194,40),(v,w,w+d,v+d))
                    pygame.draw.line(self.base,(198,206,189),v-(0,37),w-(0,37),1)
        shade.blit(texture,(0,0),special_flags=pygame.BLEND_RGBA_MIN)
        self.base.blit(shade,(0,0))
        pygame.draw.aalines(self.base,(99,107,94),True,outline)
        solids = []
        volumes = list(room.volumes)
        wall_color = REAR_WALL_COLORS.get(room.key)
        if wall_color:
            # Roofless cutaway. Preserve entry gaps and add volume along the rear outline.
            for (x,y), (end_x,end_y) in zip(room.outline, room.outline[1:] + room.outline[:1], strict=True):
                if end_x-x > 65 and y == end_y:
                    volumes.append((pygame.Rect(x,y,end_x-x,10),wall_color,"wall"))
        for rect, color, kind in volumes:
            corners = tuple(self.point(p) for p in (rect.topleft,rect.topright,rect.bottomright,rect.bottomleft))
            depth = max(p.y for p in corners)
            extent = bounds(corners).clip(texture.get_rect())
            top = texture.subsurface(extent).copy()
            top_mask = pygame.Surface(extent.size, pygame.SRCALPHA)
            top_points = [p-extent.topleft for p in corners]
            ellipse = kind == "round"
            if ellipse:
                ring = [self.point((rect.centerx + rect.width/2 * math.cos(i*math.tau/24),
                                    rect.centery + rect.height/2 * math.sin(i*math.tau/24))) for i in range(24)]
                top_points = [p-extent.topleft for p in ring]
            pygame.draw.polygon(top_mask,(255,255,255),top_points)
            top.blit(top_mask,(0,0),special_flags=pygame.BLEND_RGBA_MULT)
            wall = kind in ("wall", "glass", "gallery")
            height = 9 if wall else HEIGHTS[kind] * min(1, self.scale + .17)
            solids.append((depth, rect.center, self.solid_image(corners, extent, top, color, height, kind, rect.width)))
        self.solids = [(position, image) for _, position, image in sorted(solids, key=lambda solid: solid[0])]

    @staticmethod
    def axes(point):
        x, y = point
        return Vector2(x*COSINE-y*SINE, (x*SINE+y*COSINE)*SQUASH)

    def point(self, point):
        return self.axes(point) * self.scale + self.origin

    @staticmethod
    def move_direction(vector):
        x, y = vector.x, vector.y/SQUASH
        return Vector2(x*COSINE+y*SINE, y*COSINE-x*SINE)

    @staticmethod
    def solid_image(corners, extent, top, color, height, kind, width=0):
        height = max(1, round(height))
        canvas = pygame.Surface((extent.width, extent.height+height),pygame.SRCALPHA)
        edges = [p-extent.topleft for p in corners]
        feet = [p+(0,height) for p in edges]
        table = kind in ("desk","table","round") and width >= 32
        if table:
            legs = tuple(edges[index].lerp(sum(edges,Vector2())/4,.16) for index in (1,2,3))
            for leg in legs:
                pygame.draw.line(canvas,tint(color,-55),leg+(0,2),leg+(0,height),2)
            if kind == "round":
                canvas.blit(top,(0,3))
                canvas.blit(top,(0,0))
                return canvas, (extent.x,extent.y-height)
        for a,b,light in ((1,2,-29),(2,3,-13)):
            front_a, front_b = (edges[a]+(0,5), edges[b]+(0,5)) if table else (feet[a],feet[b])
            face = (edges[a],edges[b],front_b,front_a)
            pygame.draw.polygon(canvas,tint(color,light),face)
            pygame.draw.aaline(canvas,tint(color,-48),front_a,front_b)
            if kind == "books" and a == 2:
                shelf = feet[a].distance_to(feet[b])
                if shelf > 23:
                    pygame.draw.aaline(canvas,tint(color,-46),edges[a]+(0,4),edges[b]+(0,4))
                    for i in range(4, int(shelf)-3, 5):
                        p = edges[a].lerp(edges[b], i/shelf)
                        pigment = ((144,122,82),(111,142,132),(165,103,82),(178,162,122))[i % 4]
                        pygame.draw.line(canvas,pigment,p+(0,height-12-i%3),p+(0,height-4),2)
            if kind in ("glass", "gallery") and edges[a].distance_to(edges[b]) > 25:
                panel_color = (103,145,145) if kind == "glass" else (224,214,191)
                pygame.draw.aaline(canvas,panel_color,edges[a]+(0,3),edges[b]+(0,3))
        canvas.blit(top,(0,0))
        return canvas, (extent.x,extent.y-height)

    def draw_layers(self, target, sprites, draw_actor, sections, closed):
        layers=[(self.point(position).y,False,image) for position,image in self.solids
                if not any(section.bounds.collidepoint(position) for section in closed)]
        for section in closed:
            rect = section.bounds
            corners = [self.point(point) for point in (rect.topleft, rect.topright, rect.bottomright, rect.bottomleft)]
            pygame.draw.polygon(target, (27,39,43,197), corners)
            for u in (.21,.42,.63,.84):
                pygame.draw.aaline(target,(51,63,65),corners[0].lerp(corners[1],u),corners[3].lerp(corners[2],u))
            pygame.draw.aalines(target, (91, 112, 110), True, corners)
        for section in sections:
            self.draw_door(target, section, section in closed)
        layers.extend((self.point(point).y,True,actor) for point,actor in sprites)
        for _,moving,payload in sorted(layers,key=lambda entry:entry[0]):
            if moving:draw_actor(payload)
            else:target.blit(*payload)

    def draw_door(self, target, section, closed):
        _, edge = section.bounds.clipline(section.bounds.center, section.approach)
        offset = Vector2(section.approach) - edge
        normal = Vector2(math.copysign(1, offset.x), 0) if abs(offset.x) > abs(offset.y) else Vector2(0, math.copysign(1, offset.y))
        half_width = Vector2(-normal.y, normal.x) * 16
        hinge = self.point(edge-half_width)
        jamb = self.point(edge+half_width)
        top = Vector2(0, -32)
        frame = (hinge, hinge+top, jamb+top, jamb)
        pygame.draw.lines(target,(41,46,43),False,frame,5)
        pygame.draw.aalines(target,(185,165,132),False,frame)
        far = jamb if closed else self.point(Vector2(edge)-half_width+normal*29)
        leaf = (hinge, hinge+top, far+top, far)
        pygame.draw.polygon(target,(119,87,61),leaf)
        pygame.draw.aalines(target,(70,50,38),True,leaf)
        pygame.draw.polygon(target,(154,116,77),(
            hinge.lerp(far,.14)+(0,-5), hinge.lerp(far,.14)+(0,-26),
            hinge.lerp(far,.86)+(0,-26), hinge.lerp(far,.86)+(0,-5)))
        pygame.draw.circle(target,(235,200,126),hinge.lerp(far,.79)+(0,-15),2)
