import { estados } from "./estados.js";
const el = (id) => document.getElementById(id),
  send = (type, fields = {}) =>
    parent.postMessage(
      { isStreamlitMessage: true, type: "streamlit:" + type, ...fields },
      "*",
    );
let p,
  t = 0,
  scene,
  simple = matchMedia("(max-width: 550px), (prefers-reduced-motion: reduce)").matches,
  viewInitialized = false,
  sceneLoading,
  sceneFailed = false,
  timer,
  live = false,
  nonce = 0,
  lastDate;
const host = el("drawing"),
  range = el("time");
function clock(m) {
  if (!p.reloj_apertura) return "—";
  const [h, min] = p.reloj_apertura.split(":").map(Number),
    abs = h * 60 + min + Number(m);
  return [Math.floor(abs / 60) % 24, abs % 60]
    .map((n) => String(n).padStart(2, "0"))
    .join(":");
}
function stop() {
  clearInterval(timer);
  timer = null;
  live = false;
  el("play").textContent = "▶︎";
  el("play").setAttribute("aria-label", "Reproducir recorrido");
  el("play").setAttribute("aria-pressed", "false");
  el("live").textContent = "Ahora";
}
function draw() {
  const s = estados(p, t);
  range.value = t;
  el("clock").textContent = clock(t);
  if (!simple && !scene && !sceneLoading && !sceneFailed) {
    sceneLoading = import("./escena.js").then(({ crear }) => {
      if (!simple) scene = crear(host, () => { simple=true;scene?.dispose();scene=null;draw(); });
    }).catch(() => {
      sceneFailed = true;
      simple = true;
    }).finally(() => {
      sceneLoading = null;
      draw();
    });
  }
  const options = el("alternatives");
  options.replaceChildren();
  for (const alt of p.propuesta?.alternativas ?? []) {
    const btn = document.createElement("button");
    btn.textContent = clock(alt.inicio) + " · Cabina " + alt.cabina;
    btn.onclick = () =>
      send("setComponentValue", {
        dataType: "json",
        value: {
          evento: "alternativa",
          indice: alt.indice,
          revision: p.propuesta.revision,
          nonce: ++nonce,
        },
      });
    options.append(btn);
  }
  const labels = el("labels");
  const cabinIds = new Set(s.rooms.map(r => String(r.cabina.id)));
  for (const node of labels.children) {
    if (!cabinIds.has(node.dataset.cabin)) node.remove();
  }
  const nodes = s.rooms.map((r) => {
    let b = [...labels.children].find(node => node.dataset.cabin === String(r.cabina.id));
    if (!b) {
      b = document.createElement("button");
      b.className = "room";
      b.dataset.cabin = r.cabina.id;
      b.append(document.createElement("strong"), document.createElement("span"));
      labels.append(b);
    }
    b.firstChild.textContent = r.cabina.nombre;
    const sub = b.lastChild;
    sub.textContent =
      r.estado === "Libre" && r.siguiente
        ? "Libre hasta " + clock(r.siguiente.inicio)
        : r.estado === "Limpieza" ? "Limpieza y preparación postuso" : r.estado;
    b.title = [
      r.cabina.colaboradora,
      r.cita?.cliente,
      r.cita?.procedimiento,
      r.cita && clock(r.cita.inicio) + "–" + clock(r.cita.fin),
    ]
      .filter(Boolean)
      .join(" · ");
    b.onclick = () =>
      send("setComponentValue", {
        dataType: "json",
        value: r.cita
          ? { evento: "cita", cita_id: r.cita.id, nonce: ++nonce }
          : { evento: "cabina", cabina_id: r.cabina.id, nonce: ++nonce },
      });
    return b;
  });
  function position(points) {
    nodes.forEach((b, i) => {
      b.style.left = points[i][0] + "%";
      b.style.top = points[i][1] + "%";
    });
  }
  if (scene) scene.draw(s, position, p);
  else {
    const cols = s.rooms
      .map((r, i) => {
        const x = 86 + i * 94;
        return (
          '<g transform="translate(' +
          x +
          ' 28)"><rect width="84" height="98" fill="#f7f3eb" stroke="#a38f73"/><rect x="27" y="18" rx="5" width="29" height="48" fill="' +
          (r.estado === "Libre" ? "#92ab95" : "#ddbe81") +
          '"/><rect x="30" y="22" width="23" height="9" fill="white"/></g>'
        );
      })
      .join("");
    host.innerHTML =
      '<svg viewBox="0 0 386 155" role="img" aria-label="Plano del centro"><rect x="6" y="28" width="74" height="98" fill="#e5d6bf"/><text x="10" y="76" font-size="11">Recepción</text>' +
      cols +
      '<path d="M20 137H368" stroke="#c69c52"/><rect x="' +
      (s.maquina ? 111 + (s.maquina - 1) * 94 : 354) +
      '" y="129" rx="3" width="15" height="15" fill="#5b7c8d"/></svg>';
    position(nodes.map((_, i) => [32 + i * 24, 74]));
  }
  el("simple").textContent = sceneLoading ? "Cargando 3D…" : simple ? "Vista 3D" : "Vista simple";
  el("simple").disabled = !!sceneLoading || sceneFailed;
  el("simple").title = sceneFailed ? "No se pudo cargar 3D. El plano simple sigue disponible." : "";
  el("detail").textContent = p.reloj_apertura
    ? s.maquina
      ? "Máquina láser · Cabina " + s.maquina
      : "Máquina láser · En reposo"
    : "Define el horario en Ajustes para recorrer el día.";
  host.setAttribute(
    "aria-label",
    s.rooms.map((r) => r.cabina.nombre + ": " + r.estado).join(". "),
  );
  host.setAttribute("role", "img");
}
el("full").hidden = !document.fullscreenEnabled;
el("full").onclick = () =>
  document.fullscreenElement
    ? document.exitFullscreen()
    : document.querySelector("main").requestFullscreen();
