import * as T from "./vendor/three.module.min.js";
export function crear(host, simplify) {
  const renderer = new T.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  host.replaceChildren(renderer.domElement);
  const scene = new T.Scene(),
    cam = new T.OrthographicCamera(),
    rooms = [],
    beds = [],
    personas = [],
    rings = [],
    shines = [];
  scene.add(new T.HemisphereLight(0xfff8e5, 0xcabfae, 2.4));
  const sun = new T.DirectionalLight(0xfff3da, 2);
  sun.position.set(-5, 10, 6);
  scene.add(sun);
  function mesh(geo, color, x, y, z, parent = scene) {
    const obj = new T.Mesh(
      geo,
      new T.MeshStandardMaterial({ color, roughness: 0.88 }),
    );
    obj.position.set(x, y, z);
    parent.add(obj);
    return obj;
  }
  const box = (w, h, d, c, x, y, z, parent) =>
    mesh(new T.BoxGeometry(w, h, d), c, x, y, z, parent);
  const ball = (r, c, x, y, z, parent) =>
    mesh(new T.SphereGeometry(r, 16, 12), c, x, y, z, parent);
  const ivory = 0xf4ede0,
    wood = 0xab8054,
    sage = 0x86a9e8;
  box(16, 0.23, 6.6, 0xcabca6, 0, -0.16, 0);
  box(15.9, 0.1, 6.5, ivory, 0, 0, 0);
  box(14, 0.035, 0.045, 0xc69c52, 0, 0.08, 2.65);
  box(15.9, 2.4, 0.15, ivory, 0, 1.22, -3.15);
  box(0.16, 2.4, 5, ivory, -7.85, 1.22, -0.68);
  // Reception desk, ribbed oak front, waiting seats and wall sign.
  box(2.7, 0.85, 0.85, wood, -5.65, 0.5, -0.6);
  box(2.85, 0.15, 1, ivory, -5.65, 1, -0.6);
  for (let i = 0; i < 18; i++)
    box(0.045, 0.7, 0.06, 0xcfa775, -6.9 + i * 0.15, 0.5, -0.15);
  for (let i = 0; i < 3; i++) {
    box(0.64, 0.3, 0.73, sage, -7 + i * 0.88, 0.43, 1);
    box(0.64, 0.55, 0.17, sage, -7 + i * 0.88, 0.67, 0.66);
  }
  const sign = document.createElement("canvas");
  sign.width = 640;
  sign.height = 160;
  const ctx = sign.getContext("2d");
  ctx.fillStyle = "#f4ede0";
  ctx.fillRect(0, 0, 640, 160);
  ctx.fillStyle = "#49371f";
  ctx.font = "56px Georgia";
  ctx.textAlign = "center";
  ctx.fillText("Punto Láser", 320, 80);
  ctx.font = "25px sans-serif";
  ctx.fillText("C E N T E R", 320, 127);
  const panel = new T.Mesh(
    new T.PlaneGeometry(2.9, 0.76),
    new T.MeshBasicMaterial({ map: new T.CanvasTexture(sign) }),
  );
  panel.position.set(-5.8, 1.65, -3.06);
  scene.add(panel);
  function persona(color, x, y, z) {
    const group = new T.Group();
    scene.add(group);
    mesh(new T.CapsuleGeometry(0.13, 0.34, 4, 12), color, 0, 0.25, 0, group);
    ball(0.135, color, 0, 0.66, 0, group);
    group.position.set(x, y, z);
    return group;
  }
  for (let i = 0; i < 3; i++) {
    const x = -2.1 + i * 3.93;
    rooms.push(x);
    box(0.13, 1.72, 4.45, ivory, x - 1.75, 0.87, -0.87);
    box(3.52, 0.07, 4.35, 0xe3d9ca, x, 0.095, -0.88);
    box(0.55, 0.58, 1.65, wood, x, 0.45, -0.75);
    box(1.18, 0.22, 2.32, 0xfffaf1, x, 0.85, -0.78);
    beds.push(box(1.16, 0.09, 1.38, sage, x, 0.99, -0.48));
    box(0.92, 0.13, 0.47, 0xf8f3e8, x, 1.02, -1.53);
    const team = persona(0x503c2b, x - 0.79, 0.13, -0.6),
      client = persona(0xd7ad65, x, 1.13, -0.53);
    client.rotation.x = -Math.PI / 2;
    const sparks = new T.Group();
    scene.add(sparks);
    sparks.position.set(x, 1.35, 1);
    for (let j = 0; j < 4; j++)
      ball(0.045, 0xffdd87, (j - 1.5) * 0.13, Math.sin(j) * 0.16, 0, sparks);
    shines.push(sparks);
    personas.push([team, client]);
    const ring = mesh(
      new T.RingGeometry(0.65, 0.7, 52),
      0xc69c52,
      x,
      0.16,
      0.46,
    );
    ring.rotation.x = -Math.PI / 2;
    rings.push(ring);
    box(0.53, 0.68, 0.56, wood, x + 1, 0.46, -1.96);
    ball(0.18, sage, x + 1, 0.95, -1.96);
  }
  const cart = new T.Group();
  scene.add(cart);
  box(0.58, 0.56, 0.64, 0x5b7c8d, 0, 0.52, 0, cart);
  box(0.16, 0.48, 0.15, 0x7d939c, 0, 1, 0, cart);
  box(0.49, 0.2, 0.39, 0x405761, 0, 1.23, 0, cart);
  for (const x of [-0.22, 0.22])
    for (const z of [-0.22, 0.22]) ball(0.1, 0x443d32, x, 0.17, z, cart);
  const ghost = cart.clone(true);
  ghost.traverse(o => { if(o.isMesh) o.material=new T.MeshBasicMaterial({color:0xe9c87c,transparent:true,opacity:.48}); });
  scene.add(ghost);
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  if(!reduced.matches) renderer.domElement.animate([{opacity:0,transform:"translateY(7px)"},{opacity:1,transform:"none"}], {duration:420});
  let yaw = 0.31,
    zoom = 1,
    drag,
    frame,
    state,
    callback,
    oldMachine;
  function paint() {
    const w = host.clientWidth,
      h = host.clientHeight;
    if (w <= 0 || h <= 0) return;
    renderer.setSize(w, h, false);
    const span = Math.max(9.2, (17 * h) / w) / zoom;
    Object.assign(cam, {
      left: (-span * w) / h / 2,
      right: (span * w) / h / 2,
      top: span / 2,
      bottom: -span / 2,
      near: 0.1,
      far: 100,
    });
    cam.position.set(20 * Math.sin(yaw), 12, 20 * Math.cos(yaw));
    cam.lookAt(0, 0.5, 0);
    cam.updateProjectionMatrix();
    renderer.render(scene, cam);
    callback?.(
      rooms.map((x) => {
        const v = new T.Vector3(x, 0.12, 1.75).project(cam);
        return [(v.x + 1) * 50, (1 - v.y) * 50];
      }),
    );
  }
  host.onpointerdown = (e) => {
    if (drag || !e.isPrimary || e.button !== 0) return;
    drag = [e.clientX, yaw, e.pointerId];
    host.setPointerCapture(e.pointerId);
  };
  host.onpointermove = (e) => {
    if (drag && e.pointerId === drag[2]) {
      yaw = Math.max(
        -0.12,
        Math.min(0.74, drag[1] + (e.clientX - drag[0]) * 0.003),
      );
      paint();
    }
  };
  const endDrag = (e) => {
    if (!drag || e && e.pointerId !== drag[2]) return;
    const pointerId = drag[2];
    drag = null;
    if (host.hasPointerCapture(pointerId)) host.releasePointerCapture(pointerId);
  };
  host.onpointerup = host.onpointercancel = host.onlostpointercapture = endDrag;
  const blur = () => endDrag();
  window.addEventListener("blur", blur);
  host.onwheel = (e) => {
    if (e.ctrlKey) {
      e.preventDefault();
      zoom = Math.max(0.82, Math.min(1.25, zoom - Math.sign(e.deltaY) * 0.05));
      paint();
    }
  };
  const observer = new ResizeObserver(paint);
  observer.observe(host);
  return {
    draw(s, labels, payload) {
      state = s;
      ghost.visible=!!payload.propuesta?.usa_maquina && s.rooms.some(r=>r.propuesta);
      if(ghost.visible) ghost.position.set(rooms[payload.propuesta.cabina-1],0,1);
      sun.color.set(payload.modo==="evaluacion"?0xf4c382:0xfff3da);
      callback = labels;
      state.rooms.forEach((r, i) =>
        beds[i]?.material.color.set(
          r.estado === "Libre"
            ? sage
            : r.estado === "Pausa"
              ? 0xaaa399
              : 0xe2be71,
        ),
      );
      state.rooms.forEach((r, i) => {
        if (!personas[i]) return;
        personas[i][0].visible = [
          "Alistamiento",
          "En servicio",
          "Limpieza",
        ].includes(r.estado);
        personas[i][1].visible = r.estado === "En servicio";
        shines[i].visible = r.estado === "Limpieza";
        rings[i].visible = !!r.cita || !!r.siguiente || r.propuesta;
        rings[i].scale.setScalar(0.6 + 0.35 * r.progreso);
        if (r.estado === "Esperando llegada" || r.estado === "En espera") {
          personas[i][1].visible = true;
          personas[i][1].rotation.x = 0;
          personas[i][1].position.set(-7 + i * 0.88, 0.64, 1);
        } else {
          personas[i][1].rotation.x = -Math.PI / 2;
          personas[i][1].position.set(rooms[i], 1.13, -0.53);
        }
        rings[i].material.color.set(
          r.estado === "Alistamiento" ? sage : 0xd5b771,
        );
      });
      const target = s.maquina ? rooms[s.maquina - 1] : 7.25,
        z = s.maquina ? 1 : 2.55;
      if (oldMachine !== s.maquina) {
        cancelAnimationFrame(frame);
        const start = performance.now(),
          x0 = cart.position.x,
          z0 = cart.position.z;
        let frames=0;
        const animate = (now) => {
          frames++;
          if(now-start>750 && frames*1000/(now-start)<30 && !document.hidden){simplify();return;}
          const f = Math.min(1, (now - start) / 1200);
          const corridor=2.65;
          const x=x0+(target-x0)*Math.max(0,Math.min(1,(f-.2)/.6));
          const depth=f<.2?z0+(corridor-z0)*f/.2:f>.8?corridor+(z-corridor)*(f-.8)/.2:corridor;
          cart.position.set(x,0,depth);
          paint();
          if (f < 1 && !document.hidden) frame = requestAnimationFrame(animate);
        };
        if (
          oldMachine === undefined ||
          matchMedia("(prefers-reduced-motion: reduce)").matches
        )
          cart.position.set(target, 0, z);
        else frame = requestAnimationFrame(animate);
        oldMachine = s.maquina;
      }
      paint();
    },
    reset() {
      yaw = 0.31;
      zoom = 1;
      paint();
    },
    dispose() {
      endDrag();
      window.removeEventListener("blur", blur);
      observer.disconnect();
      cancelAnimationFrame(frame);
      renderer.dispose();
      scene.traverse((o) => {
        o.geometry?.dispose();
        o.material?.map?.dispose();
        o.material?.dispose();
      });
      host.onpointermove = host.onpointerdown = host.onwheel = null;
      host.onpointerup = host.onpointercancel = host.onlostpointercapture = null;
    },
  };
}
