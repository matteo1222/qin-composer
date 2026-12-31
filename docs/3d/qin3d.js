// Draws film.js, which tools/film.py took from the simulation. Nothing here is physics: only the drawing is exaggerated.
{
const T = THREE, $ = id => document.getElementById(id);
const unpack = p => {
  const bytes = Uint8Array.from(atob(p.data), c => c.charCodeAt(0));
  const whole = p.bits === 8 ? new Int8Array(bytes.buffer) : new Int16Array(bytes.buffer);
  const out = new Float32Array(whole.length), n = p.scale.length;
  for (let i = 0; i < out.length; i++) out[i] = whole[i] * p.scale[i % n];
  return out;
};
const mix = (a, b, t) => a + (b - a) * t, clamp = (x, a, b) => Math.min(b, Math.max(a, x));
const smooth = t => { t = clamp(t, 0, 1); return t * t * (3 - 2 * t); };

// The model's x runs from head to tail, y across, z up. On screen the head is left and 徽 and string 一 are near us,
// as an audience sees it.
const MIDDLE = 0.62, place = (x, y, z) => new T.Vector3(x - MIDDLE, z, y);
const L = FILM.length, S = FILM.strings[FILM.string], RELEASE = FILM.before / FILM.step;
const notes = {};
for (const [name, n] of Object.entries(FILM.notes)) {
  notes[name] = { ...n, partials: unpack(n.partials), modes: unpack(n.wood), pressure: unpack(n.air), frames: n.nail.length,
    loudest: n.air.scale[0] * 127 };
}
const FRAMES = notes.open.frames, PARTIALS = FILM.k.length, AIR = [FILM.air.x[2], FILM.air.z[2]];

// ---- the scene ----
T.ColorManagement.enabled = false;
const canvas = $('view'), renderer = new T.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
renderer.outputColorSpace = T.LinearSRGBColorSpace;
renderer.setClearColor('#f4eddd');
const scene = new T.Scene(), camera = new T.PerspectiveCamera(28, 1, 0.004, 30);
scene.add(new T.HemisphereLight('#ffffff', '#a08c72', 1.7));
const lamp = new T.DirectionalLight('#fff3dc', 1.5);
lamp.position.set(-0.6, 1.6, 0.9);
scene.add(lamp);

// the table: a soft shadow on paper
{
  const c = document.createElement('canvas'); c.width = 512; c.height = 128;
  const g = c.getContext('2d');
  g.filter = 'blur(14px)'; g.fillStyle = 'rgba(34,48,58,.55)'; g.fillRect(46, 34, 420, 60);
  const shade = new T.Mesh(new T.PlaneGeometry(1.52, 0.42), new T.MeshBasicMaterial({ map: new T.CanvasTexture(c), transparent: true, depthWrite: false }));
  shade.rotation.x = -Math.PI / 2; shade.position.set(0.0, FILM.table, 0);
  scene.add(shade);
}

// the body
const rest = new Float32Array(FILM.points.length), points = FILM.points.length / 3;
for (let i = 0; i < points; i++) { const p = place(FILM.points[3 * i], FILM.points[3 * i + 1], FILM.points[3 * i + 2]); p.toArray(rest, 3 * i); }
const bodyShape = new T.BufferGeometry(), now = new T.BufferAttribute(rest.slice(), 3), swell = new T.BufferAttribute(new Float32Array(points), 1);
const flipped = FILM.triangles.slice();
for (let i = 0; i < flipped.length; i += 3) [flipped[i], flipped[i + 1]] = [flipped[i + 1], flipped[i]];
bodyShape.setAttribute('position', now); bodyShape.setAttribute('swell', swell); bodyShape.setIndex(flipped);
bodyShape.computeVertexNormals();
const lacquer = new T.ShaderMaterial({
  uniforms: { lamp: { value: lamp.position.clone().normalize() }, lines: { value: 1 } },
  vertexShader: `attribute float swell; varying float s; varying vec3 n, eye, at;
    void main(){ s = swell; at = position; n = normalize(normal); vec4 p = modelViewMatrix * vec4(position, 1.);
      eye = cameraPosition - position; gl_Position = projectionMatrix * p; }`,
  fragmentShader: `varying float s; varying vec3 n, eye, at; uniform vec3 lamp; uniform float lines;
    float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
    float noise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.-2.*f);
      return mix(mix(hash(i), hash(i+vec2(1,0)), f.x), mix(hash(i+vec2(0,1)), hash(i+vec2(1,1)), f.x), f.y); }
    void main(){
      vec3 N = normalize(n), E = normalize(eye), H = normalize(lamp + E);
      float grain = noise(at.xz * vec2(9., 210.)) * .6 + noise(at.xz * vec2(30., 700.)) * .4;
      vec3 wood = mix(vec3(.25,.065,.05), vec3(.36,.11,.075), grain);
      if (at.y > .058 && abs(at.x + ${(MIDDLE - 0.085).toFixed(4)}) < .0052) wood = vec3(.13,.05,.045);
      vec3 c = wood * (.42 + .75 * max(dot(N, lamp), 0.)) + vec3(1.,.9,.75) * (.20 * pow(max(dot(N, H), 0.), 26.));
      c += vec3(.35,.3,.28) * pow(1. - max(dot(N, E), 0.), 4.) * .35;
      float up = clamp(s / 4., -1., 1.);
      c = mix(c, vec3(.86,.42,.16), lines * .55 * max(up, 0.));
      c = mix(c, vec3(.05,.10,.16), lines * .75 * max(-up, 0.));
      float f = s * 2. + .5, w = fwidth(f), d = abs(fract(f) - .5);           // one gold line for every half micrometre
      float line = 1. - smoothstep(.6 * w, 1.7 * w, .5 - d);
      c = mix(c, vec3(.95,.76,.38), lines * line * (1. - smoothstep(.25, .6, w)) * .9);
      gl_FragColor = vec4(c, 1.);
    }`,
  side: T.DoubleSide,
});
scene.add(new T.Mesh(bodyShape, lacquer));

// What stands on the wood rides on it: each thing follows the corner of the body next to it.
const riders = [], corner = p => {
  let best = 9, at = 0;
  for (let i = 0; i < points; i++) { const d = Math.hypot(rest[3 * i] - p.x, rest[3 * i + 1] - p.y, rest[3 * i + 2] - p.z); if (d < best) { best = d; at = i; } }
  return at;
};
const ride = (mesh, p = mesh.position) => { riders.push({ mesh, home: mesh.position.clone(), at: corner(p) }); scene.add(mesh); };
const carried = (at, v) => v.set(now.array[3 * at] - rest[3 * at], now.array[3 * at + 1] - rest[3 * at + 1], now.array[3 * at + 2] - rest[3 * at + 2]);

// 雁足, 徽
const foot = new T.MeshStandardMaterial({ color: '#2a0f0c', roughness: .6 });
for (const y of [-0.045, 0.045]) {
  const m = new T.Mesh(new T.CylinderGeometry(.011, .009, -FILM.table, 20), foot);
  m.position.copy(place(0.815, y, FILM.table / 2)); ride(m);
}
for (const y of [-0.06, 0.06]) {
  const m = new T.Mesh(new T.CylinderGeometry(.009, .009, -FILM.table, 16), foot);
  m.position.copy(place(0.03, y, FILM.table / 2)); ride(m);
}
const face = (x, y) => {                                     // height of the face there: the highest corner nearby
  const near = [];
  for (let i = 0; i < points; i++) if (FILM.sides[i] === 5) near.push([Math.hypot(FILM.points[3 * i] - x, FILM.points[3 * i + 1] - y), FILM.points[3 * i + 2]]);
  return Math.max(...near.sort((a, b) => a[0] - b[0]).slice(0, 5).map(p => p[1]));
};
[1 / 8, 1 / 6, 1 / 5, 1 / 4, 1 / 3, 2 / 5, 1 / 2, 3 / 5, 2 / 3, 3 / 4, 4 / 5, 5 / 6, 7 / 8].forEach((part, i) => {
  const x = S[0] + L * part, y = mix(FILM.strings[0][1], FILM.strings[0][4], part) + mix(.014, .017, part);
  const m = new T.Mesh(new T.CylinderGeometry(1, 1, .0012, 24), new T.MeshStandardMaterial({ color: '#f3efe2', roughness: .25 }));
  const r = i === 6 ? .0056 : .0026 + .0022 * (1 - Math.abs(i - 6) / 6);
  m.scale.set(r, 1, r); m.position.copy(place(x, y, face(x, y) + .0006)); ride(m);
});

// the strings. Enlarged, they would swing into the wood, so then they are drawn as if a little nearer to the eye.
const nearer = { value: 0 }, before = material => {
  material.onBeforeCompile = shader => {
    shader.uniforms.nearer = nearer;
    shader.vertexShader = 'uniform float nearer;\n' + shader.vertexShader.replace('#include <project_vertex>', `#include <project_vertex>
      vec4 close = projectionMatrix * vec4(mvPosition.xyz * (1. - nearer / length(mvPosition.xyz)), 1.);
      gl_Position.z = close.z / close.w * gl_Position.w;`);
  };
  return material;
};
const silk = new T.MeshStandardMaterial({ color: '#efe4c6', roughness: .45 }), bright = new T.MeshStandardMaterial({ color: '#ffd98a', roughness: .35, emissive: '#7a4a10' });
before(silk); before(bright);
const rods = [], rod = (a, b, r) => {
  const mesh = new T.Mesh(new T.CylinderGeometry(r, r, 1, 8), silk); mesh.frustumCulled = false; scene.add(mesh);
  rods.push({ mesh, a, b, from: corner(a), to: corner(b) });
};
FILM.strings.forEach((s, i) => {
  const a = place(s[0], s[1], s[2]), b = place(s[3], s[4], s[5]), r = FILM.diameter[i] * .62;
  if (i !== FILM.string) rod(a, b, r);
  rod(place(.052, s[1], face(.052, s[1])), a, r);
  rod(b, place(1.2215, s[4] * .9, .034), r);
});
const ends = [corner(place(S[0], S[1], S[2])), corner(place(S[3], S[4], S[5]))], shift = [new T.Vector3(), new T.Vector3()], up = new T.Vector3(0, 1, 0);
const ALONG = 260, ROUND = 8, xs = Float32Array.from({ length: ALONG }, (_, i) => L * i / (ALONG - 1));
const waves = new Float32Array(ALONG * PARTIALS);
for (let i = 0; i < ALONG; i++) for (let k = 0; k < PARTIALS; k++) waves[i * PARTIALS + k] = Math.sin(FILM.k[k] * xs[i]);
const still = Array.from(xs, x => place(mix(S[0], S[3], x / L), mix(S[1], S[4], x / L), mix(S[2], S[5], x / L)));
const base = still.map(p => p.clone());                     // the straight line between the two ends as they are now
const tube = new T.BufferGeometry(), skin = new T.BufferAttribute(new Float32Array(ALONG * ROUND * 3), 3), out = new T.BufferAttribute(new Float32Array(ALONG * ROUND * 3), 3);
{
  const index = [];
  for (let i = 0; i < ALONG - 1; i++) for (let j = 0; j < ROUND; j++) {
    const a = i * ROUND + j, b = i * ROUND + (j + 1) % ROUND;
    index.push(a, b, a + ROUND, b, b + ROUND, a + ROUND);
  }
  tube.setIndex(index); tube.setAttribute('position', skin); tube.setAttribute('normal', out);
}
const played = new T.Mesh(tube, bright); played.frustumCulled = false; scene.add(played);
const GHOSTS = 12, ghosts = Array.from({ length: GHOSTS }, (_, i) => {
  const g = new T.BufferGeometry(); g.setAttribute('position', new T.BufferAttribute(new Float32Array(ALONG * 3), 3));
  const l = new T.Line(g, before(new T.LineBasicMaterial({ color: '#ffcf70', transparent: true, opacity: .75 * (1 - i / GHOSTS), depthWrite: false })));
  l.frustumCulled = false; scene.add(l); return l;
});

// the hands. The blade is the model's own: 7 mm long, with its tip, its path and its lean.
// The hand itself is not simulated, so it is only a shape of thin ink around the nail and the fingertip.
const ink = () => new T.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { show: { value: 1 } },
  vertexShader: 'varying vec3 n, e; varying float far; void main(){ far = position.y; vec4 p = modelViewMatrix * vec4(position, 1.); n = normalMatrix * normal; e = -p.xyz; gl_Position = projectionMatrix * p; }',
  fragmentShader: `varying vec3 n, e; varying float far; uniform float show;
    void main(){ float edge = 1. - abs(dot(normalize(n), normalize(e))); vec3 c = mix(vec3(.93,.80,.70), vec3(.25,.16,.14), smoothstep(.45, 1., edge));
      gl_FragColor = vec4(c, show * (1. - smoothstep(.014, .038, far)) * mix(.34, .92, smoothstep(.25, .95, edge))); }` });
