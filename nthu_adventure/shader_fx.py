"""World-only framebuffer pass. All public positions use logical top-left pixels."""
import math
import time

VERT = """#version 330
out vec2 uv;
void main(){
    vec2 p = vec2((gl_VertexID<<1)&2,gl_VertexID&2);
    uv=p;
    gl_Position=vec4(p*2.-1.,0.,1.);
}"""
FRAG = """#version 330
uniform sampler2D base;
uniform vec2 size, focus, origin, shake;
uniform float radiance, zoom;
uniform float t, age, trauma, dark, mist, rain, warmth;
uniform vec3 tint;
in vec2 uv;
out vec4 frag;
float hash(vec2 p){
    vec3 v=fract(vec3(p.xyx)*vec3(.1031,.103,.0973));
    v+=dot(v,v.yzx+33.33);
    return fract((v.x+v.y)*v.z);
}
float noise(vec2 p){
    vec2 a=floor(p), f=fract(p);
    f=f*f*(3.-2.*f);
    return mix(mix(hash(a),hash(a+vec2(1,0)),f.x),
               mix(hash(a+vec2(0,1)),hash(a+vec2(1)),f.x),f.y);
}
void main(){
    vec2 crop=(uv-.5)/zoom+.5;
    vec2 px=vec2(crop.x,1.-crop.y)*size;
    vec2 d=px-origin;
    float r=length(d);
    float wave=clamp(1.-age*1.8,0.,1.)*exp(-pow(abs(r-age*620.)/25.,2.));
    vec2 st=crop+(shake+d/max(r,1.)*wave*11.)*vec2(1,-1)/size;
    st=clamp(st,vec2(.0015),vec2(.9985));
    vec3 c=texture(base,st).rgb;
    float l=dot(c,vec3(.213,.715,.072));
    c=mix(vec3(l),c,.84);
    float light=exp(-dot(px-focus,px-focus)*.000017);
    c*=mix(tint,vec3(1.,.965,.88),light*dark*.82);
    c+=vec3(.09,.074,.047)*light*(.28+dark)+vec3(.03,.013,0.)*warmth;
    vec3 bloom=vec3(0);
    for(int i=0;i<8;i++){
        float a=float(i)*2.39996;
        vec2 delta=vec2(cos(a),sin(a))*(2.+float(i)*1.34);
        vec3 b=texture(base,st+delta/size).rgb;
        bloom+=b*smoothstep(.77,1.,max(b.r,max(b.g,b.b)));
    }
    float tone=dot(c,vec3(.24,.65,.11));
    vec3 cool=vec3(.014,.041,.060)*(1.-smoothstep(.14,.59,tone));
    c=mix(c,vec3(tone),.08)+cool+vec3(.056,.024,-.015)*smoothstep(.39,.8,tone);
    c=(c-.32)*1.13+.283;
    c+=bloom*.016*radiance+vec3(.06,.09,.12)*wave;
    vec2 q=px*vec2(.004,.011)+vec2(t*.13,t*.032);
    float cloud=noise(q)*.65+noise(q*2.54-t*.16)*.35;
    c=mix(c,vec3(.72,.79,.795)-dark*.29,cloud*mist*(.3+.7*smoothstep(.0,.95,1.-uv.y)));
    if(rain>.95){
        float pulse=mod(t,9.7);
        c+=vec3(.18,.215,.25)*max(0.,1.-min(abs(pulse-5.7)*8.,abs(pulse-5.94)*13.));
    }
    if(rain>0.){
        vec2 p=vec2(px.x+px.y*.21,px.y-t*728.)/vec2(11,38);
        float h=hash(floor(p));
        c+=vec3(.16,.2,.24)*step(1.-rain*.19,h)*(1.-smoothstep(.01,.093,abs(fract(p.x)-.47)))*smoothstep(.45,.92,fract(p.y));
    }
    vec2 edge=uv*2.-1.;
    float v=dot(edge,edge);
    c*=1.-.17*smoothstep(.31,1.94,v);
    c+=vec3(.58,.014,.006)*trauma*smoothstep(.29,1.18,v);
    c+=(hash(px+floor(t*20.))-.5)*.018;
    frag=vec4(c,1.);
}"""


