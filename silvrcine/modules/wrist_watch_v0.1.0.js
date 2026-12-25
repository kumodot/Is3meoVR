// Wrist watch v0.1.0 - a self-contained module for SilVRCine (works in any three.js WebXR app).
//
// A small watch on one wrist. Look at it and a panel opens above it: time, headset battery, PC link, what is
// playing, and big buttons. Press them with the other controller's laser + trigger, or by touching them.
//
// The module knows nothing about the cinema. The app gives it:
//   status()  -> { link: 'live' | 'linked' | 'connecting' | 'off', app, title, fps }
//   action(id)   called when a button is pressed
//   layout()  -> { x, y, z, roll, size } meters / degrees, read every frame (x = out from the wrist, z = toward the elbow)
//   buttons      optional list of { id, label, icon }, 4 per row
// and calls update() every frame while in VR. Everything it draws lives in one group, dispose() removes it.
import * as THREE from 'three';

export const WATCH_VERSION = '0.1.0';
export const DEFAULT_BUTTONS = [
  { id: 'seekBack', label: 'Back', icon: 'rew' }, { id: 'playPause', label: 'Play / Pause', icon: 'play' },
  { id: 'seekFwd', label: 'Forward', icon: 'fwd' }, { id: 'mute', label: 'Mute', icon: 'mute' },
  { id: 'volDown', label: 'Volume', icon: 'minus' }, { id: 'volUp', label: 'Volume', icon: 'plus' },
  { id: 'library', label: 'Library', icon: 'grid' }, { id: 'menu', label: 'Menu', icon: 'list' },
];
const LINK = { live: ['#5fdc7c', 'PC live'], linked: ['#ffd43b', 'PC linked'], connecting: ['#ffd43b', 'Connecting'], off: ['#ff6b5e', 'PC off'] };
const ACCENT = '#ffb347', FG = '#f2f4f8', DIM = '#a7aebd';
const PW = 640, PH = 480, PANEL_W = 0.15, PANEL_H = PANEL_W * PH / PW;
const COLS = 4, BX = 20, BY = 232, BW = 144, BH = 112, GAP = 8;

