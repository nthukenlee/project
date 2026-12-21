(() => {
  const size = 256, frames = 24, columns = 6;
  const tau = Math.PI * 2;
  const rgba = (rgb, a) => 'rgba(' + rgb.join(',') + ',' + Math.max(0, Math.min(1, a)) + ')';
  const smooth = t => Math.max(0, Math.min(1, t)) ** 2 * (3 - 2 * Math.max(0, Math.min(1, t)));
  const bell = (p, onset = .1) => smooth(p / onset) * (1 - smooth((p - onset) / (1 - onset)));
  const noise = i => ((Math.sin(i * 91.717 + 2.9) * 43278.613) % 1 + 1) % 1;
  const palettes = {
    player: [255, 195, 94], voice: [184, 123, 244], rack: [255, 155, 56], door: [248, 77, 66],
  };

  function line(g, vertices, color, width, alpha = 1) {
    if (!vertices.length) return;
    g.strokeStyle = rgba(color, alpha);
    g.lineWidth = width;
    g.lineCap = 'round';
    g.lineJoin = 'round';
    g.beginPath();
    g.moveTo(...vertices[0]);
    for (const vertex of vertices.slice(1)) g.lineTo(...vertex);
    g.stroke();
  }

  function bloom(g, x, y, radius, color, alpha) {
    if (radius <= 0 || alpha <= 0) return;
    const glow = g.createRadialGradient(x, y, 0, x, y, radius);
    glow.addColorStop(0, rgba(color, alpha));
    glow.addColorStop(.31, rgba(color, alpha * .58));
    glow.addColorStop(1, rgba(color, 0));
    g.fillStyle = glow;
    g.fillRect(x-radius, y-radius, radius*2, radius*2);
  }

  const red=[255,74,45], gold=[255,180,68], jade=[88,238,191], ice=[109,216,255], ink=[14,19,33], bone=[255,247,215], violet=[204,139,254];
  const pt=(a,r,h=1)=>[Math.cos(a)*r,Math.sin(a)*r*h];
  function poly(g,c,p,a=1){g.fillStyle=rgba(c,a);g.beginPath();p.forEach(v=>g.lineTo(...v));g.closePath();g.fill()}
  function stroke(g,points,c,w,a=1){
    if(points.length<2)return;
    const left=[],right=[];
    for(let i=0;i<points.length;i++){
      const [x,y]=points[i], q=points[Math.min(i+1,points.length-1)],p=points[Math.max(i-1,0)];
      const angle=Math.atan2(q[1]-p[1],q[0]-p[0])+Math.PI/2;
      const [dx,dy]=pt(angle,w*Math.pow(Math.max(0,Math.sin(i*Math.PI/(points.length-1))),.68)*(.78+.22*noise(i)));
      left.push([x+dx,y+dy]);right.unshift([x-dx,y-dy]);
    }
    poly(g,ink,left.concat(right),a*.85);
    const path=(v,j=0)=>left.map(([x,y],i)=>[x+(points[i][0]-x)*(v+j*noise(i)),y+(points[i][1]-y)*(v+j*noise(i))]);
    poly(g,c,path(.25,.2).concat(path(1.59,.4).reverse()),a);
    poly(g,bone,path(.44).concat(path(.96,.37).reverse()),a*.95);
    line(g,path(-.12),c,1.1,a*.86);
    for(let i=2;i<left.length-4;i+=3)line(g,path(1.78).slice(i,i+3),ink,1,a*.78);
  }
  function sweep(g,t,c,theta=0,r=90,span=2.9,h=.83,w=12){
    const first=theta-span*.6+span*smooth((t-.18)/.82),last=theta-span*.6+span*(.45+.65*smooth(t*3.8));
    const p=Array.from({length:35},(_,i)=>pt(first+(last-first)*i/34,r+5*t+i*.13,h));
    const a=1-smooth((t-.26)/.74);
    line(g,p,c,w*2.4,a*.13);
    stroke(g,p,c,w*(1-t*.65),a);
    bloom(g,...p[22],24,c,.38*a);
  }
  function scatter(g,t,c,n=13,range=98,gravity=20,angle=0,width=tau){
    for(let i=0;i<n;i++){
      const a=angle+(noise(i+1)-.5)*width, r=range*(.38+.66*noise(i+44))*(1-(1-t)**3);
      const [x,y]=pt(a,r,.83),[u,v]=pt(a,2+15*noise(i+137)*(1-t)),drop=t*t*gravity;
      poly(g,i%4?c:ink,[[x+u,y+v+drop],[x-v*.21,y+u*.21+drop],[x-u,y-v+drop],[x+v*.12,y-u*.12+drop]],1-t);
      line(g,[[x,y+drop],[x+u,y+v+drop]],bone,1,1-t);
    }
  }
  function dash(g,t,c,angle=0,off=0){
    g.save();g.rotate(angle);g.translate(0,off);
    for(let j=0;j<4;j++){
      const x=-115+152*t+8*j;
      stroke(g,Array.from({length:18},(_,i)=>[x+i*(215-154*t-10*j)/17,(j-1.5)*(9+Math.sin(i*.26+t*6)*6)+Math.sin(i*.18)*5]),c,j===2?6:2,1-t);
    }
    g.restore()
  }
  function rift(g,t,c,n){
    for(let j=0;j<n;j++){
      const a=tau*(j+.3*noise(j))/n;
      const p=Array.from({length:8},(_,i)=>pt(a+.18*noise(i*j+8),10+i*(9+6*noise(j+4))*smooth(t*4+.3),.72));
      line(g,p,ink,5,1-t);line(g,p,c,2,1-t);
      stroke(g,p,c,3,1-t);
    }
  }
  function smoke(g,t,c,n){
    for(let i=0;i<n;i++){
      const [x,y]=pt(i*2.4,32+62*noise(i),.65),p=(t+noise(i+9))%1;
      bloom(g,x+p*14,y-30*p,16+17*p,c,.36*Math.sin(p*Math.PI));
    }
  }
  function sparks(g,t,c){scatter(g,t,c,14,93,25,0,3)}
  const animations={
    player(g,t){sweep(g,t,gold,.19,88,3.27,.93,9);scatter(g,t,gold,8,106,14,0,1.9)},
    hit(g,t){scatter(g,t,gold,11,110,25);for(let i=0;i<4;i++){g.save();g.rotate(i*1.57-.42);poly(g,bone,[[-8,0],[0,-10],[(1-t)*(85-i*12),0],[0,10]],1-smooth(t*1.57));g.restore()}bloom(g,0,0,55,gold,.79*(1-t)**2)},
    dodge(g,t){dash(g,t,[166,189,186]);scatter(g,t,ink,7,81)},
    rack(g,t){for(let i of [-1,1]){dash(g,t,gold,0,31*i);line(g,[[-106,49*i],[99,49*i]],ink,4,1-t)}scatter(g,t,gold,17,112,30,3.14,2.4)},
    voice(g,t){for(let i=0;i<3;i++){let d=(t+i*.24)%1;const path=Array.from({length:112},(_,j)=>pt(j*.057,18+84*d+noise(j)*10*(1-d),.75));line(g,path,ink,7,1-d);line(g,path,violet,3,1-d)}for(let j=-16;j<=16;j++){const h=(5+noise(j+23)*32)*(1-t);line(g,[[6*j,-h],[6*j,h]],bone,2,1-t)}},
    door(g,t){dash(g,t,red,.29);dash(g,t,red,-.29);scatter(g,t,red,20,113)},
    chalk(g,t){smoke(g,t,bone,41);scatter(g,t,bone,35,118,31)},
    mend(g,t){for(let j=0;j<3;j++)sweep(g,t,jade,t*3+2.09*j,66-t*15,2,.58,7);for(let i=0;i<5;i++){let x=(noise(i+12)-.5)*108,y=8-t*88+noise(i)*51;line(g,[[x-6,y],[x+6,y]],jade,4,1-t);line(g,[[x,y-6],[x,y+6]],bone,4,1-t)}},
    embers(g,t){smoke(g,t,[47,39,44],20);for(let j=0;j<31;j++){const [x,y]=pt(j*2.4,24+80*noise(j),.69),u=(t+noise(j+88))%1;const a=Math.sin(Math.PI*u);bloom(g,x,y,15,red,.46);line(g,[[x,y-u*26],[x+2,y-u*26-4]],gold,2,a)}}
  };
  const skills={
    counter(g,t){sweep(g,t,red,.35,90,3.7,.86,16);sweep(g,t,gold,-.09,68,2.9,.88,5);scatter(g,t,red,18,115,26,0,2.4)},
    wall(g,t){
      const fade=1-smooth((t-.34)/.66);
      for (let i=0;i<3;i++){
        const x=-101+i*27+22*smooth(t*3);
        stroke(g,[[x-17,36-i*14],[x+15,26-i*16],[x+40,22-i*17]],ice,6-i,fade);
      }
      sweep(g,t,ice,.15,96,2.5,.72,16);
      scatter(g,t,ice,17,103,28,.2,2.9);
    },
    brace(g,t){let x=40+t*37;for(let i of [-1,1]){let p=[[x-42,0],[x-23,i*78],[x+13,i*68],[x+29,i*39],[x+37,0]];poly(g,ink,p,.69*(1-t));line(g,p,gold,4,1-t);stroke(g,p,bone,5,1-t)}sweep(g,t,gold,0,98,2.4,1,6)},
    relay(g,t){
      for (let i=0;i<3;i++){
        const u=Math.max(0,t-i*.065);
        const x=-94+i*31+43*smooth(u*3.8);
        line(g,[[x-27,23],[x+23,19-i*7]],gold,2.5,1-smooth(u));
      }
      sweep(g,t,jade,.01,107,2.2,.71,13);
      g.save();g.translate(76,0);
      bloom(g,0,0,43,bone,bell(t,.22)*.67);
      scatter(g,t,gold,16,40,12,0,2.4);
      g.restore();
    },
    pulse(g,t){for(let i=0;i<3;i++){let u=(t+i*.32)%1;const path=Array.from({length:61},(_,j)=>pt(tau*j/60,(19+u*96)*(1+.05*Math.sin(j*.94)),.84));line(g,path,[37,62,151],7,(1-u)*.74);line(g,path,ice,2,1-u)}},
    zigzag(g,t){for(let [a,b] of [[[-111,47],[-42,-51]],[[-42,-51],[29,50]],[[29,50],[115,-34]]])stroke(g,Array.from({length:14},(_,i)=>[a[0]+(b[0]-a[0])*i/13,a[1]+(b[1]-a[1])*i/13]),jade,12,1-t);scatter(g,t,jade)},
    slam(g,t){rift(g,t,red,11);scatter(g,t,gold,21,103,50);bloom(g,0,0,65,red,.73*(1-t))},
    return(g,t){
      const back=1-smooth(t/.61), release=bell(t,.19);
      for(const r of [49,75,102]){
        const path=Array.from({length:33},(_,i)=>pt((i/32-.5)*3.05,r*(.61+.39*back),.76));
        stroke(g,path,violet,6,back);
      }
      stroke(g,[[4,0],[35,-13],[73,-7],[110,0]],bone,8,release);
      bloom(g,61,0,37,violet,release);
      scatter(g,t,violet,14,103,22,.05,2.35);
    },
    latch(g,t){
      const seal=smooth(t/.22), fade=1-smooth((t-.19)/.81), x=33+26*seal;
      for (const sign of [-1,1]){
        const collar=[[x-33,sign*5],[x-26,sign*61],[x+7,sign*71],[x+24,sign*45],[x+21,0]];
        poly(g,ink,collar,fade*.66);
        stroke(g,collar,gold,9,fade);
        line(g,[[x-18,sign*49],[x+9,sign*58]],bone,2,fade);
      }
      sweep(g,t,gold,0,94,1.76,.7,11);
      bloom(g,x+18,0,38,gold,bell(t,.22)*.62);
      scatter(g,t,gold,20,104,33,0,1.9);
    },
    stalk(g,t){dash(g,t,jade,.04);sweep(g,t,jade,.12,73,2.5,.74,8);scatter(g,t,ink,14)},
    arc(g,t){
      const seed=Math.floor(t*9)*83;
      const path=Array.from({length:26},(_,i)=>[-115+9.2*i,(noise(i+seed)-.5)*45*Math.sin(i*Math.PI/25)]);
      const a=1-smooth((t-.25)/.75);
      for(let j of [7,12,18]){let [x,y]=path[j];const b=Array.from({length:9},(_,i)=>[x+i*6,y+(j%2?1:-1)*(9*i+noise(seed+j*i)*11)]);line(g,b,ice,1.8,a*.86)}
      line(g,path,[19,54,93],11,a*.74);line(g,path,ice,6,a);line(g,path,[242,255,255],2.4,a);
      bloom(g,108,0,28,ice,.74*a)
    },
    frost(g,t){
      const a=1-smooth((t-.58)/.42);
      rift(g,t,ice,12);
      for(let i=0;i<17;i++){
        const th=i*2.4,d=53+noise(i)*47,[x,y]=pt(th,d,.69);
        const u=smooth((t-.13*noise(i))/.26)*a;
        const h=(31+noise(i+88)*55)*u,w=9*u,dx=Math.cos(th)*h*.38;
        const p=[[x-w,y],[x-w*.87+dx*.5,y-h*.51],[x+dx,y-h],[x+w+dx*.4,y-h*.37],[x+w*.83,y]];
        poly(g,[43,105,170],p,a);poly(g,ice,[p[0],p[1],p[2],[x+3,y]],a);
        line(g,[p[0],p[1],p[2],p[3]],bone,1.5,a);
        if(t>.49){let v=(t-.49)*2;poly(g,ice,[[x,y],[x+dx*v,y-h*(1+v)+70*v*v],[x+9,y-13]],1-v)}
      }
      scatter(g,Math.max(0,(t-.55)*2.22),ice,24,105,48)
    },
    fire(g,t){
      if(t<.4){for(let j=0;j<4;j++)sweep(g,t*.78,red,j*1.57+t,98,1.52,.78,4);bloom(g,0,0,83,red,t);return}
      const u=(t-.4)/.6;
      for(let i=0;i<13;i++){let x=144*(noise(i+6)-.5);const h=(76+noise(i)*71)*(1-u);
        stroke(g,Array.from({length:12},(_,j)=>[x*(1-j*.04)+9*Math.sin(j*.62+i+u*9),16-h*j/11]),i%3?red:gold,12,1-u)}
      sweep(g,u,gold,.33,86,5.8,.56,7);scatter(g,u,red,21,118,30);bloom(g,0,-39,64,gold,.69*(1-u))
    },
    gravity(g,t){for(let i=0;i<4;i++){stroke(g,Array.from({length:50},(_,j)=>pt(t*9+i*1.57+j*.052,(113-j*1.9)*(1-.6*t),.87)),violet,6,1-t*.7)}g.fillStyle="#10111f";g.beginPath();g.arc(0,0,37*(1-t*t),0,tau);g.fill();if(t>.84)scatter(g,(t-.84)/.16,violet,24,117)},
    plasma(g,t){for(let i=0;i<3;i++){let a=i*tau/3+t*12;sweep(g,.36,jade,a,43+55*t,1.71,.89,7);g.save();g.translate(...pt(a+.83,48+56*t,.89));g.rotate(a);poly(g,bone,[[-9,-10],[6,-15],[0,19]],.96);g.restore()}},
    rush(g,t){for(let i=0;i<3;i++)dash(g,t,[red,gold,red][i],.14*(i-1),18*(i-1));scatter(g,t,gold,9,85,0,3.14,1.3)},
    spores(g,t){smoke(g,t,[173,207,68],34);for(let i=0;i<17;i++){const [x,y]=pt(i*2.4,35+noise(i)*72,.78),a=(t+noise(i+55))%1;g.fillStyle=rgba([204,218,101],1-a);g.beginPath();g.arc(x,y-a*42,2+noise(i)*3,0,tau);g.fill()}}
  };
  for(const [key,render] of Object.entries(skills))animations['skill_'+key]=render;
  animations.deflect=(g,t)=>{
    const a=bell(t,.12);
    const path=Array.from({length:37},(_,j)=>pt(-1.39+2.78*j/36,77,.87));
    line(g,path,violet,27,a*.24);
    stroke(g,path,violet,15,a);
    stroke(g,[[-112,7],[-58,11],[8,5],[72,0]],violet,13,a*.83);
    bloom(g,62,0,48,violet,a*.78);
  };

  function frame(g, render, t, x, y) {
    g.save();
    g.beginPath();
    g.rect(x,y,size,size);
    g.clip();
    g.translate(x+size/2,y+size/2);
    g.globalCompositeOperation = 'source-over';
    render(g,t);
    g.restore();
  }

  function exportArtwork() {
    const textures = {};
    const requested=new Set(location.hash.slice(8).split(",").filter(Boolean));
    for (const [name, render] of Object.entries(animations)) {
      if (requested.size && !requested.has(name)) continue;
      const sheet = document.createElement('canvas');
      sheet.width = size*columns;
      sheet.height = size*Math.ceil(frames/columns);
      const g = sheet.getContext('2d');
      for (let i=0;i<frames;i++) frame(g,render,i/(frames-1),(i%columns)*size,Math.floor(i/columns)*size);
      textures[name] = sheet.toDataURL().split(',')[1];
    }
    const staticCues = {
      disk(g) {
        bloom(g,0,0,123,[255,255,255],.32);
        for (let i=0;i<=3;i++) {
          g.strokeStyle = rgba([255,255,255],.70-i*.16);
          g.lineWidth = i===0?2:1;
          g.beginPath();
          g.arc(0,0,118-i*6,0,tau);
          g.stroke();
        }
        for (let i=0;i<16;i++) {
          const a=i*tau/16;
          line(g,[[112*Math.cos(a),112*Math.sin(a)],[120*Math.cos(a),120*Math.sin(a)]],[255,255,255],2,.8);
        }
      },
      lane(g) {
        const fade=g.createLinearGradient(0,-110,0,110);
        fade.addColorStop(0,rgba([255,255,255],.03));
        fade.addColorStop(.5,rgba([255,255,255],.38));
        fade.addColorStop(1,rgba([255,255,255],.03));
        g.fillStyle=fade;
        g.fillRect(-121,-110,242,220);
        line(g,[[-121,-106],[121,-106]],[255,255,255],3,.83);
        line(g,[[-121,106],[121,106]],[255,255,255],3,.83);
        for(let x=-98;x<116;x+=27) {
          line(g,[[x-9,-35],[x+8,0],[x-9,35]],[255,255,255],3,.74);
        }
      },
    };
    for (const [name, render] of (requested.size ? [] : Object.entries(staticCues))) {
      const surface=document.createElement('canvas');
      surface.width=surface.height=size;
      frame(surface.getContext('2d'),render,0,0,0);
      textures[name]=surface.toDataURL().split(',')[1];
    }
    const out=document.createElement('pre');
    out.id='rendered-effects';
    out.textContent=JSON.stringify(textures);
    document.body.replaceChildren(out);
  }

  if (location.hash === '#clip') {
    const surface=document.createElement('canvas');
    surface.width=896;
    surface.height=296;
    const g=surface.getContext('2d',{alpha:false});
    const labels=['玩家重擊','錄音裡的回聲','拖架的值班員','守在接應區的人'];
    const names=['player','voice','rack','door'];
    const clip=[];
    for (let i=0;i<44;i++) {
      const elapsed=i/20;
      g.fillStyle='#172021';
      g.fillRect(0,0,surface.width,surface.height);
      for (let j=0;j<4;j++) {
        const left=j*224;
        g.fillStyle='#233032';
        g.fillRect(left+7,8,210,265);
        g.save();
        g.translate(left+112,124);
        bloom(g,0,0,100,palettes[names[j]],.058);
        g.restore();
        const t=(elapsed-.095*j)/1.45;
        if (t>0 && t<1) {
          g.save();
          g.translate(left+112,123);
          g.scale(.87,.87);
          g.globalCompositeOperation='lighter';
          animations[names[j]](g,t);
          g.restore();
        }
        g.fillStyle='#f0e9d8';
        g.textAlign='center';
        g.font='bold 19px "Microsoft JhengHei", sans-serif';
        g.fillText(labels[j],left+112,246);
        g.fillStyle=rgba(palettes[names[j]],.82);
        g.fillRect(left+77,260,70,2);
      }
      clip.push(surface.toDataURL().split(',')[1]);
    }
    const out=document.createElement('pre');
    out.id='rendered-effects';
    out.textContent=JSON.stringify([...clip.slice(12),...clip.slice(0,12)]);
    document.body.replaceChildren(out);
    return;
  }

  if (location.hash === '#export' || location.hash.startsWith('#export=')) {
    exportArtwork();
    return;
  }
  const canvases=[...document.querySelectorAll('canvas[data-effect]')];
  const toggle=document.querySelector('button');
  let playing=true, elapsed=0, last=performance.now();
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
    elapsed=700;
    playing=false;
    toggle.textContent='播放';
  }
  toggle.addEventListener('click', () => {
    playing=!playing;
    toggle.textContent=playing?'暫停':'播放';
  });
  function draw(now) {
    if (playing) elapsed += Math.min(150, now-last);
    last=now;
    for(const [i,c] of canvases.entries()) {
      const g=c.getContext('2d');
      const t=((elapsed+i*195)%1800)/1350;
      g.clearRect(0,0,c.width,c.height);
      frame(g, animations[c.dataset.effect], Math.min(.999,t), (c.width-size)/2,(c.height-size)/2);
    }
    requestAnimationFrame(draw);
  }
  requestAnimationFrame(draw);
})();