range.oninput = () => {
  stop();
  t = Number(range.value);
  draw();
};
range.onkeydown = (e) => {
  const delta = { ArrowLeft: -5, ArrowRight: 5, PageUp: 60, PageDown: -60 }[
    e.key
  ];
  if (delta) {
    e.preventDefault();
    stop();
    t = Math.max(0, Math.min(+range.max, t + delta));
    draw();
  }
};
el("simple").onclick = () => {
  simple = !simple;
  scene?.dispose();
  scene = null;
  draw();
};
el("reset").onclick = () => scene?.reset();
el("play").onclick = () => {
  if (timer) {
    stop();
    return;
  }
  if (t >= +range.max) t = 0;
  el("play").textContent = "Ⅱ";
  el("play").setAttribute("aria-label", "Pausar recorrido");
  el("play").setAttribute("aria-pressed", "true");
  timer = setInterval(() => {
    if (document.hidden) return;
    t = Math.min(+range.max, t + Number(el("speed").value));
    draw();
    if (t >= +range.max) stop();
  }, 1000);
};
el("live").onclick = () => {
  const wasLive = live;
  stop();
  if (wasLive) return;
  live = true;
  el("live").textContent = "En vivo";
  const tick = () => {
    const h = new Intl.DateTimeFormat("en-GB", {
      timeZone: "America/Bogota",
      hour: "2-digit",
      minute: "2-digit",
    }).format(new Date());
    const minutes = (s) => s.split(":").reduce((a, b) => a * 60 + Number(b), 0);
    t = Math.max(
      0,
      Math.min(+range.max, minutes(h) - minutes(p.reloj_apertura)),
    );
    draw();
  };
  tick();
  timer = setInterval(() => {
    if (!document.hidden) tick();
  }, 10000);
};
window.addEventListener("message", (e) => {
  if (e.source !== parent || e.data.type !== "streamlit:render") return;
  clearInterval(handshake);
  p = e.data.args.payload;
  if (!viewInitialized) {
    if (e.data.args.modo === "inicio") simple = false;
    viewInitialized = true;
  }
  range.max = p.cierre_min ?? 0;
  if (lastDate !== p.fecha + "-" + (p.propuesta?.inicio ?? "")) {
    stop();
    t = p.propuesta?.inicio ?? p.minuto_actual ?? 0;
    lastDate = p.fecha + "-" + (p.propuesta?.inicio ?? "");
  }
  t = Math.max(0, Math.min(+range.max, t));
  range.disabled = el("play").disabled = !p.cierre_min;
  el("live").hidden = p.minuto_actual === null;
  draw();
});
new ResizeObserver(() =>
  send("setFrameHeight", {
    height: document.querySelector("main").offsetHeight + 2,
  }),
).observe(document.querySelector("main"));
const ready = () => send("componentReady", { apiVersion: 1 });
const handshake = setInterval(ready, 400);
ready();
