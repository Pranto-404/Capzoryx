// Act two: solid things of glass and metal, threaded on one ribbon of light.
// One object per section of the page. They are built one at a time, after the first picture is already moving.
import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
import { toCreasedNormals } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { BD, CITIES } from './bd';

const clamp = (v: number, a = 0, b = 1) => Math.min(b, Math.max(a, v));

// Outline of a sign from Anek Bangla (SIL Open Font License), in a box 1000 units wide.
const PERCENT = 'M-359 -441 188 442H361L-185 -441ZM289 -463Q187 -463 133 -409Q78 -355 78 -252V-204Q78 -102 133 -47Q187 7 289 7Q391 7 446 -47Q500 -101 500 -204V-252Q500 -354 446 -409Q391 -463 289 -463ZM289 -343Q322 -343 339 -322Q355 -301 355 -260V-196Q355 -155 339 -134Q322 -113 289 -113Q256 -113 240 -134Q223 -155 223 -196V-260Q223 -301 240 -322Q256 -343 289 -343ZM-289 -7Q-391 -7 -446 48Q-500 102 -500 204V253Q-500 355 -446 409Q-391 463 -289 463Q-187 463 -133 409Q-78 355 -78 253V204Q-78 103 -133 48Q-187 -7 -289 -7ZM-289 114Q-256 114 -240 134Q-223 155 -223 196V261Q-223 302 -240 323Q-256 344 -289 344Q-322 344 -339 323Q-355 302 -355 261V196Q-355 155 -339 134Q-322 114 -289 114Z';

/** A font outline as shapes. Each contour is a shape, or a hole in the shape that holds it. */
function shapesOf(path: string, size: number): THREE.Shape[] {
  const k = size / 1000, all: THREE.Shape[] = [];
  let s = new THREE.Shape(), x = 0, y = 0;
  for (const [, c, args] of path.matchAll(/([MLHVQZ])([^MLHVQZ]*)/g)) {
    const n = (args.match(/-?\d+/g) ?? []).map((v) => Number(v) * k);
    if (c === 'M') { s = new THREE.Shape(); all.push(s); s.moveTo((x = n[0]), (y = n[1])); for (let i = 2; i < n.length; i += 2) s.lineTo((x = n[i]), (y = n[i + 1])); }
    else if (c === 'L') for (let i = 0; i < n.length; i += 2) s.lineTo((x = n[i]), (y = n[i + 1]));
    else if (c === 'H') s.lineTo((x = n[0]), y);
    else if (c === 'V') s.lineTo(x, (y = n[0]));
    else if (c === 'Q') for (let i = 0; i < n.length; i += 4) s.quadraticCurveTo(n[i], n[i + 1], (x = n[i + 2]), (y = n[i + 3]));
  }
  const inside = (p: THREE.Vector2, poly: THREE.Vector2[]) => {
    let hit = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) if ((poly[i].y > p.y) !== (poly[j].y > p.y) && p.x < ((poly[j].x - poly[i].x) * (p.y - poly[i].y)) / (poly[j].y - poly[i].y) + poly[i].x) hit = !hit;
    return hit;
  };
  const pts = all.map((a) => a.getPoints(8)), area = pts.map((p) => Math.abs(THREE.ShapeUtils.area(p))), out: THREE.Shape[] = [];
  all.forEach((a, i) => {
    const host = all.findIndex((_, j) => j !== i && area[j] > area[i] * 1.5 && inside(pts[i][0], pts[j]) && pts[i].every((p) => inside(p, pts[j])));
    if (host >= 0) all[host].holes.push(a); else out.push(a);
  });
  return out;
}

const NOISE = /* glsl */`
  float hh(vec2 p){ return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453); }
  float hi(vec2 p){ uvec2 q=uvec2(ivec2(p))*uvec2(1597334673u,3812015801u); return float(((q.x^q.y)*1597334673u)>>8)/16777216.; } // whole numbers only: phone chips round sin() differently, which cut the light into steps
  float vn(vec2 p){ vec2 i=floor(p), f=fract(p); f=f*f*(3.-2.*f); return mix(mix(hi(i),hi(i+vec2(1,0)),f.x),mix(hi(i+vec2(0,1)),hi(i+vec2(1,1)),f.x),f.y); }
  float fbm(vec2 p){ return vn(p)*.55+vn(p*2.03+7.1)*.3+vn(p*4.1+3.7)*.15; }`;
const OUT = '\n#include <tonemapping_fragment>\n#include <colorspace_fragment>\n';

