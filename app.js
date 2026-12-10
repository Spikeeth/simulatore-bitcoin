"use strict";
{
const $ = id => document.getElementById(id), KEY = "simulatore-bitcoin-v1", LEVERS = [2,3,5,10,15,20,25,30,40], TIERS = [[0,.0125,0],[150e6,.025,1875000]];
let R = null, price = 0, S = {deposits:[], entries:null, opened:null, scope:"all", target:null}, timer;

/* ---------- numeri ---------- */
const it = (n,d=0) => n.toLocaleString("it-IT",{minimumFractionDigits:d,maximumFractionDigits:d,useGrouping:"always"});
const usd = n => it(n, Math.abs(n) >= 1000 || Math.abs(n-Math.round(n)) < .005 ? 0 : 2) + " $";
const exact = n => it(n, Math.abs(n-Math.round(n)) < .005 ? 0 : 2) + " $", plain = n => n == null ? "" : it(n, Math.abs(n-Math.round(n)) < .005 ? 0 : 2);
const round = n => Math.round(n*100)/100, pct = n => it(Math.abs(n), Math.abs(n) < 10 && Math.abs(n-Math.round(n)) > .05 ? 1 : 0) + "%";
/* 1000, 1.000, 1,000, 500,25: per i dollari tre cifre dopo un separatore sono migliaia. */
function parse(text) {
  const t = String(text).replace(/[\s$]/g,""); if (!t) return null; if (!/^\d[\d.,]*$/.test(t)) return NaN;
  const m = t.replace(/\d/g,"");
  if (m.includes(".") && m.includes(",")) { const d = m.at(-1), g = d === "," ? "." : ","; return new RegExp("^\\d{1,3}(\\"+g+"\\d{3})+\\"+d+"\\d+$").test(t) ? Number(t.split(g).join("").replace(",",".")) : NaN; }
  if (m.length > 1 || /^[1-9]\d{0,2}[.,]\d{3}$/.test(t)) return /^[1-9]\d{0,2}([.,]\d{3})+$/.test(t) ? Number(t.replace(/[.,]/g,"")) : NaN;
  return Number(t.replace(",","."));
}
const good = n => typeof n === "number" && n > 0 && n <= 1e8;
const el = (tag,p={},...k) => { const n = Object.assign(document.createElement(tag),p); n.append(...k.filter(x => x != null)); return n; };
const today = () => { const d = new Date(); return new Date(d-d.getTimezoneOffset()*6e4).toISOString().slice(0,10); };
const day = s => new Date(s+"T12:00").toLocaleDateString("it-IT",{day:"numeric",month:"long",year:"numeric"});
const uid = () => Math.random().toString(36).slice(2,10);

const di = n => (/^(8|11(?!\d)|8\d)/.test(pct(n)) ? "dell’" : "del ") + pct(n), un = n => (/^(8|11(?!\d)|8\d)/.test(pct(n)) ? "l’" : "il ") + pct(n);

/* ---------- salvataggio ---------- */
const save = () => { try { localStorage.setItem(KEY,JSON.stringify(S)); } catch {} };
function load() {
  try {
    const d = JSON.parse(localStorage.getItem(KEY)); if (!d || !Array.isArray(d.deposits)) return;
    S.deposits = d.deposits.filter(x => good(x.amount) && /^\d{4}-\d\d-\d\d$/.test(x.date)); S.opened = d.opened ?? null; S.scope = d.scope === "filled" ? "filled" : "all"; S.target = good(d.target) ? d.target : null;
    if (Array.isArray(d.entries)) S.entries = d.entries.filter(e => good(e.price)).map(e => ({id:String(e.id), type:e.type === "lev" ? "lev" : "spot", amount:e.amount >= 0 ? e.amount : 0, price:e.price, lev:LEVERS.includes(e.lev) ? e.lev : 3, extra:e.extra > 0 ? e.extra : 0, auto:Boolean(e.auto), from:e.from ?? true, filled:/^\d{4}/.test(e.filled) ? e.filled : null}));
  } catch {}
}
function change(fn, message) {
  const before = JSON.stringify(S); fn(); split(); save(); render();
  if (!message) return; const [t,b] = $("toast").children; t.textContent = message; b.onclick = () => { S = JSON.parse(before); save(); render(); $("toast").hidden = true; }; $("toast").hidden = false; clearTimeout(timer); timer = setTimeout(() => $("toast").hidden = true, 8000);
}

/* ---------- calcoli ---------- */
const capital = () => round(S.deposits.reduce((s,d) => s+d.amount,0)), paid = e => round(e.amount+(e.type === "lev" ? e.extra : 0)), used = () => round(S.entries.reduce((s,e) => s+paid(e),0));
const fromReport = () => R.levels.map(l => ({id:uid(),type:"spot",amount:0,price:l.price,lev:3,extra:0,auto:true,from:true,filled:null}));
/* Gli importi non toccati si dividono in parti uguali ciò che resta. */
function split() { const free = S.entries.filter(e => e.auto && !e.filled); if (!free.length) return; const rest = Math.max(0,capital()-S.entries.filter(e => !free.includes(e)).reduce((s,e) => s+paid(e),0)), part = Math.floor(rest/free.length*100)/100; free.forEach(e => e.amount = part); }
/* Come sull'exchange: gli acquisti in leva isolata su Bitcoin formano una sola posizione, con un prezzo medio e una liquidazione. */
function liqOf(q, basis, margin) {
  if (!q) return 0; for (const [low,rate,ded] of [...TIERS].reverse()) { const p = (basis-margin-ded)/(q*(1-rate)); if (p > 0 && q*p >= low) return p; } return 0;
}
/* Prima gli ordini già entrati, poi gli altri dal prezzo più alto al più basso. Se la liquidazione arriva prima dell'ordine dopo, la posizione si chiude e quello ne apre una nuova. */
function positions(list) {
  const lev = list.filter(e => e.type === "lev" && e.amount > 0), out = []; let p = null;
  const open = (es) => { const add = es.reduce((a,e) => ({q:a.q+e.amount*e.lev/e.price, basis:a.basis+e.amount*e.lev, margin:a.margin+paid(e)}),{q:0,basis:0,margin:0}), old = p && !p.dead ? p : null;
    if (!old) out.push(p = {es:[],q:0,basis:0,margin:0,steps:{}}); p.es.push(...es); for (const k of ["q","basis","margin"]) p[k] += add[k]; p.avg = p.basis/p.q; p.liq = liqOf(p.q,p.basis,p.margin); for (const e of es) p.steps[e.id] = {liq:p.liq,margin:p.margin,q:p.q,basis:p.basis,n:p.es.length}; };
  const done = lev.filter(e => e.filled); if (done.length) open(done);
  for (const e of lev.filter(e => !e.filled).sort((a,b) => b.price-a.price)) { if (p && p.liq >= e.price) p.dead = true; open([e]); }
  return out;
}
const stepOf = (e, list=S.entries) => positions(list).find(p => p.steps[e.id])?.steps[e.id];
const spotAvg = list => { const l = list.filter(e => e.type === "spot" && e.amount > 0), q = l.reduce((s,e) => s+e.amount/e.price,0); return q ? l.reduce((s,e) => s+e.amount,0)/q : 0; };
function portfolio(P, scope=S.scope) { // floor: prezzo più basso già attraversato perché entrino tutti
  const list = S.entries.filter(e => e.amount > 0 && (scope === "all" || e.filled)), floor = scope === "all" ? Math.min(...list.map(e => e.price)) : Infinity; let v = capital(), dead = [];
  for (const e of list) if (e.type === "spot") v += e.amount*P/e.price-e.amount;
  for (const p of positions(list)) if (p.dead || p.liq && Math.min(P,floor) <= p.liq) { v -= p.margin; dead.push(p.liq); } else v += Math.max(-p.margin,p.q*P-p.basis);
  return {value:v, dead, n:list.length, floor};
}
/* Avvisi: solo confronti con numeri verificabili. */
function marginPlan(e, need) { // il margine esce dal capitale: prima quello libero, poi gli ingressi proposti non ancora toccati
  const x = Math.ceil(need/10)*10, others = S.entries.filter(o => o.auto && !o.filled && o !== e), left = round(capital()-used()), room = round(left+others.reduce((s,o) => s+o.amount,0)), miss = round(x-room);
  if (miss > .05) return {t:["Consiglio di aggiungere ",el("mark",{className:"num",textContent:exact(x)})," di margine, ma nel tuo capitale " + (room > .05 ? "restano solo " + exact(room) : "non resta niente") + ". Prima aggiungi al capitale altri " + exact(miss) + "."], label:"Aggiungi " + exact(miss) + " al capitale", fund:miss};
  const part = others.length ? Math.floor((room-x)/others.length*100)/100 : 0;
  return {t:["Consiglio di aggiungere ",el("mark",{className:"num",textContent:exact(x)})," di margine. Escono dal tuo capitale: " + (others.length ? (others.length === 1 ? "l’altro ingresso proposto scende" : "gli altri " + others.length + " ingressi proposti scendono") + " a " + exact(part) + (others.length === 1 ? "." : " l’uno.") : "ti restano liberi " + exact(round(room-x)) + ".") + (e.filled ? " Aggiungili sull’exchange, poi scrivi qui quanto hai aggiunto." : " Aggiungili sull’exchange quando l’ordine è entrato, poi scrivi qui quanto hai aggiunto.")],
    x, room, e};
}
function warnings(e) {
  const out = [], C = capital(), need = R.worstDay.pct;
  if (e.type === "lev" && e.lev >= 15 && !e.amount) out.push({hard:true, t:"Attenzione: con leva " + e.lev + "× stai mettendo a serio rischio il capitale. Basta un calo " + di(100*(1-(1-1/e.lev)/(1-TIERS[0][1]))) + " per perdere tutto quello che metti."});
  if (e.filled) { /* l'ordine è già entrato: si controlla solo la liquidazione */ } else if (e.price > price*1.001) out.push({t:"È sopra il prezzo di adesso, " + usd(price) + ": un ordine limite di acquisto entrerebbe subito."});
  else if (e.price < price*.65) out.push({t:"Bitcoin dovrebbe scendere ancora " + di(100*(1-e.price/price)) + ". Potrebbe non entrare mai, e questi soldi resterebbero fermi."});
  if (C && paid(e) > C*.4 && S.entries.length > 1) out.push({t:"Qui c’è " + un(100*paid(e)/C) + " del tuo capitale. Se questo ingresso va male pesa su tutto: valuta di dividerlo."});
  const p = stepOf(e), L = p?.liq; if (L) {
    const own = positions(S.entries).find(o => o.steps[e.id]).es.filter(o => o.filled), ref = e.filled ? p.basis/p.q : e.price, gap = 100*(1-L/ref), from = e.filled ? "Dal tuo prezzo medio" : "Dopo questo ingresso", high = e.lev >= 15, days = R.drops.filter(d => d >= gap).length, whole = p.n > 1 ? "della posizione in leva" : "di questo ingresso";
    if (gap < need && (!e.filled || own.at(-1) === e) || high) {
      const test = l => stepOf(e,S.entries.map(o => o === e ? {...e,lev:l,extra:0} : o)).liq, safe = LEVERS.filter(l => l < e.lev && 100*(1-test(l)/ref) >= need).at(-1), goal = ref*(1-need/100), x = Math.ceil((p.basis-p.margin-p.q*goal*(1-TIERS[0][1]))*100)/100;
      const acts = []; if (safe) acts.push({label:"Usa leva " + safe + "×", do:() => { e.lev = safe; e.extra = 0; }}); const margin = x > 0 ? marginPlan(e,x) : null;
      if (high) out.push({hard:true, t:"Attenzione: con leva " + e.lev + "× stai mettendo a serio rischio il capitale. " + from + " basta un calo " + di(gap) + " per perdere tutti i " + exact(p.margin) + " " + whole + "." + (days ? " Nell’ultimo mese Bitcoin è sceso almeno così, in giornata, " + (days === 1 ? "un giorno" : days + " giorni") + " su " + R.drops.length + "." : ""), acts, margin});
      else out.push({t:from + " basta un calo " + di(gap) + " e la posizione in leva viene chiusa. Il " + day(R.worstDay.date).replace(/ \d{4}$/,"") + " Bitcoin è sceso " + di(need) + " in un giorno solo. Valuta una leva più bassa o altro margine.", acts, margin});
    }
    const last = positions(S.entries).find(o => o.steps[e.id]).es.at(-1) === e, lower = S.entries.filter(o => !o.filled && o.amount && o.price <= L); if (last && lower.length) out.push({t:"La posizione in leva verrebbe chiusa a " + usd(L) + ", prima che entri il tuo ordine a " + usd(Math.max(...lower.map(o => o.price))) + "."});
  } return out;
}

/* ---------- disegni ---------- */
const svgText = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
function drawDive() {
  const s = $("dive"), W = s.clientWidth, H = s.clientHeight; if (!W) return; let top, bot; const open = Boolean(S.opened), small = W < 700, lead = document.querySelector(".lead").getBoundingClientRect().bottom-s.getBoundingClientRect().top, v = R.series.map(x => x[1]), hi = Math.max(...v), lo = 36000; top = small ? lead+44 : H*.2; bot = small ? H-190 : H*.84;
  const noteH = document.querySelector(".hero .note").offsetHeight, room = noteH+190, inner = document.querySelector(".hero .in"); if (!small) bot = Math.min(bot,H-noteH-60);
  { const fr = (hi-R.realized)/(hi-lo), need = lead+34; if (need+room > H) { inner.style.minHeight = Math.ceil(need+room)+"px"; return; } if (top+(bot-top)*fr < need) top = Math.max(0,(need-bot*fr)/(1-fr)); } /* il testo resta sempre sopra la linea bianca: se serve, l’onda si abbassa e la sezione si allunga */ /* il testo resta sempre sopra la linea bianca */
  const y = p => top+(bot-top)*(hi-p)/(hi-lo), x0 = small ? 16 : Math.max(W*.5,Math.min(660,W*.56)), x1 = small ? W*.65 : W-Math.max(W*.05,16)-130, x = i => x0+(x1-x0)*i/(v.length-1), w = y(R.realized); $("hero").style.setProperty("--surf",w+"px");
  const d = v.map((p,i) => (i ? "L" : "M")+x(i).toFixed(1)+" "+y(p).toFixed(1)).join(""), tx = x1, ty = y(v.at(-1));
  s.innerHTML = `<path d="M0 ${w}h${W}" stroke="#fff" stroke-width="2.5"/>` + (open ? `<path id="path" d="${d}" fill="none" stroke="#f7931a" stroke-width="5" stroke-linejoin="round" stroke-linecap="round"/><g id="tip"><text class="lab" x="${tx+30}" y="${ty-3}">Oggi</text><text class="lab" x="${tx+30}" y="${ty+17}" style="font-size:18px;font-weight:750">${usd(R.price)}</text>${coin(tx,ty)}</g><text class="sky" x="${x0}" y="${y(Math.max(...v.slice(0,12)))-12}">${svgText(day(R.series[0][0]).replace(/ \d{4}$/,""))}, ${usd(v[0])}</text>` : `<g class="float">${coin(small ? W*.6 : W*.72,w-(small ? 30 : 44),small ? 46 : 74)}<rect x="${(small ? W*.6 : W*.72)-90}" y="${w+1}" width="180" height="60" fill="url(#wet)" clip-path="url(#disc)" class="float-clip"/><defs><linearGradient id="wet" x2="0" y2="1"><stop stop-color="#0f7d91" stop-opacity=".6"/><stop offset="1" stop-color="#0c6c84"/></linearGradient><clipPath id="disc"><circle cx="${small ? W*.6 : W*.72}" cy="${w-(small ? 30 : 44)}" r="${small ? 48 : 76}"/></clipPath></defs></g>`);
  const p = $("path"); if (p) s.style.setProperty("--len",p.getTotalLength());
}
const coin = (x,y,r=20) => `<g class="coin" transform="translate(${x} ${y})"><circle r="${r}" fill="#f7931a" stroke="#fff" stroke-width="3"/><text text-anchor="middle" y="${r*.46}" style="font-size:${r*1.3}px">₿</text></g>`;
/* La moneta scende lungo la linea insieme al tratto che si disegna. */
function sink() {
  const path = $("path"), c = document.querySelector("#tip .coin"); if (!path || matchMedia("(prefers-reduced-motion:reduce)").matches) return;
  const len = path.getTotalLength(), t0 = performance.now(), step = t => { if (!path.isConnected) return; const off = parseFloat(getComputedStyle(path).strokeDashoffset) || 0, p = path.getPointAtLength(t-t0 > 2300 ? len : len-off); c.setAttribute("transform",`translate(${p.x} ${p.y})`); if (t-t0 <= 2300) requestAnimationFrame(step); }; requestAnimationFrame(step);
}
let seaScale = null, dragging = null;
function drawSea() {
  const s = $("sea"), W = s.clientWidth, H = s.clientHeight; if (!W) return; const ps = S.entries.map(e => e.price), done = S.entries.filter(e => e.filled && e.amount), set = done.length ? done : S.entries.filter(e => e.amount), pos1 = positions(set), avg = pos1[0]?.avg ?? spotAvg(set);
  if (!dragging) { const lo = Math.min(34000,...ps,...pos1.map(p => p.liq).filter(l => l > 12000)), hi = Math.max(R.realized*1.05,price*1.03,...ps); seaScale = [Math.max(0,lo-(hi-lo)*.07),hi+(hi-lo)*.04]; }
  const [lo,hi] = seaScale, y = p => H*(hi-p)/(hi-lo), w = y(R.realized); s.style.setProperty("--w",w+"px");
  const gapY = Math.min(34,(H-36)/Math.max(1,S.entries.length-1)), tall = Math.min(30,gapY-2), r = Math.min(9,tall/2-2); /* tanti ingressi: le etichette si restringono */
  const order = S.entries.map(e => [e,y(e.price)]).sort((a,b) => a[1]-b[1]), pos = order.map(o => Math.max(18,Math.min(H-18,o[1]))); for (let i = 1; i < pos.length; i++) pos[i] = Math.max(pos[i],pos[i-1]+gapY); for (let i = pos.length-1, m = H-18; i >= 0; i--, m -= gapY) pos[i] = Math.min(pos[i],m);
  let step = 2000; while ((hi-lo)/step > 14) step *= 2; let g = ""; for (let p = Math.ceil(lo/step)*step; p < hi; p += step) g += `<path d="M0 ${y(p)}h10" stroke="${p > R.realized ? "#04263a" : "#fff"}" stroke-opacity=".7" stroke-width="2"/>`;
  const lines = [{at:R.realized,t:"Media mercato ",c:"#fff"},{at:price,t:"Adesso ",c:"#fff",dash:1}]; if (avg) lines.push({at:avg,t:pos1.length && spotAvg(set) ? "Medio leva " : "Tuo medio ",c:"#6ff0bd"}); for (const p of pos1) if (p.liq) lines.push({at:p.liq,t:"Liquidazione ",c:"#ffa3a7"});
  lines.sort((a,b) => b.at-a.at); let low = -9; for (const l of lines) { l.y = y(l.at); if (l.y > H) continue; l.ty = low = Math.max(14,l.y-7,low+18); }
  for (const l of lines) if (l.ty) { const sky = l.ty < w; g += `<path d="M0 ${l.y}H${l.at === R.realized ? W : W-158}" stroke="${l.c}" stroke-width="${l.dash ? 2 : 3}" ${l.dash ? 'stroke-dasharray="3 6"' : ""}/><text ${sky ? 'class="sky"' : `style="fill:${l.c}"`} x="14" y="${l.ty}">${l.t}${usd(l.at)}</text>`; }
  order.forEach(([e,at],i) => { const col = e.filled ? "#35d39b" : "#f7931a", tx = W-123, ty = pos[i];
    g += `<path d="M${W-150} ${at}L${W-138} ${ty}" stroke="${col}" stroke-width="3" fill="none"/><circle cx="${W-152}" cy="${at}" r="5" fill="${col}"/><g class="grab ${e.filled ? "done" : ""}" data-id="${e.id}"><rect x="${W-140}" y="${ty-tall/2}" width="132" height="${tall}" rx="${tall/2}"/><text x="${W-58}" y="${ty+Math.min(5,tall/4)}" text-anchor="middle" style="font-size:${Math.max(9,Math.min(14,tall*.62))}px">${usd(e.price)}</text></g>`;
    if (e.amount) g += `<g class="tick" data-tick="${e.id}"><circle cx="${tx}" cy="${ty}" r="${tall/2}" fill="transparent"/><circle cx="${tx}" cy="${ty}" r="${r}" fill="${e.filled ? "#04412c" : "#fff"}" stroke="#2a1000" stroke-opacity="${e.filled ? 0 : .5}"/>${e.filled ? `<path transform="translate(${tx} ${ty}) scale(${r/9})" d="M-4 0l3 3.5 5.5-7" stroke="#fff" stroke-width="2.4" fill="none"/>` : ""}</g>`; });
  s.innerHTML = g;
}
let range = [10000,150000];
function drawValue() {
  const s = $("val"), W = s.clientWidth, H = s.clientHeight; if (!W) return; const C = capital(), T = S.target; if (!dragging) range = [Math.min(10000,T*.8),Math.max(150000,T*1.15)];
  const [lo,hi] = range, n = 240, xs = Array.from({length:n+1},(_,i) => lo+(hi-lo)*i/n), vs = xs.map(p => Math.max(0,portfolio(p).value)), max = Math.max(C*1.3,...vs,1)*1.08, x = p => 4+(W-8)*(p-lo)/(hi-lo), y = v => H-28-(H-60)*v/max, f = portfolio(T).value;
  const d = vs.map((v,i) => (i ? "L" : "M")+x(xs[i]).toFixed(1)+" "+y(v).toFixed(1)).join(""), tx = x(T), ty = y(Math.max(0,f)), right = tx < W*.62;
  let g = `<path d="${d}L${x(hi)} ${H-28}L${x(lo)} ${H-28}Z" fill="#0f7d91" fill-opacity=".45"/><path d="M4 ${y(C)}H${W-4}" stroke="#fff" stroke-dasharray="3 6" stroke-width="2"/><text x="${W-6}" y="${y(C)+18}" text-anchor="end">Hai messo ${usd(C)}</text><path d="${d}" fill="none" stroke="#f7931a" stroke-width="4.5" stroke-linejoin="round"/>`;
  let unit = 10000; while ((hi-lo)/unit > (W < 560 ? 4 : 8)) unit *= unit/10**Math.floor(Math.log10(unit)) === 2 ? 2.5 : 2; for (let p = Math.ceil(lo/unit)*unit; p <= hi; p += unit) g += `<text x="${x(p)}" y="${H-6}" text-anchor="${x(p) < 34 ? "start" : x(p) > W-34 ? "end" : "middle"}">${usd(p)}</text>`;
  if (price > lo && price < hi) g += `<path d="M${x(price)} ${H-28}v-12" stroke="#fff" stroke-width="3"/>${Math.abs(tx-x(price)) > 50 ? `<text x="${x(price)+6}" y="${H-34}">oggi</text>` : ""}`;
  g += `<path d="M${tx} 8V${H-28}" stroke="#fff" stroke-width="2"/>${coin(tx,ty,18)}<text x="${tx+(right ? 28 : -28)}" y="${f < C ? Math.min(H-40,ty+30) : Math.max(26,ty-14)}" text-anchor="${right ? "start" : "end"}" style="font-size:20px;font-weight:750;fill:#fff">${usd(Math.max(0,f))}</text>`;
  s.innerHTML = g; s.setAttribute("aria-valuemin",lo); s.setAttribute("aria-valuemax",hi); s.setAttribute("aria-valuenow",Math.round(T)); s.setAttribute("aria-valuetext","Bitcoin a "+usd(T)+", portfolio "+usd(f));
}

/* ---------- sezioni ---------- */
const HOURS = 6; // dopo sei ore i dati veloci sono segnalati come vecchi
const stale = g => g.fast && Date.now()-Date.parse(g.at) > HOURS*36e5;
function stamp(g) {
  if (g.at.length === 10) return "Dato del " + day(g.at).replace(/ \d{4}$/,""); const d = new Date(g.at), z = {timeZone:"Europe/Rome"}, date = x => x.toLocaleDateString("it-IT",{...z,day:"numeric",month:"long"});
  return "Dato delle " + d.toLocaleTimeString("it-IT",{...z,hour:"2-digit",minute:"2-digit"}) + (date(d) === date(new Date()) ? "" : " del " + date(d)) + ", ora italiana" + (stale(g) ? ". Da aggiornare" : "");
}
const LEAN = {up:"Spinge al rialzo", down:"Spinge al ribasso", neutral:"Neutro"};
function renderBalance() { // il conto dei segnali di oggi, senza pesi nascosti
  const all = R.groups.flatMap(g => g.rows.map(r => r[3]).filter(Boolean)), n = k => all.filter(x => x === k).length, up = n("up"), down = n("down"), mid = n("neutral"), b = $("balance");
  b.hidden = !all.length; if (!all.length) return; const tilt = down > up ? "il ribasso" : up > down ? "il rialzo" : null;
  b.replaceChildren(el("h2",{textContent:tilt ? "Oggi i dati pendono verso " + tilt : "Oggi i dati sono in equilibrio"}),
    el("div",{className:"bal"},...[["up",up],["neutral",mid],["down",down]].map(([k,v]) => el("span",{className:"lean "+k,style:"flex:"+Math.max(v,.4),textContent:v+" "+(k === "up" ? "al rialzo" : k === "down" ? "al ribasso" : "neutri")}))),
    el("p",{textContent:"È il conto dei segnali qui sotto, ognuno vale uno. Alcuni guardano ai prossimi giorni, altri agli anni: per esempio il prezzo sotto la media del mercato conta soprattutto nel lungo periodo."}),
    el("p",{className:"disc",textContent:"Non è un consiglio finanziario né una previsione: sono dati oggettivi messi in fila. Il prezzo può andare in qualunque direzione."}),el("p",{},el("a",{href:"https://docs.google.com/forms/d/1zLb5lZsYXk9AWHCd1VU1kDZPLDFkEXeDhPR1Cf5trHk/viewform",target:"_blank",rel:"noopener",textContent:"Un dato non ti torna? Segnalalo"})));
}
function renderReport() {
  const open = S.opened === R.updated, at = new Date(R.updated); $("water").textContent = "Linea bianca: media pagata dal mercato, " + usd(R.realized); $("when").textContent = "Dati delle " + at.toLocaleTimeString("it-IT",{timeZone:"Europe/Rome",hour:"2-digit",minute:"2-digit"}) + " del " + at.toLocaleDateString("it-IT",{timeZone:"Europe/Rome",day:"numeric",month:"long"}) + ", ora italiana";
  $("r-title").textContent = R.headline; $("r-sum").textContent = R.summary; $("r-when").textContent = $("when").textContent; $("start").textContent = open ? "Rivedi l’analisi" : "Avvia l’analisi"; if (open) { $("headline").textContent = R.headline; $("summary").textContent = R.summary; }
  $("groups").replaceChildren(...R.groups.map(g => el("div",{className:stale(g) ? "old" : ""},el("h3",{},g.name,el("small",{textContent:stamp(g)})),el("dl",{},...g.rows.map(([a,b,c,l]) => el("div",{},el("dt",{textContent:a}),el("dd",{className:"num",textContent:b}),l ? el("span",{className:"lean "+l,textContent:LEAN[l]}) : "",el("small",{textContent:c})))))));
  renderBalance();
  for (const k of ["pro","con","unknown"]) $(k).replaceChildren(...R[k].map(t => el("li",{textContent:t}))); $("sources").textContent = "Fonti: " + R.sources;
}
/* Il banner dipende dal report: promette un orario solo se l'aggiornamento automatico è attivo. */
function renderAlarm(now = new Date()) {
  const rome = (d,o) => new Intl.DateTimeFormat("sv-SE",{timeZone:"Europe/Rome",...o}).format(d), date = {year:"numeric",month:"2-digit",day:"2-digit"}, clock = {hour:"2-digit",minute:"2-digit"};
  const made = new Date(R.updated), fresh = rome(made,date) === rome(now,date), shown = day(rome(made,date)).replace(/ \d{4}$/,""); const hm = rome(now,clock), today_ = rome(now,date); let t = "";
  const next = R.extra.find(x => rome(new Date(x.at),date) === today_ && new Date(x.at) > made), at = next && new Date(next.at);
  if (!R.auto) t = "Anteprima: gli aggiornamenti automatici non sono ancora attivi. Sono previsti ogni giorno alle " + R.dailyAt + ", ora italiana, e dopo gli eventi importanti.";
  else if (!fresh) t = hm < R.dailyAt ? "Il report di oggi verrà aggiornato alle " + R.dailyAt + ", ora italiana. Stai leggendo quello del " + shown + "." : "Il report di oggi è in ritardo. Stai leggendo quello del " + shown + ".";
  else if (next) t = now < at ? "Oggi il report verrà aggiornato anche alle " + rome(at,clock) + ", ora italiana, dopo " + next.why + "." : now-at > 18e5 ? "L’aggiornamento delle " + rome(at,clock) + " è in ritardo." : "Il report si sta aggiornando dopo " + next.why + ".";
  $("alarm").textContent = t; $("alarm").hidden = !t;
}
function renderCapital() {
  const C = capital(); $("capital").textContent = exact(C); $("capital-note").textContent = C ? "" : "Parti da zero: scrivi quanto vuoi destinare a Bitcoin.";
  $("deps").replaceChildren(...S.deposits.map((d,i) => { const b = el("button",{type:"button",className:"link",textContent:"Elimina"}); b.onclick = () => change(() => S.deposits.splice(i,1),"Versamento eliminato."); return el("div",{className:"dep"},el("span",{},el("span",{className:"num",textContent:exact(d.amount)})," il "+day(d.date)),b); }));
}
const enter = (id, yes) => change(() => { const x = S.entries.find(o => o.id === id); x.filled = yes ? today() : null; x.auto = false; },yes ? "Ingresso segnato come entrato." : "Ingresso di nuovo in attesa.");
function fund(n) { $("dep").value = plain(n); $("dep").oninput(); $("dep-form").scrollIntoView({block:"center"}); $("dep").focus({preventScroll:true}); }
function marginBox(m) {
  const box = el("div",{className:"margin" + (m.t ? "" : " bare")}, m.t ? el("p",{},...m.t) : "");
  if (m.fund) { const b = el("button",{type:"button",textContent:m.label}); b.onclick = () => fund(m.fund); box.append(b); return box; }
  const input = el("input",{inputMode:"decimal",autocomplete:"off",value:plain(m.x)}), echo = el("small",{className:"echo"}), b = el("button",{textContent:"Fatto, ho aggiunto"}), f = el("form",{noValidate:true},el("label",{},"Quanto hai aggiunto, $",input),b);
  f.onsubmit = ev => { ev.preventDefault(); const n = parse(input.value); if (!good(n)) { input.setAttribute("aria-invalid",true); echo.textContent = "Scrivi un numero, per esempio " + plain(m.x); return; }
    const over = round(n-m.room); if (over > .05) { input.setAttribute("aria-invalid",true); echo.replaceChildren("Nel capitale ci sono solo " + exact(m.room) + " liberi. ",el("button",{type:"button",className:"link",textContent:"Aggiungi " + exact(over) + " al capitale",onclick:() => fund(over)})); return; }
    const id = m.e.id; change(() => { const x = S.entries.find(o => o.id === id); x.extra = round(x.extra+n); x.auto = false; },"Segnati " + exact(round(n)) + " di margine, presi dal tuo capitale."); };
  box.append(f,echo); return box;
}
function entryRow(e) {
  const box = el("article",{className:"entry"}); box.dataset.id = e.id; const head = el("header",{},el("div",{},el("span",{className:"tag"}),el("h3",{})),el("button",{type:"button",className:"link",textContent:"Elimina"}));
  const type = el("select",{},new Option("Spot","spot"),new Option("Leva isolata","lev")); type.value = e.type; const lev = el("select",{},...LEVERS.map(l => new Option(l+"×",l))); lev.value = e.lev;
  const amount = el("input",{inputMode:"decimal",autocomplete:"off",value:e.amount ? plain(e.amount) : "",placeholder:"200"}), at = el("input",{inputMode:"decimal",autocomplete:"off",value:plain(e.price)}), levLabel = el("label",{},"Leva",lev);
  box.append(head,el("div",{className:"fields"},el("label",{},"Tipo",type),el("label",{},"Quanto metti, $",amount),el("label",{},"Compro a, $",at),levLabel,el("div",{className:"liq"},el("span",{className:"liq-l"}),el("output",{className:"num"}))),el("div",{className:"fill"}),el("p",{className:"drop"}),el("small",{className:"hist"}),el("p",{className:"extra"}),el("p",{className:"rest"}),el("div",{className:"alerts"}));
  head.lastChild.setAttribute("aria-label","Elimina l’ingresso a "+usd(e.price)); head.lastChild.onclick = () => change(() => S.entries = S.entries.filter(x => x.id !== e.id),"Ingresso eliminato.");
  const live = () => S.entries.find(x => x.id === e.id);
  const c = el("input",{type:"checkbox",checked:Boolean(e.filled)}), d = el("input",{type:"date",value:e.filled ?? "",max:today(),hidden:!e.filled}); d.setAttribute("aria-label","Data di esecuzione"); c.onchange = () => enter(e.id,c.checked); d.onchange = () => { if (d.value) change(() => live().filled = d.value); };
  box.querySelector(".fill").append(el("label",{},c,"Sono entrato"),d);
  type.onchange = () => change(() => { live().type = type.value; live().extra = 0; }); lev.onchange = () => change(() => { live().lev = Number(lev.value); live().extra = 0; });
  const typed = (input,set) => { input.oninput = () => { const n = parse(input.value), bad = !good(n); input.setAttribute("aria-invalid",bad); if (bad) return; set(live(),n); split(); save(); refresh(); }; input.onblur = () => { const n = parse(input.value); if (good(n)) input.value = plain(n); }; };
  typed(amount,(x,n) => { x.amount = round(n); x.auto = false; }); typed(at,(x,n) => { x.price = n; }); return box;
}
function refresh() { // aggiorna i risultati senza ridisegnare i campi in cui si sta scrivendo
  let rest = capital(); const short = round(used()-capital()); let told = false;
  for (const box of $("entries").children) {
    const e = S.entries.find(x => x.id === box.dataset.id), step = stepOf(e), L = step?.liq ?? 0, lvl = R.levels.find(l => l.price === e.price), [type,amount,at,lev] = box.querySelectorAll("select,input"); if (document.activeElement !== amount) amount.value = e.amount ? plain(e.amount) : ""; if (document.activeElement !== at) at.value = plain(e.price);
    box.classList.toggle("spot",e.type === "spot"); const gap = 100*(e.price/price-1); box.querySelector("h3").textContent = lvl ? lvl.why : Math.abs(gap) < .1 ? "Al prezzo di adesso" : pct(gap) + (gap < 0 ? " sotto" : " sopra") + " il prezzo di adesso";
    const tag = box.querySelector(".tag"), same = e.from && lvl && e.type === "spot"; tag.textContent = e.filled ? "Entrato" : same ? "Proposto dal report" : e.from ? "Modificato da te" : "Aggiunto da te"; tag.classList.toggle("mine",!same && !e.filled); tag.classList.toggle("in",Boolean(e.filled)); box.querySelector(".fill").hidden = !e.amount && !e.filled; box.querySelector(".liq-l").textContent = step?.n > 1 ? "Liquidazione unita" : "Liquidazione";
    const d20 = box.querySelector(".drop"), gone = L >= e.price*.8; d20.hidden = !e.amount; d20.textContent = "Se dopo l’ingresso Bitcoin scende a " + usd(Math.round(e.price*.8)) + " (−20%), " + (gone ? "perdi tutti i " + exact(step.margin) + (step.n > 1 ? " della posizione in leva." : ".") : "qui perdi " + exact(round(e.amount*(e.type === "lev" ? e.lev : 1)*.2)) + ".");
    const out = box.querySelector("output"); out.className = "num" + (L ? " down" : ""); out.textContent = e.type === "spot" ? "Nessuna" : !e.amount ? "Scrivi l’importo" : L ? usd(L) + ", −" + pct(100*(1-L/(e.filled ? step.basis/step.q : e.price))) : "Nessuna";
    const h = box.querySelector(".hist"); h.hidden = !lvl; const up = lvl?.after.filter(n => n > 0).length; h.textContent = (lvl ? (lvl.after.length === 1 ? "È successo una volta sola" : "Successo in " + lvl.after.length + " ribassi") + ". Sei mesi dopo: " + lvl.after.map(n => (n > 0 ? "+" : "−") + Math.abs(n) + "%").join(", ") + ". " + (lvl.low ? "Prima di risalire è sceso fino a un altro " + Math.abs(lvl.low) + "%." : "") : "");
    box.querySelector(".alerts").replaceChildren(...warnings(e).map(w => el("div",{className:"warn" + (w.hard ? " hard" : "")},w.t,w.acts ? el("div",{},...w.acts.map(a => { const b = el("button",{type:"button",className:"link",textContent:a.label}); b.onclick = () => change(a.do,"Fatto: " + a.label.toLowerCase() + "."); return b; })) : null, w.margin ? marginBox(w.margin) : null)));
    rest = round(rest-paid(e)); const line = box.querySelector(".rest"), over = capital() && rest < -.05; line.hidden = !capital(); line.replaceChildren("Margine residuo per gli altri ingressi: ",el("strong",{className:"num",textContent:exact(Math.max(0,rest < .05 ? 0 : rest))}));
    if (!e.amount && rest < .05 && capital() && !over) line.replaceChildren("Il margine è esaurito: per usare questo ingresso aggiungi soldi al capitale o riduci gli altri.");
    if (over && !told) { told = true; line.hidden = true; box.querySelector(".alerts").prepend(el("div",{className:"warn hard"},"Attenzione: il margine è esaurito. Devi inserire nel tuo conto almeno altri " + exact(short) + ", oppure ridurre gli ingressi.",marginBox({t:"",label:"Aggiungi " + exact(short) + " al capitale",fund:short}))); }
    const ex = box.querySelector(".extra"); ex.hidden = !(e.type === "lev" && e.extra); if (!ex.hidden) { const b = el("button",{type:"button",className:"link",textContent:"Togli"}); b.onclick = () => change(() => e.extra = 0,"Margine tolto: i soldi tornano nel capitale."); ex.replaceChildren("Margine aggiunto: ",el("strong",{className:"num",textContent:exact(e.extra)}),", preso dal tuo capitale. ",b); }
  }
  const C = capital(), U = used(), left = round(C-U); if (C) $("capital-note").replaceChildren(left >= 0 ? "Ancora liberi: " : "Ti mancano: ",el("strong",{className:"num",textContent:exact(Math.abs(left) < .05 ? 0 : Math.abs(left))}));
  const lev = S.entries.filter(e => e.type === "lev" && e.amount), moved = S.entries.reduce((s,e) => s+(e.type === "lev" ? e.amount*e.lev : e.amount),0), list = [], atRisk = round(lev.reduce((s,e) => s+paid(e),0)), n = S.entries.reduce((s,e) => s+warnings(e).length,0);
  if (U > C+.01 && U) list.push(C ? "Gli ingressi valgono " + exact(U) + ", ma hai " + exact(C) + ": ti mancano " + exact(round(U-C)) + "." : "Scrivi prima il tuo capitale qui sopra.");
  if (lev.length) list.push("Con la leva muovi " + usd(moved) + " avendone " + usd(C) + ". Se la posizione in leva viene chiusa perdi " + exact(atRisk) + (C ? ", " + un(100*atRisk/C) + " del capitale." : "."));
  if (C && atRisk > C*.25) list.push("È un piano ad alto rischio: più di un quarto del capitale può sparire con una sola discesa. Sei sicuro di volerlo tenere così?");
  $("total").replaceChildren(el("p",{className:"num",textContent:C ? "Impegnati " + exact(U) + " su " + exact(C) + (C-U > .05 ? ", restano " + exact(round(C-U)) : "") : "Nessun importo: prima scrivi il tuo capitale"}), list.length ? el("ul",{},...list.map(t => el("li",{textContent:t})))   : "", C && n === 0 && !lev.length && U <= C+.01 ? el("p",{className:"soft",textContent:"Nessun avviso. Il prezzo può comunque scendere sotto il tuo ultimo ingresso."}) : C ? "" : el("p",{className:"soft",textContent:!C ? "Gli importi si dividono da soli fra gli ingressi." : n ? "Guarda gli avvisi sui singoli ingressi." : "Nessun avviso. Il prezzo può comunque scendere sotto il tuo ultimo ingresso."}));
  renderSum(); drawSea(); renderValue();
}
function lowerTo() { // quanto margine serve per portare la liquidazione al prezzo scritto
  const done = S.entries.filter(e => e.filled && e.amount), p = positions(done.length ? done : S.entries.filter(e => e.amount))[0], out = $("low-out"), n = parse($("low").value);
  $("lower").hidden = !p?.liq; if (!p?.liq) return; $("low-for").textContent = done.length ? "Calcolato sulla posizione degli ordini entrati." : "Calcolato su tutti gli ingressi in leva, come se fossero entrati.";
  if ($("low").value.trim() === "") { out.textContent = "Oggi è a " + usd(p.liq) + "."; return; } if (!good(n)) { out.textContent = "Scrivi un prezzo, per esempio " + plain(Math.round(p.liq*.9/100)*100); return; }
  if (n >= p.liq) { out.textContent = "Ci sei: la liquidazione è a " + usd(p.liq) + ", sotto " + usd(n) + "."; return; }
  const [low,rate,ded] = [...TIERS].reverse().find(t => p.q*n >= t[0]) ?? TIERS[0], need = Math.ceil((p.basis-ded-n*p.q*(1-rate)-p.margin)/10)*10, free = round(capital()-used());
  out.replaceChildren("Aggiungi ",el("mark",{className:"num",textContent:exact(need)})," di margine. " + (need > free ? "Nel capitale ti mancano " + exact(round(need-Math.max(0,free))) + "." : "Ti resterebbero liberi " + exact(round(free-need)) + "."));
  const miss = round(need-Math.max(0,free)); out.append(marginBox(miss > .05 ? {t:"",label:"Aggiungi " + exact(miss) + " al capitale",fund:miss} : {t:"",x:need,room:Math.max(0,free),e:p.es.at(-1)}));
}
function renderSum() { // prezzo medio e liquidazione: ordini entrati, e piano completo
  const done = S.entries.filter(e => e.filled && e.amount), all = S.entries.filter(e => e.amount), col = l => { const ps = positions(l); return {p:ps[0],more:ps.length > 1 ? ps[1] : null,spot:spotAvg(l)}; }, a = col(done), b = col(all), t = $("sum");
  t.hidden = !all.length; lowerTo(); if (t.hidden) return; const n = v => v ? usd(Math.round(v)) : "–", row = (name,x,y,cls="") => el("tr",{className:cls},el("th",{scope:"row",textContent:name}),el("td",{className:"num",textContent:x}),el("td",{className:"num",textContent:y})), rows = [], C = capital(), inside = l => round(l.reduce((s,e) => s+paid(e),0)), moves = l => round(l.reduce((s,e) => s+e.amount*(e.type === "lev" ? e.lev : 1),0)), left = l => { const r = round(C-inside(l)); return !C ? "–" : r < -.05 ? "−" + exact(-r) : exact(r < .05 ? 0 : r); };
  rows.push(row("Soldi dentro",exact(inside(done)),exact(inside(all)),"key"),row("Capitale residuo",left(done),left(all),"key")); if (b.p) rows.push(row("Valore con leva",exact(moves(done)),exact(moves(all))));
  if (b.p) rows.push(row(b.spot ? "Medio, leva" : "Prezzo medio",n(a.p?.avg),n(b.p.avg)),row("Liquidazione",a.p && !a.p.liq ? "Nessuna" : n(a.p?.liq),b.p.liq ? n(b.p.liq) : "Nessuna","bad"));
  if (b.spot) rows.push(row(b.p ? "Medio, spot" : "Prezzo medio",n(a.spot),n(b.spot)));   if (done.length) { const g = round(portfolio(price,"filled").value-C); const sg = v => (v > 0 ? "+" : v < 0 ? "−" : "") + exact(Math.abs(round(v))), cls = g < 0 ? "bad" : g > 0 ? "good" : "", pc = inside(done) ? " (" + (g >= 0 ? "+" : "−") + pct(100*g/inside(done)) + ")" : "";
    rows.push(row("Se chiudi tutto adesso",sg(g) + pc,"–",cls),row("Se chiudi metà",sg(g/2),"–",cls)); }
  const notes = []; if (b.more) notes.push("Scendendo, la posizione in leva verrebbe chiusa a " + usd(b.p.liq) + ". L’ordine a " + usd(b.more.es[0].price) + " ne aprirebbe una nuova."); else if (b.p?.es.length > 1) notes.push("Gli ingressi in leva si uniscono in una sola posizione.");
  if (b.p && new Set(all.filter(e => e.type === "lev").map(e => e.lev)).size > 1) notes.push("Hai scelto leve diverse: su molti exchange la posizione ne ha una sola. Meglio usare la stessa.");
  t.replaceChildren(el("table",{},el("thead",{},el("tr",{},el("td",{}),el("th",{scope:"col",textContent:"Entrati"}),el("th",{scope:"col",textContent:"Se entrano tutti"}))),el("tbody",{},...rows)),...notes.map(x => el("small",{textContent:x})));
}
function renderValue() {
  const C = capital(), T = S.target, r = portfolio(T), v = Math.max(0,r.value), diff = v-C; document.querySelectorAll("[data-scope]").forEach(b => { b.setAttribute("aria-pressed",b.dataset.scope === S.scope); const n = S.entries.filter(e => e.amount && (b.dataset.scope === "all" || e.filled)).length; b.textContent = (b.dataset.scope === "all" ? "Se entrano tutti" : "Solo quelli entrati") + " (" + n + ")"; }); if (document.activeElement !== $("target")) $("target").value = plain(T);
  const V = $("verdict"); $("val").style.display = C ? "" : "none";
  if (!C) { V.textContent = "Scrivi il tuo capitale per vedere il grafico."; $("detail").textContent = ""; return; }
  V.replaceChildren(el("span",{className:diff > .005 ? "up" : diff < -.005 ? "down" : "",textContent:Math.abs(diff) < .01 ? "In pari" : (diff > 0 ? "+" : "−") + usd(Math.abs(diff))}), el("small",{textContent:(Math.abs(diff) < .01 ? "" : (diff > 0 ? "Guadagni " + un(100*diff/C) : "Perdi " + un(100*diff/C)) + ". ") + "Il tuo portafoglio varrebbe " + usd(v) + "."}));
  const lost = r.dead.length ? "La posizione in leva verrebbe chiusa prima, a " + r.dead.map(usd).join(" e poi a ") + "." : "";
  $("detail").textContent = S.scope === "filled" ? (r.n ? "Conta " + (r.n === 1 ? "l’ordine entrato" : "i " + r.n + " ordini entrati") + " e i soldi ancora fermi. " + lost : "Nessun ingresso spuntato: anche se Bitcoin sale, il guadagno è zero.") : "Immagina che Bitcoin scenda fino a " + usd(r.floor) + ", faccia entrare tutti gli ordini e poi arrivi a " + usd(T) + ". " + lost;
  if (S.scope === "all" && T > r.floor && !r.n) $("detail").textContent = ""; drawValue();
}
function render() { renderAlarm(); renderReport(); renderCapital(); $("entries").replaceChildren(...S.entries.map(entryRow)); refresh(); drawDive(); }

/* ---------- azioni ---------- */
/* L'analisi è una pagina a sé: si apre con il pulsante, si chiude con "Torna" o con il tasto indietro del browser. */
let homeY = 0, first = false, pushed = false;
function view(report) {
  if (report === !$("report").hidden) return; if (report) homeY = scrollY; $("report").hidden = !report; document.body.classList.toggle("reading",report);
  if (report) { scrollTo({top:0,behavior:"instant"}); $("r-title").focus({preventScroll:true}); return; }
  drawDive(); refresh(); if (first) { first = false; $("capitale").scrollIntoView({behavior:"instant"}); } else scrollTo({top:homeY,behavior:"instant"}); $("start").focus({preventScroll:true});
}
function openReport() { try { history.pushState({report:true},"","#analisi"); pushed = true; } catch {} view(true); }
function closeReport() { view(false); try { if (pushed) { pushed = false; history.back(); } else history.replaceState(null,"",location.pathname+location.search); } catch {} }
addEventListener("popstate", () => { const on = location.hash === "#analisi"; pushed = on; view(on); });
document.querySelectorAll("[data-back]").forEach(b => b.onclick = closeReport);
$("start").onclick = () => {
  if (S.opened === R.updated) return openReport(); first = true; S.opened = R.updated; save(); renderReport(); drawDive(); $("hero").classList.remove("dive"); void $("hero").offsetWidth; $("hero").classList.add("dive"); sink();
  $("start").disabled = true; setTimeout(() => { $("start").disabled = false; openReport(); }, matchMedia("(prefers-reduced-motion:reduce)").matches ? 0 : 2700);
};
$("dep").oninput = () => { const n = parse($("dep").value), bad = n !== null && !good(n); $("dep").setAttribute("aria-invalid",bad); $("dep-echo").textContent = n === null ? "" : bad ? "Scrivi un numero, per esempio 1.000 oppure 500,50" : "Leggo " + exact(n); };
$("dep-form").onsubmit = ev => { ev.preventDefault(); const n = parse($("dep").value), d = $("dep-date").value || today(); if (!good(n)) { $("dep").setAttribute("aria-invalid",true); $("dep-echo").textContent = "Scrivi quanti dollari metti, per esempio 1.000"; $("dep").focus(); return; } change(() => S.deposits.push({amount:round(n),date:d}),"Aggiunti " + exact(n) + "."); $("dep").value = ""; $("dep-echo").textContent = ""; };
$("add").onclick = () => { change(() => S.entries.push({id:uid(),type:"spot",amount:0,price:Math.round(price*.95/50)*50,lev:3,extra:0,auto:true,from:false,filled:null})); $("entries").lastChild.scrollIntoView({block:"center"}); };
$("reset").onclick = () => change(() => S.entries = [...S.entries.filter(e => e.filled),...fromReport()],"Ingressi del report ripristinati.");
$("low").oninput = lowerTo;
$("target").oninput = () => { const n = parse($("target").value), bad = !good(n) || n > 1e7; $("target").setAttribute("aria-invalid",bad); if (!bad) { S.target = n; save(); renderValue(); } };
document.querySelectorAll("[data-scope]").forEach(b => b.onclick = () => { S.scope = b.dataset.scope; save(); renderValue(); });
$("sea").addEventListener("click", ev => { const t = ev.target.closest(".tick"); if (t) enter(t.dataset.tick,!S.entries.find(e => e.id === t.dataset.tick).filled); });
$("sea").addEventListener("pointerdown", ev => { const g = ev.target.closest(".grab"); if (!g || S.entries.find(e => e.id === g.dataset.id).filled) return; ev.preventDefault(); dragging = g.dataset.id; $("sea").setPointerCapture(ev.pointerId); });
$("sea").addEventListener("pointermove", ev => { if (!dragging) return; const b = $("sea").getBoundingClientRect(), [lo,hi] = seaScale, p = hi-(hi-lo)*Math.max(0,Math.min(1,(ev.clientY-b.top)/b.height)); S.entries.find(e => e.id === dragging).price = Math.max(50,Math.round(p/50)*50); refresh(); });
const v = $("val"), pick = ev => { const b = v.getBoundingClientRect(), [lo,hi] = range; S.target = Math.round((lo+(hi-lo)*Math.max(0,Math.min(1,(ev.clientX-b.left)/b.width)))/500)*500 || 500; renderValue(); };
v.addEventListener("pointerdown", ev => { dragging = "val"; v.setPointerCapture(ev.pointerId); pick(ev); }); v.addEventListener("pointermove", ev => { if (dragging === "val") pick(ev); });
for (const s of [$("sea"),v]) for (const n of ["pointerup","pointercancel"]) s.addEventListener(n, () => { if (!dragging) return; dragging = null; save(); refresh(); });
v.addEventListener("keydown", ev => { const k = {ArrowRight:1,ArrowUp:1,ArrowLeft:-1,ArrowDown:-1}[ev.key]; if (!k) return; ev.preventDefault(); S.target = Math.max(1000,S.target+k*1000); save(); renderValue(); });

/* ---------- dati dal vivo: li chiede il browser di chi guarda, direttamente ai siti pubblici ---------- */
const busy = () => { const a = document.activeElement; return dragging || (a && (a.closest(".alerts") || a.closest("#low-out") || a.closest("#lower"))); };
const ask = (url, body) => fetch(url,{cache:"no-store",signal:AbortSignal.timeout(8000),...(body ? {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)} : {})}).then(r => { if (!r.ok) throw 0; return r.json(); });
let LIVE = {};
async function livePrice() { try { const p = Number((await ask("https://api.exchange.coinbase.com/products/BTC-USD/ticker")).price); if (good(p)) { price = p; LIVE.price = p; LIVE.at = new Date(); if (!busy()) refresh(); renderLive(); } } catch {} }
async function liveMarket() {
  const [bn, hl, dv] = await Promise.allSettled([ask("https://data-api.binance.vision/api/v3/ticker/price?symbol=BTCUSDT"), ask("https://api.hyperliquid.xyz/info",{type:"metaAndAssetCtxs"}), ask("https://www.deribit.com/api/v2/public/get_volatility_index_data?currency=BTC&resolution=3600&end_timestamp=" + Date.now() + "&start_timestamp=" + (Date.now()-864e5))]);
  if (bn.status === "fulfilled") LIVE.binance = Number(bn.value.price);
  if (hl.status === "fulfilled") { const [m,c] = hl.value, i = m.universe.findIndex(a => a.name === "BTC"); if (i >= 0) { LIVE.fund = Number(c[i].funding); LIVE.oi = Number(c[i].openInterest); } }
  if (dv.status === "fulfilled") { const d = dv.value.result?.data; if (d?.length) LIVE.dvol = Number(d.at(-1)[4]); }
  renderLive();
}
function renderLive() { // una sezione in cima al report, solo con i dati che sono davvero arrivati
  const rows = [], it2 = (n,d) => n.toLocaleString("it-IT",{minimumFractionDigits:d,maximumFractionDigits:d});
  if (LIVE.price) rows.push(["Prezzo adesso",usd(LIVE.price),"Coinbase, si aggiorna ogni 10 secondi.","neutral"]);
  if (LIVE.price && LIVE.binance) { const pr = 100*(LIVE.price/LIVE.binance-1); rows.push(["Coinbase premium",(pr > 0 ? "+" : "")+it2(pr,3)+"%","Differenza fra il prezzo su Coinbase, dove comprano fondi e americani, e su Binance. " + (pr > .05 ? "Positivo: gli americani comprano di più." : pr < -.05 ? "Negativo: gli americani vendono di più." : "Quasi zero: nessuna spinta chiara."), pr > .05 ? "up" : pr < -.05 ? "down" : "neutral"]); }
  if (LIVE.fund !== undefined) rows.push(["Funding, all’ora",it2(100*LIVE.fund,4)+"%","Hyperliquid. Quanto pagano quelli al rialzo a quelli al ribasso. " + (LIVE.fund < 0 ? "Sotto zero: paura, spesso un segnale contrario." : LIVE.fund > 3e-5 ? "Molto alto: euforia, spesso prima di un calo." : "Basso: né euforia né panico."), LIVE.fund < 0 ? "up" : LIVE.fund > 3e-5 ? "down" : "neutral"]);
  if (LIVE.oi) rows.push(["Posizioni aperte con la leva",it2(LIVE.oi,0)+" BTC","Hyperliquid. Più sono, più il prezzo può muoversi di colpo per chiusure forzate.","neutral"]);
  if (LIVE.dvol) { const day = LIVE.dvol/Math.sqrt(365); rows.push(["Volatilità attesa",it2(LIVE.dvol,0),"Deribit. Il mercato si aspetta movimenti di circa il " + it2(day,1) + "% al giorno. Con la leva, tieni la liquidazione ben più lontana.","neutral"]); }
  $("live").hidden = !rows.length; if (!rows.length) return;
  $("live").replaceChildren(el("h3",{},"Adesso, dal vivo",el("small",{textContent:"Aggiornato alle " + (LIVE.at ?? new Date()).toLocaleTimeString("it-IT",{timeZone:"Europe/Rome"}) + ", ora italiana. Non entra nel conto dei segnali."})),el("dl",{},...rows.map(([a,b,c,l]) => el("div",{},el("dt",{textContent:a}),el("dd",{className:"num",textContent:b}),el("span",{className:"lean "+l,textContent:LEAN[l]}),el("small",{textContent:c})))));
}
/* ---------- salvare e ricaricare i propri dati ---------- */
$("export").onclick = () => { const a = el("a",{href:URL.createObjectURL(new Blob([JSON.stringify(S,null,1)],{type:"application/json"})),download:"simulatore-bitcoin-" + today() + ".json"}); document.body.append(a); a.click(); a.remove(); };
$("import").onchange = async ev => { const f = ev.target.files[0]; if (!f) return; try { const d = JSON.parse(await f.text()); if (!Array.isArray(d.deposits)) throw 0; const before = localStorage.getItem(KEY); localStorage.setItem(KEY,JSON.stringify(d)); load(); split(); save(); render(); $("io-msg").textContent = "Dati ricaricati dal file."; } catch { $("io-msg").textContent = "Questo file non sembra un salvataggio del simulatore."; } ev.target.value = ""; };
(async () => {
  try { const r = await fetch("report.json",{cache:"no-store"}); if (!r.ok) throw 0; R = await r.json(); } catch { $("headline").textContent = "Il report non si è caricato"; $("summary").textContent = "Controlla la connessione e ricarica la pagina."; $("start").hidden = true; return; }
  price = R.price; load(); S.entries ??= fromReport(); S.target ??= 35000; $("dep-date").value = today(); $("dep-date").max = today(); split(); render(); if (location.hash === "#analisi") view(true);
  try { if (!localStorage.getItem("simulatore-bitcoin-ok")) { $("intro").showModal(); $("intro").addEventListener("close", () => { try { localStorage.setItem("simulatore-bitcoin-ok","1"); } catch {} }, {once:true}); } } catch {}
  const ro = new ResizeObserver(() => { drawDive(); drawSea(); if (capital()) drawValue(); }); ro.observe($("hero")); ro.observe($("val").parentElement); document.fonts?.ready.then(drawDive); livePrice(); liveMarket(); setInterval(() => { if (!document.hidden) livePrice(); }, 10000); setInterval(() => { if (!document.hidden) { liveMarket(); renderAlarm(); if (!busy()) renderReport(); } }, 60000);
})();
}
