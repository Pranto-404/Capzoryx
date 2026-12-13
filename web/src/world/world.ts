// The landing world: cash as a river of light, seen over the sample shop's next 30 days. Then the river leaves the
// ground and becomes the ribbon that carries the rest of the page (forms.ts).
// The river's height IS the cash forecast (one day = DAY units); the safe limit is ground zero.
// Everything is built from code: no models, no image files, no network.
import * as THREE from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js';
import { ShaderPass } from 'three/examples/jsm/postprocessing/ShaderPass.js';
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js';
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js';
import { createForms } from './forms';

const DAY = 12;
const GATE_DAY = 21.5;
const SLAB_DAY = 17;
const LAST = 13.3;

export type WorldText = { shop: string; flat: string; real: string; flatSub: string; realSub: string; steps: string[]; before: string; after: string; sms: string; smsSub: string; bill: string; billSub: string; voice: string; khata: string };
export type WorldOpts = {
  cash: number[]; plan: number[]; reserve: number; text: WorldText; reduced: boolean;
  onFrame: (t: number, day: number, value: number) => void;
};
export type World = { setT: (t: number) => void; setPlan: (cash: number[], on: readonly boolean[]) => void; turn: (dx: number, dy: number) => void; letGo: () => void; setEnd: (top: number) => void; resize: () => void; setVisible: (v: boolean) => void; dispose: () => void };