const digit = long => new T.LatheGeometry([[0, 0], [.0022, .0004], [.0042, .0017], [.0058, .0041], [.0067, .0076], [.0071, .012], [.0070, .017], [.0068, .022], [.0073, .027], [.0076, .031], [.0073, .036], [.0071, .044], [.0072, long]]
  .map(([r, y]) => new T.Vector2(r, y)), 40);
const right = ink(), left = ink();
const horn = new T.MeshStandardMaterial({ color: '#fff6e6', roughness: .3, transparent: true, side: T.DoubleSide });
const nail = new T.Group();
{
  const s = new T.Shape(); s.moveTo(-.0036, .009); s.quadraticCurveTo(-.0042, .001, 0, 0); s.quadraticCurveTo(.0042, .001, .0036, .009); s.closePath();
  const g = new T.ExtrudeGeometry(s, { depth: .0005, bevelEnabled: true, bevelSize: .0002, bevelThickness: .0002, bevelSegments: 2, curveSegments: 24 });
  g.translate(0, 0, -.00025);
  nail.add(new T.Mesh(g, horn));
  const tip = new T.Mesh(digit(.06), right);
  tip.position.set(0, .0035, .0058); tip.rotation.x = .12; nail.add(tip);
}
scene.add(nail);
const finger = new T.Mesh(digit(.07), left); scene.add(finger);

