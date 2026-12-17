"""
Panel de graficas EN VIVO por navegador.

Motivo: matplotlib + Tk 9.0 (el que trae Python 3.14) crea la ventana pero
no la repinta, asi que la grafica "no carga". Este panel levanta un
servidor HTTP en 127.0.0.1 y dibuja con canvas del navegador: 60 fps
reales, sin instalar nada y sin depender de Tk.

Uso tipico:

    from panel_vivo import PanelVivo
    panel = PanelVivo(titulo="Curva fina Vbus-RPM", tipo="curva", valim=24)
    panel.anadir(fila)                 # una fila nueva
    panel.estado("subida 12/153")
    ...
    panel.cerrar()

Tipos de fila admitidos:

    tipo="curva" -> (pasada, cuenta_pwm, pwm_pct, rpm, rpm_std, V, V_std)
    tipo="carga" -> (R_ohm | None, V, I, P, RPM)

El servidor es de solo lectura y escucha unicamente en 127.0.0.1.
"""
from __future__ import annotations

import json
import socket
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

__all__ = ["PanelVivo"]


# ----------------------------------------------------------------------
# Pagina (HTML + CSS + JS en un solo bloque, sin CDN)
# ----------------------------------------------------------------------
_HTML = r"""<!doctype html>
<html lang="es">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Medidas en vivo</title>
<style>
  :root{
    --bg:#0d1117; --card:#11161d; --borde:#1f2833;
    --txt:#c9d1d9; --mute:#7d8794;
    --azul:#4ba3ff; --rojo:#ff6b6b; --verde:#46d19b; --ambar:#f2c14e;
  }
  *{box-sizing:border-box}
  html,body{margin:0;height:100%;background:var(--bg);color:var(--txt);
    font:14px/1.4 system-ui,-apple-system,"Segoe UI",sans-serif}
  body{display:flex;flex-direction:column;gap:10px;padding:12px}
  header{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
  h1{margin:0;font-size:17px;font-weight:650;letter-spacing:.2px}
  .sep{color:var(--mute);font-size:12px}
  .pill{background:var(--card);border:1px solid var(--borde);border-radius:999px;
    padding:4px 11px;font-size:12px;color:var(--mute);white-space:nowrap}
  .pill b{color:var(--txt);font-weight:600}
  #latido{width:9px;height:9px;border-radius:50%;background:var(--verde);
    box-shadow:0 0 0 0 rgba(70,209,155,.6);flex:0 0 auto}
  #latido.pulso{animation:lat 520ms ease-out}
  @keyframes lat{from{box-shadow:0 0 0 0 rgba(70,209,155,.55)}
                 to{box-shadow:0 0 0 11px rgba(70,209,155,0)}}
  main{flex:1;display:grid;grid-template-columns:1fr 1fr;gap:10px;min-height:0}
  @media (max-width:900px){main{grid-template-columns:1fr}}
  .card{background:var(--card);border:1px solid var(--borde);border-radius:10px;
    min-height:260px;overflow:hidden;position:relative}
  canvas{width:100%;height:100%;display:block}
  footer{display:flex;gap:10px;flex-wrap:wrap}
  .dato{background:var(--card);border:1px solid var(--borde);border-radius:8px;
    padding:6px 12px;font:12px ui-monospace,Consolas,monospace;color:var(--mute)}
  .dato b{color:var(--txt);font-weight:600}
  #aviso{position:fixed;inset:auto 0 0 0;padding:8px;text-align:center;
    background:#3b1d1d;color:#ffb4b4;font-size:12px;display:none}
</style>
<header>
  <h1 id="titulo">Medidas en vivo</h1>
  <span class="sep" id="sub"></span>
  <span class="pill" id="estado">iniciando</span>
  <span class="pill">t&nbsp;<b id="reloj">0.0 s</b></span>
  <span class="pill">n&nbsp;<b id="npuntos">0</b></span>
  <span class="pill" id="ultimo">&mdash;</span>
  <span id="latido" title="latido"></span>
</header>
<main>
  <section class="card"><canvas id="c1"></canvas></section>
  <section class="card"><canvas id="c2"></canvas></section>
</main>
<footer id="stats"></footer>
<div id="aviso">Sin conexión con el proceso de medida.</div>
<script>
"use strict";
const COL = {
  bg:'#0d1117', card:'#11161d', rejilla:'#1b2330', eje:'#39424e',
  txt:'#c9d1d9', mute:'#7d8794',
  azul:'#4ba3ff', rojo:'#ff6b6b', verde:'#46d19b', ambar:'#f2c14e'
};
const CV = [null, document.getElementById('c1'), document.getElementById('c2')];
let N = -1, fallos = 0;

function prep(cv){
  const dpr = window.devicePixelRatio || 1;
  const r = cv.getBoundingClientRect();
  const W = Math.max(140, r.width), H = Math.max(140, r.height);
  if (cv.width !== Math.round(W*dpr) || cv.height !== Math.round(H*dpr)){
    cv.width = Math.round(W*dpr);
    cv.height = Math.round(H*dpr);
  }
  const ctx = cv.getContext('2d');
  ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.fillStyle = COL.card;
  ctx.fillRect(0,0,W,H);
  return {ctx:ctx, W:W, H:H};
}

function ticks(a,b,n){
  if (!(b>a) || !isFinite(a) || !isFinite(b)) return [a];
  let paso = (b-a)/n;
  const mag = Math.pow(10, Math.floor(Math.log10(paso)));
  const norm = paso/mag;
  paso = (norm<=1?1:norm<=2?2:norm<=5?5:10) * mag;
  const out = [];
  for (let v = Math.ceil(a/paso)*paso; v <= b + paso*1e-9; v += paso) out.push(v);
  return out;
}

function dec(paso){
  if (!(paso>0)) return 0;
  if (paso >= 10) return 0;
  if (paso >= 1) return 1;
  if (paso >= 0.1) return 2;
  if (paso >= 0.01) return 3;
  return 4;
}

function rango(vals, frac, minimo){
  let a = Infinity, b = -Infinity;
  for (const v of vals){ if (v < a) a = v; if (v > b) b = v; }
  if (!isFinite(a) || !isFinite(b)) return [0,1];
  if (b-a < minimo){ const c = (a+b)/2; a = c - minimo/2; b = c + minimo/2; }
  const m = (b-a)*(frac||0.06);
  return [a-m, b+m];
}

function recta(xs, ys){
  const n = xs.length;
  if (n < 3) return null;
  let sx=0, sy=0, sxx=0, sxy=0;
  for (let i=0;i<n;i++){ sx+=xs[i]; sy+=ys[i]; sxx+=xs[i]*xs[i]; sxy+=xs[i]*ys[i]; }
  const den = n*sxx - sx*sx;
  if (Math.abs(den) < 1e-15) return null;
  const a = (n*sxy - sx*sy)/den;
  const b = (sy - a*sx)/n;
  let ssr = 0, sst = 0;
  const my = sy/n;
  for (let i=0;i<n;i++){
    const e = ys[i] - (a*xs[i]+b);
    ssr += e*e; sst += (ys[i]-my)*(ys[i]-my);
  }
  return {a:a, b:b, r2: sst>0 ? 1-ssr/sst : NaN, n:n};
}

function grafico(cv, o){
  const p = prep(cv), ctx = p.ctx, W = p.W, H = p.H;
  const pad = {l:66, r:18, t:40, b:48};
  const pw = W-pad.l-pad.r, ph = H-pad.t-pad.b;
  if (pw < 40 || ph < 40) return;

  const x0=o.x0, x1=o.x1, y0=o.y0, y1=o.y1;
  if (!(x1>x0) || !(y1>y0)) return;
  const X = v => pad.l + (v-x0)/(x1-x0)*pw;
  const Y = v => pad.t + (1-(v-y0)/(y1-y0))*ph;

  const tx = ticks(x0,x1,6), ty = ticks(y0,y1,5);
  const dx = dec(tx.length>1 ? tx[1]-tx[0] : 1);
  const dy = dec(ty.length>1 ? ty[1]-ty[0] : 1);

  ctx.font = '12px ui-monospace,Consolas,monospace';
  ctx.lineWidth = 1;
  ctx.strokeStyle = COL.rejilla;
  ctx.fillStyle = COL.mute;
  ctx.textAlign = 'right'; ctx.textBaseline = 'middle';
  for (const v of ty){
    const y = Y(v);
    ctx.beginPath(); ctx.moveTo(pad.l,y); ctx.lineTo(pad.l+pw,y); ctx.stroke();
    ctx.fillText(v.toFixed(dy), pad.l-9, y);
  }
  ctx.textAlign = 'center'; ctx.textBaseline = 'top';
  for (const v of tx){
    const x = X(v);
    ctx.beginPath(); ctx.moveTo(x,pad.t); ctx.lineTo(x,pad.t+ph); ctx.stroke();
    const et = o.xfmt ? o.xfmt(v) : v.toFixed(dx);
    ctx.fillText(et, x, pad.t+ph+8);
  }

  ctx.strokeStyle = COL.eje;
  ctx.beginPath();
  ctx.moveTo(pad.l, pad.t); ctx.lineTo(pad.l, pad.t+ph);
  ctx.lineTo(pad.l+pw, pad.t+ph); ctx.stroke();

  for (const s of (o.series||[])){
    if (!s.xs || !s.xs.length) continue;
    ctx.strokeStyle = s.color; ctx.fillStyle = s.color;
    ctx.lineWidth = s.lw || 1.7;
    if (s.xs.length > 1 && s.line !== false){
      ctx.beginPath();
      for (let i=0;i<s.xs.length;i++){
        const px = X(s.xs[i]), py = Y(s.ys[i]);
        if (i===0) ctx.moveTo(px,py); else ctx.lineTo(px,py);
      }
      ctx.stroke();
    }
    if (s.pts !== false){
      for (let i=0;i<s.xs.length;i++){
        ctx.beginPath();
        ctx.arc(X(s.xs[i]), Y(s.ys[i]), s.r || 2.3, 0, 6.2832);
        ctx.fill();
      }
    }
  }

  if (o.actual && isFinite(o.actual.x) && isFinite(o.actual.y)){
    const ax = X(o.actual.x), ay = Y(o.actual.y);
    ctx.save();
    ctx.strokeStyle = COL.txt;
    ctx.lineWidth = 1.6;
    ctx.beginPath(); ctx.arc(ax, ay, 6.5, 0, 6.2832); ctx.stroke();
    ctx.fillStyle = COL.txt;
    ctx.beginPath(); ctx.arc(ax, ay, 2.0, 0, 6.2832); ctx.fill();
    ctx.restore();
  }

  if (o.fit && o.fit.x && o.fit.x.length===2){
    ctx.save();
    ctx.beginPath();
    ctx.rect(pad.l, pad.t, pw, ph);
    ctx.clip();
    ctx.setLineDash([7,5]);
    ctx.strokeStyle = o.fit.color || COL.ambar;
    ctx.lineWidth = 1.7;
    ctx.beginPath();
    ctx.moveTo(X(o.fit.x[0]), Y(o.fit.y[0]));
    ctx.lineTo(X(o.fit.x[1]), Y(o.fit.y[1]));
    ctx.stroke();
    ctx.restore();
  }
  if (o.marca && isFinite(o.marca.x)){
    ctx.save();
    ctx.setLineDash([3,4]);
    ctx.strokeStyle = COL.verde;
    ctx.beginPath();
    ctx.moveTo(X(o.marca.x), pad.t); ctx.lineTo(X(o.marca.x), pad.t+ph);
    ctx.stroke();
    ctx.restore();
  }

  ctx.fillStyle = COL.txt;
  ctx.font = '600 13px system-ui,"Segoe UI",sans-serif';
  ctx.textAlign = 'left'; ctx.textBaseline = 'top';
  ctx.fillText(o.titulo || '', pad.l, 11);

  ctx.fillStyle = COL.mute;
  ctx.font = '12px system-ui,"Segoe UI",sans-serif';
  ctx.textAlign = 'right'; ctx.textBaseline = 'bottom';
  ctx.fillText(o.xlab || '', pad.l+pw, H-7);
  ctx.save();
  ctx.translate(15, pad.t+ph/2);
  ctx.rotate(-Math.PI/2);
  ctx.textAlign = 'center'; ctx.textBaseline = 'top';
  ctx.fillText(o.ylab || '', 0, 0);
  ctx.restore();

  let lx = pad.l + 8, ly = pad.t + 9;
  ctx.font = '12px system-ui,"Segoe UI",sans-serif';
  ctx.textBaseline = 'middle';
  for (const s of (o.series||[])){
    if (!s.label || !s.xs || !s.xs.length) continue;
    ctx.fillStyle = s.color;
    ctx.beginPath(); ctx.arc(lx+4, ly, 4, 0, 6.2832); ctx.fill();
    ctx.fillStyle = COL.txt; ctx.textAlign = 'left';
    ctx.fillText(s.label, lx+13, ly);
    lx += 24 + ctx.measureText(s.label).width;
  }
  if (o.fit && o.fit.label){
    ctx.strokeStyle = o.fit.color || COL.ambar;
    ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(lx,ly); ctx.lineTo(lx+15,ly); ctx.stroke();
    ctx.fillStyle = COL.txt; ctx.textAlign = 'left';
    ctx.fillText(o.fit.label, lx+21, ly);
  }
}

function texto(id, t){ document.getElementById(id).textContent = t; }

function ordenar(filas, i){
  return filas.slice().sort((a,b) => a[i] - b[i]);
}

function pintarCurva(d, filas){
  const validas = filas.filter(f => f[4] <= 120);
  const trans = filas.filter(f => f[4] > 120);
  const sub = ordenar(validas.filter(f => f[0] === 'subida'), 3);
  const baj = ordenar(validas.filter(f => f[0] === 'bajada'), 3);
  const tr = ordenar(trans, 3);
  const rpm = filas.map(f => f[3]);
  const vol = filas.map(f => f[5]);
  const ult = filas.length ? filas[filas.length-1] : null;

  const rx = rango(rpm, 0.05, 120);
  const ry = rango(vol, 0.09, 0.08);

  let fit = null, etiqueta = null, linea = null;
  if (validas.length >= 3){
    const ok = validas.filter(f => f[3] >= 800);
    if (ok.length >= 3){
      fit = recta(ok.map(f=>f[3]), ok.map(f=>f[5]));
    }
  }
  if (fit){
    linea = {x:[rx[0],rx[1]], y:[fit.a*rx[0]+fit.b, fit.a*rx[1]+fit.b]};
    etiqueta = 'Ke = ' + (fit.a*60/(2*Math.PI)*1000).toFixed(3) + ' mV/(rad/s)';
    texto('stats', '');
    document.getElementById('stats').innerHTML =
      '<span class="dato">a <b>' + (fit.a*1000).toFixed(4) + '</b> mV/RPM</span>' +
      '<span class="dato">b <b>' + fit.b.toFixed(4) + '</b> V</span>' +
      '<span class="dato">Ke <b>' + (fit.a*60/(2*Math.PI)*1000).toFixed(3) + '</b> mV/(rad/s)</span>' +
      '<span class="dato">Kt <b>' + (fit.a*60/(2*Math.PI)*1000).toFixed(3) + '</b> mN&middot;m/A</span>' +
      '<span class="dato">R&sup2; <b>' + fit.r2.toFixed(6) + '</b></span>' +
      '<span class="dato">n <b>' + fit.n + '</b> (RPM&ge;800, sin trans.)</span>' +
      (tr.length ? '<span class="dato">descartados <b>' + tr.length +
                   '</b> por rpm_std &gt; 120</span>' : '');
  } else {
    document.getElementById('stats').innerHTML =
      '<span class="dato">esperando puntos (RPM&ge;800) para el ajuste</span>';
  }

  grafico(CV[1], {
    titulo:'Vbus vs RPM', xlab:'RPM', ylab:'Vbus (V)',
    x0:rx[0], x1:rx[1], y0:ry[0], y1:ry[1],
    series:[
      {xs:sub.map(f=>f[3]), ys:sub.map(f=>f[5]), color:COL.azul, label:'subida'},
      {xs:baj.map(f=>f[3]), ys:baj.map(f=>f[5]), color:COL.rojo, label:'bajada'},
      {xs:tr.map(f=>f[3]), ys:tr.map(f=>f[5]), color:COL.ambar,
       label:'descartado', line:false, r:3.8}
    ],
    actual: ult ? {x:ult[3], y:ult[5]} : null,
    fit: linea ? {x:linea.x, y:linea.y, label:etiqueta} : null
  });

  const subP = ordenar(validas.filter(f => f[0] === 'subida'), 2);
  const bajP = ordenar(validas.filter(f => f[0] === 'bajada'), 2);
  const trP = ordenar(trans, 2);
  const px = rango(filas.map(f=>f[2]), 0.02, 1);
  grafico(CV[2], {
    titulo:'Vbus vs PWM', xlab:'PWM (%)', ylab:'Vbus (V)',
    x0:px[0], x1:px[1], y0:ry[0], y1:ry[1],
    series:[
      {xs:subP.map(f=>f[2]), ys:subP.map(f=>f[5]), color:COL.azul, label:'subida'},
      {xs:bajP.map(f=>f[2]), ys:bajP.map(f=>f[5]), color:COL.rojo, label:'bajada'},
      {xs:trP.map(f=>f[2]), ys:trP.map(f=>f[5]), color:COL.ambar,
       label:'descartado', line:false, r:3.8}
    ],
    actual: ult ? {x:ult[2], y:ult[5]} : null
  });
}

function pintarCarga(d, filas){
  const carg = filas.filter(f => f[0] !== null && f[2] > 0);
  const abierto = filas.filter(f => f[0] === null);

  const xs = carg.map(f => f[2]*1000);
  const ys = carg.map(f => f[1]*1000);
  const rx = rango(xs, 0.08, 20);
  const ry = rango(ys, 0.10, 20);

  let fit = null;
  if (carg.length >= 3) fit = recta(carg.map(f=>f[2]), carg.map(f=>f[1]));

  let piezas = [];
  if (abierto.length){
    piezas.push('<span class="dato">Voc <b>' +
      (abierto[abierto.length-1][1]*1000).toFixed(1) + '</b> mV</span>');
  }
  if (fit){
    const rint = -fit.a, voc = fit.b, pmax = rint > 0 ? voc*voc/(4*rint) : NaN;
    piezas.push('<span class="dato">Rint <b>' + rint.toFixed(3) + '</b> &Omega;</span>');
    piezas.push('<span class="dato">Isc <b>' + (rint>0 ? (voc/rint*1000).toFixed(1) : '-') + '</b> mA</span>');
    piezas.push('<span class="dato">Pmax <b>' + (pmax*1000).toFixed(2) + '</b> mW en ' + rint.toFixed(2) + ' &Omega;</span>');
    piezas.push('<span class="dato">R&sup2; <b>' + fit.r2.toFixed(5) + '</b></span>');
    piezas.push('<span class="dato">n <b>' + fit.n + '</b></span>');
  } else {
    piezas.push('<span class="dato">esperando al menos 3 cargas para el ajuste</span>');
  }
  document.getElementById('stats').innerHTML = piezas.join('');

  grafico(CV[1], {
    titulo:'Recta de carga', xlab:'Corriente (mA)', ylab:'Tension (mV)',
    x0:rx[0], x1:rx[1], y0:ry[0], y1:ry[1],
    series:[{xs:xs, ys:ys, color:COL.azul, label:'medido'}],
    fit: fit ? {
      x:[0, rx[1]],
      y:[fit.b*1000, (fit.b + fit.a*rx[1]/1000)*1000],
      label:'Voc - Rint*I'
    } : null
  });

  const rs = carg.map(f => f[0]);
  const ps = carg.map(f => f[3]*1000);
  const lx = rs.map(r => Math.log10(r));
  const lr = rango(lx, 0.06, 0.3);
  const pr = rango(ps, 0.12, 5);
  grafico(CV[2], {
    titulo:'Potencia entregada', xlab:'Resistencia (ohm)', ylab:'Potencia (mW)',
    x0:lr[0], x1:lr[1], y0:pr[0], y1:pr[1],
    xfmt:v => { const r = Math.pow(10,v);
                return r >= 10 ? r.toFixed(0) : r.toFixed(r>=1?1:2); },
    series:[{xs:lx, ys:ps, color:COL.rojo, label:'P(R)'}],
    marca: fit ? {x: Math.log10(-fit.a)} : null
  });
}

function pintar(d){
  texto('titulo', d.titulo || 'Medidas en vivo');
  texto('sub', d.valim ? ('alimentación ' + d.valim + ' V') : '');
  texto('estado', d.estado || 'midiendo');
  texto('reloj', (d.t||0).toFixed(1) + ' s');
  const filas = d.filas || [];
  texto('npuntos', filas.length);
  const u = filas.length ? filas[filas.length-1] : null;
  if (!u) texto('ultimo', '—');
  else if (d.tipo === 'carga') texto('ultimo', 'V ' +
        Number(u[1]).toFixed(3) + '  I ' + (Number(u[2]) * 1000).toFixed(0) + ' mA');
  else texto('ultimo', 'PWM ' + Number(u[2]).toFixed(2) + '%  RPM ' +
        Number(u[3]).toFixed(0) + '  V ' + Number(u[5]).toFixed(3));

  if (filas.length !== N){
    N = filas.length;
    const dot = document.getElementById('latido');
    dot.classList.remove('pulso');
    void dot.offsetWidth;
    dot.classList.add('pulso');
  }

  if (d.tipo === 'carga') pintarCarga(d, filas);
  else pintarCurva(d, filas);
}

async function bucle(){
  try{
    const r = await fetch('data', {cache:'no-store'});
    if (r.ok){
      pintar(await r.json());
      fallos = 0;
      document.getElementById('aviso').style.display = 'none';
    }
  }catch(e){
    fallos++;
    if (fallos > 4) document.getElementById('aviso').style.display = 'block';
  }
  setTimeout(bucle, 200);
}

window.addEventListener('resize', () => { N = -1; });
bucle();
</script>
</html>
"""


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # silencio: no llenar la consola
        pass

    def do_GET(self):
        ruta = self.path.split("?")[0]
        panel = self.server.panel
        if ruta == "/data":
            cuerpo = json.dumps(panel._snapshot(), ensure_ascii=False).encode("utf-8")
            tipo = "application/json; charset=utf-8"
        elif ruta in ("/", "/index.html"):
            cuerpo = _HTML.encode("utf-8")
            tipo = "text/html; charset=utf-8"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(cuerpo)