export function createWristWatch({ status, action, layout, buttons = DEFAULT_BUTTONS }) {
  const root = new THREE.Group();
  root.name = 'WristWatch';
  root.visible = false;

  // ---- watch body: strap + case, one mesh with vertex colors, not lit (you must find it in the dark) ----
  const body = new THREE.Mesh(bodyGeometry(), new THREE.MeshBasicMaterial({ vertexColors: true }));
  root.add(body);
  const face = canvasPlane(192, 192, 0.034, 0.034);
  face.mesh.position.z = 0.0076;
  root.add(face.mesh);

  // ---- panel: floats over the watch and turns to you, drawn over everything so the hand never hides it ----
  const panel = canvasPlane(PW, PH, PANEL_W, PANEL_H);
  panel.mesh.material.depthTest = false;
  panel.mesh.renderOrder = 30;
  panel.mesh.visible = false;
  let host = null; // the object the panel is parented to (scene space)

  let battery = null;
  if (navigator.getBattery) navigator.getBattery().then((b) => { battery = b; }).catch(() => {});

  const s = { open: 0, look: 0, hover: -1, pressed: -1, flash: 0, tipFront: false, faceKey: '', panelKey: '', placed: false };
  const v = { n: new THREE.Vector3(), c: new THREE.Vector3(), eye: new THREE.Vector3(), gaze: new THREE.Vector3(), up: new THREE.Vector3(), t: new THREE.Vector3(), r: new THREE.Vector3(), p: new THREE.Vector3() };
  const q = new THREE.Quaternion(), qi = new THREE.Quaternion(), m = new THREE.Matrix4(), ray = new THREE.Raycaster();

  function rect(i) { return { x: BX + (i % COLS) * (BW + GAP), y: BY + Math.floor(i / COLS) * (BH + GAP), w: BW, h: BH }; }
  function buttonAt(u, w) { // canvas uv (0..1, v up)
    const x = u * PW, y = (1 - w) * PH;
    return buttons.findIndex((_, i) => { const r = rect(i); return x >= r.x && x <= r.x + r.w && y >= r.y && y <= r.y + r.h; });
  }
  function press(i) {
    if (i < 0) return false;
    s.pressed = i; s.flash = 0.18;
    action(buttons[i].id);
    return true;
  }

  /**
   * One frame. Returns the distance of the laser hit on the panel, or null.
   * wrist: Object3D the watch is worn on (a controller grip, or a wrist joint later), hand: 'left' | 'right'
   * ray: { origin, dir } of the other hand or null, tip: point that can touch the buttons or null, allow: false keeps the panel shut
   */
  function update(dt, { wrist, hand, camera, scene, laser = null, tip = null, allow = true }) {
    if (!wrist) { hide(); return null; }
    if (root.parent !== wrist) wrist.add(root);
    if (host !== scene) { host = scene; scene.add(panel.mesh); }
    root.visible = true;
    const L = layout(), side = hand === 'left' ? -1 : 1, roll = THREE.MathUtils.degToRad(L.roll);
    // back of the hand = out to the side, turned up by "roll"
    v.n.set(side * Math.cos(roll), Math.sin(roll), 0);
    root.position.set(side * L.x, L.y, L.z);
    root.scale.setScalar(L.size);
    v.t.set(0, 0, 1); v.r.crossVectors(v.t, v.n).normalize(); // strap runs around the wrist, across the forearm
    root.quaternion.setFromRotationMatrix(m.makeBasis(v.t, v.p.crossVectors(v.n, v.t), v.n));
    root.updateWorldMatrix(true, false);

    camera.getWorldPosition(v.eye);
    camera.getWorldDirection(v.gaze);
    v.up.set(0, 1, 0).applyQuaternion(camera.getWorldQuaternion(q));
    v.c.setFromMatrixPosition(root.matrixWorld);
    v.n.set(0, 0, 1).transformDirection(root.matrixWorld);
    v.t.copy(v.eye).sub(v.c);
    const dist = v.t.length(); v.t.divideScalar(dist || 1);

    // the time on the face always stands upright for you, however the wrist is turned
    root.getWorldQuaternion(qi).invert();
    v.p.copy(v.up).applyQuaternion(qi);
    face.mesh.rotation.z = Math.atan2(-v.p.x, v.p.y);

    // open when you look at it: face toward you + near the middle of your view (or already in use)
    const facing = v.n.dot(v.t), looking = -v.gaze.dot(v.t);
    const wide = s.open > 0.5; // easier to keep open than to open
    const want = allow && dist < 0.85 && facing > (wide ? 0.1 : 0.5) && (looking > (wide ? 0.8 : 0.9) || s.hover >= 0);
    s.look = THREE.MathUtils.clamp(s.look + (want ? dt / 0.18 : -dt / 0.35), 0, 1);
    s.open += ((s.look >= 1 || (wide && s.look > 0) ? 1 : 0) - s.open) * Math.min(1, dt * 12);

    s.flash = Math.max(0, s.flash - dt);
    if (!s.flash) s.pressed = -1;
    drawFace();

    let hit = null, hover = -1;
    if (s.open > 0.02) {
      const pm = panel.mesh;
      // floats a little over the watch, upright, facing you
      v.p.copy(v.c).addScaledVector(v.n, 0.03).addScaledVector(v.up, 0.075 * L.size).addScaledVector(v.t, 0.02);
      m.lookAt(v.eye, v.p, v.up); q.setFromRotationMatrix(m);
      if (!s.placed) { pm.position.copy(v.p); pm.quaternion.copy(q); s.placed = true; }
      const k = Math.min(1, dt * 14); // follows softly: steady enough to press
      pm.position.lerp(v.p, k); pm.quaternion.slerp(q, k);
      pm.scale.setScalar(Math.max(0.001, s.open) * L.size);
      pm.material.opacity = s.open;
      pm.visible = true;
      pm.updateMatrixWorld(true);
      if (s.open > 0.6) {
        if (tip) {
          v.r.copy(tip); pm.worldToLocal(v.r); // panel space: x, y in meters, z = in front of it
          const inside = Math.abs(v.r.x) < PANEL_W / 2 && Math.abs(v.r.y) < PANEL_H / 2 && Math.abs(v.r.z) < 0.05;
          const over = inside ? buttonAt(v.r.x / PANEL_W + 0.5, v.r.y / PANEL_H + 0.5) : -1;
          if (over >= 0 && s.tipFront && v.r.z <= 0) press(over);
          if (over >= 0) hover = over;
          s.tipFront = inside ? v.r.z > 0 && (s.tipFront || v.r.z > 0.012) : v.r.z > 0; // must come back out before the next press
        }
        if (laser && hover < 0) {
          ray.set(laser.origin, laser.dir);
          const h = ray.intersectObject(pm, false)[0];
          if (h) { hit = h.distance; hover = buttonAt(h.uv.x, h.uv.y); }
        }
      }
      s.hover = hover;
      drawPanel();
    } else {
      s.hover = -1; s.placed = false; s.tipFront = false;
      panel.mesh.visible = false;
    }
    return hit;
  }
  function hide() { root.visible = false; panel.mesh.visible = false; s.open = s.look = 0; s.hover = -1; s.placed = false; }
  function dispose() {
    hide();
    for (const o of [root, panel.mesh]) if (o.parent) o.parent.remove(o);
    for (const o of [body, face.mesh, panel.mesh]) { o.geometry.dispose(); if (o.material.map) o.material.map.dispose(); o.material.dispose(); }
  }

  // ---- drawing: only when something changed ----
  function clock() { const d = new Date(); return [String(d.getHours()).padStart(2, '0'), String(d.getMinutes()).padStart(2, '0')]; }
  const charge = () => (battery ? Math.round(battery.level * 100) : null);
  function drawFace() {
    const [h, mi] = clock(), b = charge(), link = LINK[status().link] || LINK.off, key = h + mi + b + link[0];
    if (key === s.faceKey) return;
    s.faceKey = key;
    const c = face.ctx;
    c.clearRect(0, 0, 192, 192);
    c.fillStyle = '#05070b'; c.beginPath(); c.arc(96, 96, 95, 0, 7); c.fill();
    c.lineWidth = 9; c.strokeStyle = '#2a303d'; c.beginPath(); c.arc(96, 96, 84, 0, 7); c.stroke();
    if (b !== null) { c.strokeStyle = b <= 20 ? '#ff6b5e' : ACCENT; c.beginPath(); c.arc(96, 96, 84, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * b / 100); c.stroke(); }
    c.fillStyle = FG; c.textAlign = 'center'; c.textBaseline = 'middle'; c.font = 'bold 56px system-ui, sans-serif';
    c.fillText(h + ':' + mi, 96, 94, 140);
    c.fillStyle = link[0]; c.beginPath(); c.arc(96, 142, 7, 0, 7); c.fill();
    face.tex.needsUpdate = true;
  }
  function drawPanel() {
    const st = status(), [h, mi] = clock(), b = charge(), link = LINK[st.link] || LINK.off;
    const key = [h, mi, b, link[1], st.app, st.title, st.fps, s.hover, s.pressed].join('|');
    if (key === s.panelKey) return;
    s.panelKey = key;
    const c = panel.ctx;
    c.clearRect(0, 0, PW, PH);
    c.fillStyle = 'rgba(12,14,20,0.94)'; rr(c, 2, 2, PW - 4, PH - 4, 30); c.fill();
    c.strokeStyle = 'rgba(255,179,71,0.55)'; c.lineWidth = 3; rr(c, 3, 3, PW - 6, PH - 6, 29); c.stroke();
    c.textBaseline = 'middle'; c.textAlign = 'left';
    c.fillStyle = FG; c.font = 'bold 92px system-ui, sans-serif'; c.fillText(h + ':' + mi, 28, 74);
    c.textAlign = 'right'; c.font = '30px system-ui, sans-serif';
    c.fillStyle = b !== null && b <= 20 ? '#ff6b5e' : FG;
    if (b !== null) c.fillText('Headset ' + b + '%' + (battery.charging ? ' +' : ''), PW - 28, 46);
    c.fillStyle = link[0]; c.fillText(link[1], PW - 28, b !== null ? 90 : 56);
    c.textAlign = 'left';
    c.fillStyle = ACCENT; c.font = 'bold 28px system-ui, sans-serif'; c.fillText(st.app || 'No app', 28, 152, 380);
    if (st.fps) { c.textAlign = 'right'; c.fillStyle = DIM; c.font = '28px system-ui, sans-serif'; c.fillText(st.fps + ' fps', PW - 28, 152); c.textAlign = 'left'; }
    c.fillStyle = FG; c.font = '32px system-ui, sans-serif'; c.fillText(cut(c, st.title || 'Nothing playing', PW - 56), 28, 194);
    buttons.forEach((bt, i) => {
      const r = rect(i), hot = i === s.hover, down = i === s.pressed;
      c.fillStyle = down ? '#5fdc7c' : hot ? '#3c4458' : '#1d212c'; rr(c, r.x, r.y, r.w, r.h, 18); c.fill();
      if (hot && !down) { c.strokeStyle = '#5fdc7c'; c.lineWidth = 4; rr(c, r.x + 2, r.y + 2, r.w - 4, r.h - 4, 16); c.stroke(); }
      const col = down ? '#0b0c10' : FG;
      icon(c, bt.icon, r.x + r.w / 2, r.y + 44, col);
      c.fillStyle = down ? '#0b0c10' : DIM; c.textAlign = 'center'; c.font = '23px system-ui, sans-serif';
      c.fillText(bt.label, r.x + r.w / 2, r.y + 90, r.w - 10); c.textAlign = 'left';
    });
    panel.tex.needsUpdate = true;
  }

  return {
    version: WATCH_VERSION, update, hide, dispose,
    /** Trigger pulled: true when a button took it. */
    click: () => press(s.hover),
    get hover() { return s.hover >= 0; },
    get open() { return s.open > 0.5; },
    objects: { root, panel: panel.mesh },
  };
}