// the air, on an upright sheet through the middle of the qin
const cells = new Uint8Array(AIR[0] * AIR[1]).fill(128);
const sheet = new T.DataTexture(cells, AIR[0], AIR[1], T.RedFormat);
sheet.magFilter = sheet.minFilter = T.LinearFilter; sheet.unpackAlignment = 1;
const wind = new T.ShaderMaterial({
  uniforms: { sheet: { value: sheet }, size: { value: new T.Vector2(...AIR) }, show: { value: 0 } }, transparent: true, depthWrite: false, side: T.DoubleSide,
  vertexShader: 'varying vec2 u; void main(){ u = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
  fragmentShader: `varying vec2 u; uniform sampler2D sheet; uniform vec2 size; uniform float show;
    float look(vec2 at){                                                // smooth between the points of the grid
      vec2 p = at * (size - 1.) , i = floor(p), f = p - i, g = 1. - f;
      vec2 w0 = g*g*g/6., w1 = (4. - 6.*f*f + 3.*f*f*f)/6., w3 = f*f*f/6., w2 = 1. - w0 - w1 - w3;
      vec2 a = w0 + w1, b = w2 + w3, pa = (i - .5 + w1/a) / size, pb = (i + 1.5 + w3/b) / size;
      return (texture2D(sheet, pa).r*a.x + texture2D(sheet, vec2(pb.x,pa.y)).r*b.x)*a.y + (texture2D(sheet, vec2(pa.x,pb.y)).r*a.x + texture2D(sheet, pb).r*b.x)*b.y;
    }
    void main(){
      float v = (look(u) - .50196) * 2.;
      vec2 e = smoothstep(vec2(0.), vec2(.14, .07), u) * smoothstep(vec2(0.), vec2(.14, .22), 1. - u);
      float a = abs(v) * e.x * e.y * show;
      gl_FragColor = v > 0. ? vec4(.13,.21,.27, min(a * 1.6, .85)) : vec4(.78,.27,.18, min(a * 1.3, .75));
    }`,
});
{
  const [x0, x1] = FILM.air.x, [z0, z1] = FILM.air.z, m = new T.Mesh(new T.PlaneGeometry(x1 - x0, z1 - z0), wind);
  m.position.copy(place((x0 + x1) / 2, 0, (z0 + z1) / 2)); m.renderOrder = 5; scene.add(m);
}

