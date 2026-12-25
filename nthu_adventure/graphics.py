"""ModernGL drawing target for legacy layout commands. SDL surfaces are source
assets (map bake, glyph masks, sprite atlas), never the live screen."""
import math
from collections import OrderedDict
from array import array
import pygame as pg
from pygame import Rect, Vector2
from .shader_fx import ShaderFX, VERT as FULLSCREEN_VERTEX

def __getattr__(key):
    return getattr(pg,key)

VERT="""#version 330
in vec2 point, coords;
in vec4 tint;
out vec2 uv;
out vec4 color;
void main(){
    gl_Position=vec4(point*vec2(1./640.,-1./360.)+vec2(-1,1),0,1);
    uv=coords;
    color=tint/255.;
}"""
FRAG="""#version 330
uniform sampler2D tex;
uniform bool landscape;
uniform vec3 lens;
uniform int ink;
uniform float opacity;
uniform vec4 hair;
uniform vec3 coat;
uniform vec3 complexion;
uniform vec2 crown;
uniform float cycle;
float dust(vec2 v){
    vec3 u=fract(vec3(v.xyx)*vec3(.1031,.103,.0973));
    u+=dot(u,u.yzx+33.33);
    return fract((u.x+u.y)*u.z);
}
float grain(vec2 p){
    vec2 a=floor(p),f=smoothstep(vec2(0),vec2(1),fract(p));
    return mix(mix(dust(a),dust(a+vec2(1,0)),f.x),mix(dust(a+vec2(0,1)),dust(a+1.),f.x),f.y);
}
in vec2 uv;
in vec4 color;
out vec4 result;
void main(){
    result=texture(tex,uv)*color;
    if(lens.z>0. && distance(gl_FragCoord.xy,lens.xy)>lens.z)discard;
    if(ink==1){
        vec2 p=uv*vec2(65.,23.);
        float d=grain(p*vec2(.14,.7))*.54+grain(p*vec2(.57,1.2))*.2+dust(floor(p*vec2(10.,15.)))*.26;
        vec2 v=uv*2.-1.;
        float f=1.-smoothstep(.53,1.13,length(v*vec2(.98,.93))+.21*(d-.5));
        result.a*=f*(.82+.25*d)*(1.-smoothstep(.75,1.,max(abs(v.x),abs(v.y))));
    }else if(ink==2){
        float m=grain(uv*vec2(4.,49.));
        result.a*=1.-smoothstep(.89,1.,abs(uv.y*2.-1.)+.26*m+.1*dust(uv)+.12*uv.x);
        result.rgb*=.72+.31*m+.27*uv.y;
    }else if(ink==3){
        vec2 p=uv*vec2(8.,2.5);
        vec2 k=floor(p);
        float h=dust(k);
        float t=fract(cycle*(.34+h*.41)+h*9.);
        vec2 q=fract(p)-vec2(.25+.46*h+.09*sin(6.*t),.9-.8*t);
        float r=length(q);
        result.a*=sin(3.14159*t)*(.92*(1.-smoothstep(.0,.04,r))+.43*exp(-r*16.));
    }
    if(ink==8){
        // Foreshortened splash, feathered by the pixel footprint.
        vec2 p=uv*2.-1.;
        float r=length(p);
        float aa=max(.08,fwidth(r)*.55);
        result.a*=(1.-smoothstep(.025,.025+aa,abs(r-.71)))*(.59+.41*abs(p.y));
    }else if(ink>=5){
        vec2 p=uv*2.-1.;
        float t=clamp(cycle,0.,1.);
        vec3 dark=vec3(.10,.042,.038), light=vec3(1.,.96,.78);
        vec3 dye=mix(color.rgb,vec3(1.,.23,.085),.35+.48*smoothstep(.68,1.,t));
        float line=0., edge=0., fill=0.;
        if(ink==6){
            // Two rails and marching chevrons. Keep the centre transparent.
            float y=abs(p.y), x=uv.x;
            float a=abs(fract(x*5.+y*.29-2.*t)-.5);
            float rail=abs(y-.93);
            line=1.-smoothstep(.022,.055,rail);
            line+=.93*(1.-smoothstep(.027,.078,a))*(1.-smoothstep(.50,.78,y));
            float front=abs(x-t);
            line+=.7*exp(-front*70.);
            edge=max(1.-smoothstep(.06,.11,rail),.48*(1.-smoothstep(.065,.13,a)));
            fill=.14+.19*t+.32*exp(-front*14.);
        }else{
            float r=length(p), a=atan(p.y,p.x+.00001);
            if(ink==5){
                // Broken outer dial, inward sweep and four fixed sight marks.
                float gap=abs(fract(a*1.90986+t*.75)-.5);
                float tick=smoothstep(.08,.14,gap);
                float ring=abs(r-.962);
                line=1.-smoothstep(.009,.022,ring);
                line+=tick*(1.-smoothstep(.012,.028,abs(r-.86)));
                float sweep=abs(r-(.94-.85*t));
                line+=.89*exp(-sweep*68.);
                line+=smoothstep(.58,.82,r)*(1.-smoothstep(.012,.033,min(abs(p.x),abs(p.y))));
                edge=max(1.-smoothstep(.025,.052,ring),tick*(1.-smoothstep(.029,.055,abs(r-.86))));
                fill=(.14+.18*t+.27*exp(-sweep*11.))*(1.-smoothstep(.91,.99,r));
            }else{
                // Hand-cut shards travel outwards after contact.
                float id=floor(a*5.73);
                float seed=dust(vec2(id,2.));
                float ray=abs(fract(a*5.73)-.5);
                float band=.12+.83*(1.-pow(1.-t,3.));
                float arc=abs(r-band*(.89+.08*seed+.025*sin(6.*a)));
                line=exp(-arc*70.)*smoothstep(.10,.5,seed);
                line+=1.4*(1.-smoothstep(.02,.16,ray))*exp(-abs(r-band*(.57+.48*seed))*13.);
                line+=exp(-r*6.)*1.8;
                fill=exp(-arc*15.)*.55;
                float fade=(1.-smoothstep(.17,1.,t))*(1.-smoothstep(.90,1.,r));
                result=vec4(mix(color.rgb,light,min(1.,line)),clamp(line+fill,0.,1.)*fade);
            }
        }
        if(ink!=7){
            result=vec4(mix(mix(dye,dark,edge),mix(dye,light,.72),min(line,1.)),clamp(max(edge*.92,line)+fill,0.,1.));
        }
    }
    if(ink==4){
        vec2 p=fract(uv*4.)-crown;
        vec3 rgb=result.rgb;
        float v=dot(rgb,vec3(.33,.5,.17));
        float head=1.-smoothstep(.078,.097,length(p*vec2(.90,1.25)));
        float locks=head*(1.-smoothstep(.018,.109,rgb.r-rgb.b));
        float skin=smoothstep(.066,.16,rgb.r-rgb.b)*smoothstep(.24,.48,v);
        float dye=smoothstep(.007,.043,rgb.g-rgb.r)*smoothstep(.07,.18,v);
        rgb=mix(rgb,coat*v*2.35,dye);
        rgb=mix(rgb,rgb*complexion,skin);
        float streak=0.;
        if(hair.a==1.)streak=.35*exp(-abs(p.x+p.y*.7-.015)*95.);
        if(hair.a==2.)streak=.13*sin(p.x*140.+sin(p.y*130.)*1.4);
        if(hair.a==3.)streak=.48*exp(-abs(p.x-.32*p.y+.052)*190.);
        result.rgb=mix(rgb,hair.rgb*min(1.55,v*5.)+vec3(.72,.55,.36)*streak,locks);
    }
    if(landscape){
        vec2 p=uv*vec2(textureSize(tex,0));
        float shade=grain(p/141.)*.64+grain(p/49.)*.36;
        float grit=dust(floor(p));
        float light=.83+.22*shade+.066*(grit-.5);
        float paved=smoothstep(.69,.8,result.g)*smoothstep(.59,.68,result.b);
        float wet=smoothstep(.57,.84,grain(p/vec2(79,18))+.06*grit);
        vec3 pavement=mix(result.rgb,result.rgb*vec3(.78,.84,.88),.18+wet*.27);
        vec2 seam=abs(fract((p+vec2(p.y*.21,0.))/vec2(69.,38.))-.5);
        float joint=1.-.053*smoothstep(.481,.50,max(seam.x,seam.y));
        vec3 grass=mix(result.rgb,vec3(.20,.29,.22),.11);
        result.rgb=mix(grass,pavement*joint,paved)*light;
        result.rgb*=.92+.13*grain(p/vec2(210.,75.));
    }
    result.a*=opacity;
}
"""
WHITE=(255,255,255,255)