# Each flake has a stable depth, fall speed and phase. Integrate the gusts
# analytically so changing frame rates and camera movement never reset a flake.
SNOW_VERTEX = """#version 330
uniform vec2 size, camera;
uniform float seconds, amount;
out vec2 local;
out float alpha, blur;
float rand(float i){
    vec3 a=fract(vec3(i)*vec3(.1099,.1317,.0973));
    a+=dot(a,a.zxy+31.73);
    return fract((a.x+a.z)*a.y);
}
const vec2 corners[6]=vec2[6](vec2(-1,-1),vec2(1,-1),vec2(1,1),
                              vec2(1,1),vec2(-1,1),vec2(-1,-1));
void main(){
    float i=float(gl_InstanceID)+1.;
    float t=seconds;
    float z=pow(rand(i+918.),2.3);
    float phase=rand(i+2719.)*6.283185;
    vec2 span=size+vec2(24.);
    vec2 p=vec2(rand(i),rand(i+1801.))*span;
    float flutter=t*(.82+rand(i+3958.)*.93)+phase;
    float gust=38.*sin(t*.36)+10.*sin(t*.81+.8)+6.*sin(t*1.41+phase);
    p.x+=(.6+.85*z)*(gust+t*(6.+rand(i+4916.)*12.)+
                      (5.+z*9.)*sin(flutter)+7.*sin(t*.51+phase));
    p.y+=t*(20.+25.*rand(i+5071.)+z*47.)+2.8*sin(flutter*1.37+phase);
    p=mod(p-camera*(.88+.31*z),span)-12.;
    float radius=.85+rand(i+6169.)*.64+z*z*2.7;
    float a=flutter*.87+.32*sin(t+phase);
    vec2 v=corners[gl_VertexID];
    local=v;
    blur=.26+.54*z*z;
    alpha=amount*(.32+.38*rand(i+7852.))*(.76+.24*sin(flutter*.86))*(1.-.27*z*z);
    v*=radius*vec2(.84+.16*cos(flutter),1.16);
    p+=mat2(cos(a),sin(a),-sin(a),cos(a))*v;
    gl_Position=vec4(p/size*vec2(2.,-2.)+vec2(-1.,1.),0.,1.);
}"""
SNOW_FRAGMENT = """#version 330
in vec2 local;
in float alpha, blur;
out vec4 frag;
void main(){
    float r=length(local);
    float cover=1.-smoothstep(.52-.55*blur,1.,r);
    frag=vec4(.9,.95,1.,alpha*cover);
}"""


class ShaderFX:
    def __init__(self,ctx):
        self.program=ctx.program(vertex_shader=VERT,fragment_shader=FRAG)
        self.quad=ctx.vertex_array(self.program,[])
        self.ctx=ctx
        self.snow_program=ctx.program(vertex_shader=SNOW_VERTEX,fragment_shader=SNOW_FRAGMENT)
        self.flakes=ctx.vertex_array(self.snow_program,[])
        self.snow_amount=0.
        self.snow_tick=time.perf_counter()
        self.radiance=1.
        self.zoom=1.
        self.shake_scale=1.
        self.kick_at=-1.
        self.kick_vector=(0,0)
        self.start=time.perf_counter()
        self.hit=self.wave=-10.
        self.origin=(0,0)
        self.axis=(1,0)

    def shockwave(self,point,direction=(1,.35)):
        self.origin=tuple(point)
        length=max(1,math.hypot(*direction))
        self.axis=tuple(x/length for x in direction)
        self.wave=time.perf_counter()

    def kick(self,direction,pixels):
        self.kick_at=time.perf_counter()
        length=max(1.,math.hypot(*direction))
        self.kick_vector=tuple(x*pixels/length for x in direction)

    def blood(self):
        self.hit=time.perf_counter()

    def apply(self,source,weather='clear',night=False,focus=None,indoors=False,
              blackout=False,powered=False,dusk=False,camera=(0,0),**kwargs):
        now=time.perf_counter()
        from .game_theme import ambient_color
        ambient=ambient_color(weather,night,indoors=indoors,powered=powered,blackout=blackout,dusk=dusk)
        if indoors:
            weather='clear'
        dark=.15 if powered else .88 if night else .54 if blackout else .2 if dusk else 0
        visual=kwargs.get("visual",1.)
        rain={'storm':1.,'rain':.6}.get(weather,0.)
        tint=tuple(.39+.61*x/255 for x in ambient)
        age=now-self.wave
        amp=math.sin(age*109)*max(0,1-age*4)*5
        age_kick=now-self.kick_at
        kick=math.cos(age_kick*85)*max(0,1-age_kick/.132)**2
        shift=tuple((a*amp+b*kick)*self.shake_scale for a,b in zip(self.axis,self.kick_vector))
        args=dict(zoom=self.zoom,radiance=self.radiance,size=source.size,focus=tuple(focus) if focus is not None else (640,360),
                  origin=self.origin,shake=shift,age=min(age,1.),
                  trauma=max(0,1-(now-self.hit)*2.75),t=now-self.start,dark=dark,rain=rain*visual,
                  warmth=float(dusk and not night),
                  mist=0 if indoors else .64*visual if weather=='fog' else (.12+rain*.13)*visual,
                  tint=tuple(v*(1-dark*k) for v,k in zip(tint,(.41,.33,.18))))
        for name,value in args.items():
            self.program[name].value=value
        source.use()
        self.quad.render(vertices=3)
        dt=min(.1,now-self.snow_tick)
        self.snow_tick=now
        self.snow_amount=0. if indoors else max(0., min(1., self.snow_amount + dt*(.85 if weather=="snow" else -1.6)))
        if self.snow_amount:
            self.snow_program["size"].value=source.size
            self.snow_program["camera"].value=tuple(camera)
            self.snow_program["seconds"].value=now-self.start
            self.snow_program["amount"].value=self.snow_amount
            self.ctx.enable(self.ctx.BLEND)
            self.ctx.blend_func=self.ctx.SRC_ALPHA,self.ctx.ONE_MINUS_SRC_ALPHA
            self.flakes.render(vertices=6,instances=round(795*visual))
            self.ctx.disable(self.ctx.BLEND)