// ---- one moment ----
const bend = new Float32Array(ALONG * 2);
function shapeOf(note, frame, swing) {                       // up and across, metres on screen
  const i = clamp(frame, 0, FRAMES - 1), a = Math.floor(i), b = Math.min(a + 1, FRAMES - 1), t = i - a, q = note.partials, n = 2 * PARTIALS;
  bend.fill(0);
  for (let d = 0; d < 2; d++) for (let k = 0; k < PARTIALS; k++) {
    const v = mix(q[a * n + d * PARTIALS + k], q[b * n + d * PARTIALS + k], t);
    if (v) for (let j = 0; j < ALONG; j++) bend[2 * j + d] += v * waves[j * PARTIALS + k];
  }
  // Where the left finger holds the string is drawn true to size. Only the swing around that is enlarged.
  const held = note.finger[1][a] > 0 ? note.finger[0] : 0, h = held ? Math.round(held / L * (ALONG - 1)) : 0;
  const down = held ? [bend[2 * h], bend[2 * h + 1]] : [0, 0];
  for (let j = 0; j < ALONG; j++) for (let d = 0; d < 2; d++) {
    const line = held ? down[d] * (xs[j] < held ? xs[j] / held : (L - xs[j]) / (L - held)) : 0;
    bend[2 * j + d] = line + swing * (bend[2 * j + d] - line);
  }
  return down;
}
const M = FILM.hz.length, moves = unpack(FILM.move), amounts = new Float32Array(M);
function draw(note, frame, look) {
  const i = clamp(frame, 0, FRAMES - 1), a = Math.floor(i), b = Math.min(a + 1, FRAMES - 1), t = i - a;
  // wood
  for (let m = 0; m < M; m++) amounts[m] = mix(note.modes[a * M + m], note.modes[b * M + m], t);
  const P = now.array, W = swell.array;
  for (let v = 0, k = 0; v < points; v++) {
    let x = 0, y = 0, z = 0;
    for (let m = 0; m < M; m++, k++) { x += amounts[m] * moves[k]; y += amounts[m] * moves[k + M]; z += amounts[m] * moves[k + 2 * M]; }
    k += 2 * M;
    P[3 * v] = rest[3 * v] + look.wood * x; P[3 * v + 1] = rest[3 * v + 1] + look.wood * z; P[3 * v + 2] = rest[3 * v + 2] + look.wood * y;
    const side = FILM.sides[v];
    W[v] = 1e6 * (side > 3 ? z : side > 1 ? y : x) * (side % 2 ? 1 : -1);
  }
  now.needsUpdate = swell.needsUpdate = true; bodyShape.computeVertexNormals();
  lacquer.uniforms.lines.value = look.lines; nearer.value = look.string > 1.5 ? .045 : 0;
  for (const { mesh, home, at } of riders) mesh.position.copy(carried(at, shift[0])).add(home);
  for (const { mesh, a, b, from, to } of rods) {
    const p = carried(from, new T.Vector3()).add(a), q = carried(to, new T.Vector3()).add(b);
    mesh.position.copy(p).lerp(q, .5); mesh.scale.set(1, p.distanceTo(q), 1); mesh.quaternion.setFromUnitVectors(up, q.sub(p).normalize());
  }
  carried(ends[0], shift[0]); carried(ends[1], shift[1]);
  for (let j = 0; j < ALONG; j++) base[j].copy(still[j]).addScaledVector(shift[0], 1 - xs[j] / L).addScaledVector(shift[1], xs[j] / L);
  // strings
  for (let g = GHOSTS - 1; g >= 0; g--) {
    const old = i - (g + 1) * 2.2, line = ghosts[g]; line.visible = old > RELEASE - 4 && look.trail;
    if (!line.visible) continue;
    shapeOf(note, old, look.string);
    const p = line.geometry.attributes.position;
    for (let j = 0; j < ALONG; j++) p.setXYZ(j, base[j].x, base[j].y + bend[2 * j], base[j].z + bend[2 * j + 1]);
    p.needsUpdate = true;
  }
  const down = shapeOf(note, i, look.string), r = FILM.diameter[FILM.string] / 2 * look.thick;
  for (let j = 0; j < ALONG; j++) for (let s = 0; s < ROUND; s++) {
    const w = s / ROUND * 2 * Math.PI, c = Math.cos(w), n = Math.sin(w);
    skin.setXYZ(j * ROUND + s, base[j].x, base[j].y + bend[2 * j] + c * r, base[j].z + bend[2 * j + 1] + n * r); out.setXYZ(j * ROUND + s, 0, c, n);
  }
  skin.needsUpdate = out.needsUpdate = true;
  // right hand
  const na = note.nail[a], nb = note.nail[b], lean = mix(na[2], nb[2], t), sx = note.nail_x / L * (ALONG - 1), jn = Math.floor(sx);
  const p0 = base[jn].clone().lerp(base[jn + 1], sx - jn), gone = smooth((i - RELEASE - 22) / 26);
  nail.position.set(p0.x, p0.y + look.string * mix(na[1], nb[1], t), p0.z + look.string * mix(na[0], nb[0], t));
  nail.rotation.set(-lean, 0, 0); nail.scale.setScalar(look.hand); nail.visible = gone < 1 && i < FRAMES;
  horn.opacity = 1 - gone; right.uniforms.show.value = 1 - gone;
  // left hand
  finger.visible = note.finger[1][a] > 0;
  if (finger.visible) {
    const h = Math.round(note.finger[0] / L * (ALONG - 1)), dir = new T.Vector3(0, .6, -.8);
    finger.position.set(base[h].x, base[h].y + down[0] + .0034, base[h].z + down[1] + .0042);
    finger.quaternion.setFromUnitVectors(new T.Vector3(0, 1, 0), dir);
  }
  // air: a power below one, so that the far, weak waves can be seen beside the near, strong ones
  wind.uniforms.show.value = look.air;
  if (look.air > .01) {
    const f = i / 2, fa = Math.floor(f), fb = Math.min(fa + 1, Math.ceil(FRAMES / 2) - 1), u = f - fa, n = cells.length;
    for (let c = 0; c < n; c++) {
      const v = mix(note.pressure[fa * n + c], note.pressure[fb * n + c], u) / (note.loudest * .4);
      cells[c] = 128 + 127 * clamp(Math.sign(v) * Math.abs(v) ** .65, -1, 1);
    }
    sheet.needsUpdate = true;
  }
}