const clamp = (v: number, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const smooth = (a: number, b: number, v: number) => { const k = clamp((v - a) / (b - a)); return k * k * (3 - 2 * k); };
const mix = (a: number, b: number, k: number) => a + (b - a) * k;
const rand = (seed: number) => { const s = Math.sin(seed * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); };

const UP = new THREE.Vector3(0, 1, 0);
const C = { green: new THREE.Color('#1fe08a'), pale: new THREE.Color('#b9ffdc'), ember: new THREE.Color('#ff4a3d'), gold: new THREE.Color('#d8ff6a') };
const OUT = '\n#include <tonemapping_fragment>\n#include <colorspace_fragment>\n';
const NOISE = /* glsl */`
  float hh(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
  float hi(vec2 p){ uvec2 q=uvec2(ivec2(p))*uvec2(1597334673u,3812015801u); return float(((q.x^q.y)*1597334673u)>>8)/16777216.; } // whole numbers only: phone chips round sin() differently, which cut the light into steps
  float vn(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f); return mix(mix(hi(i),hi(i+vec2(1,0)),f.x),mix(hi(i+vec2(0,1)),hi(i+vec2(1,1)),f.x),f.y); }
  float fbm(vec2 p){ return vn(p)*.55+vn(p*2.03+7.1)*.3+vn(p*4.1+3.7)*.15; }`;
const DOT = /* glsl */`float dotA(){ float r=length(gl_PointCoord-.5)*2.; return exp(-r*r*3.2)*smoothstep(1.,.7,r); }`;

/** Text drawn to a canvas, for signs and cards inside the world. */
function tex(w: number, h: number, draw: (g: CanvasRenderingContext2D) => void): THREE.CanvasTexture {
  const c = document.createElement('canvas'); c.width = w; c.height = h;
  draw(c.getContext('2d')!);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
  return t;
}
const FONT = '"Anek Bangla", "Hind Siliguri", system-ui, sans-serif';
function fit(g: CanvasRenderingContext2D, s: string, size: number, max: number, weight = 700) {
  let px = size;
  do { g.font = `${weight} ${px}px ${FONT}`; px -= 4; } while (g.measureText(s).width > max && px > 14);
}

/** Let the browser answer a tap or a scroll between two pieces of work. */
const breathe = () => new Promise<void>((ok) => { const c = new MessageChannel(); c.port1.onmessage = () => ok(); c.port2.postMessage(0); });

/** Built in small steps. Resolves once the first picture is on the canvas; `gone` stops the work if the page has moved on. */
export async function createWorld(canvas: HTMLCanvasElement, o: WorldOpts, gone: () => boolean): Promise<World | null> {
  const small = Math.min(window.innerWidth, window.innerHeight) < 620 || /Android|iPhone|iPad/i.test(navigator.userAgent);
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: small, powerPreference: 'high-performance' });
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.12;
  let dpr = Math.min(window.devicePixelRatio || 1, small ? 1.6 : 1.75);
  renderer.setPixelRatio(dpr);
  const scene = new THREE.Scene();
  const fog = new THREE.FogExp2(0x020605, 0.011);
  scene.fog = fog;
  const camera = new THREE.PerspectiveCamera(50, 1, 0.1, 1200);
  const trash: { dispose: () => void }[] = [];
  const keep = <T extends { dispose: () => void }>(x: T): T => { trash.push(x); return x; };
  {
    // a photographer's studio: dark room, a few long soft lights, so metal and glass get clean highlights
    const room = new THREE.Scene(), box = new THREE.PlaneGeometry(1, 1);
    room.add(new THREE.Mesh(new THREE.SphereGeometry(40, 24, 16), new THREE.MeshBasicMaterial({ color: '#04110c', side: THREE.BackSide })));
    const lamp = (hex: string, k: number, w: number, h: number, x: number, y: number, z: number) => { const m = new THREE.Mesh(box, new THREE.MeshBasicMaterial({ color: new THREE.Color(hex).multiplyScalar(k), side: THREE.DoubleSide })); m.scale.set(w, h, 1); m.position.set(x, y, z); m.lookAt(0, 0, 0); room.add(m); };
    lamp('#f4fffa', 9, 22, 7, 0, 20, 6); lamp('#c9ffe6', 7, 5, 24, -20, 4, 8); lamp('#e2ffb0', 5, 4, 20, 20, 2, 6); lamp('#1f6b4c', 1, 30, 6, 0, -16, 10); lamp('#e9fff6', 3, 3, 16, 9, 6, 20); lamp('#eafff6', 0.75, 26, 13, -7, 9, 24); lamp('#efffd6', 0.5, 14, 22, 18, -4, 22); lamp('#8fd9b8', 1.3, 26, 8, 0, 6, -22);
    const pm = new THREE.PMREMGenerator(renderer); scene.environment = keep(pm.fromScene(room, 0.035)).texture; scene.environmentIntensity = 0.62; pm.dispose();
    room.traverse((m) => { if (m instanceof THREE.Mesh) { (m.geometry as THREE.BufferGeometry).dispose(); (m.material as THREE.Material).dispose(); } });
  }
  await breathe(); if (gone()) { renderer.dispose(); return null; }
  const walk = new THREE.Group(); scene.add(walk); // everything on the ground; hidden once we leave it

  /* ---------- Cash as height ---------- */
  const yOf = (v: number) => { const x = (v - o.reserve) / 24000; return x > 0 ? 9 * (1 - Math.exp(-x / 9)) : x; };
  const at = (arr: number[], d: number) => {
    const c = clamp(d, 0, arr.length - 1), i = Math.min(arr.length - 2, Math.floor(c)), k = c - i;
    return mix(arr[i], arr[i + 1], k * k * (3 - 2 * k));
  };
  const roadY = (d: number) => yOf(at(o.cash, d));
  let goal = o.plan, goalOn = [1, 1, 1], settled = true; // the plan the visitor has chosen, and the one the bridge is moving from
  const live = [...o.plan], liveOn = [1, 1, 1];
  const bridgeY = (d: number) => yOf(at(live, d));
  const shared = { uTime: { value: 0 }, uFog: { value: fog.color }, uDen: { value: fog.density }, uPx: { value: 1 } };
  const FOG = /* glsl */`float fd=length(vView); float ff=1.-exp(-uDen*uDen*fd*fd); col=mix(col,uFog,ff);`;

  /* ---------- Ground: a dark survey map, split by the canyon where cash runs short ---------- */
  const canyon = (z: number) => smooth(-58, -72, z) * (1 - smooth(-262, -288, z));
  const groundY = (x: number, z: number) => {
    const ax = Math.abs(x);
    const n = Math.sin(x * 0.11 + z * 0.05) * 1.6 + Math.sin(x * 0.047 - z * 0.083) * 2.4 + Math.sin(x * 0.23 + z * 0.19) * 0.5;
    const base = mix(2.1, 7, smooth(-250, -300, z));
    const hills = smooth(26, 92, ax) * (13 + n * 2.6) + smooth(8, 26, ax) * n * 0.2;
    const cut = canyon(z) * (1 - smooth(13 + n, 30 + n * 2, ax));
    // never let the land rise over the water
    const bed = z < -262 ? bridgeY(-z / DAY) : z < -60 ? Math.min(bridgeY(-z / DAY), roadY(-z / DAY)) : Math.min(roadY(-z / DAY), roadY(-z / DAY + 0.35)), h = base + hills - cut * (24 + n * 0.6);
    return mix(Math.min(h, bed - 0.7), h, smooth(7, 13, ax));
  };
  {
    const g = keep(new THREE.PlaneGeometry(260, 660, small ? 64 : 130, small ? 160 : 300));
    g.rotateX(-Math.PI / 2); g.translate(0, 0, -260);
    const p = g.attributes.position as THREE.BufferAttribute;
    for (let i = 0; i < p.count; i++) p.setY(i, groundY(p.getX(i), p.getZ(i)));
    walk.add(new THREE.Mesh(g, keep(new THREE.ShaderMaterial({
      uniforms: { ...shared, uA: { value: C.green }, uR: { value: C.ember } },
      vertexShader: /* glsl */`varying vec3 vP,vView; void main(){ vP=position; vec4 mv=modelViewMatrix*vec4(position,1.); vView=mv.xyz; gl_Position=projectionMatrix*mv; }`,
      fragmentShader: /* glsl */`uniform vec3 uA,uR,uFog; uniform float uTime,uDen; varying vec3 vP,vView; ${NOISE}
        float iso(float v,float px){ float w=fwidth(v); return (1.-smoothstep(0.,w*px,abs(fract(v-.5)-.5)))*(1.-smoothstep(.3,.9,w)); }
        void main(){
          float n=fbm(vP.xz*.085)*1.7+fbm(vP.xz*.31)*.35; float h=vP.y+n;
          float low=smoothstep(.4,-7.,vP.y); vec3 hue=mix(uA,uR,low);
          float bold=iso(h*.25,1.6);
          float spill=exp(-abs(vP.x)*.17)*(1.-low*.5);
          float wet=smoothstep(.5,.62,fbm(vP.xz*vec2(.16,.05)+4.)); vec3 V=normalize(vView); float gl=pow(1.-abs(V.y),5.);
          vec3 col=vec3(.0032,.0056,.005)+hue*(.002+.012*spill*(.35+wet))+vec3(.05,.085,.07)*gl*wet*.28*(1.-low);
          col+=hue*bold*(.012+.05*spill+.07*low)+hue*spill*spill*.035;
          ${FOG} gl_FragColor=vec4(col,1.);${OUT}}`,
    }))));
  }

  /* ---------- Sky: night, a breath of aurora, and a horizon that can burn or dawn ---------- */
  const skyU = { ...shared, uTop: { value: new THREE.Color() }, uHor: { value: new THREE.Color() }, uAur: { value: 0.5 }, uSun: { value: 0 } };
  const sky = new THREE.Mesh(keep(new THREE.SphereGeometry(1000, 32, 20)), keep(new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false, uniforms: skyU,
    vertexShader: `varying vec3 vD; void main(){ vD=normalize(position); gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
    fragmentShader: /* glsl */`uniform vec3 uTop,uHor; uniform float uAur,uSun,uTime; varying vec3 vD; ${NOISE}
      void main(){ float y=vD.y; float h=pow(1.-clamp(y*1.35+.05,0.,1.),3.4); vec3 col=mix(uTop,uHor,h);
        vec2 q=vec2(vD.x/(abs(vD.z)+.25), y); float cur=fbm(vec2(q.x*2.1+fbm(q*3.+uTime*.02)*1.4, uTime*.03));
        float a=pow(cur,3.)*smoothstep(.02,.2,y)*smoothstep(.78,.2,y)*(.55+.45*vn(vec2(q.x*26.+uTime*.1,y*2.)));
        col+=vec3(.05,.42,.27)*a*uAur;
        vec2 s=vec2(vD.x,(y-.03)*1.45); float sun=exp(-dot(s,s)*9.)*smoothstep(-.2,-.75,vD.z); float core=exp(-dot(s,s)*260.)*smoothstep(-.2,-.75,vD.z); float band=exp(-abs(y-.02)*9.)*smoothstep(.2,-.9,vD.z);
        float wisp=pow(fbm(vec2(q.x*1.6,y*13.)+2.),2.)*smoothstep(.0,.1,y)*smoothstep(.5,.12,y);
        col+=(vec3(.92,.42,.2)*sun*.5+vec3(1.,.78,.5)*core*1.3+vec3(.62,.27,.13)*band*.42+vec3(.85,.42,.26)*wisp*sun*.8)*uSun;
        gl_FragColor=vec4(col,1.);${OUT}}`,
  })));
  scene.add(sky);
  {
    const n = small ? 160 : 320, p = new Float32Array(n * 3), s = new Float32Array(n);
    for (let i = 0; i < n; i++) { const a = rand(i) * 6.283, y = 0.03 + rand(i + 77) * 0.95, r = Math.sqrt(1 - y * y); p.set([Math.cos(a) * r * 960, y * 960, Math.sin(a) * r * 960], i * 3); s[i] = rand(i + 5); }
    const g = keep(new THREE.BufferGeometry()); g.setAttribute('position', new THREE.BufferAttribute(p, 3)); g.setAttribute('aS', new THREE.BufferAttribute(s, 1));
    const m = new THREE.Points(g, keep(new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: shared,
      vertexShader: `attribute float aS; uniform float uTime,uPx; varying float vA; void main(){ vA=(.2+.8*pow(aS,5.))*(.75+.25*sin(uTime*(.6+aS)+aS*60.)); gl_PointSize=uPx*(1.1+1.5*pow(aS,8.)); gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }`,
      fragmentShader: `varying float vA; ${DOT} void main(){ gl_FragColor=vec4(vec3(.85,1.,.95)*vA*dotA(),1.);${OUT}}`,
    })));
    sky.add(m);
  }

  /* ---------- The river of cash, and the second river the plan opens ---------- */
  type River = { body: THREE.Mesh; u: Record<string, { value: number }> };
  function river(plan: 0 | 1, d0: number, d1: number): River {
    const step = 0.1, n = Math.round((d1 - d0) / step), pos: number[] = [], uv: number[] = [], idx: number[] = [], half = 5.4, fn = plan ? bridgeY : roadY;
    for (let i = 0; i <= n; i++) {
      const d = d0 + i * step, y = fn(d);
      pos.push(-half, y, -d * DAY, half, y, -d * DAY); uv.push(-1, d, 1, d);
      if (i < n) { const a = i * 2; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
    }
    const g = keep(new THREE.BufferGeometry());
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx);
    const own = { uShow: { value: d0 }, uDim: { value: 1 } };
    const u = { ...shared, ...own, uA: { value: C.green }, uR: { value: C.ember }, uW: { value: C.pale } };
    const body = new THREE.Mesh(g, keep(new THREE.ShaderMaterial({
      uniforms: u, transparent: true, side: THREE.DoubleSide, depthWrite: false,
      vertexShader: /* glsl */`varying vec2 vU; varying vec3 vView; varying float vY; void main(){ vU=uv; vY=position.y; vec4 mv=modelViewMatrix*vec4(position,1.); vView=mv.xyz; gl_Position=projectionMatrix*mv; }`,
      fragmentShader: /* glsl */`uniform vec3 uA,uR,uW,uFog; uniform float uTime,uShow,uDen,uDim; varying vec2 vU; varying vec3 vView; varying float vY; ${NOISE}
        void main(){ if(vU.y>uShow) discard;
          float ax=abs(vU.x); vec3 hue=mix(uA,uR,smoothstep(.4,-2.2,vY));
          float w=fbm(vec2(vU.x*2.4,vU.y*.7-uTime*.1));
          float a=fbm(vec2(vU.x*4.6+w*3.,vU.y*.8-uTime*.3)), b=fbm(vec2(vU.x*13.-w*4.,vU.y*1.3-uTime*.55));
          float f1=pow(1.-abs(2.*a-1.),8.), f2=pow(1.-abs(2.*b-1.),14.);
          float shore=pow(1.-smoothstep(.2,1.,ax),1.25);
          float head=exp(-2.2*max(0.,uShow-vU.y));
          vec3 col=hue*(.035+.1*shore)+mix(hue,uW,.35)*f1*.5*shore+mix(hue,uW,.6)*f2*.5*shore+uW*head*.7*shore;
          float near=smoothstep(3.,11.,length(vView));
          ${FOG} gl_FragColor=vec4(col*uDim,(shore*.82+f1*.2*shore)*near*uDim);${OUT}}`,
    })));
    body.renderOrder = 1; walk.add(body);
    return { body, u: own };
  }
  const road = river(0, -2, 22.4);
  const bridge = river(1, 5, 46); bridge.body.frustumCulled = false;
  /** Lets the bridge rise or sink to the plan the visitor chose. */
  function reshape(dt: number) {
    if (settled) return;
    const k = o.reduced ? 1 : 1 - Math.exp(-dt * 4.5); settled = true;
    live.forEach((v, i) => { const left = goal[i] - v; live[i] = Math.abs(left) < 200 ? goal[i] : v + left * k; if (live[i] !== goal[i]) settled = false; });
    liveOn.forEach((v, i) => { const left = goalOn[i] - v; liveOn[i] = Math.abs(left) < 0.01 ? goalOn[i] : v + left * k; if (liveOn[i] !== goalOn[i]) settled = false; });
    const p = bridge.body.geometry.attributes.position as THREE.BufferAttribute;
    for (let i = 0; i < p.count; i++) p.setY(i, bridgeY(-p.getZ(i) / DAY));
    p.needsUpdate = true;
    hoops.forEach((g) => { g.userData.y = bridgeY(g.userData.day) + 1.4; });
    names[1].position.y = Math.max(bridgeY(8.8) + 0.4, roadY(10.3) + 4.4); // never over the other name
  }

  /* The safe limit: a thin red sheet you must not sink below */
  const resU = { ...shared, uR: { value: C.ember }, uO: { value: 0 } };
  {
    const g = keep(new THREE.PlaneGeometry(150, 250)); g.rotateX(-Math.PI / 2); g.translate(0, 0, -174);
    walk.add(new THREE.Mesh(g, keep(new THREE.ShaderMaterial({
      uniforms: resU, transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending,
      vertexShader: `varying vec3 vP,vView; void main(){ vP=position; vec4 mv=modelViewMatrix*vec4(position,1.); vView=mv.xyz; gl_Position=projectionMatrix*mv; }`,
      fragmentShader: /* glsl */`uniform vec3 uR; uniform float uO,uTime,uDen; varying vec3 vP,vView; ${NOISE}
        void main(){ float mist=fbm(vP.xz*.07+vec2(uTime*.05,uTime*.11)); float m2=fbm(vP.xz*.2-uTime*.07);
          float side=1.-smoothstep(4.,36.,abs(vP.x)+mist*10.); float end=smoothstep(-298.,-270.,vP.z)*(1.-smoothstep(-78.,-60.,vP.z));
          float fd=length(vView); float a=(pow(mist,3.)*.2+pow(m2,5.)*.22)*side*end*exp(-uDen*uDen*fd*fd)*uO*smoothstep(2.,16.,fd); gl_FragColor=vec4(uR*a,1.);${OUT}}`,
    }))));
  }

  /* ---------- Light for solid things ---------- */
  scene.add(new THREE.HemisphereLight(0xcfe9dd, 0x030806, 0.35));
  const keyLight = new THREE.DirectionalLight(0xf2fff8, 0.4); keyLight.position.set(-18, 30, 22); scene.add(keyLight);
  const shopLight = new THREE.PointLight(0xd9ff9a, 60, 26, 1.1); shopLight.position.set(9.2, 6.5, -8.6); walk.add(shopLight);

  /* ---------- The shop: a small lit room in a dark street ---------- */
  const tint = (g: THREE.BufferGeometry, hex: string) => {
    const c = new THREE.Color(hex), n = g.attributes.position.count, a = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) { a[i * 3] = c.r; a[i * 3 + 1] = c.g; a[i * 3 + 2] = c.b; }
    g.setAttribute('color', new THREE.BufferAttribute(a, 3)); return g;
  };
  const box = (w: number, h: number, d: number, x: number, y: number, z: number, hex: string, rx = 0) => {
    const g = new THREE.BoxGeometry(w, h, d); if (rx) g.rotateX(rx); g.translate(x, y, z); return tint(g, hex);
  };
  function stall(rich: boolean) {
    const p: THREE.BufferGeometry[] = [
      box(7, 0.35, 5.4, 0, 0.18, 0, '#6f8f82'), box(7, 5, 0.16, 0, 2.7, -2.4, '#3d5a4e'), box(0.16, 5, 4.8, -3.4, 2.7, 0, '#48685b'), box(0.16, 5, 4.8, 3.4, 2.7, 0, '#48685b'),
      box(7.5, 0.18, 5.5, 0, 5.3, -0.05, '#42574e'), box(5.2, 1.15, 0.9, 0, 0.95, 1.6, '#7c9f90'), box(5.5, 0.08, 1.1, 0, 1.56, 1.6, '#f3fff9'),
    ];
    for (let i = 0; i < 14; i++) p.push(box(0.5, 0.05, 2.5, -3.28 + i * 0.505, 4.66, 3.35, i % 2 ? '#e9fff5' : '#1c8f60', 0.36));
    if (rich) {
      const cols = ['#bfe8d4', '#f1e3c4', '#8fd0b2', '#e8fff4', '#d8b98a', '#5fae8b'];
      for (let r = 0; r < 3; r++) {
        p.push(box(6.5, 0.05, 0.95, 0, 1.86 + r * 0.82, -1.85, '#9fbcb0'));
        for (let i = 0; i < 15; i++) { const g = new THREE.CylinderGeometry(0.17, 0.17, 0.8, 14); g.rotateX(Math.PI / 2); g.translate(-2.95 + i * 0.42, 2.08 + r * 0.82, -1.85); p.push(tint(g, cols[(i * 2 + r * 3) % 6])); if (i % 2) { const g2 = g.clone(); g2.translate(-0.21, 0.3, 0); p.push(tint(g2, cols[(i + r) % 6])); } }
      }
      for (let i = 0; i < 6; i++) for (let k = 0; k <= i % 3; k++) p.push(box(0.72, 0.09, 0.62, -2.1 + i * 0.84, 1.66 + k * 0.1, 1.6, cols[(i + k) % 6]));
      for (const s of [-1, 1]) { const g = new THREE.CylinderGeometry(0.045, 0.045, 4.2, 8); g.translate(s * 3.3, 2.1, 4.35); p.push(tint(g, '#9fbcb0')); }
    } else for (let i = 0; i < 9; i++) p.push(box(0.5, 0.3 + rand(i) * 0.5, 0.5, -2.2 + i * 0.55, 1.9 + rand(i + 4) * 0.4, -1.4, i % 2 ? '#a8cdbc' : '#d9c8a2'));
    const g = keep(mergeGeometries(p.map((x) => (x.index ? x.toNonIndexed() : x)))!); p.forEach((x) => x.dispose());
    return g;
  }
  const glassy = keep(new THREE.MeshStandardMaterial({ vertexColors: true, color: '#59675f', roughness: 0.4, metalness: 0.25, envMapIntensity: 0.5 }));
  const lampMat = keep(new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: shared,
    vertexShader: `varying vec2 vU; varying float vF; void main(){ vU=uv;
      #ifdef USE_INSTANCING
      vec4 mv=modelViewMatrix*instanceMatrix*vec4(position,1.);
      #else
      vec4 mv=modelViewMatrix*vec4(position,1.);
      #endif
      vF=length(mv.xyz); gl_Position=projectionMatrix*mv; }`,
    fragmentShader: `uniform float uDen; varying vec2 vU; varying float vF; void main(){ vec2 p=(vU-vec2(.5,.82))*vec2(1.7,1.15); float a=exp(-dot(p,p)*3.4)*smoothstep(0.,.1,vU.x)*smoothstep(1.,.9,vU.x)*smoothstep(0.,.25,vU.y); gl_FragColor=vec4(vec3(1.,.66,.32)*a*.62*exp(-uDen*uDen*vF*vF),1.);${OUT}}`,
  }));
  const lampGeo = keep(new THREE.PlaneGeometry(6.6, 4.4)); lampGeo.translate(0, 2.9, -1.25);
  const edgeMat = keep(new THREE.LineBasicMaterial({ color: '#b9ffdf', transparent: true, opacity: 0.12, blending: THREE.AdditiveBlending, depthWrite: false }));
  const hero = new THREE.Group();
  {
    const g = stall(true);
    hero.add(new THREE.Mesh(g, glassy), new THREE.Mesh(lampGeo, lampMat), new THREE.LineSegments(keep(new THREE.EdgesGeometry(g, 30)), edgeMat));
    const t = keep(tex(1400, 260, (x) => { x.textAlign = 'center'; x.textBaseline = 'middle'; x.shadowColor = 'rgba(201,255,74,.5)'; x.shadowBlur = 20; x.fillStyle = '#eaffcf'; fit(x, o.text.shop, 150, 1240, 600); x.fillText(o.text.shop, 700, 140);  }));
    const sign = new THREE.Mesh(keep(new THREE.PlaneGeometry(6.9, 1.28)), keep(new THREE.MeshBasicMaterial({ map: t, transparent: true, depthWrite: false }))); sign.position.set(0, 6.28, 2.42); sign.renderOrder = 4; hero.add(sign);
  }
  hero.position.set(10.5, 2.3, -12); hero.rotation.y = -0.62; hero.scale.setScalar(1.12); walk.add(hero);
  {
    const g = stall(false), spots: [number, number, number][] = [];
    for (let i = 0; i < 2; i++) { spots.push([-25 - rand(i) * 3, -20 - i * 11, Math.PI / 2 - 0.3 + rand(i + 9) * 0.3]); spots.push([13 + rand(i + 3) * 2, -27 - i * 10, -Math.PI / 2 + rand(i + 6) * 0.3]); }
    for (let i = 0; i < 12; i++) for (const s of [-1, 1]) spots.push([s * (12.5 + rand(i * 3 + s) * 2.5), -298 - i * 11.5 - rand(i) * 3, -s * Math.PI / 2 + (rand(i + s) - 0.5) * 0.3]);
    const im = new THREE.InstancedMesh(g, glassy, spots.length), lamps = new THREE.InstancedMesh(lampGeo, lampMat, spots.length), q = new THREE.Object3D();
    spots.forEach(([x, z, r], i) => {
      q.position.set(x, groundY(x, z) - 0.2, z); q.rotation.set(0, r, 0); q.scale.setScalar(0.95 + rand(i) * 0.25); q.updateMatrix(); im.setMatrixAt(i, q.matrix); lamps.setMatrixAt(i, q.matrix);
    });
    im.frustumCulled = lamps.frustumCulled = false; keep(im); keep(lamps); walk.add(im, lamps);
  }

  await breathe(); if (gone()) { renderer.dispose(); return null; }

  /* The town: dark towers, small honest windows. The far one wakes up at the end */
  const townU = { ...shared, uWake: { value: 0 } };
  {
    const list: [number, number, number, number, number][] = [];
    const put = (x: number, z: number, w: number, h: number, d: number, i: number) => { list.push([x, z, w, h, d]); if (rand(i + 400) > 0.45) list.push([x + (rand(i) - 0.5) * w * 0.3, z, w * 0.55, h * (1.12 + rand(i + 8) * 0.3), d * 0.55]); };
    for (let i = 0; i < (small ? 46 : 90); i++) { const s = i % 2 ? 1 : -1; put(s * (34 + rand(i) * 58), 2 - rand(i + 50) * 66, 5 + rand(i + 20) * 7, 7 + rand(i + 7) * 20, 5 + rand(i + 31) * 6, i); }
    for (let i = 0; i < (small ? 90 : 190); i++) { const s = i % 2 ? 1 : -1; put(s * (23 + Math.pow(rand(i + 90), 1.4) * 78), -292 - rand(i + 150) * 200, 5 + rand(i + 11) * 8, 8 + Math.pow(rand(i + 70), 2) * 46, 5 + rand(i + 5) * 7, i + 200); }
    const g = keep(new THREE.BoxGeometry(1, 1, 1)); g.translate(0, 0.5, 0);
    const im = new THREE.InstancedMesh(g, keep(new THREE.ShaderMaterial({
      uniforms: townU,
      vertexShader: /* glsl */`varying vec3 vW,vN,vView; varying float vId;
        void main(){ vec4 w=instanceMatrix*vec4(position,1.); vW=w.xyz; vN=normalize(mat3(instanceMatrix)*normal); vId=fract(instanceMatrix[3][0]*.37+instanceMatrix[3][2]*.13); vec4 mv=viewMatrix*w; vView=mv.xyz; gl_Position=projectionMatrix*mv; }`,
      fragmentShader: /* glsl */`uniform vec3 uFog; uniform float uTime,uDen,uWake; varying vec3 vW,vN,vView; varying float vId; ${NOISE}
        void main(){ float side=1.-step(.5,abs(vN.y)); vec2 c=vec2(abs(vN.x)>.5?vW.z:vW.x,vW.y)/vec2(.82,1.18); vec2 id=floor(c), f=fract(c);
          float fw=max(fwidth(c.x),fwidth(c.y)); float aa=fw*.9+.02;
          float w=smoothstep(.3-aa,.3+aa,f.x)*smoothstep(.7+aa,.7-aa,f.x)*smoothstep(.34-aa,.34+aa,f.y)*smoothstep(.72+aa,.72-aa,f.y)*side;
          float far=smoothstep(-270.,-300.,vW.z); float occ=mix(.3,mix(.05,.46,uWake),far)*(.35+1.3*vn(vec2(id.y*.23,vId*40.)));
          float r=hh(id+vId*91.), on=step(1.-occ,r), b=.18+1.1*pow(hh(id.yx+vId*13.),4.);
          vec3 lamp=mix(vec3(1.,.8,.52),vec3(.62,1.,.84),step(.62,hh(id+vId*7.)));
          float blur=smoothstep(.4,1.1,fw); vec3 lit=lamp*mix(w*on*b,occ*.06,blur)*1.15;
          vec3 base=vec3(.004,.0075,.0065)*(1.1+vN.x*.45+vN.z*.35)+vec3(.004,.02,.014)*smoothstep(18.,-2.,vW.y);
          vec3 col=base+lit; ${FOG} gl_FragColor=vec4(col,1.);${OUT}}`,
    })), list.length);
    const q = new THREE.Object3D();
    list.forEach(([x, z, w, h, d], i) => { q.position.set(x, groundY(x, z) - 3, z); q.scale.set(w, h, d); q.updateMatrix(); im.setMatrixAt(i, q.matrix); });
    im.frustumCulled = false; keep(im); walk.add(im);
  }

  /* ---------- Coins: struck metal, few of them ---------- */
  const COINS = small ? 22 : 34, FALL = small ? 16 : 30;
  const coins = (() => {
    const emboss = (paint: (g: CanvasRenderingContext2D, up: string, down: string) => void, up: string, down: string, srgb: boolean) => {
      const t = keep(tex(512, 512, (g) => {
        g.fillStyle = down; g.fillRect(0, 0, 512, 512); g.strokeStyle = up; g.lineWidth = 7; g.beginPath(); g.arc(256, 256, 218, 0, 7); g.stroke();
        for (let i = 0; i < 60; i++) { const a = (i / 60) * 6.283; g.fillStyle = up; g.beginPath(); g.arc(256 + Math.cos(a) * 236, 256 + Math.sin(a) * 236, 5, 0, 7); g.fill(); }
        paint(g, up, down);
      }));
      if (!srgb) t.colorSpace = THREE.NoColorSpace;
      return t;
    };
    const glyph = (g: CanvasRenderingContext2D, up: string) => { g.fillStyle = up; g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = `700 300px "Anek Mini", ${FONT}`; const m = g.measureText('৳'); g.fillText('৳', 256, 256 + (m.actualBoundingBoxAscent - m.actualBoundingBoxDescent) / 2); };
    const bump = emboss(glyph, '#fff', '#555', false), map = emboss(glyph, '#fff3d4', '#b59a62', true);
    const face = keep(new THREE.MeshStandardMaterial({ map, bumpMap: bump, bumpScale: 5, metalness: 1, roughness: 0.3, envMapIntensity: 2.1 }));
    const rim = keep(new THREE.MeshStandardMaterial({ color: '#d9bd80', metalness: 1, roughness: 0.2, envMapIntensity: 2.1 }));
    const L = [[0.52, 0.05], [0.535, 0.072], [0.6, 0.072], [0.625, 0.05], [0.625, -0.05], [0.6, -0.072], [0.535, -0.072], [0.52, -0.05]].map(([x, y]) => new THREE.Vector2(x, y));
    const seg = small ? 32 : 56, side = new THREE.LatheGeometry(L, seg), top = new THREE.CircleGeometry(0.525, seg), bot = new THREE.CircleGeometry(0.525, seg);
    top.rotateX(-Math.PI / 2); top.translate(0, 0.05, 0); bot.rotateZ(Math.PI); bot.rotateX(Math.PI / 2); bot.translate(0, -0.05, 0);
    const g = keep(mergeGeometries([side, top, bot], true)!); side.dispose(); top.dispose(); bot.dispose(); rim.side = THREE.DoubleSide;
    const im = new THREE.InstancedMesh(g, [rim, face, face], COINS + FALL); im.frustumCulled = false; keep(im); walk.add(im); return im;
  })();

  await breathe(); if (gone()) { renderer.dispose(); return null; }

  /* ---------- Records arriving: SMS, bill, voice, khata, as sheets of glass ---------- */
  const sheet = (draw: (g: CanvasRenderingContext2D) => void) => keep(tex(760, 440, (g) => {
    const r = (k: number) => { g.beginPath(); g.roundRect(6 + k, 6 + k, 748 - k * 2, 428 - k * 2, 46 - k); };
    const bg = g.createLinearGradient(0, 0, 760, 440); bg.addColorStop(0, 'rgba(38,66,56,.92)'); bg.addColorStop(1, 'rgba(10,22,17,.88)'); g.fillStyle = bg; r(0); g.fill();
    const ed = g.createLinearGradient(0, 0, 760, 440); ed.addColorStop(0, 'rgba(255,255,255,.75)'); ed.addColorStop(0.4, 'rgba(255,255,255,.14)'); ed.addColorStop(1, 'rgba(160,255,210,.4)'); g.strokeStyle = ed; g.lineWidth = 3; r(1); g.stroke();
    g.textBaseline = 'alphabetic'; draw(g);
  }));
  const line = (g: CanvasRenderingContext2D, a: string, b: string, dot: string) => {
    g.fillStyle = dot; g.beginPath(); g.arc(84, 92, 22, 0, 7); g.fill(); g.fillStyle = 'rgba(230,255,243,.72)'; g.font = `500 40px ${FONT}`; g.fillText(a, 124, 106);
    g.fillStyle = '#fff'; fit(g, b, 108, 640, 600); g.fillText(b, 60, 290);
    g.fillStyle = 'rgba(230,255,243,.2)'; g.fillRect(60, 350, 420, 8); g.fillRect(60, 374, 260, 8);
  };
  const cardMats = [
    sheet((g) => line(g, o.text.smsSub, o.text.sms, '#ff5fa0')), sheet((g) => line(g, o.text.billSub, o.text.bill, '#f3c77a')),
    sheet((g) => { g.fillStyle = 'rgba(230,255,243,.72)'; g.font = `500 40px ${FONT}`; g.fillText(o.text.voice, 60, 106); for (let i = 0; i < 46; i++) { const h = 14 + Math.abs(Math.sin(i * 0.9) * Math.sin(i * 0.23 + 1)) * 190; g.fillStyle = i < 30 ? '#5cf0ad' : 'rgba(230,255,243,.35)'; g.beginPath(); g.roundRect(60 + i * 14, 260 - h / 2, 6, h, 3); g.fill(); } }),
    sheet((g) => { g.fillStyle = 'rgba(230,255,243,.72)'; g.font = `500 40px ${FONT}`; g.fillText(o.text.khata, 60, 106); g.strokeStyle = 'rgba(230,255,243,.16)'; g.lineWidth = 2; for (let i = 0; i < 5; i++) { g.beginPath(); g.moveTo(60, 180 + i * 52); g.lineTo(700, 180 + i * 52); g.stroke(); } g.strokeStyle = '#fff'; g.lineWidth = 4; for (let i = 0; i < 4; i++) { g.beginPath(); for (let x = 0; x < 330 - i * 40; x += 5) g.lineTo(70 + x, 164 + i * 52 + Math.sin(x * 0.13 + i * 2) * 9 + Math.sin(x * 0.31) * 5); g.stroke(); g.beginPath(); for (let x = 0; x < 90; x += 5) g.lineTo(590 + x, 164 + i * 52 + Math.sin(x * 0.2 + i) * 9); g.stroke(); } }),
  ].map((m) => keep(new THREE.MeshBasicMaterial({ map: m, transparent: true, side: THREE.DoubleSide, depthWrite: false, toneMapped: false })));
  const cardGeo = keep(new THREE.PlaneGeometry(4, 2.32));
  const cards = Array.from({ length: small ? 7 : 11 }, (_, i) => { const m = new THREE.Mesh(cardGeo, cardMats[i % 4]); m.renderOrder = 5; walk.add(m); return m; });

  /* ---------- Three hoops over the new river: the three steps of the plan ---------- */
  const hoopMat = keep(new THREE.MeshStandardMaterial({ color: '#e8fff4', metalness: 1, roughness: 0.16, emissive: '#4dffb0', emissiveIntensity: 0.5, envMapIntensity: 1.6 }));
  const hoops = [8, 10.8, 13.6].map((d, i) => {
    const g = new THREE.Group();
    g.add(new THREE.Mesh(keep(new THREE.TorusGeometry(6.6, 0.055, 12, 160)), hoopMat));
    const fine = new THREE.Mesh(keep(new THREE.TorusGeometry(7.05, 0.014, 6, 160)), hoopMat); fine.position.z = 0.2; g.add(fine);
    const t = keep(tex(1024, 200, (c) => { c.textAlign = 'center'; c.textBaseline = 'middle'; c.shadowColor = 'rgba(0,8,5,.95)'; c.shadowBlur = 26; c.fillStyle = '#fff'; fit(c, o.text.steps[i], 100, 960, 600); c.fillText(o.text.steps[i], 512, 104); c.fillText(o.text.steps[i], 512, 104); }));
    const lab = new THREE.Mesh(keep(new THREE.PlaneGeometry(7.6, 1.48)), keep(new THREE.MeshBasicMaterial({ map: t, transparent: true, depthWrite: false }))); lab.position.y = 8.2; lab.renderOrder = 6; g.add(lab);
    g.position.set(0, bridgeY(d) + 1.4, -d * DAY); g.userData.y = g.position.y; g.userData.day = d; walk.add(g);
    return g;
  });

  /* ---------- The names of the two rivers, seen from the side: do nothing, or take the plan ---------- */
  const names = [o.text.before, o.text.after].map((s, i) => {
    const t = keep(tex(900, 190, (c) => { c.textBaseline = 'middle'; c.textAlign = 'center'; fit(c, s, 92, 700, 650); const w = c.measureText(s).width + 110; c.fillStyle = i ? 'rgba(3,40,24,.92)' : 'rgba(52,8,6,.92)'; c.beginPath(); c.roundRect(450 - w / 2, 18, w, 154, 77); c.fill(); c.strokeStyle = i ? '#7dffc0' : '#ff8a7a'; c.lineWidth = 4; c.stroke(); c.fillStyle = i ? '#d9ffec' : '#ffd8d1'; c.fillText(s, 450, 100); }));
    const m = new THREE.Mesh(keep(new THREE.PlaneGeometry(12, 2.53)), keep(new THREE.MeshBasicMaterial({ map: t, transparent: true, depthWrite: false, depthTest: false, fog: false, toneMapped: false }))); m.renderOrder = 7; m.visible = false;
    m.position.set(...(i ? [0, bridgeY(8.8) + 0.4, -8.8 * DAY] : [0, roadY(10.3) + 0.6, -10.3 * DAY]) as [number, number, number]); walk.add(m); return m;
  });

  /* ---------- The loan stone that turns around ---------- */
  const slab = new THREE.Group();
  {
    const side = (big: string, sub: string, hue: string, deep: string) => keep(tex(820, 1160, (g) => {
      const bg = g.createLinearGradient(0, 0, 300, 1160); bg.addColorStop(0, deep); bg.addColorStop(1, '#030706'); g.fillStyle = bg; g.fillRect(0, 0, 820, 1160);
      const gl = g.createRadialGradient(410, 500, 20, 410, 500, 560); gl.addColorStop(0, `${hue}3a`); gl.addColorStop(1, `${hue}00`); g.fillStyle = gl; g.fillRect(0, 0, 820, 1160);
      g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = '#fff'; fit(g, big, 300, 700, 600); g.fillText(big, 410, 530);
      g.fillStyle = hue; g.fillRect(350, 700, 120, 4); fit(g, sub, 66, 680, 500); g.fillText(sub, 410, 790);
    }));
    const face = (m: THREE.Texture) => keep(new THREE.MeshStandardMaterial({ map: m, emissive: '#ffffff', emissiveMap: m, emissiveIntensity: 0.5, roughness: 0.12, metalness: 0.2, envMapIntensity: 1.2 }));
    const stone = new THREE.Mesh(keep(new RoundedBoxGeometry(7.2, 10.2, 0.6, 4, 0.12)), keep(new THREE.MeshStandardMaterial({ color: '#0b1512', roughness: 0.14, metalness: 0.85, envMapIntensity: 1.8 })));
    const plane = keep(new THREE.PlaneGeometry(6.96, 9.96)), f = new THREE.Mesh(plane, face(side(o.text.flat, o.text.flatSub, '#7dffc4', '#0c2a1f'))), b = new THREE.Mesh(plane, face(side(o.text.real, o.text.realSub, '#ff8a7a', '#31100d')));
    f.position.z = 0.306; b.position.z = -0.306; b.rotation.y = Math.PI; slab.add(stone, f, b);
  }
  slab.position.set(6.6, bridgeY(SLAB_DAY) + 7.6, -SLAB_DAY * DAY); walk.add(slab);

  /* ---------- The passport gate: a QR that opens ---------- */
  const gate = new THREE.Group(), gy = bridgeY(GATE_DAY) + 7.2;
  gate.position.set(0, gy, -GATE_DAY * DAY); walk.add(gate);
  const ring1 = new THREE.Mesh(keep(new THREE.TorusGeometry(10, 0.11, 14, 200)), keep(new THREE.MeshStandardMaterial({ color: '#e9ffc2', metalness: 1, roughness: 0.18, emissive: '#b9f04a', emissiveIntensity: 0.28, envMapIntensity: 2 })));
  const ring2 = new THREE.Mesh(keep(new THREE.TorusGeometry(11.2, 0.025, 8, 200)), hoopMat);
  gate.add(ring1, ring2);
  const ticks = new THREE.InstancedMesh(keep(new THREE.BoxGeometry(0.05, 0.7, 0.05)), hoopMat, 120);
  { const q = new THREE.Object3D(); for (let i = 0; i < 120; i++) { const a = (i / 120) * Math.PI * 2; q.position.set(Math.cos(a) * 12, Math.sin(a) * 12, 0); q.rotation.z = a + Math.PI / 2; q.scale.y = i % 10 ? 0.45 : 1.3; q.updateMatrix(); ticks.setMatrixAt(i, q.matrix); } keep(ticks); gate.add(ticks); }
  const qr: [number, number][] = [];
  for (let r = 0; r < 25; r++) for (let c = 0; c < 25; c++) {
    const corner = (r < 8 && c < 8) || (r < 8 && c > 16) || (r > 16 && c < 8), rr = r > 16 ? 24 - r : r, cc = c > 16 ? 24 - c : c;
    const on = corner ? (rr < 7 && cc < 7 && (rr === 0 || rr === 6 || cc === 0 || cc === 6 || (rr > 1 && rr < 5 && cc > 1 && cc < 5))) : rand(r * 31 + c * 17) > 0.54;
    if (on) qr.push([c - 12, 12 - r]);
  }
  const qrMesh = new THREE.InstancedMesh(keep(new RoundedBoxGeometry(0.46, 0.46, 0.16, 2, 0.05)), keep(new THREE.MeshStandardMaterial({ color: '#eafff5', emissive: '#8dffcb', emissiveIntensity: 0.3, roughness: 0.22, metalness: 0.5, envMapIntensity: 1.4 })), qr.length);
  qrMesh.frustumCulled = false; keep(qrMesh); gate.add(qrMesh);

  /* ---------- Act two: the ribbon and what hangs on it. Built later, in the background ---------- */
  const F = new THREE.Vector3(0, 330, -700);
  const forms = createForms({ scene, small, cash: o.cash, reserve: o.reserve, time: shared.uTime, keep, breathe: async () => { await breathe(); if (gone() || dead) throw new Error('gone'); }, warm: (x) => warm(x) }, F);

  /* ---------- Camera route: passes through every key without stopping at any ---------- */
  type Key = { t: number; p: number[]; l: number[]; side: number; day: number };
  const fk = (t: number, dx: number, dy: number, dz: number, side: number, lift = 0): Key => { const c = forms.centre(Math.min(13, Math.round(t))); return { t, p: [c.x + dx, c.y + dy - lift, c.z + dz], l: [c.x, c.y - lift, c.z], side, day: 28 }; }; // lift raises the shape on screen
  const K: Key[] = [
    { t: 0, p: [-5, 7.6, 12.4], l: [6.6, 5.2, -13], side: 1, day: 0 },
    { t: 1, p: [-1.4, 10.4, -6], l: [0.6, 3.2, -58], side: 0.8, day: 1.6 },
    { t: 1.55, p: [-3, 12.2, -26], l: [0, -1, -80], side: 0, day: 4.4 },
    { t: 2, p: [-25, 14.5, -52], l: [1, -7, -71], side: -0.8, day: 6 },
    { t: 2.5, p: [-2.4, -3.4, -84], l: [1, -10, -126], side: -0.2, day: 10 },
    { t: 3, p: [13.5, 12.6, -70], l: [-1.5, 5.6, -112], side: 1, day: 10 },
    { t: 3.55, p: [0.6, 9.8, -118], l: [0, 6.6, -170], side: 0.3, day: 14 },
    { t: 4, p: [-1.4, 9.8, -186], l: [5.0, 9.4, -206], side: 0.9, day: 17 },
    { t: 4.5, p: [-1, 11.4, -206], l: [0, 12, -250], side: 0, day: 20 },
    { t: 5, p: [0, 12.6, -222], l: [0, 13, -258], side: -1, day: 22 },
    { t: 5.55, p: [0, 12.8, -266], l: [0, 13, -320], side: 0, day: 24 },
    { t: 6, p: [0, 14.2, -298], l: [0, 17.5, -420], side: 0, day: 25 },
    { t: 6.45, p: [0, 78, -390], l: [0, 150, -640], side: 0.2, day: 28 },
    fk(7, -13, 7, 64, 1), fk(8, 0, 13, 66, 0), fk(9, 8, 19, 64, 1.75), fk(10, -15, 4, 62, 1), fk(11, 9, 5, 76, 0, 4), fk(12, 15, 3, 62, -1), fk(13, 0, 2, 66, 0), fk(13.4, 0, 1, 66, 0),
  ];
  const chan = K.map((k) => [...k.p, ...k.l, k.side, k.day]);
  const tan = chan.map((c, i) => c.map((_, j) => {
    const a = Math.max(0, i - 1), b = Math.min(K.length - 1, i + 1), dt = K[b].t - K[a].t;
    const l = i ? (c[j] - chan[a][j]) / (K[i].t - K[a].t) : 0, r = i < K.length - 1 ? (chan[b][j] - c[j]) / (K[b].t - K[i].t) : 0;
    return l * r <= 0 ? 0 : Math.sign(l) * Math.min(Math.abs((chan[b][j] - chan[a][j]) / dt), 2.4 * Math.min(Math.abs(l), Math.abs(r))); // no overshoot into the land
  }));
  const pos = new THREE.Vector3(), look = new THREE.Vector3(), v8 = new Array<number>(8).fill(0);
  let side = 1, day = 0;
  function route(t: number) {
    let i = 0; while (i < K.length - 2 && t > K[i + 1].t) i++;
    const h = K[i + 1].t - K[i].t, s = clamp((t - K[i].t) / h), s2 = s * s, s3 = s2 * s;
    for (let j = 0; j < 8; j++) v8[j] = (2 * s3 - 3 * s2 + 1) * chan[i][j] + (s3 - 2 * s2 + s) * h * tan[i][j] + (3 * s2 - 2 * s3) * chan[i + 1][j] + (s3 - s2) * h * tan[i + 1][j];
    pos.set(v8[0], v8[1], v8[2]); look.set(v8[3], v8[4], v8[5]); side = v8[6]; day = v8[7];
  }

  /* ---------- Per-frame staging ---------- */
  const q = new THREE.Object3D(), tmp = new THREE.Color(), col = (h: string) => new THREE.Color(h);
  const night = col('#030a08'), blood = col('#0d0302'), dawn = col('#1c1a15'), space = col('#010403');
  const topN = col('#010303'), topD = col('#04140f'), horN = col('#05241a'), horR = col('#3a0d08'), horD = col('#2a2a22'), horS = col('#021410');
  q.rotation.order = 'YXZ';
  function stage(t: number, time: number) {
    shared.uTime.value = time;
    const up = smooth(6.3, 6.95, t);
    walk.visible = up < 0.999;
    const red = smooth(1.5, 2.1, t) * (1 - smooth(2.6, 3.1, t)), deep = smooth(2.1, 2.45, t) * (1 - smooth(2.6, 2.9, t)), light = smooth(5.3, 6.05, t) * (1 - up);
    fog.color.copy(tmp.copy(night).lerp(blood, red).lerp(dawn, light).lerp(space, up)); fog.density = mix(mix(0.0105, 0.016, deep), 0.0056, smooth(5.3, 6.05, t)); shared.uDen.value = fog.density;
    skyU.uTop.value.copy(topN).lerp(topD, light).lerp(space, up); skyU.uHor.value.copy(horN).lerp(horR, red).lerp(horD, light).lerp(horS, up);
    skyU.uAur.value = mix(0.62, 0.1, Math.max(red, light)) + up * 0.1; skyU.uSun.value = smooth(5.3, 6.05, t) * (1 - smooth(6.15, 6.75, t)); townU.uWake.value = smooth(5.4, 6.3, t);
    forms.stage(t, time, W / H < 0.95);
    if (!walk.visible) return;

    road.u.uShow.value = mix(3.2, 23, smooth(0.15, 1.4, t)); const gone = smooth(3.14, 3.42, t); road.u.uDim.value = 1 - gone; road.body.visible = gone < 0.999;
    names.forEach((m, i) => { const k = smooth(2.8, 2.98, t) * (1 - smooth(3.08, 3.24, t)); m.visible = k > 0.01; (m.material as THREE.MeshBasicMaterial).opacity = k * (i ? 1 : 0.95); m.quaternion.copy(camera.quaternion); if (!i) { const d = W / H < 0.95 ? 12.4 : 10.3; m.position.set(0, roadY(d) + 0.6, -d * DAY); } });
    bridge.u.uShow.value = mix(5, 46, smooth(2.5, 4, t)); bridge.body.visible = t > 2.45;
    resU.uO.value = smooth(1.35, 1.9, t) * (1 - 0.55 * smooth(2.8, 3.3, t)) * (1 - smooth(3.7, 4.3, t));
    hoops.forEach((g, i) => { const k = smooth(2.55 + i * 0.14, 2.98 + i * 0.14, t) * liveOn[i]; g.visible = k > 0.001; g.scale.setScalar(0.7 + 0.3 * k); g.position.y = g.userData.y - (1 - k) * 14; g.rotation.y = (1 - k) * 1.2; });

    slab.rotation.y = mix(-0.2, Math.PI - 0.3, smooth(3.6, 3.97, t)); slab.position.y = bridgeY(SLAB_DAY) + 7.6 + Math.sin(time * 0.7) * 0.14; slab.visible = t > 2.9 && t < 5;
    ring2.rotation.z = -time * 0.05; ticks.rotation.z = time * 0.03 + t * 0.6;
    const open = smooth(4.98, 5.45, t); gate.visible = t > 3;
    if (gate.visible) {
      qr.forEach(([x, y], i) => {
        const r = rand(i), a = Math.atan2(y, x), k = smooth(r * 0.25, 0.75 + r * 0.25, open), far = k * (9 + r * 18);
        q.position.set(x * 0.5 + Math.cos(a) * far, y * 0.5 + Math.sin(a) * far, Math.sin(time * 0.9 + x * 0.5 + y * 0.3) * 0.12 + k * (r - 0.3) * 18);
        q.rotation.set(k * r * 4, k * 3 * (r - 0.5), 0); q.scale.setScalar(1 - k * 0.55); q.updateMatrix(); qrMesh.setMatrixAt(i, q.matrix);
      });
      qrMesh.instanceMatrix.needsUpdate = true;
    }

    for (let i = 0; i < COINS; i++) {
      const early = i < COINS * 0.45, d = early ? 0.25 + (i / (COINS * 0.45)) * 5 : 23.5 + ((i - COINS * 0.45) / (COINS * 0.55)) * 12;
      const s = i % 2 ? 1 : -1, y = (early ? roadY(d) : bridgeY(d)) + 1.25 + rand(i + 3) * 1.7 + Math.sin(time * 0.8 + i) * 0.16;
      q.position.set(s * (1 + rand(i) * 2.2), y, -d * DAY); q.rotation.set(Math.PI / 2 + Math.sin(time * 0.6 + i * 2) * 0.22, time * 0.55 + i * 1.3, 0);
      q.scale.setScalar((early ? 0.82 : smooth(5.2, 5.8, t)) * (0.75 + rand(i + 9) * 0.35)); q.updateMatrix(); coins.setMatrixAt(i, q.matrix);
    }
    const falling = smooth(1.3, 1.8, t) * (1 - smooth(2.2, 2.45, t));
    for (let i = 0; i < FALL; i++) {
      const u = (time * (0.1 + rand(i) * 0.08) + rand(i + 5)) % 1;
      q.position.set((rand(i + 40) - 0.5) * 9, mix(5, -24, u * u), -66 - u * 16 - rand(i + 60) * 14); q.rotation.set(time * 1.1 + i, i + time * 0.5, time * 0.8); q.scale.setScalar(falling * 0.9 * smooth(0, 0.08, u)); q.updateMatrix(); coins.setMatrixAt(COINS + i, q.matrix);
    }
    coins.instanceMatrix.needsUpdate = true;

    const fly = smooth(0.12, 0.6, t) * (1 - smooth(1.45, 1.8, t));
    cards.forEach((m, i) => {
      m.visible = fly > 0.01; if (!m.visible) return;
      const u = (time * 0.05 + i / cards.length) % 1, s = i % 2 ? 1 : -1, d = 1.9 + (i * 0.618 % 1) * 3.4, e = u * u * (3 - 2 * u);
      m.position.set(mix(s * 12, s * 0.6, e), mix(groundY(12, -d * DAY) + 4.4, roadY(d) + 0.2, e) + Math.sin(u * Math.PI) * 4.4, -d * DAY - e * 8);
      m.rotation.set(-e * 0.75, s * (1 - e) * 0.55, s * (1 - e) * 0.06); m.scale.setScalar(mix(1.1, 0.12, Math.pow(u, 6)) * smooth(0, 0.1, u) * fly);
    });
    shopLight.intensity = 60 + Math.sin(time * 1.3) * 2.5;
  }

  /* ---------- Drawing ---------- */
  let composer: EffectComposer | null = null, bloom: UnrealBloomPass | null = null, W = 1, H = 1;
  const grade = new ShaderPass({
    uniforms: { tDiffuse: { value: null }, uT: { value: 0 } },
    vertexShader: `varying vec2 vU; void main(){ vU=uv; gl_Position=vec4(position.xy,0.,1.); }`,
    // a little lens: soft colour split at the edges, darker corners, fine film grain (it also hides banding in the dark)
    fragmentShader: /* glsl */`uniform sampler2D tDiffuse; uniform float uT; varying vec2 vU;
      void main(){ vec2 d=vU-.5; float r=dot(d,d); vec2 o=d*r*.011; vec3 c=vec3(texture2D(tDiffuse,vU+o).r,texture2D(tDiffuse,vU).g,texture2D(tDiffuse,vU-o).b);
        c*=1.-smoothstep(.14,.62,r)*.5; float g=fract(sin(dot(gl_FragCoord.xy+uT,vec2(12.9898,78.233)))*43758.5453); c+=(g-.5)*.02; gl_FragColor=vec4(c,1.); }`,
  });
  if (!small) {
    const rt = new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, samples: 4 });
    composer = new EffectComposer(renderer, rt); composer.addPass(new RenderPass(scene, camera));
    bloom = new UnrealBloomPass(new THREE.Vector2(4, 4), 0.42, 0.75, 0.6); composer.addPass(bloom); composer.addPass(new OutputPass()); composer.addPass(grade);
  }
  const resize = () => {
    W = canvas.clientWidth || 1; H = canvas.clientHeight || 1;
    renderer.setPixelRatio(dpr); renderer.setSize(W, H, false); composer?.setPixelRatio(dpr); composer?.setSize(W, H);
    shared.uPx.value = dpr * clamp(H / 900, 0.8, 1.3);
    camera.aspect = W / H; camera.fov = W / H < 0.8 ? 68 : W / H < 1.2 ? 60 : 50;
    if (up) draw(0);
  };
  let up = false, target = 0, cur = 0, vel = 0, raf = 0, last = 0, visible = true, dead = false, px = 0, py = 0, mx = 0, my = 0, slow = 0, time = 5, endTop = 0.6, yaw = 0, pitch = 0, yawTo = 0, pitchTo = 0, held = false; const tmpV = new THREE.Vector3();
  function draw(dt: number) {
    if (dead) return;
    if (o.reduced) cur = Math.round(target);
    else {
      time += dt;
      // a weighted spring: the camera has mass, so a notch of the wheel never shows as a jerk
      const w = 4.6, steps = Math.max(1, Math.ceil(dt / 0.012)), h = dt / steps;
      for (let i = 0; i < steps; i++) { vel += ((target - cur) * w * w - 2 * w * vel) * h; cur += vel * h; }
    }
    px += (mx - px) * (1 - Math.exp(-dt * 2)); py += (my - py) * (1 - Math.exp(-dt * 2));
    const c = clamp(cur, 0, LAST); route(c);
    reshape(dt);
    if (!held) { const k = Math.exp(-dt * 0.9); yawTo *= k; pitchTo *= k; }
    yaw += (yawTo - yaw) * (o.reduced ? 1 : 1 - Math.exp(-dt * 7)); pitch += (pitchTo - pitch) * (o.reduced ? 1 : 1 - Math.exp(-dt * 7));
    const amp = c > 6.6 ? 5 : 1.1;
    camera.position.copy(pos); camera.position.x += px * amp; camera.position.y += -py * amp * 0.65 + (o.reduced ? 0 : Math.sin(time * 0.4) * 0.1);
    stage(c, time);
    // the last scene stands exactly between the menu and the closing words, whatever the screen
    const fin = smooth(12.25, 12.9, c), head = Math.min(0.14, 84 / H), room = Math.max(0.18, endTop - head);
    if (fin > 0) { const far = Math.max(70, 42 / (room * 0.94 * 2 * Math.tan((camera.fov * Math.PI) / 360))); tmpV.copy(camera.position).sub(look); camera.position.copy(look).addScaledVector(tmpV, mix(1, far / tmpV.length(), fin)); }
    if (W / H < 0.95) { const back = smooth(6.5, 7, c) * 0.34 * (1 - fin); camera.position.lerpVectors(look, camera.position, 1 + back); } // narrow screens stand further back from the shapes
    if (Math.abs(yaw) + Math.abs(pitch) > 0.0005) {
      // On the ground you turn your head; in front of a shape you walk around it.
      const around = smooth(6.4, 7, c);
      tmpV.copy(look).sub(camera.position); const far = tmpV.length();
      tmpV.applyAxisAngle(UP, -yaw * (1 - around)); tmpV.y += pitch * far * 0.5 * (1 - around); look.copy(camera.position).add(tmpV);
      tmpV.copy(camera.position).sub(look).applyAxisAngle(UP, -yaw * 1.5 * around); tmpV.y -= pitch * far * 0.7 * around; camera.position.copy(look).add(tmpV);
    }
    camera.lookAt(look);
    camera.rotateZ(clamp(-vel * 0.016, -0.03, 0.03)); // leans a little into the movement
    // keep the subject clear of the words: beside them on wide screens, above or below on phones
    const portrait = W / H < 0.95;
    const ox = portrait ? 0 : -side * 0.17 * W, oy = mix(portrait ? (c < 0.5 ? mix(-0.2, 0.13, smooth(0, 0.5, c)) : mix(0.13, 0.235, smooth(6.5, 7, c))) : 0, 0.5 - (head + room * 0.5), fin) * H;
    camera.setViewOffset(W, H, ox, oy, W, H); camera.updateProjectionMatrix();
    sky.position.copy(camera.position);
    grade.uniforms.uT.value = (time * 61) % 97;
    if (composer) composer.render(); else renderer.render(scene, camera);
    const plan = c > 2.75;
    o.onFrame(c, day, at(plan ? goal : o.cash, Math.round(day)));
  }
  const loop = (now: number) => {
    if (dead || !visible || document.hidden) { raf = 0; return; }
    const ms = now - last; last = now;
    // if the device struggles, lower the cost rather than drop frames
    if (ms > 30 && ms < 200) slow += 1; else slow = Math.max(0, slow - 0.5);
    if (slow > 45) { slow = 0; if (composer) { composer.dispose(); bloom?.dispose(); composer = null; } else dpr = Math.max(0.8, dpr * 0.8); if (dpr > 1.25) dpr = 1.25; resize(); }
    draw(Math.min(0.1, ms / 1000)); raf = requestAnimationFrame(loop);
  };
  const wake = () => { if (dead) return; if (o.reduced) { draw(0); return; } if (!raf && visible && !document.hidden) { last = performance.now(); raf = requestAnimationFrame(loop); } };
  const onMove = (e: PointerEvent) => { if (e.pointerType !== 'mouse') return; mx = e.clientX / window.innerWidth - 0.5; my = e.clientY / window.innerHeight - 0.5; };
  window.addEventListener('pointermove', onMove, { passive: true }); document.addEventListener('visibilitychange', wake);
  let warming: Promise<unknown> = Promise.resolve();
  function dispose() {
    dead = true; cancelAnimationFrame(raf); window.removeEventListener('pointermove', onMove); document.removeEventListener('visibilitychange', wake);
    // three.js polls the shaders it is compiling, so they must outlive that poll.
    void warming.catch(() => {}).then(() => { trash.forEach((x) => x.dispose()); composer?.dispose(); bloom?.dispose(); grade.dispose(); renderer.dispose(); });
  }
  /** Compile an object's shaders off to the side, for the buffer it will really be drawn into, so nothing stalls mid-scroll. */
  async function warm(x: THREE.Object3D) {
    const was = renderer.getRenderTarget(); if (composer) renderer.setRenderTarget(composer.readBuffer);
    const p = renderer.compileAsync(x, camera, scene); renderer.setRenderTarget(was);
    warming = p; await p;
  }
  resize();
  await warm(scene); if (gone()) { dispose(); return null; }
  up = true; draw(0); wake();
  void forms.build().catch(() => {}).then(() => { if (!dead && o.reduced) draw(0); });
  if (import.meta.env.DEV) (window as unknown as { __snap?: (t?: number, at?: number) => HTMLCanvasElement }).__snap = (t = target, at = 9) => { target = cur = t; vel = 0; time = at; draw(0); draw(0); return canvas; };

  return {
    setT: (t) => { target = clamp(t, 0, LAST); if (o.reduced) draw(0); },
    setPlan: (cash, on) => { goal = cash; goalOn = on.map(Number); settled = false; if (o.reduced) draw(0); },
    turn: (dx, dy) => { held = true; yawTo = clamp(yawTo + dx, -0.85, 0.85); pitchTo = clamp(pitchTo + dy, -0.28, 0.28); if (o.reduced) draw(0); },
    letGo: () => { held = false; if (o.reduced) { yawTo = pitchTo = 0; draw(0); } },
    setEnd: (v) => { endTop = clamp(v, 0.3, 0.95); }, resize, setVisible: (v) => { visible = v; wake(); },
    dispose,
  };
}