class Crop:
    def __init__(self,texture,rect):
        self.texture=texture
        self.region=Rect(rect)
        self.size=self.region.size

    def get_size(self): return self.size
    def get_rect(self,**kw):
        rect=Rect((0,0),self.size)
        for k,v in kw.items(): setattr(rect,k,v)
        return rect

class Transform:
    def __getattr__(self,name): return getattr(pg.transform,name)
    def smoothscale(self,image,size,*args):
        if isinstance(image,Crop):
            image.size=size
            return image
        return pg.transform.smoothscale(image,size,*args)
transform=Transform()

# Presentation uses a dedicated shader so that clipping, tint and minimap
# masks from the world/UI pass cannot affect the window's back buffer.
PRESENT_FRAGMENT = """#version 330
uniform sampler2D frame;
in vec2 uv;
out vec4 pixel;
void main() {
    pixel = vec4(texture(frame, uv).rgb, 1.);
}
"""


class Canvas:
    size=(1280,720)
    def __init__(self,ctx):
        self.ctx=ctx
        self.fx=ShaderFX(ctx)
        self.output_program = ctx.program(vertex_shader=FULLSCREEN_VERTEX, fragment_shader=PRESENT_FRAGMENT)
        self.output_quad = ctx.vertex_array(self.output_program, [])
        self.next_probe = 0
        self.screen_size = None
        self.cache=OrderedDict()
        self.memory=0
        self.scratch=ctx.framebuffer([self.texture(self.size)])
        self.world,self.final=[ctx.framebuffer([self.texture(self.size)]) for _ in range(2)]
        self.white=self.texture((1,1),bytes(WHITE))
        self.program=ctx.program(vertex_shader=VERT,fragment_shader=FRAG)
        self.buf=ctx.buffer(reserve=2**20,dynamic=True)
        self.vao=ctx.vertex_array(self.program,[(self.buf,'2f 2f 4f','point','coords','tint')])
        self.bufdata=[]
        self.current=None
        self.clip=self.get_rect()
        self.begin()

    def texture(self,size,data=None):
        tex=self.ctx.texture(size,4,data)
        tex.repeat_x=tex.repeat_y=False
        return tex

    def opacity(self, value):
        self.flush()
        self.program["opacity"].value=value

    def begin(self):
        self.opacity(1.)
        self.program['ink'].value = 0
        self.program['landscape'].value = False
        self.program['lens'].value = (0, 0, 0)
        self.target=self.world
        self.target.use()
        self.ctx.viewport = (0, 0, *self.size)
        self.ctx.scissor=None
        self.clip=self.get_rect()
        self.target.clear(.055,.08,.083,1)
        self.ctx.enable_only(self.ctx.BLEND)
        self.ctx.blend_func=self.ctx.SRC_ALPHA,self.ctx.ONE_MINUS_SRC_ALPHA

    def post(self,**options):
        self.flush()
        if self.target is self.final: return
        self.target=self.final
        self.target.use()
        self.ctx.viewport = (0, 0, *self.size)
        self.ctx.scissor = None
        self.ctx.disable(self.ctx.BLEND)
        self.fx.apply(self.world.color_attachments[0],**options)
        self.ctx.enable(self.ctx.BLEND)

    def present(self, window, view, *, check=True):
        self.flush()
        w, h = window.get_framebuffer_size()
        if min(w, h, view.width, view.height) <= 0:
            return True
        screen = self.ctx.screen
        screen.use()
        self.ctx.scissor = None
        self.ctx.enable_only(0)
        # The fullscreen triangle overwrites the whole viewport. Only clear
        # the margins, so an interrupted draw never exposes a black clear.
        if view.x or view.y or view.width != window.width or view.height != window.height:
            sx, sy = w / window.width, h / window.height
            x, y = round(view.x*sx), round(view.y*sy)
            right, top = x + round(view.w*sx), y + round(view.h*sy)
            for margin in ((0,0,x,h),(right,0,w-right,h),(0,0,w,y),(0,top,w,h-top)):
                if min(margin[2:]) > 0:
                    screen.clear(.025,.033,.04,1,viewport=margin)
        sx, sy = w / window.width, h / window.height
        viewport = (round(view.x*sx), round(view.y*sy), round(view.w*sx), round(view.h*sy))
        self.ctx.viewport = viewport
        self.target.color_attachments[0].use(0)
        self.output_quad.render(vertices=3)
        # Probe the actual window, after all post-processing and HUD passes.
        # A single almost-black scan line may simply be night or letterboxing.
        now = pg.time.get_ticks()
        if check and (self.screen_size != (w,h) or now >= self.next_probe):
            self.next_probe = now + 500
            self.screen_size = (w, h)
            x, y, width, height = viewport
            from pyglet import gl
            gl.glReadBuffer(gl.GL_BACK)
            line = (gl.GLubyte * (width * 4))()
            for fraction in (.5, .91, .22):
                gl.glReadPixels(x, y + int(height*fraction), width, 1, gl.GL_RGBA, gl.GL_UNSIGNED_BYTE, line)
                if max(bytes(line)[1::4], default=0) > 32:
                    break
            else:
                return False
        window.flip()
        return True

    def release(self):
        self.bufdata.clear()
        for texture in self.cache.values():
            texture.release()
        self.cache.clear()
        for framebuffer in (self.world, self.final, self.scratch):
            framebuffer.color_attachments[0].release()
            framebuffer.release()
        for resource in (self.vao, self.buf, self.white, self.program, self.fx.quad,
                         self.fx.program, self.fx.flakes, self.fx.snow_program, self.output_quad, self.output_program):
            resource.release()

    def capture(self,path):
        from PIL import Image
        self.flush()
        Image.frombytes('RGB',self.size,self.target.read()).transpose(Image.Transpose.FLIP_TOP_BOTTOM).save(path)

    def get_rect(self): return Rect(0,0,*self.size)
    def get_width(self): return 1280
    def get_height(self): return 720
    def get_size(self): return self.size
    def get_clip(self): return self.clip.copy()
    def set_clip(self,rect=None):
        self.flush()
        self.clip=r=self.get_rect().clip(rect) if rect is not None else self.get_rect()
        self.ctx.scissor=(r.left,720-r.bottom,r.w,r.h)

    def subsurface(self,rect):
        self.flush()
        self.ctx.copy_framebuffer(self.scratch,self.target)
        self.target.use()
        # The scratch attachment for crops must be sampleable.
        return Crop(self.scratch.color_attachments[0],rect)

    def flush(self):
        if self.bufdata:
            self.current.use()
            self.buf.write(array('f',self.bufdata))
            self.vao.render(vertices=len(self.bufdata)//8)
            self.bufdata.clear()

    def bind(self,tex):
        if tex is not self.current or len(self.bufdata)>245760:
            self.flush()
            self.current=tex

    def quad(self,tex,x,y,w,h,u=0,v=0,U=1,V=1,c=WHITE):
        self.bind(tex)
        X,Y=x+w,y+h
        self.bufdata.extend((x,y,u,v,*c,X,y,U,v,*c,X,Y,U,V,*c,x,y,u,v,*c,X,Y,U,V,*c,x,Y,u,V,*c))

    def source(self,image):
        if image in self.cache:
            self.cache.move_to_end(image)
            return self.cache[image]
        w,h=image.get_size()
        tex=self.texture((w,h),pg.image.tobytes(image,'RGBA'))
        self.cache[image]=tex
        self.memory+=w*h*4
        while len(self.cache)>1 and (self.memory>448*1024**2 or len(self.cache)>1800):
            old,o=self.cache.popitem(last=False)
            self.memory-=o.width*o.height*4
            if o is self.current: self.flush()
            o.release()
        return tex

    def lens(self,center=(0,0),radius=0):
        self.flush()
        self.program['lens'].value=(center[0],720-center[1],radius)

    def ink(self,rect,color,style=1,time=0.):
        self.flush()
        self.program['ink'].value=style
        self.program['cycle'].value=time
        self.quad(self.white,*rect,c=color)
        self.flush()
        self.program['ink'].value=0

    def survivor(self,image,center,size,look,row,frame,*,vertical=False):
        from .character_art import HAIR,SKIN,COATS
        self.flush()
        p=self.program
        p['ink'].value=4
        p['coat'].value=tuple(x/255 for x in COATS[look.get('shirt',0)%6])
        p['complexion'].value=tuple(x/y for x,y in zip(SKIN[look.get('skin',1)%4],SKIN[1]))
        p['hair'].value=(*[x/255 for x in HAIR[look.get('hair_color',0)%5]],float(look.get('hair_style',0)))
        p['crown'].value=(.5,.145) if vertical else (((.60,.096),(.65,.15),(.68,.15),(.70,.31)),
                          ((.60,.103),(.65,.16),(.68,.15),(.66,.33)),
                          ((.52,.11),(.50,.18),(.46,.17),(.56,.22)),
                          ((.50,.12),(.49,.17),(.46,.18),(.55,.22)))[row][frame]
        self.sprite(image,center,size)
        self.flush()
        p['ink'].value=0

    def sprite(self,image,center,size,angle=0,tint=WHITE):
        parent=image.get_abs_parent()
        tex=self.source(parent)
        a,b=image.get_abs_offset()
        u,v=a/tex.width,b/tex.height
        U,V=(a+image.get_width())/tex.width,(b+image.get_height())/tex.height
        x,y=center
        w,h=size
        if not angle:
            self.quad(tex,x-w/2,y-h/2,w,h,u,v,U,V,tint)
            return
        self.rotated(tex,x,y,w,h,angle,tint,u,v,U,V)

    def warning(self,style,center,size,tone,progress,angle=0.):
        self.flush()
        self.program['ink'].value=style
        self.program['cycle'].value=progress
        self.rotated(self.white,*center,*size,angle,(*tone,255),0.,0.,1.,1.)
        self.flush()
        self.program['ink'].value=0

    def rotated(self,tex,x,y,w,h,angle,tint,u,v,U,V):
        self.bind(tex)
        p=Vector2(w*.5,0).rotate(angle)
        q=Vector2(0,h*.5).rotate(angle)
        for dx,dy,i,j in ((-1,-1,u,v),(1,-1,U,v),(1,1,U,V),(-1,-1,u,v),(1,1,U,V),(-1,1,u,V)):
            self.bufdata.extend((x+p.x*dx+q.x*dy,y+p.y*dx+q.y*dy,i,j,*tint))

    def ground(self,image,camera):
        self.flush()
        self.program["landscape"].value=True
        self.blit(image,(0,0),camera)
        self.flush()
        self.program["landscape"].value=False

    def blit(self,image,pos,area=None,special_flags=0):
        x,y=pos[0],pos[1]
        if isinstance(image,Crop):
            r=image.region
            self.quad(image.texture,x,y,*image.size,r.x/1280,1-r.y/720,r.right/1280,1-r.bottom/720)
            return Rect((x,y),image.size)
        W,H=image.get_size()
        r=Rect(area) if area is not None else Rect(0,0,W,H)
        out=Rect(x,y,r.w,r.h)
        if W and H and self.clip.colliderect(out):
            a=image.get_alpha()
            self.quad(self.source(image),x,y,r.w,r.h,r.x/W,r.y/H,r.right/W,r.bottom/H,
                      (255,255,255,255 if a is None else a))
        return out
    def blits(self,seq,doreturn=True): return [self.blit(*args) for args in seq]
    def fill(self,color,rect=None,special_flags=0):
        return draw.rect(self,color,rect or self.get_rect())

    def poly(self,points,color):
        if len(points)<3: return
        self.bind(self.white)
        c=(*color,255) if len(color)==3 else color
        data=self.bufdata
        a,b=points[0]
        x,y=points[1]
        for X,Y in points[2:]:
            data.extend((a,b,0,0,*c,x,y,0,0,*c,X,Y,0,0,*c))
            x,y=X,Y


def stroke(target,c,closed,pts,width=1):
    for i in range(0 if closed else 1,len(pts)):
        x,y=pts[i-1]
        X,Y=pts[i]
        k=width*.5/max(.001,math.hypot(X-x,Y-y))
        u,v=(Y-y)*k,(x-X)*k
        target.poly(((x+u+.5,y+v+.5),(X+u+.5,Y+v+.5),(X-u+.5,Y-v+.5),(x-u+.5,y-v+.5)),c)

class Draw:
    def __getattr__(self,op):
        def route(target,c,*args,**kwargs):
            if not isinstance(target,Canvas):
                return getattr(pg.draw,op)(target,c,*args,**kwargs)
            if op in ('line','aaline'):
                return stroke(target,c,False,args[:2],args[2] if len(args)>2 else kwargs.get('width',1))
            if op in ('lines','aalines'):
                return stroke(target,c,args[0],list(args[1]),args[2] if len(args)>2 else kwargs.get('width',1))
            i={'circle':2,'arc':3}.get(op,1)
            width=args[i] if len(args)>i else kwargs.get('width',0 if op!='arc' else 1)
            if op=='polygon':
                pts=list(args[0])
            elif op=='rect':
                r=Rect(args[0])
                if r.w<=0 or r.h<=0:return r
                if not width:
                    target.quad(target.white,*r,c=(*c,255) if len(c)==3 else c)
                    return r
                pts=[r.topleft,(r.right-1,r.top),(r.right-1,r.bottom-1),(r.left,r.bottom-1)]
            else:
                if op=='circle':
                    (x,y),rx=args[:2]
                    ry=rx
                else:
                    r=Rect(args[0])
                    x,y=r.center
                    rx,ry=r.w*.5,r.h*.5
                a,b=args[1:3] if op=='arc' else (0,math.tau)
                n=max(9,min(64,int(max(rx,ry)*1.4)))
                pts=[(x+rx*math.cos(t),y-ry*math.sin(t)) for t in (a+(b-a)*j/n for j in range(n+1))]
            if width: stroke(target,c,op!='arc',pts,width)
            else: target.poly(pts,c)
        setattr(self,op,route)
        return route
draw=Draw()