export const GAP = 124;
const AHEAD = new THREE.Vector3(Math.SQRT1_2, Math.SQRT1_2, 0); // the way the pointer faces
const M = 0.84; // one unit of the logo drawing, in world units
export type Forms = { centre: (i: number) => THREE.Vector3; stage: (t: number, time: number, narrow: boolean) => void; build: () => Promise<void>; ready: () => boolean };
type Ctx = {
  scene: THREE.Scene; small: boolean; cash: number[]; reserve: number; time: { value: number };
  keep: <T extends { dispose: () => void }>(x: T) => T; breathe: () => Promise<void>; warm: (o: THREE.Object3D) => Promise<void>;
};

export function createForms({ scene, small, cash, reserve, time: uTime, keep, breathe, warm }: Ctx, F: THREE.Vector3): Forms {
  const centre = (i: number) => new THREE.Vector3(F.x + (i - 7) * GAP, F.y + Math.sin((i - 7) * 1.15) * 9, F.z);
  const root = new THREE.Group(); root.visible = false; scene.add(root);
  const items: { i: number; g: THREE.Group; turn: number; base: number; tick?: (time: number, near: number, t: number) => void }[] = [];
  let done = false;
  const rise = { value: 0 };

  /* ---------- What things are made of ---------- */
  const metal = (color: string, roughness = 0.2, metalness = 1, env = 1.15) => keep(small
    ? new THREE.MeshStandardMaterial({ color, roughness, metalness, envMapIntensity: env })
    : new THREE.MeshPhysicalMaterial({ color, roughness, metalness, envMapIntensity: env, clearcoat: 1, clearcoatRoughness: 0.06 }));
  const glow = (color: string, k = 1) => keep(new THREE.MeshBasicMaterial({ color: new THREE.Color(color).multiplyScalar(k) }));
  const curve = small ? 7 : 14;
  const solid = (shapes: THREE.Shape | THREE.Shape[], depth: number, bevel: number, m: THREE.Material) => {
    const raw = new THREE.ExtrudeGeometry(shapes, { depth, bevelThickness: bevel, bevelSize: bevel * 0.8, bevelOffset: -bevel * 0.8, bevelSegments: small ? 4 : 7, curveSegments: curve });
    raw.translate(0, 0, -depth / 2); const g = keep(toCreasedNormals(raw, 0.62)); raw.dispose();
    return new THREE.Mesh(g, m);
  };
  // a soft light behind each thing, so its edge reads against the dark
  const haloGeo = keep(new THREE.PlaneGeometry(1, 1));
  const halo = (color: string, size: number, power: number) => {
    const m = new THREE.Mesh(haloGeo, keep(new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { uC: { value: new THREE.Color(color) }, uP: { value: power } },
      vertexShader: 'varying vec2 vU; void main(){ vU=uv-.5; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }',
      fragmentShader: `uniform vec3 uC; uniform float uP; varying vec2 vU; void main(){ float r=length(vU)*2.; float a=pow(max(0.,1.-r),2.2); gl_FragColor=vec4(uC*a*uP,1.);${OUT}}`,
    })));
    m.scale.setScalar(size); m.position.z = -26; m.renderOrder = -1; return m;
  };
  const add = (i: number, turn: number, base: number, make: (g: THREE.Group, stand: THREE.Group) => ((time: number, near: number, t: number) => void) | void) => {
    const stand = new THREE.Group(), g = new THREE.Group(); stand.position.copy(centre(i)); stand.add(g); stand.visible = false;
    const tick = make(g, stand) || undefined; root.add(stand); items.push({ i, g, turn, base, tick });
    return stand;
  };

  /* ---------- The ribbon: the same cash, now a band of light that runs through every section ---------- */
  const silk = (phase: number, width: number, lift: number, power: number) => {
    const p: THREE.Vector3[] = [new THREE.Vector3(0, 2, -330), new THREE.Vector3(0, 26, -430), new THREE.Vector3(-40, 130, -560), new THREE.Vector3(-110, 250, -690), new THREE.Vector3(-96, F.y - 18 + lift, F.z - 30)];
    for (let i = 7; i <= 12; i++) { const c = centre(i); p.push(new THREE.Vector3(c.x - GAP * 0.28, c.y + Math.sin(i * 2.1 + phase) * 11 + lift, c.z - 24 - Math.cos(i * 1.7 + phase) * 8), new THREE.Vector3(c.x + GAP * 0.24, c.y + Math.sin(i * 2.1 + 2.2 + phase) * 13 + lift, c.z - 20)); }
    const end = centre(13).add(new THREE.Vector3((23.47 - 24) * M, (24 - 8.81) * M, -2.5)); // both ribbons run into the start of the ring
    p.push(new THREE.Vector3(end.x - 52, end.y + 12 + lift * 1.2, end.z - 22), new THREE.Vector3(end.x - 22, end.y + 2 + lift * 0.5, end.z - 10), end);
    const path = new THREE.CatmullRomCurve3(p, false, 'centripetal'), n = small ? 420 : 760, across = 6, pos: number[] = [], uv: number[] = [], nor: number[] = [], idx: number[] = [];
    const L = path.getLength(), P = path.getSpacedPoints(n), T = new THREE.Vector3(), side = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0), N = new THREE.Vector3();
    for (let j = 0; j <= n; j++) {
      T.copy(P[Math.min(n, j + 1)]).sub(P[Math.max(0, j - 1)]).normalize(); side.crossVectors(T, up).normalize(); N.crossVectors(side, T).normalize();
      const a = phase + j / n * 15 + Math.sin(j / n * 31) * 0.5, dir = side.clone().multiplyScalar(Math.cos(a)).addScaledVector(N, Math.sin(a)), nn = new THREE.Vector3().crossVectors(T, dir);
      for (let k = 0; k <= across; k++) { const v = k / across * 2 - 1, w = width * (0.1 + 0.9 * Math.sqrt(clamp((1 - j / n) * L / 70))), q = P[j].clone().addScaledVector(dir, v * w).addScaledVector(nn, (1 - v * v) * w * 0.16); pos.push(q.x, q.y, q.z); uv.push(v, (j / n) * L); nor.push(nn.x, nn.y, nn.z); }
      if (j < n) for (let k = 0; k < across; k++) { const a0 = j * (across + 1) + k, b0 = a0 + across + 1; idx.push(a0, b0, a0 + 1, a0 + 1, b0, b0 + 1); }
    }
    const g = keep(new THREE.BufferGeometry()); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx);
    const m = new THREE.Mesh(g, keep(new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, uniforms: { uTime, uP: { value: power } },
      vertexShader: /* glsl */`uniform float uTime; varying vec2 vU; varying vec3 vN,vV; void main(){ vU=uv; vec3 p=position+normal*sin(uv.y*.045-uTime*.5)*1.5; vec4 mv=modelViewMatrix*vec4(p,1.); vV=normalize(-mv.xyz); vN=normalize(normalMatrix*normal); gl_Position=projectionMatrix*mv; }`,
      fragmentShader: /* glsl */`uniform float uTime,uP; varying vec2 vU; varying vec3 vN,vV; ${NOISE}
        void main(){ float ax=min(1.,abs(vU.x)), f=min(1.,abs(dot(normalize(vN),normalize(vV))));
          float warp=fbm(vec2(vU.x*1.6,vU.y*.03-uTime*.07)); float a=fbm(vec2(vU.x*3.4+warp*2.6,vU.y*.026-uTime*.16)); float thread=pow(max(0.,1.-abs(2.*a-1.)),7.);
          float body=pow(1.-ax,.8)*.5+.5*exp(-pow((ax-.86)*9.,2.)); float sheen=pow(1.-f,2.2);
          vec3 deep=vec3(.012,.2,.12), mint=vec3(.2,.95,.6), pale=vec3(.78,1.,.9);
          vec3 c=mix(deep,mint,.25+.5*sheen)*(.22+.5*sheen)+mint*thread*.34+pale*thread*sheen*.6+pale*pow(f,24.)*.35;
          gl_FragColor=vec4(c*body*smoothstep(1.,.93,ax)*smoothstep(10.,170.,vU.y)*uP,1.);${OUT}}`,
    })));
    m.frustumCulled = false; m.renderOrder = -1; root.add(m);
    return m;
  };

  /* ---------- The things themselves, in page order ---------- */
  const steps: (() => THREE.Object3D)[] = [
    () => silk(0, 8.5, -6, 0.62),
    // 7: the country, cut from dark green glass, with light standing on its towns
    () => add(7, 0.5, 0.3, (g, stand) => {
      stand.add(halo('#1b8f5f', 120, 0.2));
      const S = 7.3, proj = (lo: number, la: number) => new THREE.Vector2((lo - 90.35) * 0.9157 * S, (la - 23.7) * S), tilt = new THREE.Group(); tilt.rotation.x = -0.42; tilt.scale.setScalar(1.12); g.add(tilt);
      const polys = BD.map((p) => p.map(([a, b]) => proj(a / 100, b / 100))).filter((p) => Math.abs(THREE.ShapeUtils.area(p)) > 0.25);
      const land = solid(polys.map((p) => new THREE.Shape(p)), 1.5, 0.16, metal('#07402a', 0.5, 0.45, 0.55)); tilt.add(land);
      const edge = glow('#8dffc9', 0.95);
      polys.forEach((p) => { const c = new THREE.CatmullRomCurve3(p.map((q) => new THREE.Vector3(q.x, q.y, 0.94)), true, 'catmullrom', 0.2); tilt.add(new THREE.Mesh(keep(new THREE.TubeGeometry(c, Math.min(900, p.length * 5), small ? 0.07 : 0.055, 4, true)), edge)); });
      const towns = CITIES.map(([lo, la, w]) => ({ ...proj(lo, la), w }));
      tilt.add(new THREE.Mesh(keep(new THREE.ShapeGeometry(polys.map((p) => new THREE.Shape(p)))), keep(new THREE.ShaderMaterial({
        transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { uTime, uT: { value: towns.map((t) => new THREE.Vector3(t.x, t.y, t.w)) } },
        vertexShader: 'varying vec2 vP; void main(){ vP=position.xy; gl_Position=projectionMatrix*modelViewMatrix*vec4(position.xy,.96,1.); }',
        fragmentShader: /* glsl */`uniform vec3 uT[${towns.length}]; uniform float uTime; varying vec2 vP; void main(){ float l=0.,r=0.; for(int i=0;i<${towns.length};i++){ float d=distance(vP,uT[i].xy), w=uT[i].z; l+=w*exp(-d*d/(1.2+4.*w)); float k=fract(uTime*.22+float(i)*.618); r+=w*exp(-pow((d-k*5.)*2.6,2.))*(1.-k)*.4; } gl_FragColor=vec4(vec3(.16,.95,.56)*l*.3+vec3(.7,1.,.88)*(l*l*.12+r*.3),1.);${OUT}}`,
      }))));
      const beamGeo = keep(new THREE.CylinderGeometry(0.09, 0.13, 1, 10, 1, true)); beamGeo.translate(0, 0.5, 0); beamGeo.rotateX(Math.PI / 2);
      const beam = keep(new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, vertexShader: 'varying float vH; void main(){ vH=position.z; gl_Position=projectionMatrix*modelViewMatrix*instanceMatrix*vec4(position,1.); }', fragmentShader: `varying float vH; void main(){ gl_FragColor=vec4(vec3(.72,1.,.88)*pow(clamp(1.-vH,0.,1.),1.7)*.8,1.);${OUT}}` }));
      const beams = new THREE.InstancedMesh(beamGeo, beam, towns.length), q = new THREE.Object3D();
      towns.forEach((t, i) => { q.position.set(t.x, t.y, 0.9); q.scale.set(0.9 + t.w, 0.9 + t.w, 1.2 + t.w * 4.5); q.updateMatrix(); beams.setMatrixAt(i, q.matrix); }); keep(beams); tilt.add(beams);
      // Dhaka hears from the other towns
      const arcMat = keep(new THREE.ShaderMaterial({ transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { uTime }, vertexShader: 'attribute float aI; varying float vS,vI; void main(){ vS=uv.x; vI=aI; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }', fragmentShader: `uniform float uTime; varying float vS,vI; void main(){ float k=fract(uTime*.24+vI*.37)*1.5-.2; float p=exp(-pow((vS-k)*9.,2.))*step(vS,k+.3); gl_FragColor=vec4(vec3(.35,1.,.7)*.16+vec3(.85,1.,.94)*p,1.);${OUT}}` }));
      towns.slice(1, 11).forEach((t, i) => {
        const a = new THREE.Vector3(t.x, t.y, 1), b = new THREE.Vector3(towns[0].x, towns[0].y, 1), m = a.clone().lerp(b, 0.5); m.z += a.distanceTo(b) * 0.55;
        const tg = keep(new THREE.TubeGeometry(new THREE.QuadraticBezierCurve3(a, m, b), 36, 0.045, 5)); tg.setAttribute('aI', new THREE.Float32BufferAttribute(new Float32Array(tg.attributes.position.count).fill(i), 1)); tilt.add(new THREE.Mesh(tg, arcMat));
      });
    }),
    // 8: the month ahead as a sheet of silk; it burns where the cash is under the safe limit
    () => add(8, 0, 0, (g) => {
      const W = 168, D = 84, nx = small ? 130 : 220, nz = small ? 34 : 56, geo = keep(new THREE.PlaneGeometry(W, D, nx, nz)); geo.rotateX(-Math.PI / 2);
      const p = geo.attributes.position as THREE.BufferAttribute, under = new Float32Array(p.count), soft = cash.map((_, i) => { let a = 0, b = 0; cash.forEach((v, j) => { const w = Math.exp(-((i - j) ** 2) / 2.4); a += v * w; b += w; }); return a / b; });
      for (let i = 0; i < p.count; i++) {
        const x = p.getX(i), z = p.getZ(i), d = clamp((x / W) * 1.5 + 0.5) * (cash.length - 1), a = Math.min(cash.length - 2, Math.floor(d)), k = d - a, c = soft[a] + (soft[a + 1] - soft[a]) * k;
        const f = Math.exp(-(((z - 4) / 24) ** 2)), h = clamp((c - reserve) / 30000, -9, 12);
        p.setY(i, h * f + Math.sin(x * 0.07 + z * 0.09) * 1.5 * (1 - f * 0.6) - 13); under[i] = clamp(-h / 5) * f;
      }
      geo.setAttribute('aU', new THREE.BufferAttribute(under, 1)); geo.computeVertexNormals();
      g.add(new THREE.Mesh(geo, keep(new THREE.ShaderMaterial({
        transparent: true, side: THREE.DoubleSide, depthWrite: true, uniforms: { uTime },
        vertexShader: /* glsl */`attribute float aU; uniform float uTime; varying float vB; varying vec2 vU; varying vec3 vN,vV,vP; void main(){ vB=aU; vU=uv; vP=position; vec3 q=position; q.y+=sin(position.x*.06+position.z*.11+uTime*.45)*.55; vec4 mv=modelViewMatrix*vec4(q,1.); vV=-mv.xyz; vN=normalMatrix*normal; gl_Position=projectionMatrix*mv; }`,
        fragmentShader: /* glsl */`uniform float uTime; varying float vB; varying vec2 vU; varying vec3 vN,vV,vP; ${NOISE}
          void main(){ vec3 n=normalize(vN), v=normalize(vV); if(dot(n,v)<0.) n=-n; float b=smoothstep(.12,.75,vB); vec3 hue=mix(vec3(.06,.6,.37),vec3(.8,.1,.06),b), pale=mix(vec3(.72,1.,.88),vec3(1.,.78,.66),b);
            float fr=pow(1.-clamp(dot(n,v),0.,1.),3.); vec3 l=normalize(vec3(-.35,.8,.5)), hl=normalize(l+v); float sp=pow(max(0.,dot(n,hl)),34.), broad=max(0.,dot(n,l));
            float fold=fbm(vec2(vP.x*.05+uTime*.05,vP.z*.16)); float thread=pow(max(0.,1.-abs(2.*fold-1.)),9.);
            float crest=exp(-pow((vP.z-4.)*.9,2.)), soft=exp(-pow((vP.z-4.)*.17,2.));
            vec3 c=hue*(.02+.13*broad*broad*(1.-.45*b))+hue*fr*.42+pale*sp*.4+hue*thread*.13+pale*crest*.85+hue*soft*.2;
            float e=smoothstep(0.,.2,vU.x)*smoothstep(1.,.8,vU.x)*smoothstep(0.,.22,vU.y)*smoothstep(1.,.7,vU.y); gl_FragColor=vec4(c*e,e);${OUT}}`,
      }))));
    }),
    // 9: three turned rings, with the phone standing in the middle
    () => add(9, 0, 0, (g) => {
      const steel = metal('#dffbee', 0.16), lit = glow('#9dffd2', 1.5), spin: THREE.Object3D[] = [];
      [[20, 0.42], [26.5, 0.16], [31, 0.07]].forEach(([r, w], i) => {
        const o = new THREE.Group(), t = new THREE.Mesh(keep(new THREE.TorusGeometry(r, w, 14, small ? 120 : 220)), steel); t.rotation.x = Math.PI / 2; o.add(t);
        const c = new THREE.Mesh(keep(new THREE.TorusGeometry(r, w * 1.05 + 0.02, 10, 60, 0.7 + i * 0.3)), lit); c.rotation.x = Math.PI / 2; o.add(c); o.position.y = -8 - i * 0.9; g.add(o); spin.push(o);
      });
      const pool = halo('#1fae74', 92, 0.36); pool.rotation.x = -Math.PI / 2; pool.position.set(0, -11, 0); g.add(pool);
      return (time) => spin.forEach((o, i) => { o.rotation.y = time * (i % 2 ? -0.26 : 0.2) + i * 2; });
    }),
    // 10: the percent sign, in copper: the real price of a loan
    () => add(10, 0.75, -0.42, (g, stand) => { stand.add(halo('#b5502f', 110, 0.2)); const m = solid(shapesOf(PERCENT, 33), 4.2, 0.8, metal('#e39a74', 0.22)); m.rotation.x = 0.06; g.add(m); }),
    // 11: a glass globe with weather inside; five small steps go round it
    () => add(11, 0.4, 0, (g, stand) => {
      stand.add(halo('#1b8f6a', 120, 0.2)); const R = 13.5;
      g.add(new THREE.Mesh(keep(new THREE.SphereGeometry(R, small ? 48 : 96, small ? 32 : 64)), keep(new THREE.ShaderMaterial({
        transparent: true, uniforms: { uTime },
        vertexShader: 'varying vec3 vN,vV,vP; void main(){ vP=normalize(position); vec4 mv=modelViewMatrix*vec4(position,1.); vV=-mv.xyz; vN=normalMatrix*normal; gl_Position=projectionMatrix*mv; }',
        fragmentShader: /* glsl */`uniform float uTime; varying vec3 vN,vV,vP; ${NOISE}
          void main(){ vec3 n=normalize(vN), v=normalize(vV); float f=clamp(dot(n,v),0.,1.), rim=pow(1.-f,3.2);
            vec3 r=refract(-v,n,.72); vec2 q=r.xy*2.2+vec2(uTime*.05,0.); float a=fbm(q+fbm(q*1.4-uTime*.06)*1.7), band=pow(max(0.,1.-abs(2.*a-1.)),5.);
            vec3 c=vec3(.004,.03,.02)+vec3(.05,.5,.31)*band*(.3+.7*f)+vec3(.7,1.,.86)*pow(band,4.)*.5*f;
            vec3 l1=normalize(vec3(-.5,.75,.55)), l2=normalize(vec3(.75,-.2,.5)); c+=vec3(1.)*smoothstep(.93,.985,dot(reflect(-v,n),l1))*.8+vec3(1.,.8,.6)*pow(max(0.,dot(reflect(-v,n),l2)),40.)*.35;
            c+=mix(vec3(.15,.85,.55),vec3(.85,1.,.95),rim)*rim*1.1; gl_FragColor=vec4(c,.97);${OUT}}`,
      }))));
      const steel = metal('#e8fff5', 0.14), gold = metal('#d8ff6a', 0.2), orb = new THREE.Group(); orb.rotation.set(0.42, 0, 0.16); g.add(orb);
      const ring = new THREE.Mesh(keep(new THREE.TorusGeometry(21.5, 0.06, 10, 200)), steel); ring.rotation.x = Math.PI / 2; orb.add(ring);
      const ball = keep(new THREE.SphereGeometry(1.15, 36, 24)), sat = Array.from({ length: 5 }, (_, i) => { const b = new THREE.Mesh(ball, i === 4 ? gold : steel); orb.add(b); return b; });
      return (time) => sat.forEach((b, i) => { const a = time * 0.16 + (i / 5) * 6.283; b.position.set(Math.cos(a) * 21.5, 0, Math.sin(a) * 21.5); });
    }),
    // 12: the shield
    () => add(12, 0.75, 0.36, (g, stand) => {
      stand.add(halo('#1b8f5f', 110, 0.22));
      const shield = (k: number) => { const s = new THREE.Shape(), p = (a: number, b: number) => [(a - 0.5) * k, (0.5 - b) * k] as const; s.moveTo(...p(0.5, 0.03)); s.bezierCurveTo(...p(0.62, 0.13), ...p(0.78, 0.17), ...p(0.9, 0.18)); s.bezierCurveTo(...p(0.91, 0.55), ...p(0.77, 0.83), ...p(0.5, 0.97)); s.bezierCurveTo(...p(0.23, 0.83), ...p(0.09, 0.55), ...p(0.1, 0.18)); s.bezierCurveTo(...p(0.22, 0.17), ...p(0.38, 0.13), ...p(0.5, 0.03)); return s; };
      const rim = solid(shield(37), 2.6, 0.9, metal('#dffbee', 0.2)), face = solid(shield(31.5), 1, 0.5, metal('#0e6b48', 0.2, 0.85, 1.3)); face.position.z = 2.4; g.add(rim, face);
      const tick = metal('#f4fffa', 0.16), a = new THREE.Vector2(-5.6, -0.2), b = new THREE.Vector2(-1.6, -4.4), c = new THREE.Vector2(6.2, 4.6);
      [[a, b], [b, c]].forEach(([s, e]) => { const m = new THREE.Mesh(keep(new THREE.CapsuleGeometry(1.05, s.distanceTo(e), 10, 24)), tick); m.position.set((s.x + e.x) / 2, (s.y + e.y) / 2 + 0.6, 3.6); m.rotation.z = Math.atan2(e.y - s.y, e.x - s.x) - Math.PI / 2; m.scale.z = 0.62; g.add(m); });
    }),
    // 13: the end of the road. All the light runs into one ring, the coin and the C. The owner's books grow inside it and the pointer flies out to tomorrow. It is the Capzoryx mark (Logo.tsx), standing up.
    () => add(13, 0.5, -0.1, (g, stand) => {
      const at = (x: number, y: number, z = 0) => new THREE.Vector3((x - 24) * M, (24 - y) * M, z), R = 2.8 * M;
      // dawn behind a dark horizon
      const sky = new THREE.Mesh(keep(new THREE.PlaneGeometry(420, 240)), keep(new THREE.ShaderMaterial({
        transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, uniforms: { uTime, uK: rise },
        vertexShader: 'varying vec2 vP; void main(){ vP=position.xy; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }',
        fragmentShader: /* glsl */`uniform float uTime,uK; varying vec2 vP; ${NOISE}
          void main(){ float d=length(vP-vec2(0.,-236.))-210.; float x=vP.x-mix(-40.,22.,uK); float sun=exp(-x*x/900.), wide=exp(-x*x/6500.);
            float air=step(0.,d)*exp(-d*.085), high=step(0.,d)*exp(-d*.03), limb=exp(-d*d*3.2), under=step(d,0.)*exp(d*.2);
            float veil=.8+.35*fbm(vec2(vP.x*.03+uTime*.03,d*.09));
            vec3 c=vec3(.08,.78,.45)*air*wide*(.34-.16*sun)*veil+vec3(.05,.42,.27)*high*wide*.22*veil+vec3(1.,.66,.3)*air*air*sun*.6+mix(vec3(.5,1.,.78),vec3(1.,.9,.7),sun)*limb*(wide*.5+sun)*.85+vec3(.1,.5,.3)*under*sun*.2;
            vec2 e=smoothstep(vec2(210.,120.),vec2(120.,62.),abs(vP)); gl_FragColor=vec4(c*e.x*e.y*(.15+.85*uK),1.);${OUT}}`,
      })));
      sky.position.z = -46; sky.renderOrder = -2; stand.add(sky);

      // light runs round the ring to its open end, again and again
      const skin = metal('#ffffff', 0.17, 0.82, 1.5), beat = { value: -1 };
      skin.vertexColors = true; skin.fog = false; skin.emissive = new THREE.Color('#0c8a52'); skin.emissiveIntensity = small ? 0.6 : 0.42;
      skin.onBeforeCompile = (h) => {
        h.uniforms.uBeat = beat;
        h.vertexShader = h.vertexShader.replace('#include <common>', '#include <common>\nattribute float aS; varying float vS;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvS=aS;');
        h.fragmentShader = h.fragmentShader.replace('#include <common>', '#include <common>\nuniform float uBeat; varying float vS;').replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\ntotalEmissiveRadiance+=vec3(.5,1.,.78)*exp(-pow((vS-uBeat)*6.,2.))*.34;');
      };
      // the flat mark's colours, from its lower left to its upper right
      const deep = new THREE.Color('#0fbf73'), mid = new THREE.Color('#2df08a'), lime = new THREE.Color('#b4f53e'), C = new THREE.Color();
      const mark = (geo: THREE.BufferGeometry, f: (i: number) => number, off = new THREE.Vector3()) => {
        const p = geo.attributes.position, n = p.count, v = new Float32Array(n), col = new Float32Array(n * 3);
        for (let i = 0; i < n; i++) {
          const k = clamp(((p.getX(i) + off.x) / M + (p.getY(i) + off.y) / M * 1.07 + 33) / 63);
          v[i] = f(i); (k < 0.55 ? C.lerpColors(deep, mid, k / 0.55) : C.lerpColors(mid, lime, (k - 0.55) / 0.45)).toArray(col, i * 3);
        }
        geo.setAttribute('aS', new THREE.BufferAttribute(v, 1)); geo.setAttribute('color', new THREE.BufferAttribute(col, 3)); return new THREE.Mesh(keep(geo), skin);
      };

      // the ring: a coin and a C, drawn from the top, round the left and the bottom, open where the pointer leaves
      const pts: THREE.Vector3[] = [];
      for (let i = 0; i <= 40; i++) { const t = ((92 + (i / 40) * 266) * Math.PI) / 180; pts.push(at(24 + Math.cos(t) * 15.2, 24 - Math.sin(t) * 15.2)); }
      const path = new THREE.CatmullRomCurve3(pts, false, 'centripetal'), N = small ? 110 : 200, around = small ? 24 : 40, tube = new THREE.TubeGeometry(path, N, R, around, false), tuv = tube.attributes.uv;
      const ring = mark(tube, (i) => tuv.getX(i)); g.add(ring);
      const ball = () => new THREE.SphereGeometry(R * 0.998, around, 16), foot = mark(ball(), () => 0, pts[0]), tip = mark(ball(), () => 1, pts[40]), P = new THREE.Vector3(); foot.position.copy(pts[0]); g.add(foot, tip);

      // the books: two bars that grow
      const white = metal('#f2fff8', 0.25, 0.1, 0.9); white.fog = false; white.emissive = new THREE.Color('#d4f5e4'); white.emissiveIntensity = small ? 0.62 : 0.55;
      const bar = (x: number, y: number, h: number) => {
        const o = new THREE.Group(), m = new THREE.Mesh(keep(new RoundedBoxGeometry(4 * M, h * M, 4 * M, small ? 3 : 6, 1.5 * M)), white);
        m.position.y = (h * M) / 2; o.position.copy(at(x + 2, y + h)); o.add(m); g.add(o); return o;
      };
      const low = bar(16.4, 26.6, 5.4), high = bar(22.2, 23, 9);

      // the pointer: the copilot. Two folded faces on each side, like a paper plane
      const face = (hex: string, glowHex: string) => { const m = metal(hex, 0.26, 0.4, 1.2); m.flatShading = true; m.side = THREE.DoubleSide; m.fog = false; m.emissive = new THREE.Color(glowHex); m.emissiveIntensity = small ? 0.62 : 0.45; return m; };
      const wing = (side: 1 | -1, m: THREE.Material) => {
        const q = 1.02 * M, top = [0, 10 * q, 0], out = [7.4 * q * side, -8 * q, 0], f = [0, -4.2 * q, 2.6 * q], b = [0, -4.2 * q, -2.6 * q], geo = new THREE.BufferGeometry();
        geo.setAttribute('position', new THREE.Float32BufferAttribute((side > 0 ? [top, f, out, top, out, b, f, b, out] : [top, out, f, top, b, out, f, out, b]).flat(), 3)); geo.computeVertexNormals();
        return new THREE.Mesh(keep(geo), m);
      };
      const plane = new THREE.Group(), bright = face('#c9ff4a', '#a9dc2c'); plane.add(wing(1, face('#7bd61f', '#57a212')), wing(-1, bright)); plane.rotation.z = -Math.PI / 4; g.add(plane);
      const home = at(33.2, 14.6, 1.2), nest = at(25, 23, 1.2), glowing = halo('#b9f04a', 24, 0.3); glowing.position.copy(at(33.6, 14.4, -6)); g.add(glowing);

      const E = (a: number, b: number, v: number) => { const k = clamp((v - a) / (b - a)); return 1 - (1 - k) ** 3; };
      return (time, _near, t) => {
        const k = E(12.34, 12.74, t), b1 = E(12.6, 12.8, t), b2 = E(12.68, 12.88, t), e = E(12.78, 12.99, t);
        rise.value = E(12.4, 13.02, t);
        ring.visible = foot.visible = tip.visible = k > 0.002; tube.setDrawRange(0, Math.floor(k * N) * around * 6); path.getPointAt(Math.floor(k * N) / N, P); tip.position.copy(P);
        low.visible = b1 > 0.002; low.scale.y = Math.max(0.01, b1); high.visible = b2 > 0.002; high.scale.y = Math.max(0.01, b2);
        plane.visible = glowing.visible = e > 0.002; plane.scale.setScalar(Math.max(0.01, e)); glowing.scale.setScalar(24 * Math.max(0.01, e)); plane.position.lerpVectors(nest, home, e).addScaledVector(AHEAD, Math.sin(time * 0.9) * 0.22 * e); plane.rotation.y = (1 - e) * 2.6;
        beat.value = t > 12.9 ? ((time * 0.42) % 1.9) - 0.3 : -1; bright.emissiveIntensity = (small ? 0.62 : 0.45) + 0.5 * Math.exp(-(((beat.value - 1.12) * 6) ** 2));
      };
    }),
    () => silk(2.4, 4.2, 9, 0.36),
  ];

  return {
    centre, ready: () => done,
    build: async () => { for (const s of steps) { await breathe(); await warm(s()); } done = true; },
    stage: (t, time, narrow) => {
      root.visible = t > 5.9; if (!root.visible) return;
      for (const { i, g, turn, base, tick } of items) {
        const d = t - i, near = Math.abs(d); g.parent!.visible = near < 0.97; if (near >= 0.97) continue;
        g.rotation.y = base - d * turn * 1.5 + Math.sin(time * 0.35 + i) * 0.13; g.rotation.x = Math.sin(time * 0.27 + i * 2) * 0.035; g.position.y = Math.sin(time * 0.5 + i) * 0.45;
        if (i === 8) g.scale.x = narrow ? 0.46 : 1; // the whole month has to fit on a phone
        tick?.(time, near, t);
      }
    },
  };
}