// ---------------- helpers ----------------
function canvasPlane(w, h, mw, mh) {
  const cv = document.createElement('canvas'); cv.width = w; cv.height = h;
  const tex = new THREE.CanvasTexture(cv); tex.colorSpace = THREE.SRGBColorSpace;
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(mw, mh), new THREE.MeshBasicMaterial({ map: tex, transparent: true, toneMapped: false }));
  return { mesh, tex, ctx: cv.getContext('2d') };
}
function bodyGeometry() {
  const pos = [], col = [], c = new THREE.Color();
  const add = (g, hex) => {
    const n = g.index ? g.toNonIndexed() : g, nr = n.attributes.normal, p = n.attributes.position;
    for (let i = 0; i < p.count; i++) {
      pos.push(p.getX(i), p.getY(i), p.getZ(i));
      const k = 0.55 + 0.45 * Math.max(0, nr.getZ(i) * 0.8 + nr.getY(i) * 0.4); // painted shading, no lights needed
      c.setHex(hex).multiplyScalar(k); col.push(c.r, c.g, c.b);
    }
  };
  add(new THREE.CylinderGeometry(0.0195, 0.021, 0.012, 24).rotateX(Math.PI / 2), 0x5a6070); // case
  add(new THREE.TorusGeometry(0.0185, 0.0016, 6, 24).translate(0, 0, 0.0065), 0xffb347);     // ring
  // strap: an oval band around the wrist (the wrist is under the case, along x)
  const N = 20, rx = 0.031, rz = 0.024, w = 0.011, y = (a) => Math.sin(a) * rx, z = (a) => Math.cos(a) * rz - rz;
  const strap = new THREE.BufferGeometry(), sp = [];
  for (let i = 0; i < N; i++) {
    const a = i / N * Math.PI * 2, b = (i + 1) / N * Math.PI * 2;
    const A = [-w, y(a), z(a)], B = [w, y(a), z(a)], C = [w, y(b), z(b)], D = [-w, y(b), z(b)];
    sp.push(...A, ...C, ...B, ...A, ...D, ...C, ...A, ...B, ...C, ...A, ...C, ...D); // both sides
  }
  strap.setAttribute('position', new THREE.Float32BufferAttribute(sp, 3)); strap.computeVertexNormals();
  add(strap, 0x2b2f3a);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  return g;
}
function rr(c, x, y, w, h, r) { c.beginPath(); if (c.roundRect) c.roundRect(x, y, w, h, r); else c.rect(x, y, w, h); }
function cut(c, t, w) { if (c.measureText(t).width <= w) return t; while (t.length > 3 && c.measureText(t + '...').width > w) t = t.slice(0, -1); return t + '...'; }
function icon(c, k, x, y, col) {
  c.fillStyle = c.strokeStyle = col; c.lineWidth = 6; c.lineCap = 'round';
  const tri = (cx, d) => { c.beginPath(); c.moveTo(cx - 11 * d, y - 18); c.lineTo(cx + 13 * d, y); c.lineTo(cx - 11 * d, y + 18); c.fill(); };
  const line = (...p) => { c.beginPath(); c.moveTo(p[0], p[1]); c.lineTo(p[2], p[3]); c.stroke(); };
  if (k === 'rew') { tri(x - 12, -1); tri(x + 12, -1); }
  else if (k === 'fwd') { tri(x - 12, 1); tri(x + 12, 1); }
  else if (k === 'play') { tri(x - 14, 1); c.fillRect(x + 8, y - 18, 8, 36); c.fillRect(x + 22, y - 18, 8, 36); }
  else if (k === 'plus' || k === 'minus') { line(x - 16, y, x + 16, y); if (k === 'plus') line(x, y - 16, x, y + 16); }
  else if (k === 'mute') { c.fillRect(x - 24, y - 8, 10, 16); c.beginPath(); c.moveTo(x - 16, y - 8); c.lineTo(x - 2, y - 20); c.lineTo(x - 2, y + 20); c.lineTo(x - 16, y + 8); c.fill(); line(x + 10, y - 9, x + 26, y + 9); line(x + 26, y - 9, x + 10, y + 9); }
  else if (k === 'grid') { for (const a of [-20, 4]) for (const b of [-20, 4]) c.fillRect(x + a, y + b, 16, 16); }
  else if (k === 'list') { for (const b of [-14, 0, 14]) line(x - 18, y + b, x + 18, y + b); }
}