// ---- where to look from ----
const nailAt = n => still[Math.round(n.nail_x / L * (ALONG - 1))], fingerAt = n => still[Math.round((n.finger[1][300] > 0 ? n.finger[0] : L / 2) / L * (ALONG - 1))];
const slower = f => Math.round(1 / (f * FILM.step) / 10) * 10;
const STEPS = {
  Nail: { at: n => nailAt(n).clone().add(new T.Vector3(0, .002, 0)), far: .15, turn: .95, tilt: .30, from: 8, to: 168, pace: 20, string: 1, wood: 0, hand: 1, thick: 1, lines: 0, air: 0, trail: 0, narrow: .12,
    words: n => `The nail lands beside string 三, drags it aside, leans over and slips off. Here everything has its true shape: the string gives way by ${pulled(n)} mm before it escapes. A harder stroke hooks it deeper.` },
  String: { at: () => new T.Vector3(0, .02, -.05), far: 1.8, turn: .0, tilt: 1.05, from: 118, to: 560, pace: 30, string: 12, wood: 0, hand: 2.2, thick: 2.6, lines: 0, air: 0, trail: 1, narrow: 1.44, tall: { turn: -.95, tilt: .95, narrow: 1.3 },
    words: n => ({
      open: 'The bend the nail made does not simply spring back. It runs along the string at 196 metres a second, turns round at both ends and is back 87 times a second. That is the note, F.',
      stopped: 'The bend now runs only between the bridge and the finger. Its way is shorter, so it is back sooner, 131 times a second. The string behind the finger stays almost still.',
      harmonic: 'The finger only touches the string, at one third of its length from the tail. All waves that would move there die. What is left swings in three parts, and the two points between them stand still.' })[n] },
  Finger: { at: n => fingerAt(n).clone().add(new T.Vector3(0, .004, 0)), far: .42, turn: .55, tilt: .34, from: 90, to: 500, pace: 30, string: 3, wood: 0, hand: 1.2, thick: 1.2, lines: 0, air: 0, trail: 1, narrow: .3,
    words: n => ({
      open: 'An open string has no finger on it. This is its middle, where it swings widest. Choose the stopped note or the harmonic to see what the left hand does.',
      stopped: 'The left thumb presses the string onto the wood with 7 newtons, like the weight of a 700 gram book. The fingertip is soft, so it takes a little of the sound away, first of all the highs.',
      harmonic: 'The fingertip rests on the string with 0.2 newtons, the weight of a letter, and never presses it down. It leaves after a sixth of a second and the string rings on alone.' })[n] },
  Wood: { at: () => new T.Vector3(0, .02, 0), far: 1.95, turn: -.22, tilt: .62, from: 126, to: 600, pace: 26, string: 4, wood: 1000, hand: 2, thick: 1.4, lines: 1, air: 0, trail: 1, narrow: 1.5, tall: { turn: -.9, tilt: .8, narrow: 1.2 },
    words: n => `The string tugs at the bridge and at the tail, and the whole box bends. It moves at most ${notes[n].wood_um.toFixed(0)} thousandths of a millimetre, much less than a hair is thick. Each gold line is half a thousandth. Orange rises, dark sinks. The slow sway on its feet is left out.` },
  Air: { at: () => new T.Vector3(0, .22, 0), far: 2.75, turn: .0, tilt: .16, from: 126, to: 520, pace: 22, string: 5, wood: 900, hand: 2, thick: 1.5, lines: 1, air: 1, trail: 1, narrow: 1.5,
    words: () => 'The moving wood squeezes the air and lets it go. Dark is pressed air, red is thinned air. The waves leave at 343 metres a second and reach your ear a metre away after 3 thousandths of a second. The string itself is too thin to be heard.' },
};
function pulled(name) {                                       // how far the nail takes the string along, in millimetres
  const n = notes[name], j = Math.round(n.nail_x / L * (ALONG - 1)), at = f => { shapeOf(n, f, 1); return [bend[2 * j], bend[2 * j + 1]]; }, from = at(0);
  let most = 0; for (let f = 0; f < RELEASE; f++) { const p = at(f); most = Math.max(most, Math.hypot(p[0] - from[0], p[1] - from[1])); }
  return (1000 * most).toFixed(1);
}
const view = { at: new T.Vector3(), far: 2, turn: 0, tilt: .5, string: 5, wood: 0, hand: 1, thick: 1, lines: 0, air: 0, trail: 1 };
const own = { turn: 0, tilt: 0, zoom: 1 };
let step = 'String', note = 'open', frame = 0, playing = true, rested = 0;
function aim(target, much) {
  const wide = canvas.clientWidth / Math.max(1, canvas.clientHeight), s = { ...STEPS[target], ...(wide < 1.3 && STEPS[target].tall) }, fits = s.narrow / (2 * Math.tan(T.MathUtils.degToRad(14)) * wide);
  view.at.lerp(s.at(notes[note]), much);
  for (const k of ['turn', 'tilt', 'string', 'wood', 'hand', 'thick', 'lines', 'air']) view[k] = mix(view[k], s[k], much);
  view.far = mix(view.far, Math.max(s.far * .62, fits), much); view.trail = s.trail;
}
function render() {
  const w = canvas.clientWidth, h = canvas.clientHeight, size = renderer.getSize(new T.Vector2());
  if (size.x !== w || size.y !== h) { renderer.setPixelRatio(Math.min(2, devicePixelRatio)); renderer.setSize(w, h, false); }
  camera.aspect = w / h; camera.updateProjectionMatrix();
  const turn = view.turn + own.turn, tilt = clamp(view.tilt + own.tilt, -1.3, 1.5), far = view.far * own.zoom;
  camera.position.set(Math.sin(turn) * Math.cos(tilt), Math.sin(tilt), Math.cos(turn) * Math.cos(tilt)).multiplyScalar(far).add(view.at);
  camera.lookAt(view.at);
  camera.setViewOffset(w, h, 0, -.07 * h, w, h);               // leave room for the title
  draw(notes[note], frame, view);
  renderer.render(scene, camera);
}
window.QIN = { view, own, STEPS, aim, render, set: (s, n, f) => { step = s; note = n; frame = f; }, stop: () => { playing = false; stopped = true; }, RELEASE };
let stopped = false;