def _puerto_libre(inicial: int, intentos: int = 15) -> int:
    for puerto in range(inicial, inicial + intentos):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", puerto))
            except OSError:
                continue
            return puerto
    raise RuntimeError(f"No hay puerto libre entre {inicial} y "
                       f"{inicial + intentos - 1}.")


class PanelVivo:
    """Servidor local que publica las medidas para una pagina de graficas."""

    def __init__(self, titulo: str = "Medidas en vivo", tipo: str = "curva",
                 valim: float = 0.0, puerto: int = 8765, abrir: bool = True,
                 verboso: bool = True):
        if tipo not in ("curva", "carga"):
            raise ValueError("tipo debe ser 'curva' o 'carga'")
        self._lock = threading.Lock()
        self._filas: list = []
        self._estado = "iniciando"
        self._t0 = time.monotonic()
        self._datos = {"tipo": tipo, "titulo": titulo, "valim": float(valim)}

        self.puerto = _puerto_libre(puerto)
        self._srv = ThreadingHTTPServer(("127.0.0.1", self.puerto), _Handler)
        self._srv.daemon_threads = True
        self._srv.panel = self
        self._hilo = threading.Thread(target=self._srv.serve_forever,
                                     kwargs={"poll_interval": 0.2},
                                     daemon=True)
        self._hilo.start()
        self.url = f"http://127.0.0.1:{self.puerto}/"
        if verboso:
            print(f"  Panel en vivo: {self.url}")
            print("  (se abre solo en el navegador; Ctrl+C aqui para parar)")
        if abrir:
            try:
                webbrowser.open(self.url)
            except Exception:
                pass

    # -- API -----------------------------------------------------------
    def anadir(self, fila) -> None:
        with self._lock:
            self._filas.append(list(fila))

    def reemplazar(self, filas) -> None:
        with self._lock:
            self._filas = [list(f) for f in filas]

    def estado(self, texto: str) -> None:
        with self._lock:
            self._estado = str(texto)

    def __len__(self) -> int:
        return len(self._filas)

    # -- interno -------------------------------------------------------
    def _snapshot(self) -> dict:
        with self._lock:
            filas = list(self._filas)
            estado = self._estado
        d = dict(self._datos)
        d["estado"] = estado
        d["filas"] = filas
        d["t"] = round(time.monotonic() - self._t0, 2)
        return d

    def cerrar(self) -> None:
        try:
            self._srv.shutdown()
        except Exception:
            pass
        try:
            self._srv.server_close()
        except Exception:
            pass