// ---- the controls ----
const NAMES = { open: ['Open', '散三'], stopped: ['Stopped', '大9三'], harmonic: ['Harmonic', '泛9三'] };
$('steps').innerHTML = Object.keys(STEPS).map(s => `<button class="pick" id="step-${s}">${s}</button>`).join('');
$('notes').innerHTML = Object.entries(NAMES).map(([k, [en, zh]]) => `<button class="pick" id="note-${k}">${en} <span class="long" lang="zh-Hant">${zh}</span></button>`).join('');
function tell() {
  const s = STEPS[step];
  for (const k in STEPS) $('step-' + k).setAttribute('aria-pressed', k === step);
  for (const k in NAMES) $('note-' + k).setAttribute('aria-pressed', k === note);
  $('words').textContent = s.words(note);
  const big = [s.string > 1 && `string ${s.string} times`, s.wood && `wood ${s.wood} times`].filter(Boolean).join(', ');
  $('scale').textContent = `${slower(s.pace)} times slower than life. ` + (big ? `Movement enlarged: ${big}.` : 'Nothing is enlarged.');
  $('play').textContent = playing ? 'Pause' : 'Play';
}
const start = () => { frame = STEPS[step].from; rested = 0; own.turn = own.tilt = 0; own.zoom = 1; tell(); };
for (const k in STEPS) $('step-' + k).onclick = () => { step = k; if (k === 'Finger' && note === 'open') note = 'stopped'; start(); };
for (const k in NAMES) $('note-' + k).onclick = () => { note = k; start(); };
$('play').onclick = () => { playing = !playing; tell(); };
$('time').oninput = e => { const s = STEPS[step]; frame = mix(s.from, s.to, e.target.value / 1000); playing = false; tell(); };
let sounding;
$('sun').onclick = () => { sounding?.pause(); sounding = new Audio('data:audio/mpeg;base64,' + notes[note].sound); sounding.play().catch(() => {}); };
const fingers = new Map();
canvas.onpointerdown = e => { fingers.set(e.pointerId, [e.clientX, e.clientY]); canvas.setPointerCapture(e.pointerId); };
canvas.onpointerup = canvas.onpointercancel = e => fingers.delete(e.pointerId);
canvas.onpointermove = e => {
  const was = fingers.get(e.pointerId); if (!was) return;
  const apart = () => { const [a, b] = [...fingers.values()]; return Math.hypot(a[0] - b[0], a[1] - b[1]); };
  if (fingers.size === 2) { const before = apart(); fingers.set(e.pointerId, [e.clientX, e.clientY]); own.zoom = clamp(own.zoom * before / Math.max(1, apart()), .15, 3); return; }
  own.turn -= (e.clientX - was[0]) * .006; own.tilt += (e.clientY - was[1]) * .006;
  own.tilt = clamp(own.tilt, -1.3 - view.tilt, 1.5 - view.tilt); fingers.set(e.pointerId, [e.clientX, e.clientY]);
};
canvas.addEventListener('wheel', e => { e.preventDefault(); own.zoom = clamp(own.zoom * Math.exp(e.deltaY * .001), .15, 3); }, { passive: false });

if (matchMedia('(prefers-reduced-motion: reduce)').matches) playing = false;
start(); if (!playing) frame = 240;
aim(step, 1);
let last = performance.now();
const tick = time => {
  if (stopped) return;
  const dt = Math.min(.1, (time - last) / 1000), s = STEPS[step]; last = time;
  if (playing) { frame += dt * s.pace; if (frame > s.to) { frame = s.to; rested += dt; if (rested > .6) { frame = s.from; rested = 0; } } $('time').value = 1000 * (frame - s.from) / (s.to - s.from); }
  aim(step, 1 - Math.exp(-dt * 4)); render(); requestAnimationFrame(tick);
};
requestAnimationFrame(tick);
}
