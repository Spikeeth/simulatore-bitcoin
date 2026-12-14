"use strict";
{
const $ = id => document.getElementById(id), KEY = "simulatore-bitcoin-v1", LEVERS = [2,3,5,10,15,20,25,30,40], TIERS = [[0,.0125,0],[150e6,.025,1875000]];
let R = null, price = 0, S = {deposits:[], entries:null, opened:null, scope:"all", target:null, eur:false, dca:null, back:null, closes:[]}, timer;
const FEES = {lev:[.00015,.00045], spot:[.0004,.0007]}; // Hyperliquid, livello base: ordine limite in apertura, a mercato in chiusura

/* ---------- numeri ---------- */
const it = (n,d=0) => n.toLocaleString("it-IT",{minimumFractionDigits:d,maximumFractionDigits:d,useGrouping:"always"});
let SVG = false, FX = {rate:0, at:"", live:false}; // dollari per un euro
const eur = n => FX.rate && S.eur && !SVG ? " (" + it(n/FX.rate, Math.abs(n/FX.rate) >= 1000 || Math.abs(n/FX.rate-Math.round(n/FX.rate)) < .005 ? 0 : 2) + " €)" : "";
const signed = (n, f) => { const s = n > .004 ? "+" : n < -.004 ? "−" : "", t = (f || usd)(Math.abs(n)); return s + t.replace(" (", " (" + s); };
const del = d => (/^(1|8|11)( |$)/.test(d) ? "dell’" : "del ") + d, il = d => (/^(1|8|11)( |$)/.test(d) ? "l’" : "il ") + d, Il = d => (/^(1|8|11)( |$)/.test(d) ? "L’" : "Il ") + d;
const usd = n => it(n, Math.abs(n) >= 1000 || Math.abs(n-Math.round(n)) < .005 ? 0 : 2) + " $" + eur(n);
const exact = n => it(n, Math.abs(n-Math.round(n)) < .005 ? 0 : 2) + " $" + eur(n), plain = n => n == null ? "" : it(n, Math.abs(n-Math.round(n)) < .005 ? 0 : 2);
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
    S.deposits = d.deposits.filter(x => good(x.amount) && /^\d{4}-\d\d-\d\d$/.test(x.date)); S.opened = d.opened ?? null; S.scope = d.scope === "filled" ? "filled" : "all"; S.target = good(d.target) ? d.target : null; S.eur = d.eur === true; S.dca = d.dca && typeof d.dca === "object" ? d.dca : null; S.back = d.back && typeof d.back === "object" ? d.back : null; S.closes = Array.isArray(d.closes) ? d.closes.filter(c => c && ["lev","short","spot"].includes(c.what) && good(c.price) && c.part > 0 && c.part <= 1).map(c => ({id:String(c.id), what:c.what, part:c.part, how:c.how === "reduce" ? "reduce" : "market", price:c.price, date:/^\d{4}-\d\d-\d\d$/.test(c.date) ? c.date : today(), done:c.done !== false})) : [];
    if (Array.isArray(d.entries)) S.entries = d.entries.filter(e => good(e.price)).map(e => ({id:String(e.id), type:["lev","short"].includes(e.type) ? e.type : "spot", amount:e.amount >= 0 ? e.amount : 0, price:e.price, lev:LEVERS.includes(e.lev) ? e.lev : 3, extra:e.extra > 0 ? e.extra : 0, auto:Boolean(e.auto), from:e.from ?? true, filled:/^\d{4}/.test(e.filled) ? e.filled : null, sl:good(e.sl) ? e.sl : null, tp:good(e.tp) ? e.tp : null}));
  } catch {}
}
function change(fn, message) {
  const before = JSON.stringify(S); fn(); split(); save(); render();
  if (!message) return; const [t,b] = $("toast").children; t.textContent = message; b.onclick = () => { S = JSON.parse(before); save(); render(); $("toast").hidden = true; }; $("toast").hidden = false; clearTimeout(timer); timer = setTimeout(() => $("toast").hidden = true, 8000);
}

/* ---------- calcoli ---------- */
const capital = () => round(S.deposits.reduce((s,d) => s+d.amount,0)), paid = e => round(e.amount+(e.type !== "spot" ? e.extra : 0)), used = () => round(S.entries.reduce((s,e) => s+paid(e),0)-(S.closes.length ? closed().released : 0)), cash = () => round(capital()+(S.closes.length ? closed().realized : 0));
const fromReport = () => R.levels.map(l => ({id:uid(),type:"spot",amount:0,price:l.price,lev:3,extra:0,auto:true,from:true,filled:null,sl:null,tp:null}));
const sideOf = e => e.type === "short" ? -1 : 1, notional = e => e.amount*(e.type === "spot" ? 1 : e.lev), feeOf = e => notional(e)*(e.type === "spot" ? FEES.spot[0]+FEES.spot[1] : FEES.lev[0]+FEES.lev[1]);
/* Gli importi non toccati si dividono in parti uguali ciò che resta. */
function split() { const free = S.entries.filter(e => e.auto && !e.filled); if (!free.length) return; const rest = Math.max(0,capital()-S.entries.filter(e => !free.includes(e)).reduce((s,e) => s+paid(e),0)), part = Math.floor(rest/free.length*100)/100; free.forEach(e => e.amount = part); }
/* Come sull'exchange: gli acquisti in leva isolata su Bitcoin formano una sola posizione, con un prezzo medio e una liquidazione. */
/* Liquidazione in margine isolato: si calcola come Hyperliquid e come Bybit e si tiene la più prudente,
   cioè la più vicina al prezzo d'ingresso. Hyperliquid: mantenimento 1,25% fino a 150 milioni di dollari, 2,5% oltre.
   Bybit: mantenimento 0,5% più la commissione per chiudere (0,055%). */
const BYBIT = {mmr:.005, taker:.00055};
function liqHL(q, basis, margin, s) { for (const [low,rate,ded] of [...TIERS].reverse()) { const p = s === 1 ? (basis-margin-ded)/(q*(1-rate)) : (basis+margin+ded)/(q*(1+rate)); if (p > 0 && q*p >= low) return p; } return 0; }
function liqBybit(q, basis, margin, s) { const fee = basis*BYBIT.taker, p = s === 1 ? (basis-margin+fee)/(q*(1-BYBIT.mmr)) : (basis+margin-fee)/(q*(1+BYBIT.mmr)); return p > 0 ? p : 0; }
function liqOf(q, basis, margin, s=1) { // long: sotto il prezzo; short: sopra
  if (!q) return 0; const a = liqHL(q,basis,margin,s), b = liqBybit(q,basis,margin,s); if (!a || !b) return a || b; return s === 1 ? Math.max(a,b) : Math.min(a,b);
}
/* Prima gli ordini già entrati, poi gli altri nell'ordine in cui il prezzo li raggiunge. Se la liquidazione arriva prima dell'ordine dopo, la posizione si chiude e quello ne apre una nuova. */
function positions(list, s=1) {
  const lev = list.filter(e => e.type === (s === 1 ? "lev" : "short") && e.amount > 0), out = []; let p = null;
  const open = (es) => { const add = es.reduce((a,e) => ({q:a.q+e.amount*e.lev/e.price, basis:a.basis+e.amount*e.lev, margin:a.margin+paid(e)}),{q:0,basis:0,margin:0}), old = p && !p.dead ? p : null;
    if (!old) out.push(p = {es:[],q:0,basis:0,margin:0,steps:{},side:s}); p.es.push(...es); for (const k of ["q","basis","margin"]) p[k] += add[k]; p.avg = p.basis/p.q; p.liq = liqOf(p.q,p.basis,p.margin,s); for (const e of es) p.steps[e.id] = {liq:p.liq,margin:p.margin,q:p.q,basis:p.basis,n:p.es.length,side:s}; };
  const done = lev.filter(e => e.filled); if (done.length) { open(done); applyCloses(p, s === 1 ? "lev" : "short"); }
  for (const e of lev.filter(e => !e.filled).sort((a,b) => s*(b.price-a.price))) { if (p && p.liq && s*(p.liq-e.price) >= 0) p.dead = true; open([e]); }
  return out;
}
/* Chiusure già fatte: tolgono una parte della posizione al prezzo indicato. Il margine si libera in proporzione, la leva resta la stessa. */
function applyCloses(p, what) {
  p.realized = 0; p.released = 0; p.closed = 0;
  for (const c of S.closes.filter(c => c.done && c.what === what).sort((a,b) => a.date.localeCompare(b.date))) { if (!p.q) break;
    const f = c.part, pnl = p.side*f*(p.q*c.price-p.basis); p.realized += Math.max(-f*p.margin,pnl); p.released += f*p.margin; p.closed++;
    p.q *= 1-f; p.basis *= 1-f; p.margin *= 1-f; p.avg = p.q ? p.basis/p.q : 0; p.liq = p.q ? liqOf(p.q,p.basis,p.margin,p.side) : 0; }
}
function spotClosed() { // spot già venduto: quota rimasta e guadagno incassato
  const own = S.entries.filter(e => e.type === "spot" && e.filled && e.amount > 0); let k = 1, realized = 0, released = 0; const q0 = own.reduce((s,e) => s+e.amount/e.price,0), c0 = own.reduce((s,e) => s+e.amount,0);
  for (const c of S.closes.filter(c => c.done && c.what === "spot").sort((a,b) => a.date.localeCompare(b.date))) { realized += c.part*k*(q0*c.price-c0); released += c.part*k*c0; k *= 1-c.part; }
  return {k, realized, released};
}
function closed() { const l = positions(S.entries,1)[0], sh = positions(S.entries,-1)[0], sp = spotClosed(); return {realized:(l?.realized ?? 0)+(sh?.realized ?? 0)+sp.realized, released:(l?.released ?? 0)+(sh?.released ?? 0)+sp.released, l, sh, sp}; }
const allPos = list => [...positions(list,1),...positions(list,-1)];
const stepOf = (e, list=S.entries) => allPos(list).find(p => p.steps[e.id])?.steps[e.id];
const spotAvg = list => { const l = list.filter(e => e.type === "spot" && e.amount > 0), q = l.reduce((s,e) => s+e.amount/e.price,0); return q ? l.reduce((s,e) => s+e.amount,0)/q : 0; };
function portfolio(P, scope=S.scope) { // per entrare tutti il prezzo scende fino al long più basso e sale fino allo short più alto
  const list = S.entries.filter(e => e.amount > 0 && (scope === "all" || e.filled)), up = list.filter(e => e.type !== "short"), dn = list.filter(e => e.type === "short");
  const floor = scope === "all" && up.length ? Math.min(...up.map(e => e.price)) : Infinity, ceil = scope === "all" && dn.length ? Math.max(...dn.map(e => e.price)) : 0, lo = Math.min(P,floor), hi = Math.max(P,ceil);
  const sp = spotClosed(), wait = what => S.closes.filter(c => !c.done && c.what === what).sort((a,b) => what === "short" ? b.price-a.price : a.price-b.price);
  let v = capital()+sp.realized, dead = [], fees = 0; for (const e of list) fees += feeOf(e);
  let spotRest = 1; for (const c of wait("spot")) if (P >= c.price) { const own = list.filter(e => e.type === "spot" && e.filled); v += c.part*spotRest*own.reduce((s,e) => s+e.amount*sp.k*(c.price/e.price-1),0); spotRest *= 1-c.part; }
  for (const e of list) if (e.type === "spot") { const k = e.filled ? sp.k*spotRest : 1, x = e.sl && lo <= e.sl ? e.sl : e.tp && P >= e.tp ? e.tp : P; v += k*(e.amount*x/e.price-e.amount); }
  for (const p0 of allPos(list)) { const p = {...p0}, s = p.side; v += p.realized ?? 0;
    if (p.closed === undefined || !p.es.some(e => e.filled)) {} else for (const c of wait(s === 1 ? "lev" : "short")) if (s*(P-c.price) >= 0 && p.q) { const f = c.part; v += Math.max(-f*p.margin, s*f*(p.q*c.price-p.basis)); p.q *= 1-f; p.basis *= 1-f; p.margin *= 1-f; }
    const hit = p.dead || (p.liq && (s === 1 ? lo <= p.liq : hi >= p.liq));
    if (p.closed || p.q !== p0.q || !p.es.some(e => e.sl || e.tp)) { if (hit) { v -= p.margin; dead.push(p.liq); } else v += Math.max(-p.margin,s*(p.q*P-p.basis)); continue; }
    let lost = false; for (const e of p.es) { const q = e.amount*e.lev/e.price, stop = e.sl && (s === 1 ? lo <= e.sl && e.sl > (p.liq || 0) : hi >= e.sl && (!p.liq || e.sl < p.liq));
      const pnl = stop ? s*q*(e.sl-e.price) : hit ? -paid(e) : e.tp && s*(P-e.tp) >= 0 ? s*q*(e.tp-e.price) : s*q*(P-e.price); if (!stop && hit) lost = true; v += Math.max(-paid(e),pnl); }
    if (lost) dead.push(p.liq);
  }
  return {value:v-fees, fees, dead, n:list.length, floor, ceil};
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
  if (e.type !== "spot" && e.lev >= 15 && !e.amount) out.push({hard:true, t:"Attenzione: con leva " + e.lev + "× stai mettendo a serio rischio il capitale. Basta un calo " + di(100*(1-(1-1/e.lev)/(1-TIERS[0][1]))) + " per perdere tutto quello che metti."});
  const sh = e.type === "short";
  if (e.filled) { /* l'ordine è già entrato: si controlla solo la liquidazione */ } else if (!sh && e.price > price*1.001) out.push({t:"È sopra il prezzo di adesso, " + usd(price) + ": un ordine limite di acquisto entrerebbe subito."});
  else if (sh && e.price < price*.999) out.push({t:"È sotto il prezzo di adesso, " + usd(price) + ": un ordine limite di vendita entrerebbe subito."});
  else if (sh && e.price > price*1.35) out.push({t:"Bitcoin dovrebbe salire ancora del " + pct(100*(e.price/price-1)) + ". Potrebbe non entrare mai."});
  else if (!sh && e.price < price*.65) out.push({t:"Bitcoin dovrebbe scendere ancora " + di(100*(1-e.price/price)) + ". Potrebbe non entrare mai, e questi soldi resterebbero fermi."});
  if (C && paid(e) > C*.4 && S.entries.length > 1) out.push({t:"Qui c’è " + un(100*paid(e)/C) + " del tuo capitale. Se questo ingresso va male pesa su tutto: valuta di dividerlo."});
  const p = stepOf(e), L = p?.liq; if (L) {
    const pos = allPos(S.entries).find(o => o.steps[e.id]), s = pos.side, own = pos.es.filter(o => o.filled), ref = e.filled ? p.basis/p.q : e.price, gap = 100*s*(1-L/ref), move = s === 1 ? "un calo" : "una salita", from = e.filled ? "Dal tuo prezzo medio" : "Dopo questo ingresso", high = e.lev >= 15, days = R.drops.filter(d => d >= gap).length, whole = p.n > 1 ? "della posizione in leva" : "di questo ingresso";
    if (gap < need && (!e.filled || own.at(-1) === e) || high) {
      const test = l => stepOf(e,S.entries.map(o => o === e ? {...e,lev:l,extra:0} : o)).liq, safe = LEVERS.filter(l => l < e.lev && 100*s*(1-test(l)/ref) >= need).at(-1), goal = ref*(1-s*need/100), x = Math.ceil((s === 1 ? p.basis-p.margin-p.q*goal*(1-TIERS[0][1]) : p.q*goal*(1+TIERS[0][1])-p.basis-p.margin)*100)/100;
      const acts = []; if (safe) acts.push({label:"Usa leva " + safe + "×", do:() => { e.lev = safe; e.extra = 0; }}); const margin = x > 0 ? marginPlan(e,x) : null;
      if (high) out.push({hard:true, t:"Attenzione: con leva " + e.lev + "× stai mettendo a serio rischio il capitale. " + from + " basta " + move + " " + di(gap) + " per perdere tutti i " + exact(p.margin) + " " + whole + "." + (days && s === 1 ? " Nell’ultimo mese Bitcoin è sceso almeno così, in giornata, " + (days === 1 ? "un giorno" : days + " giorni") + " su " + R.drops.length + "." : ""), acts, margin});
      else out.push({t:from + " basta " + move + " " + di(gap) + " e la posizione viene chiusa. " + Il(day(R.worstDay.date).replace(/ \d{4}$/,"")) + " Bitcoin è sceso " + di(need) + " in un giorno solo" + (s === 1 ? "" : ": in salita può muoversi altrettanto") + ". Valuta una leva più bassa o altro margine.", acts, margin});
    }
    const last = pos.es.at(-1) === e, lower = S.entries.filter(o => !o.filled && o.amount && o.type === e.type && s*(o.price-L) <= 0); if (last && lower.length) out.push({t:"La posizione " + (s === 1 ? "in leva" : "short") + " verrebbe chiusa a " + usd(L) + ", prima che entri il tuo ordine a " + usd(s === 1 ? Math.max(...lower.map(o => o.price)) : Math.min(...lower.map(o => o.price))) + "."});
  }
  if (e.sl || e.tp) { const s = sideOf(e), L = stepOf(e)?.liq;
    if (e.sl && s*(e.sl-e.price) >= 0) out.push({t:"Lo stop loss deve stare " + (s === 1 ? "sotto" : "sopra") + " il prezzo d’ingresso, " + usd(e.price) + "."});
    else if (e.sl && L && s*(e.sl-L) <= 0) out.push({t:"Lo stop loss è oltre la liquidazione, " + usd(L) + ": la posizione verrebbe chiusa prima. Avvicinalo al prezzo d’ingresso."});
    if (e.tp && s*(e.tp-e.price) <= 0) out.push({t:"Il take profit deve stare " + (s === 1 ? "sopra" : "sotto") + " il prezzo d’ingresso, " + usd(e.price) + "."}); }
  return out;
}

/* ---------- disegni ---------- */
const svgText = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
function drawDive() { SVG = true; try {
  const s = $("dive"), W = s.clientWidth, H = s.clientHeight; if (!W) return; let top, bot; const open = Boolean(S.opened), small = W < 700, lead = document.querySelector(".lead").getBoundingClientRect().bottom-s.getBoundingClientRect().top, v = R.series.map(x => x[1]), hi = Math.max(...v), lo = 36000; if (LIVE.price) { if (R.series.at(-1)[0] === new Date().toISOString().slice(0,10)) v[v.length-1] = LIVE.price; else v.push(LIVE.price); } /* l’ultimo punto è il prezzo dal vivo */ top = small ? lead+44 : H*.2; bot = small ? H-190 : H*.84;
  const noteH = document.querySelector(".hero .note").offsetHeight, room = noteH+190, inner = document.querySelector(".hero .in"); if (!small) bot = Math.min(bot,H-noteH-60);
  { const fr = (hi-R.realized)/(hi-lo), need = lead+34; if (need+room > H) { inner.style.minHeight = Math.ceil(need+room)+"px"; return; } if (top+(bot-top)*fr < need) top = Math.max(0,(need-bot*fr)/(1-fr)); } /* il testo resta sempre sopra la linea bianca: se serve, l’onda si abbassa e la sezione si allunga */ /* il testo resta sempre sopra la linea bianca */
  const y = p => top+(bot-top)*(hi-p)/(hi-lo), x0 = small ? 16 : Math.max(W*.5,Math.min(660,W*.56)), x1 = small ? W*.65 : W-Math.max(W*.05,16)-130, x = i => x0+(x1-x0)*i/(v.length-1), w = y(R.realized); $("hero").style.setProperty("--surf",w+"px");
  const d = v.map((p,i) => (i ? "L" : "M")+x(i).toFixed(1)+" "+y(p).toFixed(1)).join(""), tx = x1, ty = y(v.at(-1));
  s.innerHTML = `<path d="M0 ${w}h${W}" stroke="#fff" stroke-width="2.5"/>` + (open ? `<path id="path" d="${d}" fill="none" stroke="#f7931a" stroke-width="5" stroke-linejoin="round" stroke-linecap="round"/><g id="tip"><text class="lab" x="${tx+30}" y="${ty-3}">${LIVE.price ? "Adesso" : "Oggi"}</text><text class="lab" x="${tx+30}" y="${ty+17}" style="font-size:18px;font-weight:750">${usd(price)}</text>${coin(tx,ty)}</g><text class="sky" x="${x0}" y="${y(Math.max(...v.slice(0,12)))-12}">${svgText(day(R.series[0][0]).replace(/ \d{4}$/,""))}, ${usd(v[0])}</text>` : `<g class="float">${coin(small ? W*.6 : W*.72,w-(small ? 30 : 44),small ? 46 : 74)}<rect x="${(small ? W*.6 : W*.72)-90}" y="${w+1}" width="180" height="60" fill="url(#wet)" clip-path="url(#disc)" class="float-clip"/><defs><linearGradient id="wet" x2="0" y2="1"><stop stop-color="#0f7d91" stop-opacity=".6"/><stop offset="1" stop-color="#0c6c84"/></linearGradient><clipPath id="disc"><circle cx="${small ? W*.6 : W*.72}" cy="${w-(small ? 30 : 44)}" r="${small ? 48 : 76}"/></clipPath></defs></g>`);
  const p = $("path"); if (p) s.style.setProperty("--len",p.getTotalLength());
  } finally { SVG = false; }
}
const coin = (x,y,r=20) => `<g class="coin" transform="translate(${x} ${y})"><circle r="${r}" fill="#f7931a" stroke="#fff" stroke-width="3"/><text text-anchor="middle" y="${r*.46}" style="font-size:${r*1.3}px">₿</text></g>`;
/* La moneta scende lungo la linea insieme al tratto che si disegna. */
function sink() {
  const path = $("path"), c = document.querySelector("#tip .coin"); if (!path || matchMedia("(prefers-reduced-motion:reduce)").matches) return;
  const len = path.getTotalLength(), t0 = performance.now(), step = t => { if (!path.isConnected) return; const off = parseFloat(getComputedStyle(path).strokeDashoffset) || 0, p = path.getPointAtLength(t-t0 > 2300 ? len : len-off); c.setAttribute("transform",`translate(${p.x} ${p.y})`); if (t-t0 <= 2300) requestAnimationFrame(step); }; requestAnimationFrame(step);
}
let seaScale = null, dragging = null;
function drawSea() { SVG = true; try {
  const s = $("sea"), W = s.clientWidth, H = s.clientHeight; if (!W) return; const ps = S.entries.map(e => e.price), done = S.entries.filter(e => e.filled && e.amount), set = done.length ? done : S.entries.filter(e => e.amount), pos1 = allPos(set), avg = positions(set)[0]?.avg ?? spotAvg(set);
  if (!dragging) { const lo = Math.min(34000,...ps,...pos1.map(p => p.liq).filter(l => l > 12000)), hi = Math.max(R.realized*1.05,price*1.03,...ps,...pos1.filter(p => p.side < 0 && p.liq && p.liq < price*1.6).map(p => p.liq)); seaScale = [Math.max(0,lo-(hi-lo)*.07),hi+(hi-lo)*.04]; }
  const [lo,hi] = seaScale, y = p => H*(hi-p)/(hi-lo), w = y(R.realized); s.style.setProperty("--w",w+"px");
  const gapY = Math.min(34,(H-36)/Math.max(1,S.entries.length-1)), tall = Math.min(30,gapY-2), r = Math.min(9,tall/2-2); /* tanti ingressi: le etichette si restringono */
  const order = S.entries.map(e => [e,y(e.price)]).sort((a,b) => a[1]-b[1]), pos = order.map(o => Math.max(18,Math.min(H-18,o[1]))); for (let i = 1; i < pos.length; i++) pos[i] = Math.max(pos[i],pos[i-1]+gapY); for (let i = pos.length-1, m = H-18; i >= 0; i--, m -= gapY) pos[i] = Math.min(pos[i],m);
  let step = 2000; while ((hi-lo)/step > 14) step *= 2; let g = ""; for (let p = Math.ceil(lo/step)*step; p < hi; p += step) g += `<path d="M0 ${y(p)}h10" stroke="${p > R.realized ? "#04263a" : "#fff"}" stroke-opacity=".7" stroke-width="2"/>`;
  const lines = [{at:R.realized,t:"Media mercato ",c:"#fff"},{at:price,t:"Adesso ",c:"#fff",dash:1}]; if (avg) lines.push({at:avg,t:pos1.length && spotAvg(set) ? "Medio leva " : "Tuo medio ",c:"#6ff0bd"}); for (const c of S.closes) if (!c.done) lines.push({at:c.price,t:"Reduce-only ",c:"#ffd166",dash:1}); for (const p of pos1) if (p.liq) lines.push({at:p.liq,t:p.side === 1 ? "Liquidazione " : "Liq. short ",c:"#ffa3a7"});
  lines.sort((a,b) => b.at-a.at); let low = -9; for (const l of lines) { l.y = y(l.at); if (l.y > H) continue; l.ty = low = Math.max(14,l.y-7,low+18); }
  for (const l of lines) if (l.ty) { const sky = l.ty < w; g += `<path d="M0 ${l.y}H${l.at === R.realized ? W : W-158}" stroke="${l.c}" stroke-width="${l.dash ? 2 : 3}" ${l.dash ? 'stroke-dasharray="3 6"' : ""}/><text ${sky ? 'class="sky"' : `style="fill:${l.c};stroke:#0a4f66;stroke-width:4px;paint-order:stroke;stroke-linejoin:round"`} x="14" y="${l.ty}">${l.t}${usd(l.at)}</text>`; }
  order.forEach(([e,at],i) => { const col = e.filled ? "#35d39b" : "#f7931a", tx = W-123, ty = pos[i];
    g += `<path d="M${W-150} ${at}L${W-138} ${ty}" stroke="${col}" stroke-width="3" fill="none"/><circle cx="${W-152}" cy="${at}" r="5" fill="${col}"/><g class="grab ${e.filled ? "done" : ""}" data-id="${e.id}"><rect class="hit" x="${W-146}" y="${ty-Math.min(gapY,44)/2}" width="144" height="${Math.min(gapY,44)}"/><rect x="${W-140}" y="${ty-tall/2}" width="132" height="${tall}" rx="${tall/2}"/><text x="${W-58}" y="${ty+Math.min(5,tall/4)}" text-anchor="middle" style="font-size:${Math.max(9,Math.min(14,tall*.62))}px">${usd(e.price)}</text></g>`;
    if (e.amount) g += `<g class="tick" data-tick="${e.id}"><circle cx="${tx}" cy="${ty}" r="${Math.max(tall/2,Math.min(22,gapY/2))}" fill="transparent"/><circle cx="${tx}" cy="${ty}" r="${r}" fill="${e.filled ? "#04412c" : "#fff"}" stroke="#2a1000" stroke-opacity="${e.filled ? 0 : .5}"/>${e.filled ? `<path transform="translate(${tx} ${ty}) scale(${r/9})" d="M-4 0l3 3.5 5.5-7" stroke="#fff" stroke-width="2.4" fill="none"/>` : ""}</g>`; });
  s.innerHTML = g;
  } finally { SVG = false; }
}
let range = [10000,150000];
function drawValue() { SVG = true; try {
  const s = $("val"), W = s.clientWidth, H = s.clientHeight; if (!W) return; const C = capital(), T = S.target; if (!dragging) range = [Math.min(10000,T*.8),Math.max(150000,T*1.15)];
  const [lo,hi] = range, n = 240, xs = Array.from({length:n+1},(_,i) => lo+(hi-lo)*i/n), vs = xs.map(p => Math.max(0,portfolio(p).value)), max = Math.max(C*1.3,...vs,1)*1.08, x = p => 4+(W-8)*(p-lo)/(hi-lo), y = v => H-28-(H-60)*v/max, f = portfolio(T).value;
  const d = vs.map((v,i) => (i ? "L" : "M")+x(xs[i]).toFixed(1)+" "+y(v).toFixed(1)).join(""), tx = x(T), ty = y(Math.max(0,f)), right = tx < W*.62;
  let g = `<path d="${d}L${x(hi)} ${H-28}L${x(lo)} ${H-28}Z" fill="#0f7d91" fill-opacity=".45"/><path d="M4 ${y(C)}H${W-4}" stroke="#fff" stroke-dasharray="3 6" stroke-width="2"/><text x="${W-6}" y="${y(C)+18}" text-anchor="end">Hai messo ${usd(C)}</text><path d="${d}" fill="none" stroke="#f7931a" stroke-width="4.5" stroke-linejoin="round"/>`;
  let unit = 10000; while ((hi-lo)/unit > (W < 560 ? 4 : 8)) unit *= unit/10**Math.floor(Math.log10(unit)) === 2 ? 2.5 : 2; for (let p = Math.ceil(lo/unit)*unit; p <= hi; p += unit) g += `<text x="${x(p)}" y="${H-6}" text-anchor="${x(p) < 34 ? "start" : x(p) > W-34 ? "end" : "middle"}">${usd(p)}</text>`;
  if (price > lo && price < hi) g += `<path d="M${x(price)} ${H-28}v-12" stroke="#fff" stroke-width="3"/>${Math.abs(tx-x(price)) > 50 ? `<text x="${x(price)+6}" y="${H-34}">oggi</text>` : ""}`;
  g += `<path d="M${tx} 8V${H-28}" stroke="#fff" stroke-width="2"/>${coin(tx,ty,18)}<text x="${tx+(right ? 28 : -28)}" y="${f < C ? Math.min(H-40,ty+30) : Math.max(26,ty-14)}" text-anchor="${right ? "start" : "end"}" style="font-size:20px;font-weight:750;fill:#fff">${usd(Math.max(0,f))}</text>`;
  s.innerHTML = g; s.setAttribute("aria-valuemin",lo); s.setAttribute("aria-valuemax",hi); s.setAttribute("aria-valuenow",Math.round(T)); s.setAttribute("aria-valuetext","Bitcoin a "+usd(T)+", portfolio "+usd(f));
  } finally { SVG = false; }
}

/* ---------- sezioni ---------- */
const HOURS = 6; // dopo sei ore i dati veloci sono segnalati come vecchi
const stale = g => g.fast && Date.now()-Date.parse(g.at) > HOURS*36e5;
function stamp(g) {
  if (g.at.length === 10) return "Dato " + del(day(g.at).replace(/ \d{4}$/,"")); const d = new Date(g.at), z = {timeZone:"Europe/Rome"}, date = x => x.toLocaleDateString("it-IT",{...z,day:"numeric",month:"long"});
  return "Dato delle " + d.toLocaleTimeString("it-IT",{...z,hour:"2-digit",minute:"2-digit"}) + (date(d) === date(new Date()) ? "" : " " + del(date(d))) + ", ora italiana" + (stale(g) ? ". Da aggiornare" : "");
}
const LEAN = {up:"Spinge al rialzo", down:"Spinge al ribasso", neutral:"Neutro"};
function renderFx() { // il cambio usato, sempre dichiarato
  $("eur").checked = S.eur; const n = $("fx-note"); n.hidden = !S.eur;
  n.textContent = !FX.rate ? "Cambio euro non disponibile in questo momento." : "Cambio usato: 1 € = " + it(FX.rate,4) + " $" + (FX.live ? ", dal vivo (Coinbase)." : ", " + FX.at + ".");
}
function renderBalance() { // il conto dei segnali di oggi, senza pesi nascosti
  const all = R.groups.flatMap(g => g.rows.map(r => r[3]).filter(Boolean)), n = k => all.filter(x => x === k).length, up = n("up"), down = n("down"), mid = n("neutral"), b = $("balance");
  b.hidden = !all.length; if (!all.length) return; const tilt = down > up ? "il ribasso" : up > down ? "il rialzo" : null;
  b.replaceChildren(el("h2",{textContent:tilt ? "In questo report i dati pendono verso " + tilt : "In questo report i dati sono in equilibrio"}),
    el("div",{className:"bal"},...[["up",up],["neutral",mid],["down",down]].map(([k,v]) => el("span",{className:"lean "+k,style:"flex:"+Math.max(v,.4),textContent:v+" "+(k === "up" ? "al rialzo" : k === "down" ? "al ribasso" : "neutri")}))),
    el("p",{textContent:"È il conto dei segnali qui sotto, ognuno vale uno. Alcuni guardano ai prossimi giorni, altri agli anni: per esempio il prezzo sotto la media del mercato conta soprattutto nel lungo periodo."}),
    el("p",{className:"disc",textContent:"Non è un consiglio finanziario né una previsione: sono dati oggettivi messi in fila. Il prezzo può andare in qualunque direzione."}),el("p",{},el("a",{href:"https://docs.google.com/forms/d/1zLb5lZsYXk9AWHCd1VU1kDZPLDFkEXeDhPR1Cf5trHk/viewform",target:"_blank",rel:"noopener",textContent:"Un dato non ti torna? Segnalalo"})));
}
function renderReport() {
  const open = S.opened === R.updated, at = new Date(R.updated); $("water").textContent = "Linea bianca: media pagata dal mercato, " + usd(R.realized); $("when").textContent = "Dati delle " + at.toLocaleTimeString("it-IT",{timeZone:"Europe/Rome",hour:"2-digit",minute:"2-digit"}) + " " + del(at.toLocaleDateString("it-IT",{timeZone:"Europe/Rome",day:"numeric",month:"long"})) + ", ora italiana";
  $("r-title").textContent = R.headline; $("r-sum").textContent = sumText(); $("r-when").textContent = $("when").textContent; $("start").textContent = open ? "Rivedi l’analisi" : "Avvia l’analisi"; if (open) { $("headline").textContent = R.headline; $("summary").textContent = sumText(); }
  $("groups").replaceChildren(...R.groups.map(g => el("div",{className:stale(g) ? "old" : ""},el("h3",{},g.name,g.name === "On-chain" ? info("onchain","on-chain") : g.name.startsWith("ETF") ? info("etf","un ETF") : "",el("small",{textContent:stamp(g)})),el("dl",{},...g.rows.map(([a,b,c,l]) => el("div",{},el("dt",{},a,termOf(a) ? info(termOf(a),a.toLowerCase()) : ""),el("dd",{className:"num",textContent:b}),l ? el("span",{className:"lean "+l,textContent:LEAN[l]}) : "",el("small",{textContent:c})))))));
  renderBalance();
  for (const k of ["pro","con","unknown"]) $(k).replaceChildren(...R[k].map(t => el("li",{textContent:t}))); $("sources").textContent = "Fonti: " + R.sources + (R.errors?.length ? " ⚠️ Non letto o sostituito in questo aggiornamento: " + R.errors.join("; ") + "." : "");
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
  $("deps").replaceChildren(...S.deposits.map((d,i) => { const b = el("button",{type:"button",className:"link",textContent:"Elimina"}); b.onclick = () => change(() => S.deposits.splice(i,1),"Versamento eliminato."); return el("div",{className:"dep"},el("span",{},el("span",{className:"num",textContent:exact(d.amount)})," "+il(day(d.date))),b); }));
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
  const type = el("select",{},new Option("Spot","spot"),new Option("Leva ↑","lev"),new Option("Short ↓","short")); type.value = e.type; const lev = el("select",{},...LEVERS.map(l => new Option(l+"×",l))); lev.value = e.lev;
  const amount = el("input",{inputMode:"decimal",autocomplete:"off",value:e.amount ? plain(e.amount) : "",placeholder:"200"}), at = el("input",{inputMode:"decimal",autocomplete:"off",value:plain(e.price)}), levLabel = el("label",{},el("span",{},"Leva",info("leva","la leva")),lev);
  box.append(head,el("div",{className:"fields"},el("label",{},el("span",{},"Tipo",info("tipo","spot, leva e short")),type),el("label",{},"Quanto metti, $",amount),el("label",{className:"at-l"},el("span",{className:"at-t"},"Compro a, $"),at),levLabel,el("div",{className:"liq"},el("span",{},el("span",{className:"liq-l"}),info("liquidazione","la liquidazione")),el("output",{className:"num"}))),el("small",{className:"alone"}),el("div",{className:"fill"}),el("details",{className:"sltp"}),el("p",{className:"drop"}),el("small",{className:"hist"}),el("p",{className:"extra"}),el("p",{className:"rest"}),el("div",{className:"alerts"}));
  head.lastChild.setAttribute("aria-label","Elimina l’ingresso a "+usd(e.price)); head.lastChild.onclick = () => change(() => S.entries = S.entries.filter(x => x.id !== e.id),"Ingresso eliminato.");
  const live = () => S.entries.find(x => x.id === e.id);
  const c = el("input",{type:"checkbox",checked:Boolean(e.filled)}), d = el("input",{type:"date",value:e.filled ?? "",max:today(),hidden:!e.filled}); d.setAttribute("aria-label","Data di esecuzione"); c.onchange = () => enter(e.id,c.checked); d.onchange = () => { if (d.value) change(() => live().filled = d.value); };
  box.querySelector(".fill").append(el("label",{},c,"Sono entrato"),d);
  type.onchange = () => change(() => { live().type = type.value; live().extra = 0; }); lev.onchange = () => change(() => { live().lev = Number(lev.value); live().extra = 0; });
  /* Un campo vuoto o sbagliato non cambia i calcoli: sotto si vede quale cifra resta in uso. L’importo si può azzerare, il prezzo no. */
  const typed = (input,set,get,zero) => { const keep = el("small",{className:"keep",hidden:true}); input.after(keep);
    const read = () => { const t = input.value.trim(), n = zero && (t === "" || parse(t) === 0) ? 0 : parse(t); return zero && n === 0 ? 0 : good(n) ? n : null; };
    input.oninput = () => { const n = read(), bad = n === null; input.setAttribute("aria-invalid",bad); keep.hidden = !bad; if (bad) { keep.textContent = "Nei calcoli resta " + (get(live()) ? exact(get(live())) : "0 $"); return; } set(live(),n); split(); save(); refresh(); };
    input.onblur = () => { const n = read(); input.value = n === null ? plain(get(live())) : n === 0 && zero ? "0" : plain(n); input.setAttribute("aria-invalid",false); keep.hidden = true; }; };
  typed(amount,(x,n) => { x.amount = round(n); x.auto = false; },x => x.amount,true); typed(at,(x,n) => { x.price = n; },x => x.price,false);
  const sl = el("input",{inputMode:"decimal",autocomplete:"off",value:plain(e.sl),placeholder:"nessuno"}), tp = el("input",{inputMode:"decimal",autocomplete:"off",value:plain(e.tp),placeholder:"nessuno"}), dt = box.querySelector(".sltp");
  const opt = (input,k) => { input.oninput = () => { const t = input.value.trim(), n = parse(t), bad = t !== "" && !good(n); input.setAttribute("aria-invalid",bad); if (bad) return; live()[k] = t === "" ? null : n; live().auto = false; save(); refresh(); }; input.onblur = () => { const n = parse(input.value); if (good(n)) input.value = plain(n); }; };
  opt(sl,"sl"); opt(tp,"tp"); dt.open = Boolean(e.sl || e.tp);
  dt.append(el("summary",{},"Stop loss",info("stop","lo stop loss")," e take profit",info("take","il take profit")," ",el("small",{textContent:"facoltativi ma consigliati"})),el("div",{className:"sltp-f"},el("label",{},"Stop loss, chiudi in perdita a $",sl),el("label",{},"Take profit, chiudi in guadagno a $",tp)),el("small",{className:"sltp-n"}));
  return box;
}
function refresh() { // aggiorna i risultati senza ridisegnare i campi in cui si sta scrivendo
  let rest = capital(); const short = round(used()-capital()); let told = false;
  for (const box of $("entries").children) {
    const e = S.entries.find(x => x.id === box.dataset.id), step = stepOf(e), L = step?.liq ?? 0, lvl = R.levels.find(l => l.price === e.price), [type,amount,at,lev] = box.querySelectorAll("select,input"); if (document.activeElement !== amount) amount.value = e.amount ? plain(e.amount) : ""; if (document.activeElement !== at) at.value = plain(e.price);
    box.classList.toggle("spot",e.type === "spot"); box.querySelector(".at-t").textContent = e.type === "short" ? "Vendo a, $" : "Compro a, $";
    { const s = sideOf(e), q = notional(e)/e.price, nt = box.querySelector(".sltp-n"); nt.textContent = !e.amount || !(e.sl || e.tp) ? "Ordini che chiudono da soli: limitano la perdita o fissano il guadagno." : [e.sl ? "Allo stop perdi circa " + exact(round(Math.min(paid(e),Math.abs(q*(e.sl-e.price))))) : "", e.tp ? "Al take profit guadagni circa " + exact(round(Math.abs(q*(e.tp-e.price)))) : ""].filter(Boolean).join(". ") + "."; } const gap = 100*(e.price/price-1); box.querySelector("h3").textContent = lvl ? lvl.why : Math.abs(gap) < .1 ? "Al prezzo di adesso" : pct(gap) + (gap < 0 ? " sotto" : " sopra") + " il prezzo di adesso";
    const tag = box.querySelector(".tag"), same = e.from && lvl && e.type === "spot"; tag.textContent = e.filled ? "Entrato" : same ? "Proposto dal report" : e.from ? "Modificato da te" : "Aggiunto da te"; tag.classList.toggle("mine",!same && !e.filled); tag.classList.toggle("in",Boolean(e.filled)); box.querySelector(".fill").hidden = !e.amount && !e.filled; box.querySelector(".liq-l").textContent = step?.n > 1 ? "Liquidazione unita" : "Liquidazione"; { const al = box.querySelector(".alone"), solo = e.type !== "spot" && e.amount ? liqOf(e.amount*e.lev/e.price, e.amount*e.lev, paid(e), sideOf(e)) : 0; al.hidden = !(step?.n > 1 && solo); if (!al.hidden) al.textContent = "Da solo sarebbe " + usd(solo) + ". Qui è unita agli altri ingressi " + (sideOf(e) === 1 ? "in leva" : "short") + " già entrati o più vicini al prezzo: sull’exchange diventano una sola posizione, con un prezzo medio."; }
    const sd = sideOf(e), to = e.price*(1-sd*.2), d20 = box.querySelector(".drop"), gone = L && sd*(L-to) >= 0; d20.hidden = !e.amount; d20.textContent = "Se dopo l’ingresso Bitcoin " + (sd === 1 ? "scende a " + usd(Math.round(to)) + " (−20%), " : "sale a " + usd(Math.round(to)) + " (+20%), ") + (gone ? "perdi tutti i " + exact(step.margin) + (step.n > 1 ? " della posizione." : ".") : "qui perdi " + exact(round(notional(e)*.2)) + ".");
    const out = box.querySelector("output"); out.className = "num" + (L ? " down" : ""); out.textContent = e.type === "spot" ? "Nessuna" : !e.amount ? "Scrivi l’importo" : L ? usd(L) + ", " + (sideOf(e) === 1 ? "−" : "+") + pct(100*sideOf(e)*(1-L/(e.filled ? step.basis/step.q : e.price))) : "Nessuna";
    const h = box.querySelector(".hist"); h.hidden = !lvl; const up = lvl?.after.filter(n => n > 0).length; h.textContent = (lvl ? (lvl.after.length === 1 ? "Livello raggiunto in un solo ribasso storico. Sei mesi dopo il rendimento era " + (lvl.after[0] > 0 ? "positivo" : "negativo") : "Livello raggiunto in " + lvl.after.length + " ribassi storici. Sei mesi dopo, il rendimento era positivo in " + up + " casi su " + lvl.after.length) + ": " + lvl.after.map(n => (n > 0 ? "+" : "−") + Math.abs(n) + "%").join(", ") + ". " + (lvl.low ? "Prima di risalire è sceso fino a un altro " + Math.abs(lvl.low) + "%." : "") : "");
    box.querySelector(".alerts").replaceChildren(...warnings(e).map(w => el("div",{className:"warn" + (w.hard ? " hard" : "")},w.t,w.acts ? el("div",{},...w.acts.map(a => { const b = el("button",{type:"button",className:"link",textContent:a.label}); b.onclick = () => change(a.do,"Fatto: " + a.label.toLowerCase() + "."); return b; })) : null, w.margin ? marginBox(w.margin) : null)));
    rest = round(rest-paid(e)); const line = box.querySelector(".rest"), over = capital() && rest < -.05; line.hidden = !capital(); line.replaceChildren("Margine residuo per gli altri ingressi",info("margine","il margine"),": ",el("strong",{className:"num",textContent:exact(Math.max(0,rest < .05 ? 0 : rest))}));
    if (!e.amount && rest < .05 && capital() && !over) line.replaceChildren("Il margine è esaurito: per usare questo ingresso aggiungi soldi al capitale o riduci gli altri.");
    if (over && !told) { told = true; line.hidden = true; box.querySelector(".alerts").prepend(el("div",{className:"warn hard"},"Attenzione: il margine è esaurito. Devi inserire nel tuo conto almeno altri " + exact(short) + ", oppure ridurre gli ingressi.",marginBox({t:"",label:"Aggiungi " + exact(short) + " al capitale",fund:short}))); }
    const ex = box.querySelector(".extra"); ex.hidden = !(e.type !== "spot" && e.extra); if (!ex.hidden) { const b = el("button",{type:"button",className:"link",textContent:"Togli"}); b.onclick = () => change(() => e.extra = 0,"Margine tolto: i soldi tornano nel capitale."); ex.replaceChildren("Margine aggiunto: ",el("strong",{className:"num",textContent:exact(e.extra)}),", preso dal tuo capitale. ",b); }
  }
  const C = capital(), U = used(), left = round(C-U); if (C) $("capital-note").replaceChildren(left >= 0 ? "Ancora liberi: " : "Ti mancano: ",el("strong",{className:"num",textContent:exact(Math.abs(left) < .05 ? 0 : Math.abs(left))}));
  const lev = S.entries.filter(e => e.type !== "spot" && e.amount), side = t => { const l = S.entries.filter(e => e.type === t && e.amount); return {n:l.length, expo:round(l.reduce((s,e) => s+notional(e),0)), risk:round(l.reduce((s,e) => s+paid(e),0))}; }, L = side("lev"), Sh = side("short"), list = [], n = S.entries.reduce((s,e) => s+warnings(e).length,0);
  if (U > C+.01 && U) list.push(C ? "Gli ingressi valgono " + exact(U) + ", ma hai " + exact(C) + ": ti mancano " + exact(round(U-C)) + "." : "Scrivi prima il tuo capitale qui sopra.");
  const share = x => C ? ", " + un(100*x/C) + " del capitale." : ".";
  if (L.n) list.push("Long con la leva: muovi " + exact(L.expo) + " al rialzo con " + exact(L.risk) + " di margine. Se Bitcoin scende e la posizione viene chiusa perdi " + exact(L.risk) + share(L.risk));
  if (Sh.n) list.push("Short con la leva: muovi " + exact(Sh.expo) + " al ribasso con " + exact(Sh.risk) + " di margine. Se Bitcoin sale e la posizione viene chiusa perdi " + exact(Sh.risk) + share(Sh.risk));
  if (C && (L.risk > C*.25 || Sh.risk > C*.25)) list.push("È un piano ad alto rischio: più di un quarto del capitale può sparire con un solo movimento " + (L.risk > C*.25 && Sh.risk > C*.25 ? "in un senso o nell’altro" : L.risk > C*.25 ? "in discesa" : "in salita") + ". Sei sicuro di volerlo tenere così?");
  $("total").replaceChildren(el("p",{className:"num",textContent:C ? "Impegnati " + exact(U) + " su " + exact(C) + (C-U > .05 ? ", restano " + exact(round(C-U)) : "") : "Nessun importo: prima scrivi il tuo capitale"}), list.length ? el("ul",{},...list.map(t => el("li",{textContent:t})))   : "", C && n === 0 && !lev.length && U <= C+.01 ? el("p",{className:"soft",textContent:"Nessun avviso. Il prezzo può comunque scendere sotto il tuo ultimo ingresso."}) : C ? "" : el("p",{className:"soft",textContent:!C ? "Gli importi si dividono da soli fra gli ingressi." : n ? "Guarda gli avvisi sui singoli ingressi." : "Nessun avviso. Il prezzo può comunque scendere sotto il tuo ultimo ingresso."}));
  renderSum(); renderCloses(); drawSea(); renderValue();
}
/* Margine minimo perché la liquidazione (la più prudente tra Hyperliquid e Bybit) arrivi al prezzo voluto o più lontano. Arrotondato per eccesso a 10 $. */
function marginFor(p, target) {
  const ok = m => { const l = liqOf(p.q, p.basis, p.margin+m, p.side); return !l || (p.side === 1 ? l <= target : l >= target); };
  let lo = 0, hi = p.basis; if (!ok(hi)) return Infinity; for (let i = 0; i < 60; i++) { const mid = (lo+hi)/2; ok(mid) ? hi = mid : lo = mid; }
  let m = Math.ceil(hi/10)*10; while (!ok(m)) m += 10; return m;
}
function lowerTo() { // quanto margine serve per portare la liquidazione al prezzo scritto
  const done = S.entries.filter(e => e.filled && e.amount), p = positions(done.length ? done : S.entries.filter(e => e.amount))[0], out = $("low-out"), n = parse($("low").value);
  $("lower").hidden = !p?.liq; if (!p?.liq) return; $("low-for").textContent = done.length ? "Calcolato sulla posizione degli ordini entrati." : "Calcolato su tutti gli ingressi in leva, come se fossero entrati.";
  if ($("low").value.trim() === "") { out.textContent = "Oggi è a " + usd(p.liq) + "."; return; } if (!good(n)) { out.textContent = "Scrivi un prezzo, per esempio " + plain(Math.round(p.liq*.9/100)*100); return; }
  if (n >= p.liq) { out.textContent = "Ci sei: la liquidazione è a " + usd(p.liq) + ", sotto " + usd(n) + "."; return; }
  const need = marginFor(p, n), free = round(capital()-used());
  out.replaceChildren("Aggiungi ",el("mark",{className:"num",textContent:exact(need)})," di margine. " + (need > free ? "Nel capitale ti mancano " + exact(round(need-Math.max(0,free))) + "." : "Ti resterebbero liberi " + exact(round(free-need)) + "."));
  const miss = round(need-Math.max(0,free)); out.append(marginBox(miss > .05 ? {t:"",label:"Aggiungi " + exact(miss) + " al capitale",fund:miss} : {t:"",x:need,room:Math.max(0,free),e:p.es.at(-1)}));
}
/* Costi: commissioni sempre; funding in tre scenari, perché nessuno può prevederlo. */
const HOURLY_BASE = .0000125; // componente fissa di Hyperliquid: 0,01% ogni 8 ore
function costBox(all) {
  if (!all.length) return ""; const fees = all.reduce((s,e) => s+feeOf(e),0), lev = all.filter(e => e.type !== "spot"), lb = lev.filter(e => e.type === "lev").reduce((s,e) => s+notional(e),0), sb = lev.filter(e => e.type === "short").reduce((s,e) => s+notional(e),0), net = lb-sb, h = 24*182;
  const rows = [el("div",{},el("dt",{textContent:"Commissioni, apertura e chiusura"}),el("dd",{className:"num",textContent:signed(-round(fees),exact)}))];
  if (lev.length) { const live = LIVE.fund ?? (R.funding?.now ?? null), sc = [["Se resta come adesso",live],R.funding?.avg != null ? ["Come la media dell’ultimo anno",R.funding.avg] : ["Al valore normale di Hyperliquid",HOURLY_BASE],["Come nel mese peggiore dell’ultimo anno",R.funding?.worst ?? null]];
    for (const [name,r] of sc) if (r != null) { const c = -net*r*h; rows.push(el("div",{},el("dt",{},name,el("small",{textContent:" " + it(100*r,5) + "% all’ora"})),el("dd",{className:"num",textContent:signed(round(c),exact)}))); } }
  return el("div",{className:"costs"},el("h3",{},"Costi stimati",info("commissioni","una commissione"),info("funding","il funding")),el("dl",{},...rows),el("small",{textContent:(lev.length ? "Funding per sei mesi con tutte le posizioni in leva aperte. Il segno è per te: − paghi, + ricevi. Quando il funding è positivo, chi è long paga chi è short. Nessuno può prevederlo: per questo ci sono più scenari. " : "") + "Commissioni base di Hyperliquid: ordine limite in apertura, a mercato in chiusura. Già tolte dal valore del portafoglio."}));
}
function renderSum() { // prezzo medio e liquidazione: ordini entrati, e piano completo
  const done = S.entries.filter(e => e.filled && e.amount), all = S.entries.filter(e => e.amount), col = l => { const ps = positions(l), sh = positions(l,-1); return {p:ps[0],more:ps.length > 1 ? ps[1] : null,spot:spotAvg(l),sh:sh[0]}; }, a = col(done), b = col(all), t = $("sum");
  t.hidden = !all.length; lowerTo(); if (t.hidden) return; const n = v => v ? usd(Math.round(v)) : "–", row = (name,x,y,cls="") => el("tr",{className:cls},el("th",{scope:"row"},name,/^(Medio|Prezzo medio)/.test(name) ? info("medio","il prezzo medio") : /^Liquidazione/.test(name) ? info("liquidazione","la liquidazione") : name === "Valore con leva" ? info("leva","la leva") : ""),el("td",{className:"num",textContent:x}),el("td",{className:"num",textContent:y})), rows = [], CL = S.closes.length ? closed() : {realized:0,released:0}, C = capital()+CL.realized, inside = l => round(l.reduce((s,e) => s+paid(e),0)-(l.some(e => e.filled) ? CL.released : 0)), moves = l => round(l.reduce((s,e) => s+notional(e),0)), left = l => { const r = round(C-inside(l)); return !C ? "–" : r < -.05 ? signed(r,exact) : exact(r < .05 ? 0 : r); };
  if (S.closes.some(c => c.done)) rows.push(row("Già incassato",signed(round(CL.realized),exact),"",CL.realized < 0 ? "bad" : "good")); rows.push(row("Soldi dentro",exact(inside(done)),exact(inside(all)),"key"),row("Capitale residuo",left(done),left(all),"key")); if (b.p || b.sh) rows.push(row("Valore con leva",exact(moves(done)),exact(moves(all))));
  if (b.p) rows.push(row(b.spot ? "Medio, leva" : "Prezzo medio",n(a.p?.avg),n(b.p.avg)),row("Liquidazione",a.p && !a.p.liq ? "Nessuna" : n(a.p?.liq),b.p.liq ? n(b.p.liq) : "Nessuna","bad"));
  if (b.spot) rows.push(row(b.p ? "Medio, spot" : "Prezzo medio",n(a.spot),n(b.spot)));
  if (b.sh) rows.push(row("Medio, short",n(a.sh?.avg),n(b.sh.avg)),row("Liquidazione short",a.sh && !a.sh.liq ? "Nessuna" : n(a.sh?.liq),b.sh.liq ? n(b.sh.liq) : "Nessuna","bad"));   if (done.length) { const g = round(portfolio(price,"filled").value-C); const sg = v => signed(round(v),exact), cls = g < 0 ? "bad" : g > 0 ? "good" : "", pc = inside(done) ? " (" + (g >= 0 ? "+" : "−") + pct(100*g/inside(done)) + ")" : "";
    rows.push(row("Se chiudi tutto adesso",sg(g) + pc,"–",cls),row("Se chiudi metà",sg(g/2),"–",cls)); }
  const notes = []; if (b.more) notes.push("Scendendo, la posizione in leva verrebbe chiusa a " + usd(b.p.liq) + ". L’ordine a " + usd(b.more.es[0].price) + " ne aprirebbe una nuova."); else if (b.p?.es.length > 1) notes.push("Gli ingressi in leva si uniscono in una sola posizione.");
  if (b.p && new Set(all.filter(e => e.type === "lev").map(e => e.lev)).size > 1) notes.push("Hai scelto leve diverse: su molti exchange la posizione ne ha una sola. Meglio usare la stessa.");
  const costs = costBox(all); t.replaceChildren(el("table",{},el("thead",{},el("tr",{},el("td",{}),el("th",{scope:"col",textContent:"Entrati"}),el("th",{scope:"col",textContent:"Se entrano tutti"}))),el("tbody",{},...rows)),...notes.map(x => el("small",{textContent:x})),costs);
}
function renderValue() {
  const C = capital(), T = S.target, r = portfolio(T), v = Math.max(0,r.value), diff = v-C; document.querySelectorAll("[data-scope]").forEach(b => { b.setAttribute("aria-pressed",b.dataset.scope === S.scope); const n = S.entries.filter(e => e.amount && (b.dataset.scope === "all" || e.filled)).length; b.textContent = (b.dataset.scope === "all" ? "Se entrano tutti" : "Solo quelli entrati") + " (" + n + ")"; }); if (document.activeElement !== $("target")) $("target").value = plain(T);
  const V = $("verdict"); $("val").style.display = C ? "" : "none";
  if (!C) { V.textContent = "Scrivi il tuo capitale per vedere il grafico."; $("detail").textContent = ""; return; }
  V.replaceChildren(el("span",{className:diff > .005 ? "up" : diff < -.005 ? "down" : "",textContent:Math.abs(diff) < .01 ? "In pari" : signed(diff)}), el("small",{textContent:(Math.abs(diff) < .01 ? "" : (diff > 0 ? "Guadagni " + un(100*diff/C) : "Perdi " + un(100*diff/C)) + ". ") + "Il tuo portafoglio varrebbe " + usd(v) + "."}));
  const lost = r.dead.length ? "La posizione in leva verrebbe chiusa prima, a " + r.dead.map(usd).join(" e poi a ") + "." : "";
  $("detail").textContent = S.scope === "filled" ? (r.n ? "Conta " + (r.n === 1 ? "l’ordine entrato" : "i " + r.n + " ordini entrati") + " e i soldi ancora fermi. " + lost : "Nessun ingresso spuntato: anche se Bitcoin sale, il guadagno è zero.") : (r.ceil && r.floor < Infinity ? "Immagina che Bitcoin salga fino a " + usd(r.ceil) + " e scenda fino a " + usd(r.floor) + ", così entrano tutti gli ordini, e poi arrivi a " + usd(T) + ". " : r.ceil ? "Immagina che Bitcoin salga fino a " + usd(r.ceil) + ", faccia entrare tutti gli short e poi arrivi a " + usd(T) + ". " : "Immagina che Bitcoin scenda fino a " + usd(r.floor) + ", faccia entrare tutti gli ordini e poi arrivi a " + usd(T) + ". ") + lost;
  if (S.scope === "all" && T > r.floor && !r.n) $("detail").textContent = ""; drawValue();
}
/* ---------- chiusure: posizione chiusa tutta o in parte, oppure ordine reduce-only in attesa ---------- */
const CL_NAME = {lev:"Long", short:"Short", spot:"Spot"};
function renderCloses() {
  const box = $("closes"), have = ["lev","short","spot"].filter(w => S.entries.some(e => e.filled && e.amount > 0 && (w === "lev" ? e.type === "lev" : e.type === w)));
  box.hidden = !have.length && !S.closes.length; if (box.hidden) return;
  const sel = $("cl-what"), keep = sel.value; sel.replaceChildren(...have.map(w => el("option",{value:w,textContent:CL_NAME[w]}))); if (have.includes(keep)) sel.value = keep;
  const reduce = box.querySelector('input[name="cl-how"]:checked')?.value === "reduce"; $("cl-pct-l").hidden = $("cl-part").value !== "p"; $("cl-date-l").hidden = reduce;
  $("cl-price-t").textContent = reduce ? "Prezzo dell’ordine, $" : "Chiusa a, $"; if (!$("cl-date").value) $("cl-date").value = today(); $("cl-add").disabled = !have.length;
  if (!have.length) $("cl-msg").textContent = "Segna come entrato almeno un ordine (cerchio verde nel grafico) per poter registrare una chiusura.";
  const C = closed(), part = c => c.part === 1 ? "tutta" : pct(c.part*100);
  $("cl-list").replaceChildren(...S.closes.map(c => { const li = el("li",{className:c.done ? "" : "wait"});
    li.append(el("span",{textContent:`${CL_NAME[c.what]}: ${part(c)} ${c.done ? "chiusa a " + usd(c.price) + " " + il(day(c.date)) : "· ordine reduce-only a " + usd(c.price) + ", in attesa"}`}));
    if (!c.done) { const ok = el("button",{type:"button",textContent:"È scattato"}); ok.onclick = () => { c.done = true; c.date = today(); save(); refresh(); }; li.append(ok); }
    const x = el("button",{type:"button",textContent:"Elimina"}); x.setAttribute("aria-label","Elimina questa chiusura"); x.onclick = () => { S.closes = S.closes.filter(o => o !== c); save(); refresh(); }; li.append(x); return li; }));
  const sum = [C.l, C.sh].filter(p => p?.closed).map(p => `${p.side === 1 ? "Long" : "Short"}: resta ${p.q ? usd(Math.round(p.q*p.avg)) + " mossi, liquidazione " + (p.liq ? usd(Math.round(p.liq)) : "nessuna") : "niente, posizione chiusa"}`);
  if (S.closes.some(c => c.done && c.what === "spot")) sum.push(C.sp.k > 1e-9 ? `Spot: resta il ${pct(C.sp.k*100)} dei Bitcoin` : "Spot: tutto venduto");
  if (sum.length) $("cl-list").append(el("li",{},el("span",{textContent:sum.join(" · ")})));
}
function addClose() {
  const what = $("cl-what").value, how = document.querySelector('input[name="cl-how"]:checked').value, P = parse($("cl-price").value), f = $("cl-part").value === "1" ? 1 : parse($("cl-pct").value)/100, msg = $("cl-msg");
  if (!what) return; if (!good(P)) { msg.textContent = "Scrivi il prezzo, per esempio 98.500."; $("cl-price").focus(); return; }
  if (!(f > 0 && f <= 1)) { msg.textContent = "Scrivi una percentuale fra 1 e 100."; $("cl-pct").focus(); return; }
  const side = what === "short" ? -1 : 1, p = what === "spot" ? null : positions(S.entries,side)[0], ref = p?.avg || price;
  if (how === "market" && p?.liq && side*(P-p.liq) <= 0) { msg.textContent = `A ${usd(P)} questa posizione sarebbe già stata liquidata (liquidazione ${usd(Math.round(p.liq))}). Controlla il prezzo: se è stata liquidata non serve registrare una chiusura.`; return; }
  if (how === "reduce" && what !== "spot" && side*(P-price) < 0) msg.textContent = `Attenzione: questo ordine è dal lato della perdita rispetto al prezzo attuale (${usd(Math.round(price))}). Di solito un reduce-only si mette come obiettivo di guadagno.`; else msg.textContent = "";
  S.closes.push({id:uid(), what, part:Math.round(f*1e4)/1e4, how, price:P, date:how === "reduce" ? today() : $("cl-date").value || today(), done:how === "market"});
  $("cl-price").value = ""; $("cl-pct").value = ""; save(); refresh(); if (!msg.textContent) msg.textContent = how === "market" ? "Chiusura registrata: i conti sopra sono aggiornati." : "Ordine registrato: nel grafico «Se Bitcoin arriva a» conta quando il prezzo ci arriva.";
}
function render() { renderBack(); renderDca(); renderAlarm(); renderReport(); renderCapital(); $("entries").replaceChildren(...S.entries.map(entryRow)); refresh(); drawDive(); }

/* ---------- azioni ---------- */
/* L'analisi è una pagina a sé: si apre con il pulsante, si chiude con "Torna" o con il tasto indietro del browser. */
let homeY = 0, first = false, pushed = false;
function view(report) {
  if (report === !$("report").hidden) return; if (report) homeY = scrollY; $("report").hidden = !report; document.body.classList.toggle("reading",report);
  if (report) { scrollTo({top:0,behavior:"instant"}); $("r-title").focus({preventScroll:true}); return; }
  drawDive(); refresh(); if (first) { first = false; $("capitale").scrollIntoView({behavior:"instant"}); } else scrollTo({top:homeY,behavior:"instant"}); $("start").focus({preventScroll:true});
}
function openReport() { renderChart(); try { history.pushState({report:true},"","#analisi"); pushed = true; } catch {} view(true); }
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
/* Sul telefono il dito che parte da un'etichetta sposta l'ingresso e non fa scorrere la pagina; altrove la pagina scorre normalmente. */
$("sea").addEventListener("touchstart", ev => { const g = ev.target.closest?.(".grab"); if (g && !S.entries.find(e => e.id === g.dataset.id)?.filled) ev.preventDefault(); }, {passive:false});
$("sea").addEventListener("touchmove", ev => { if (dragging && dragging !== "val") ev.preventDefault(); }, {passive:false});
$("sea").addEventListener("pointerdown", ev => { const g = ev.target.closest(".grab"); if (!g || S.entries.find(e => e.id === g.dataset.id).filled) return; ev.preventDefault(); dragging = g.dataset.id; $("sea").setPointerCapture(ev.pointerId); });
$("sea").addEventListener("pointermove", ev => { if (!dragging) return; const b = $("sea").getBoundingClientRect(), [lo,hi] = seaScale, p = hi-(hi-lo)*Math.max(0,Math.min(1,(ev.clientY-b.top)/b.height)); S.entries.find(e => e.id === dragging).price = Math.max(50,Math.round(p/50)*50); refresh(); });
const v = $("val"), pick = ev => { const b = v.getBoundingClientRect(), [lo,hi] = range; S.target = Math.round((lo+(hi-lo)*Math.max(0,Math.min(1,(ev.clientX-b.left)/b.width)))/500)*500 || 500; renderValue(); };
v.addEventListener("pointerdown", ev => { dragging = "val"; v.setPointerCapture(ev.pointerId); pick(ev); }); v.addEventListener("pointermove", ev => { if (dragging === "val") pick(ev); });
for (const s of [$("sea"),v]) for (const n of ["pointerup","pointercancel"]) s.addEventListener(n, () => { if (!dragging) return; dragging = null; save(); refresh(); });
v.addEventListener("keydown", ev => { const k = {ArrowRight:1,ArrowUp:1,ArrowLeft:-1,ArrowDown:-1}[ev.key]; if (!k) return; ev.preventDefault(); S.target = Math.max(1000,S.target+k*1000); save(); renderValue(); });

/* ---------- parole nuove: una "i" accanto spiega in italiano semplice ---------- */
const GLOSS = {
  tipo:"Spot: compri Bitcoin veri con i tuoi soldi. Leva ↑: scommetti al rialzo con soldi prestati dall’exchange. Short ↓: scommetti al ribasso. Con leva e short c’è un prezzo di liquidazione.",
  spot:"Compri Bitcoin veri con i tuoi soldi. Se il prezzo scende perdi in proporzione, ma nessuno ti chiude la posizione.",
  leva:"Con la leva l’exchange ti presta soldi: con 100 $ e leva 10 muovi 1.000 $. Guadagni e perdite sono 10 volte più grandi.",
  long:"Scommessa al rialzo: guadagni se il prezzo sale.",
  short:"Scommessa al ribasso: guadagni se il prezzo scende. Perdi se sale.",
  liquidazione:"Il prezzo a cui l’exchange chiude da solo la tua posizione in leva perché i soldi che hai messo non bastano più a coprire la perdita. Perdi il margine di quella posizione.",
  margine:"I soldi tuoi che metti in una posizione con la leva. In margine isolato puoi perdere al massimo questi.",
  isolato:"Margine isolato: ogni posizione usa solo i soldi che ci hai messo. Se viene liquidata, il resto del conto non si tocca.",
  medio:"Il prezzo medio a cui sei entrato, pesato sugli importi. Più ingressi sulla stessa direzione diventano una sola posizione con questo prezzo.",
  stop:"Stop loss: un ordine che chiude la posizione se il prezzo va contro di te fino a quel livello. Limita la perdita.",
  take:"Take profit: un ordine che chiude la posizione quando il prezzo arriva al tuo obiettivo. Incassa il guadagno.",
  reduce:"Reduce-only (solo riduzione): un ordine che può solo ridurre o chiudere una posizione che hai già. Non può mai aprirne una nuova o ingrandirla, anche se lo sbagli.",
  limite:"Ordine limite: compri o vendi solo al prezzo che scegli tu, o meglio. Se il prezzo non ci arriva, l’ordine resta in attesa.",
  mercato:"Ordine a mercato: compri o vendi subito al prezzo di quel momento.",
  funding:"Quanto si pagano a vicenda, ogni ora, chi scommette al rialzo e chi al ribasso con la leva. Positivo: paga chi è long. Molto alto vuol dire euforia.",
  commissioni:"Il costo che l’exchange trattiene a ogni acquisto e vendita.",
  premium:"Coinbase premium: differenza fra il prezzo su Coinbase, molto usato in America da fondi e grandi investitori, e su Binance. Positivo: gli americani comprano di più.",
  volatilita:"Volatilità attesa: di quanto il mercato si aspetta che Bitcoin si muova. Più è alta, più movimenti grandi ci si aspetta, in un senso o nell’altro.",
  taker:"Chi compra o vende subito, a mercato, sta spingendo il prezzo: accetta di pagare di più pur di entrare (o di incassare di meno pur di uscire). Se prevalgono gli acquisti a mercato, la spinta di breve è al rialzo.",
  ls:"Ogni contratto ha sempre un long e uno short dall’altra parte, quindi le quantità totali sono uguali. Quello che cambia è quante persone stanno da una parte: se quasi tutti sono long, sotto il prezzo ci sono tante liquidazioni pronte a scattare, e viceversa. Spesso il mercato va contro la folla.",
  oi:"Posizioni aperte (open interest): il totale delle scommesse con la leva ancora aperte. Molte posizioni vuol dire più rischio di chiusure forzate a catena.",
  realized:"Prezzo medio pagato dal mercato (realized price): la media dei prezzi a cui tutti i Bitcoin si sono mossi l’ultima volta. È come il prezzo medio di carico di tutto il mercato.",
  mvrv:"Prezzo diviso la media pagata dal mercato (MVRV). Sotto 1 il mercato nel suo insieme è in perdita.",
  exchange:"Gli exchange sono i siti dove si comprano e vendono criptovalute, come Binance, Coinbase o Hyperliquid.",
  etf:"Fondi quotati in Borsa che comprano Bitcoin per i loro clienti. Se comprano, aumenta la domanda.",
  paura:"Indice da 0 a 100 che misura l’umore del mercato: vicino a 0 paura, vicino a 100 avidità.",
  stablecoin:"Criptovalute che valgono sempre 1 dollaro, come USDT o USDC. Sono soldi pronti per comprare.",
  dca:"DCA o PAC: compri la stessa cifra a intervalli regolari, qualunque sia il prezzo. Così il prezzo medio si spalma nel tempo.",
  onchain:"Dati presi direttamente dalla blockchain di Bitcoin: chi tiene le monete, a che prezzo le ha mosse, quante vanno sugli exchange."
};
const info = (k, what) => { const b = el("button",{type:"button",className:"info",textContent:"i"}); b.dataset.k = k; b.setAttribute("aria-label","Cos’è " + (what ?? k) + "?"); b.setAttribute("aria-expanded","false"); return b; };
let TIP = null; const tipOff = () => { if (TIP) { TIP.b.setAttribute("aria-expanded","false"); TIP.t.remove(); TIP = null; } };
document.addEventListener("click", ev => { const b = ev.target.closest?.(".info"); if (TIP && ev.target.closest?.(".tip")) return; const same = TIP?.b === b; tipOff(); if (!b || same) return;
  ev.preventDefault(); ev.stopPropagation(); const t = el("div",{className:"tip",role:"tooltip",textContent:GLOSS[b.dataset.k]}); t.id = "tip"; document.body.append(t); b.setAttribute("aria-expanded","true"); b.setAttribute("aria-describedby","tip");
  const r = b.getBoundingClientRect(), w = Math.min(320, innerWidth-24); t.style.width = w + "px"; const left = Math.max(12, Math.min(innerWidth-w-12, r.left+r.width/2-w/2)), h = t.offsetHeight, below = r.bottom+8+h < innerHeight || r.top < h+16;
  t.style.left = left + scrollX + "px"; t.style.top = (below ? r.bottom+8 : r.top-h-8) + scrollY + "px"; t.style.setProperty("--ax", (r.left+r.width/2-left) + "px"); t.classList.add(below ? "dn" : "up"); TIP = {b,t}; }, true);
document.addEventListener("keydown", ev => { if (ev.key === "Escape") tipOff(); }); addEventListener("resize", tipOff);
const TERMS = [[/^Prezzo medio del mercato|media pagata dal mercato/i,"realized"],[/diviso media/i,"mvrv"],[/^Funding/i,"funding"],[/premium/i,"premium"],[/Volatilit/i,"volatilita"],[/Posizioni aperte/i,"oi"],[/long e chi è short/i,"ls"],[/compra a mercato/i,"taker"],[/^Liquidazioni/i,"liquidazione"],[/sugli exchange/i,"exchange"],[/paura e avidit/i,"paura"],[/Stablecoin/i,"stablecoin"],[/^Ultime 3 sedute|sedute prima/i,"etf"]];
const termOf = name => TERMS.find(([r]) => r.test(name))?.[1];
/* ---------- storico: prova sul passato e acquisto periodico ---------- */
let HIST = null;
async function loadHistory() { if (!HIST) { const r = await fetch("history.json",{cache:"no-store"}); if (!r.ok) throw 0; HIST = (await r.json()).p; } return HIST; }
const gapIn = (a,b) => { for (let i = 1; i < HIST.length; i++) { const d = (Date.parse(HIST[i][0])-Date.parse(HIST[i-1][0]))/864e5; if (d > 3 && HIST[i][0] > a && HIST[i-1][0] < b) return [HIST[i-1][0],HIST[i][0]]; } return null; };
function line(svg, pts, base) { // linea semplice del valore nel tempo
  const W = svg.clientWidth || 600, H = svg.clientHeight || 160, vs = pts.map(p => p[1]), lo = Math.min(...vs,base), hi = Math.max(...vs,base), x = i => 4+(W-8)*i/Math.max(1,pts.length-1), y = v => H-18-(H-30)*(v-lo)/Math.max(1,hi-lo);
  svg.innerHTML = `<path d="M4 ${y(base)}H${W-4}" stroke="currentColor" stroke-opacity=".35" stroke-dasharray="3 5"/><path d="${pts.map((p,i) => (i ? "L" : "M")+x(i).toFixed(1)+" "+y(p[1]).toFixed(1)).join("")}" fill="none" stroke="#f7931a" stroke-width="3"/><text x="4" y="${H-2}">${svgText(day(pts[0][0]))}</text><text x="${W-4}" y="${H-2}" text-anchor="end">${svgText(day(pts.at(-1)[0]))}</text>`;
}
/* Prova sul passato. Fra una chiusura giornaliera e la successiva si assume che il prezzo vada in linea retta:
   ordini, stop, take profit e liquidazioni scattano nell’ordine in cui il prezzo li incontra, uno alla volta. */
function backtest(start, months) {
  const C = capital(), list = S.entries.filter(e => e.amount > 0), from = HIST.findIndex(p => p[0] >= start); if (from < 0 || !list.length) return null;
  const end = new Date(Date.parse(HIST[from][0])+months*30.44*864e5).toISOString().slice(0,10), days = HIST.slice(from).filter(p => p[0] <= end), p0 = days[0][1], k = p0/price;
  const st = list.map(e => ({e, s:sideOf(e), at:e.price*k, sl:e.sl ? e.sl*k : null, tp:e.tp ? e.tp*k : null, in:null, out:null, pnl:0}));
  const pos = {1:null,"-1":null}, events = [], curve = []; let fees = 0, realized = 0;
  const posOf = s => pos[s] ??= {q:0,basis:0,margin:0,liq:0,open:[]}, relq = (p,s) => { p.liq = p.q ? liqOf(p.q,p.basis,p.margin,s) : 0; };
  const fill = (x, d, at) => { x.in = d; x.fill = at; fees += feeOf(x.e); events.push(day(d) + ": entra l’ordine a " + usd(Math.round(at)));
    if (x.e.type !== "spot") { const p = posOf(x.s), q = x.e.amount*x.e.lev/at; x.q = q; p.q += q; p.basis += q*at; p.margin += paid(x.e); p.open.push(x); relq(p,x.s); } };
  const close = (x, d, at, why) => { const p = x.e.type === "spot" ? null : pos[x.s]; x.out = d;
    if (!p) x.pnl = x.e.amount*(at/x.fill-1); else { x.pnl = Math.max(-paid(x.e), x.s*x.q*(at-x.fill)); p.q -= x.q; p.basis -= x.q*x.fill; p.margin -= paid(x.e); p.open = p.open.filter(o => o !== x); relq(p,x.s); }
    realized += x.pnl; events.push(day(d) + ": " + why + " a " + usd(Math.round(at))); };
  const liquidate = (s, d) => { const p = pos[s]; for (const x of p.open) { x.out = d; x.pnl = -paid(x.e); realized += x.pnl; } events.push(day(d) + ": " + (s === 1 ? "posizione in leva" : "posizione short") + " liquidata a " + usd(Math.round(p.liq))); pos[s] = null; };
  for (const x of st) if (x.s === 1 ? x.at >= p0 : x.at <= p0) fill(x, days[0][0], p0); // ordini già oltre il prezzo di partenza: entrano subito
  let cur = p0;
  for (const [d,c] of days) {
    for (let guard = 0; guard < 200 && c !== cur; guard++) { // prossimo evento nella direzione del movimento
      const down = c < cur, hit = v => v != null && (down ? v < cur && v >= c : v > cur && v <= c), ev = [];
      for (const x of st) { if (!x.in && (x.s === 1) === down && hit(x.at)) ev.push([x.at, () => fill(x,d,x.at)]);
        if (x.in && !x.out) { const slHit = x.s === 1 ? down : !down; if (x.sl && slHit && hit(x.sl)) ev.push([x.sl, () => close(x,d,x.sl,"stop loss")]); if (x.tp && !slHit && hit(x.tp)) ev.push([x.tp, () => close(x,d,x.tp,"take profit")]); } }
      for (const s of [1,-1]) { const p = pos[s]; if (p && p.open.length && p.liq && (s === 1) === down && hit(p.liq)) ev.push([p.liq, () => liquidate(s,d)]); }
      if (!ev.length) { cur = c; break; } ev.sort((a,b) => down ? b[0]-a[0] : a[0]-b[0]); cur = ev[0][0]; ev[0][1]();
    }
    let v = C+realized-fees; for (const x of st) if (x.in && !x.out && x.e.type === "spot") v += x.e.amount*(c/x.fill-1);
    for (const s of [1,-1]) { const p = pos[s]; if (p && p.open.length) v += Math.max(-p.margin, s*(p.q*c-p.basis)); }
    curve.push([d,v]);
  }
  const vals = curve.map(p => p[1]); return {p0, k, end:days.at(-1), curve, events, filled:st.filter(x => x.in).length, n:st.length, final:vals.at(-1), min:Math.min(...vals), C, fees};
}
async function renderBack() {
  const box = $("back"), on = Boolean(S.back); $("back-on").checked = on; box.hidden = !on; if (!on) return;
  const out = $("back-out"); try { await loadHistory(); } catch { out.textContent = "Lo storico dei prezzi non si è caricato. Riprova più tardi."; return; }
  $("back-from").min = HIST[0][0]; $("back-from").max = HIST.at(-60)[0]; if (document.activeElement !== $("back-from")) $("back-from").value = S.back.from; $("back-months").value = String(S.back.months);
  if (!capital() || !S.entries.some(e => e.amount > 0)) { out.replaceChildren("Prima scrivi il capitale e almeno un ingresso con un importo."); $("back-line").innerHTML = ""; return; }
  const r = backtest(S.back.from, S.back.months); if (!r) { out.textContent = "Nessun dato per questa data."; return; }
  const g = r.final-r.C, gap = gapIn(S.back.from, r.end[0]);
  out.replaceChildren(el("p",{className:"big num"},el("span",{className:g > .005 ? "up" : g < -.005 ? "down" : "",textContent:signed(round(g))}),el("small",{textContent:"Dopo " + S.back.months + " mesi il portafoglio varrebbe " + usd(round(r.final)) + ". Nel momento peggiore " + usd(round(r.min)) + "."})),
    el("p",{textContent:Il(day(HIST.find(p => p[0] >= S.back.from)[0])) + " Bitcoin valeva " + usd(Math.round(r.p0)) + ". I tuoi ingressi sono stati messi alle stesse distanze di oggi: ogni prezzo moltiplicato per " + it(r.k,3) + ". " + (r.filled === 1 ? "Entrato 1 ordine" : "Entrati " + r.filled + " ordini") + " su " + r.n + "."}),
    r.events.length ? el("ul",{className:"ev"},...r.events.slice(0,12).map(t => el("li",{textContent:t}))) : el("p",{className:"soft",textContent:"In questo periodo nessun ordine è entrato."}),
    el("small",{textContent:"Calcolato sui prezzi di chiusura giornalieri, supponendo che fra una chiusura e l’altra il prezzo vada in linea retta: ordini, stop e liquidazioni scattano nell’ordine in cui il prezzo li incontra. Durante il giorno il prezzo scende e sale di più, quindi nella realtà liquidazioni e stop possono scattare prima. Commissioni incluse, funding escluso." + (gap ? " Mancano i dati dal " + day(gap[0]) + " al " + day(gap[1]) + "." : "")}));
  line($("back-line"), r.curve, r.C);
}
function dca(amount, every, from) {
  const pts = HIST.filter(p => p[0] >= from); if (!pts.length) return null; let k = 0, next = from, spent = 0, coins = 0, buys = 0; const curve = [], dates = [], [y0,m0,d0] = from.split("-").map(Number);
  const nth = i => { if (every === "w") { const t = new Date(Date.UTC(y0,m0-1,d0+7*i)); return t.toISOString().slice(0,10); } const t = new Date(Date.UTC(y0,m0-1+i,1)), last = new Date(Date.UTC(t.getUTCFullYear(),t.getUTCMonth()+1,0)).getUTCDate(); t.setUTCDate(Math.min(d0,last)); return t.toISOString().slice(0,10); }; // nei mesi più corti, l’ultimo giorno del mese
  for (const [d,c] of pts) { if (d >= next) { spent += amount; coins += amount*(1-FEES.spot[0])/c; buys++; dates.push(d); next = nth(++k); } curve.push([d, coins*c-spent]); }
  return {spent, coins, buys, avg:spent/coins, now:coins*price, lump:spent*(1-FEES.spot[0])/pts[0][1]*price, first:pts[0], curve, dates};
}
async function renderDca() {
  const box = $("dca"), on = Boolean(S.dca); $("dca-on").checked = on; box.hidden = !on; if (!on) return;
  const out = $("dca-out"); try { await loadHistory(); } catch { out.textContent = "Lo storico dei prezzi non si è caricato. Riprova più tardi."; return; }
  for (const [k,id] of [["amount","dca-amount"],["from","dca-from"]]) if (document.activeElement !== $(id)) $(id).value = k === "amount" ? plain(S.dca.amount) : S.dca.from; $("dca-every").value = S.dca.every; $("dca-from").min = HIST[0][0];
  const r = dca(S.dca.amount, S.dca.every, S.dca.from); if (!r) { out.textContent = "Nessun dato per questa data."; return; } const g = r.now-r.spent;
  out.replaceChildren(el("p",{className:"big num"},el("span",{className:g >= 0 ? "up" : "down",textContent:signed(Math.round(g))}),el("small",{textContent:"Con " + r.buys + " acquisti da " + usd(S.dca.amount) + " avresti speso " + usd(Math.round(r.spent)) + " e oggi avresti " + it(r.coins,4) + " BTC, che valgono " + usd(Math.round(r.now)) + "."})),
    el("p",{textContent:"Prezzo medio pagato: " + usd(Math.round(r.avg)) + ". Se invece avessi messo tutto il primo giorno, " + il(day(r.first[0])) + " a " + usd(Math.round(r.first[1])) + ", oggi avresti " + usd(Math.round(r.lump)) + "."}),
    el("small",{textContent:"Prezzi di chiusura giornalieri, commissione d’acquisto inclusa. Il passato non dice come andrà: serve a capire come si comporta un acquisto regolare nei rialzi e nei ribassi." + (gapIn(S.dca.from,"9999") ? " Mancano alcuni giorni di dati nel 2026: in quei giorni nessun acquisto." : "")}));
  line($("dca-line"), r.curve, 0);
}
/* ---------- dati dal vivo: li chiede il browser di chi guarda, direttamente ai siti pubblici ---------- */
const busy = () => { const a = document.activeElement; return dragging || (a && (a.closest(".alerts") || a.closest("#low-out") || a.closest("#lower"))); };
const ask = (url, body) => fetch(url,{cache:"no-store",signal:AbortSignal.timeout(8000),...(body ? {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)} : {})}).then(r => { if (!r.ok) throw 0; return r.json(); });
let LIVE = {};
/* Il riassunto del report usa il prezzo dal vivo, quando c’è. */
function sumText() { if (!LIVE.price) return R.summary; const g = Math.round(100*Math.abs(1-LIVE.price/R.realized)), a = /^(8|11)$/.test(String(g)) ? "l’" + g : "il " + g;
  return R.summary.replace(/Oggi vale [\d.]+\u00a0\$, (l’|il )\d+% in (meno|più)\./, "Adesso vale " + usd(Math.round(LIVE.price)) + ", " + a + "% in " + (LIVE.price < R.realized ? "meno" : "più") + "."); }
let drawnAt = 0;
const SOURCES = [["Coinbase","https://api.exchange.coinbase.com/products/BTC-USD/ticker",x => x.price],["Binance","https://data-api.binance.vision/api/v3/ticker/price?symbol=BTCUSDT",x => x.price],["Kraken","https://api.kraken.com/0/public/Ticker?pair=XBTUSD",x => Object.values(x.result)[0].c[0]]];
async function livePrice() { // prova le fonti una dopo l’altra: basta che una risponda
  for (const [name,url,get] of SOURCES) { try { const p = Number(get(await ask(url))); if (!good(p)) continue;
    price = p; LIVE.price = p; LIVE.src = name; LIVE.at = new Date(); if (!busy()) refresh(); renderLive();
    if (S.opened) { $("summary").textContent = sumText(); $("r-sum").textContent = sumText(); }
    $("livep").textContent = "Prezzo dal vivo: " + usd(p) + ", alle " + LIVE.at.toLocaleTimeString("it-IT",{timeZone:"Europe/Rome"}) + " (" + name + ")";
    if (S.opened && !$("start").disabled && Math.abs(p/(drawnAt || 1)-1) > .001) { drawnAt = p; drawDive(); }
    if (S.eur) ask("https://api.exchange.coinbase.com/products/BTC-EUR/ticker").then(x => { const e = Number(x.price); if (good(e)) { const was = FX.rate; FX = {rate:p/e, at:"", live:true}; if (!was) render(); renderFx(); } }).catch(() => {});
    return; } catch {} }
  $("livep").textContent = "Prezzo dal vivo non disponibile: uso quello del report.";
}
async function liveMarket() {
  const all = await Promise.allSettled([ask("https://data-api.binance.vision/api/v3/ticker/price?symbol=BTCUSDT"), ask("https://api.hyperliquid.xyz/info",{type:"metaAndAssetCtxs"}), ask("https://www.deribit.com/api/v2/public/get_volatility_index_data?currency=BTC&resolution=3600&end_timestamp=" + Date.now() + "&start_timestamp=" + (Date.now()-864e5)), ask("https://fapi.binance.com/futures/data/openInterestHist?symbol=BTCUSDT&period=1h&limit=25"), ask("https://api.bybit.com/v5/market/open-interest?category=linear&symbol=BTCUSDT&intervalTime=1h&limit=25"), ask("https://fapi.binance.com/futures/data/globalLongShortAccountRatio?symbol=BTCUSDT&period=1h&limit=1"), ask("https://fapi.binance.com/futures/data/topLongShortPositionRatio?symbol=BTCUSDT&period=1h&limit=1"), ask("https://api.bybit.com/v5/market/account-ratio?category=linear&symbol=BTCUSDT&period=1h&limit=1"), ask("https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=1h&limit=25"), ask("https://fapi.binance.com/futures/data/takerlongshortRatio?symbol=BTCUSDT&period=1h&limit=4"), ask("https://api.gateio.ws/api/v4/futures/usdt/contract_stats?contract=BTC_USDT&interval=1h&limit=24")]);
  const [bn, hl, dv, boi, yoi, bls, btop, yls, kl, tk, gt] = all, ok = r => r.status === "fulfilled" ? r.value : null, ts = Date.now();
  { const b = ok(boi), y = ok(yoi)?.result?.list, k = ok(kl); LIVE.oiAt = ts;
    if (Array.isArray(b) && b.length) { LIVE.oiB = Number(b.at(-1).sumOpenInterest); LIVE.oiB0 = Number(b[0].sumOpenInterest); LIVE.oiBt = Number(b.at(-1).timestamp); }
    if (y?.length) { LIVE.oiY = Number(y[0].openInterest); LIVE.oiY0 = Number(y.at(-1).openInterest); }
    if (Array.isArray(k) && k.length > 1) LIVE.px24 = 100*(Number(k.at(-1)[4])/Number(k[0][1])-1);
    const g = ok(bls)?.[0], t = ok(btop)?.[0], yy = ok(yls)?.result?.list?.[0];
    { const t = ok(tk); if (Array.isArray(t) && t.length) { const b = t.reduce((s,x) => s+Number(x.buyVol),0), se = t.reduce((s,x) => s+Number(x.sellVol),0); if (b+se > 0) LIVE.taker = {r:b/(b+se), at:Number(t.at(-1).timestamp)}; } }
    { const g = ok(gt); if (Array.isArray(g) && g.length) LIVE.liq = {l:g.reduce((s,x) => s+Number(x.long_liq_usd_new ?? x.long_liq_usd ?? 0),0), s:g.reduce((s,x) => s+Number(x.short_liq_usd_new ?? x.short_liq_usd ?? 0),0), h:g.length, at:g.at(-1).time*1000, big:g.reduce((a,x) => Number(x.long_liq_usd_new ?? 0)+Number(x.short_liq_usd_new ?? 0) > Number(a.long_liq_usd_new ?? 0)+Number(a.short_liq_usd_new ?? 0) ? x : a, g[0])}; }
    LIVE.ls = {acc:g ? Number(g.longAccount) : null, top:t ? Number(t.longAccount) : null, by:yy ? Number(yy.buyRatio) : null, at:Number(g?.timestamp ?? yy?.timestamp ?? 0)}; }
  if (bn.status === "fulfilled") LIVE.binance = Number(bn.value.price);
  if (hl.status === "fulfilled") { const [m,c] = hl.value, i = m.universe.findIndex(a => a.name === "BTC"); if (i >= 0) { LIVE.fund = Number(c[i].funding); LIVE.oi = Number(c[i].openInterest); LIVE.hlAt = Date.now(); } }
  if (dv.status === "fulfilled") { const d = dv.value.result?.data; if (d?.length) LIVE.dvol = Number(d.at(-1)[4]); }
  renderLive(); if (!BASE && R) BASE = snap();
}
function renderLive() { // una sezione in cima al report, solo con i dati che sono davvero arrivati
  const rows = [], it2 = (n,d) => n.toLocaleString("it-IT",{minimumFractionDigits:d,maximumFractionDigits:d});
  if (LIVE.price) rows.push(["Prezzo adesso",usd(LIVE.price),(LIVE.src ?? "Coinbase") + ", si aggiorna ogni 10 secondi.","neutral","Aggiornato alle " + LIVE.at.toLocaleTimeString("it-IT",{timeZone:"Europe/Rome"})]);
  if (LIVE.price && LIVE.binance) { const pr = 100*(LIVE.price/LIVE.binance-1); rows.push(["Coinbase premium",(pr > 0 ? "+" : "")+it2(pr,3)+"%","Differenza fra il prezzo su Coinbase, dove comprano fondi e americani, e su Binance. " + (pr > .05 ? "Positivo: gli americani comprano di più." : pr < -.05 ? "Negativo: gli americani vendono di più." : "Quasi zero: nessuna spinta chiara."), pr > .05 ? "up" : pr < -.05 ? "down" : "neutral"]); }
  if (LIVE.fund !== undefined) rows.push(["Funding, all’ora",it2(100*LIVE.fund,4)+"%","Hyperliquid. Quanto pagano quelli al rialzo a quelli al ribasso. " + (LIVE.fund < 0 ? "Sotto zero: paura, spesso un segnale contrario." : LIVE.fund > 3e-5 ? "Molto alto: euforia, spesso prima di un calo." : "Basso: né euforia né panico."), LIVE.fund < 0 ? "up" : LIVE.fund > 3e-5 ? "down" : "neutral"]);
  const hm = t => new Date(t).toLocaleTimeString("it-IT",{timeZone:"Europe/Rome",hour:"2-digit",minute:"2-digit"});
  const oiParts = [["Binance",LIVE.oiB,LIVE.oiB0],["Bybit",LIVE.oiY,LIVE.oiY0],["Hyperliquid",LIVE.oi]].filter(x => x[1] > 0);
  if (oiParts.length) { const tot = oiParts.reduce((s,x) => s+x[1],0), both = oiParts.filter(x => x[2] > 0), d = both.length ? 100*(both.reduce((s,x) => s+x[1],0)/both.reduce((s,x) => s+x[2],0)-1) : null, px = LIVE.px24;
    const lean = "neutral"; let why = "";
    if (d != null && px != null) { const oiUp = d > 1, oiDn = d < -1, pUp = px > .5, pDn = px < -.5;
      why = oiUp && pUp ? "Salgono insieme prezzo e posizioni: entrano nuovi long. Spinta al rialzo, ma con più long a leva sotto il prezzo cresce il rischio di una discesa veloce se gira." : oiUp && pDn ? "Il prezzo scende e le posizioni crescono: entrano nuovi short. Se il prezzo rimbalza, gli short chiusi di forza possono spingerlo su di colpo." : oiDn && pUp ? "Il prezzo sale mentre le posizioni calano: si stanno chiudendo gli short. Rialzo meno solido, spinto da chiusure." : oiDn && pDn ? "Prezzo e posizioni scendono insieme: si chiudono i long, anche liquidati. Spesso la pressione in vendita si sta scaricando." : "Posizioni quasi ferme: nessuna spinta chiara.";
    }
    rows.push(["Posizioni aperte con la leva",it2(tot,0)+" BTC",oiParts.map(x => x[0] + " " + it2(x[1],0)).join(", ") + (d != null ? `. In 24 ore: posizioni ${d >= 0 ? "+" : "−"}${it2(Math.abs(d),1)}%, prezzo ${px >= 0 ? "+" : "−"}${it2(Math.abs(px ?? 0),1)}%. ` + why : ". Più sono, più il prezzo può muoversi di colpo per chiusure forzate."),lean,"Aggiornato alle " + hm(LIVE.oiAt ?? LIVE.hlAt ?? Date.now()) + (LIVE.oiBt ? ", ultimo dato orario di Binance delle " + hm(LIVE.oiBt) : "")]); }
  const L = LIVE.ls; if (L && (L.acc ?? L.by) != null) { const crowd = L.acc ?? L.by, top = L.top, p = x => it2(100*x,0) + "%";
    const lean = crowd > .65 ? "down" : crowd < .45 ? "up" : "neutral";
    rows.push(["Chi è long e chi è short",`${p(crowd)} long · ${p(1-crowd)} short`,
      `Conti sui futures: ${L.acc != null ? "Binance " + p(L.acc) + " long" : ""}${L.acc != null && L.by != null ? ", " : ""}${L.by != null ? "Bybit " + p(L.by) + " long" : ""}${top != null ? ". Grandi trader di Binance, per soldi: " + p(top) + " long" : ""}. ` + (crowd > .65 ? "La folla è molto sbilanciata al rialzo: tanti long con la leva hanno la liquidazione sotto il prezzo. Se scende, le chiusure forzate possono spingerlo ancora più giù." : crowd < .45 ? "La folla è sbilanciata al ribasso: tanti short hanno la liquidazione sopra il prezzo. Se sale, le chiusure forzate possono spingerlo ancora più su." : "Folla abbastanza equilibrata."),
      lean,(L.at ? "Dato orario delle " + hm(L.at) : "")]); }
  if (LIVE.liq && LIVE.liq.l+LIVE.liq.s > 0) { const q = LIVE.liq, tot = q.l+q.s, lsh = q.l/tot, k$ = v => v >= 1e6 ? it(v/1e6,1) + " mln $" : it(Math.round(v/1e3),0) + " mila $", bh = q.big ? Number(q.big.long_liq_usd_new ?? 0) > Number(q.big.short_liq_usd_new ?? 0) ? "long" : "short" : "";
    rows.push(["Liquidazioni nelle ultime 24 ore",k$(tot),`Gate.io, perpetuo BTC: chiusi di forza ${k$(q.l)} di long e ${k$(q.s)} di short. ` + (lsh > .7 ? "Hanno pagato soprattutto i long: il prezzo è sceso abbastanza da farli saltare." : lsh < .3 ? "Hanno pagato soprattutto gli short: il prezzo è salito abbastanza da farli saltare." : "Divise fra long e short: movimenti in entrambe le direzioni.") + (q.big ? ` L’ora peggiore è stata quella delle ${hm(q.big.time*1000)}, soprattutto ${bh}. È un solo exchange: gli importi totali del mercato sono più grandi, ma la proporzione è indicativa.` : ""),"neutral","Dato orario delle " + hm(q.at)]); }
  if (LIVE.taker) { const r = LIVE.taker.r, lean = r > .53 ? "up" : r < .47 ? "down" : "neutral"; rows.push(["Chi compra a mercato",pct(100*r) + " acquisti","Binance, perpetuo, ultime 4 ore: quota degli scambi fatti da chi compra subito al prezzo di mercato. " + (r > .53 ? "Prevalgono gli acquisti aggressivi." : r < .47 ? "Prevalgono le vendite aggressive." : "Acquisti e vendite quasi in pari."),lean,"Dato orario delle " + hm(LIVE.taker.at)]); }
  if (LIVE.dvol) { const day = LIVE.dvol/Math.sqrt(365); rows.push(["Volatilità attesa",it2(LIVE.dvol,0),"Deribit. Il mercato si aspetta movimenti di circa il " + it2(day,1) + "% al giorno. Con la leva, tieni la liquidazione ben più lontana.","neutral"]); }
  $("live").hidden = !rows.length; if (!rows.length) return;
  const map = el("p",{className:"map"},"Mappa delle liquidazioni del mercato, gratis ma solo da guardare: ",el("a",{href:"https://coinmarketcap.com/charts/liquidation-heatmap/",target:"_blank",rel:"noopener",textContent:"CoinMarketCap"})," o ",el("a",{href:"https://www.coinglass.com/pro/futures/LiquidationHeatMap",target:"_blank",rel:"noopener",textContent:"CoinGlass"}),". Le zone più chiare sono dove si chiuderebbero tante posizioni: il prezzo spesso ci passa.");
  $("live").replaceChildren(el("h3",{},"Adesso, dal vivo",el("small",{textContent:"Ora italiana. Ogni dato ha la sua ora sotto. Non entra nel conto dei segnali."})),el("dl",{},...rows.map(([a,b,c,l,w]) => el("div",{},el("dt",{},a,termOf(a) ? info(termOf(a),a.toLowerCase()) : ""),el("dd",{className:"num",textContent:b}),el("span",{className:"lean "+l,textContent:LEAN[l]}),el("small",{textContent:c}),w ? el("small",{className:"when",textContent:w}) : null))),map);
}
/* ---------- grafico a candele (perpetuo BTCUSDT di Binance) e ventaglio di 4.000 percorsi possibili ---------- */
let CANDLES = {}, TF = "1d", MC = null;
async function candles(tf) { if (CANDLES[tf]) return CANDLES[tf]; const n = tf === "1d" ? 90 : 120;
  for (const [u,src] of [[`https://fapi.binance.com/fapi/v1/klines?symbol=BTCUSDT&interval=${tf}&limit=${n}`,"Binance, perpetuo BTCUSDT"],[`https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=${tf}&limit=${n}`,"Binance, spot BTCUSDT"]])
    try { const k = await ask(u); if (Array.isArray(k) && k.length > 10) return CANDLES[tf] = {src, at:Date.now(), k:k.map(x => [x[0],+x[1],+x[2],+x[3],+x[4]])}; } catch {}
  return null; }
function rng(seed) { return () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
/* Percorsi presi a pezzi di 3 giorni dai movimenti veri di Bitcoin dal 2022, senza tendenza (media zero) e riportati alla volatilità attesa di oggi (Deribit). */
function project(p0, days=21, n=4000) {
  const H = HIST.filter(x => x[0] >= "2022-01-01"), r = []; for (let i = 1; i < H.length; i++) r.push(Math.log(H[i][1]/H[i-1][1]));
  const mean = r.reduce((a,b) => a+b,0)/r.length, sd = Math.sqrt(r.reduce((a,b) => a+(b-mean)**2,0)/r.length), z = r.map(x => (x-mean)/sd);
  const last30 = r.slice(-30), dvol = LIVE.dvol ?? R.verifica?.dvol, sig = dvol ? dvol/100/Math.sqrt(365) : Math.sqrt(last30.reduce((a,b) => a+b*b,0)/last30.length);
  const K90 = R.verifica?.k90 ?? {1:.97,7:.96,14:1.08,21:1.24}, K50 = R.verifica?.k50 ?? {1:1.07,7:.88,14:.86,21:.82};
  const kAt = (K,d) => { const hs = K[2] ? [1,2,7,14,21] : [1,7,14,21]; if (d <= 1) return K[1]; for (let i = 0; i < hs.length-1; i++) if (d <= hs[i+1]) return K[hs[i]]+(K[hs[i+1]]-K[hs[i]])*(d-hs[i])/(hs[i+1]-hs[i]); return K[21]; };
  const rand = rng(Math.round(p0)), paths = []; for (let j = 0; j < n; j++) { let lp = 0; const P = new Float64Array(days+1); P[0] = p0; let mn = p0, mx = p0;
    for (let d = 1; d <= days;) { const s = Math.floor(rand()*(z.length-3)); for (let b = 0; b < 3 && d <= days; b++, d++) { lp += z[s+b]*sig-sig*sig/2; P[d] = p0*Math.exp(lp); mn = Math.min(mn,P[d]); mx = Math.max(mx,P[d]); } }
    paths.push({P,mn,mx}); }
  const q = (arr,f) => { const a = [...arr].sort((x,y) => x-y); return a[Math.min(a.length-1,Math.floor(f*a.length))]; }, band = [];
  for (let d = 0; d <= days; d++) { const col = paths.map(x => x.P[d]), raw = [.05,.25,.5,.75,.95].map(f => q(col,f)), ks = [kAt(K90,d),kAt(K50,d),1,kAt(K50,d),kAt(K90,d)]; band.push(raw.map((v,i) => raw[2]*Math.exp(ks[i]*Math.log(v/raw[2])))); }
  const touch = lvl => { const k = kAt(K90,days); return paths.filter(x => lvl < p0 ? p0*Math.exp(k*Math.log(x.mn/p0)) <= lvl : p0*Math.exp(k*Math.log(x.mx/p0)) >= lvl).length/n; };
  return {p0, days, band, touch, sig, dvol, n, since:H[0][0]};
}
let VIEW = null, DRAG = null, PINCH = null; // finestra di zoom: [inizio, fine] in millisecondi; null = tutto
async function renderChart() {
  const sec = $("chart"); try { await loadHistory(); } catch { sec.hidden = true; return; } const c = await candles(TF); sec.hidden = false;
  const p0 = LIVE.price || c?.k.at(-1)[4] || price; MC = project(p0); drawChart(c); chartText(c);
}
function myLevels() { const out = [], list = S.entries.filter(e => e.amount > 0 && e.type !== "spot");
  for (const s of [1,-1]) { const p = positions(list,s)[0]; if (p?.liq) out.push({at:p.liq, t:(s === 1 ? "Liquidazione long " : "Liquidazione short "), c:"#f6465d"}); }
  if (S.target) out.push({at:S.target, t:"Il tuo prezzo di prova ", c:"#4aa3ff"}); return out; }
function drawChart(c) {
  const svg = $("cv"), W = svg.clientWidth || 800, H = svg.clientHeight || 420, narrow = W < 560, padR = narrow ? 60 : 78, legW = narrow ? 0 : 196, padB = 26, plotW = W-padR-legW, step = TF === "1d" ? 864e5 : 144e5;
  const all = c?.k ?? [], now = Date.now(), fullT0 = all.length ? all[0][0] : now-60*864e5, fullT1 = now+MC.days*864e5, def = narrow ? [now-(TF === "1d" ? 35 : 10)*864e5, fullT1] : [fullT0, fullT1];
  let [t0,t1] = VIEW ?? def; t0 = Math.max(fullT0-step, t0); t1 = Math.min(fullT1, t1); if (t1-t0 < 2*864e5) t1 = t0+2*864e5;
  const k = all.filter(r => r[0]+step >= t0 && r[0] <= t1), x = t => (t-t0)/(t1-t0)*plotW, dayOf = t => Math.max(0, Math.min(MC.days, (t-now)/864e5));
  const bandVis = MC.band.map((b,d) => [now+d*864e5, b]).filter(([t]) => t >= t0-864e5 && t <= t1+864e5);
  const vals = [...k.flatMap(r => [r[2],r[3]]), ...bandVis.flatMap(([,b]) => [b[0],b[4]])], lv = myLevels(), lo0 = Math.min(...vals), hi0 = Math.max(...vals), show = lv.filter(l => l.at > lo0*.97 && l.at < hi0*1.03);
  let lo = Math.min(lo0, ...show.map(l => l.at)), hi = Math.max(hi0, ...show.map(l => l.at)); const m = (hi-lo)*.06; lo -= m; hi += m; const y = v => (hi-v)/(hi-lo)*(H-padB);
  const fmt = v => it(v,0), cw = Math.max(1.5, Math.min(16, (x(t0+step)-x(t0))*.7)); let g = `<defs><clipPath id="cvclip"><rect x="0" y="0" width="${plotW}" height="${H-padB}"/></clipPath></defs>`;
  for (let i = 0; i <= 5; i++) { const v = lo+(hi-lo)*i/5, yy = y(v); g += `<path d="M0 ${yy}H${plotW}" stroke="currentColor" stroke-opacity=".1"/><text x="${plotW+6}" y="${yy+4}" font-size="11" fill="currentColor" opacity=".6">${fmt(Math.round(v/100)*100)}</text>`; }
  for (let d = 0; d <= MC.days; d += 7) { const tt = now+d*864e5; if (tt < t0 || tt > t1) continue; const xx = x(tt); g += `<path d="M${xx} 0V${H-padB}" stroke="currentColor" stroke-opacity="${d ? .12 : .35}" ${d ? 'stroke-dasharray="2 4"' : ""}/><text x="${xx}" y="${H-8}" font-size="11" text-anchor="middle" fill="currentColor" opacity=".7">${d ? (narrow ? "+" + d + "g" : "+" + d/7 + (d === 7 ? " settimana" : " sett.")) : "Oggi"}</text>`; }
  if (t0 < now) { const span = t1-t0, every = span > 50*864e5 ? 14 : span > 20*864e5 ? 7 : span > 6*864e5 ? 2 : 1; for (let d = Math.ceil((t0-now)/864e5); d < 0; d++) if (-d % every === 0 && -d >= (span > 6*864e5 ? 3 : 1)) { const tt = now+d*864e5; g += `<text x="${x(tt)}" y="${H-8}" font-size="10" text-anchor="middle" fill="currentColor" opacity=".45">${new Date(tt).toLocaleDateString("it-IT",{day:"numeric",month:"short"})}</text>`; } }
  g += `<g clip-path="url(#cvclip)">`;
  const LM = R.liqmap, lvl = (LM?.levels ?? []).filter(l => l[1] > lo && l[0] < hi), mx = Math.max(1, ...lvl.map(l => Math.max(l[2],l[3]))), bw = plotW*.2;
  for (const l of lvl) { const y0 = y(l[1]), hgt = Math.max(1.5, y(l[0])-y0-1); for (const [v,col] of [[l[2],"#f6465d"],[l[3],"#2ebd85"]]) if (v > 0) g += `<rect x="${plotW-v/mx*bw}" y="${y0}" width="${v/mx*bw}" height="${hgt}" fill="${col}" fill-opacity=".35"><title>${col === "#f6465d" ? "Long" : "Short"} liquidati fra ${fmt(l[0])} e ${fmt(l[1])}: ${it(v,0)} BTC</title></rect>`; }
  const pts = MC.band.map((b,d) => [x(now+d*864e5), b]), area = (a,b2) => "M" + pts.map(([xx,b]) => `${xx} ${y(b[a])}`).join("L") + "L" + pts.map(([xx,b]) => `${xx} ${y(b[b2])}`).reverse().join("L") + "Z";
  g += `<path d="${area(0,4)}" fill="#f7931a" fill-opacity=".14"/><path d="${area(1,3)}" fill="#f7931a" fill-opacity=".34"/><path d="M${pts.map(([xx,b]) => `${xx} ${y(b[2])}`).join("L")}" fill="none" stroke="#f7931a" stroke-width="2" stroke-dasharray="5 5"/>`;
  for (const r of k) { const up = r[4] >= r[1], col = up ? "#2ebd85" : "#f6465d", xx = x(r[0]+step/2), top = y(Math.max(r[1],r[4])), bh = Math.max(1, Math.abs(y(r[1])-y(r[4])));
    g += `<path d="M${xx} ${y(r[2])}V${y(r[3])}" stroke="${col}" stroke-width="1.2"/><rect x="${xx-cw/2}" y="${top}" width="${cw}" height="${bh}" fill="${col}" rx="1"/>`; }
  g += `</g>`;
  const tagY = []; for (const l of [...show, {at:MC.p0, t:"Adesso ", c:"currentColor"}]) { let yy = y(l.at); while (tagY.some(v => Math.abs(v-yy) < 15)) yy += 15; tagY.push(yy);
    g += `<path d="M0 ${y(l.at)}H${plotW}" stroke="${l.c}" stroke-width="1.5" stroke-dasharray="${l.t === "Adesso " ? "1 4" : "6 4"}" opacity=".9"/><text x="${plotW-6}" y="${yy-5}" font-size="11" font-weight="700" text-anchor="end" fill="${l.c}">${l.t}${fmt(Math.round(l.at))}</text>`; }
  if (legW) { // legenda accanto all'ultimo giorno visibile del ventaglio
    const d = Math.round(dayOf(Math.min(t1, fullT1))), b = MC.band[d], lx = W-legW+10, row = (yy, sw, t1_, t2_) => `${sw}<text x="${lx+26}" y="${yy}" font-size="14.5" font-weight="700" fill="currentColor">${t1_}</text><text x="${lx+26}" y="${yy+18}" font-size="13.5" fill="currentColor" opacity=".75">${t2_}</text>`;
    if (d >= 1) { const cy = Math.min(H-padB-200, Math.max(14, y(b[2])-100)), sq = (yy,op,dash) => `<rect x="${lx}" y="${yy-13}" width="18" height="18" rx="3" fill="${dash ? "none" : "#f7931a"}" fill-opacity="${op}" ${dash ? 'stroke="currentColor" stroke-opacity=".45" stroke-dasharray="3 3"' : ""}/>`;
      g += `<text x="${lx}" y="${cy}" font-size="13.5" font-weight="700" fill="currentColor" opacity=".8">Fra ${d} ${d === 1 ? "giorno" : "giorni"}</text>`;
      g += row(cy+30, sq(cy+30,.34), "Più probabile", `metà dei casi`) + `<text x="${lx+26}" y="${cy+66}" font-size="13.5" fill="currentColor">${fmt(Math.round(b[1]/100)*100)} – ${fmt(Math.round(b[3]/100)*100)}</text>`;
      g += row(cy+96, sq(cy+96,.14), "Meno frequente", `9 casi su 10`) + `<text x="${lx+26}" y="${cy+132}" font-size="13.5" fill="currentColor">${fmt(Math.round(b[0]/100)*100)} – ${fmt(Math.round(b[4]/100)*100)}</text>`;
      g += row(cy+162, sq(cy+162,0,1), "Raro", "1 caso su 10, fuori");
      g += row(cy+202, `<path d="M${lx} ${cy+196}h18" stroke="#f7931a" stroke-width="2.5" stroke-dasharray="4 3"/>`, "Centro", fmt(Math.round(b[2]/100)*100)); }
  }
  svg.setAttribute("viewBox",`0 0 ${W} ${H}`); svg.innerHTML = g;
  const tip = $("cv-tip"), toT = cx => t0+cx/plotW*(t1-t0), pick = ev => { const rc = svg.getBoundingClientRect(), px = (ev.touches?.[0] ?? ev).clientX-rc.left; if (px > plotW) return; const t = toT(px);
    if (t <= now) { const c1 = k.reduce((a,b) => Math.abs(b[0]+step/2-t) < Math.abs(a[0]+step/2-t) ? b : a, k[0]); if (!c1) return; const dt = new Date(c1[0]);
      tip.textContent = dt.toLocaleString("it-IT",{timeZone:"Europe/Rome",day:"numeric",month:"short",...(TF === "4h" ? {hour:"2-digit",minute:"2-digit"} : {})}) + `: apertura ${fmt(c1[1])}, massimo ${fmt(c1[2])}, minimo ${fmt(c1[3])}, chiusura ${fmt(c1[4])} $`; }
    else { const d = Math.round(dayOf(t)), b = MC.band[d]; tip.textContent = `Fra ${d} ${d === 1 ? "giorno" : "giorni"}: più probabile fra ${fmt(Math.round(b[1]))} e ${fmt(Math.round(b[3]))} $ (metà dei casi), meno frequente fino a ${fmt(Math.round(b[0]))}–${fmt(Math.round(b[4]))} $ (9 su 10). Fuori: casi rari.`; } };
  svg.onmousemove = ev => { if (!DRAG) pick(ev); };
  /* zoom: rotella o pizzico, trascina per spostare, doppio clic per tornare a tutto */
  const zoom = (f, cx) => { const tc = toT(cx), a = tc-(tc-t0)*f, b = tc+(t1-tc)*f; VIEW = [a,b]; drawChart(c); };
  svg.onwheel = ev => { ev.preventDefault(); const rc = svg.getBoundingClientRect(); zoom(ev.deltaY > 0 ? 1.2 : 1/1.2, Math.min(plotW, ev.clientX-rc.left)); };
  svg.onpointerdown = ev => { if (ev.pointerType === "touch" || ev.button) return; DRAG = {x:ev.clientX, t0, t1}; svg.setPointerCapture(ev.pointerId); svg.style.cursor = "grabbing"; };
  svg.onpointermove = ev => { if (!DRAG) return; const dt = (DRAG.x-ev.clientX)/plotW*(DRAG.t1-DRAG.t0); VIEW = [DRAG.t0+dt, DRAG.t1+dt]; drawChart(c); };
  svg.onpointerup = svg.onpointercancel = () => { DRAG = null; svg.style.cursor = ""; };
  svg.ondblclick = () => { VIEW = null; drawChart(c); };
  svg.ontouchstart = ev => { if (ev.touches.length === 2) { const [a,b] = ev.touches; PINCH = {d:Math.abs(a.clientX-b.clientX), cx:(a.clientX+b.clientX)/2-svg.getBoundingClientRect().left, t0, t1}; } else pick(ev); };
  svg.ontouchmove = ev => { if (ev.touches.length === 2 && PINCH) { ev.preventDefault(); const [a,b] = ev.touches, f = PINCH.d/Math.max(20, Math.abs(a.clientX-b.clientX)), tc = PINCH.t0+PINCH.cx/plotW*(PINCH.t1-PINCH.t0); VIEW = [tc-(tc-PINCH.t0)*f, tc+(PINCH.t1-tc)*f]; drawChart(c); } else pick(ev); };
  svg.ontouchend = () => { PINCH = null; };
  $("cv-zoom").hidden = false; $("cv-reset").disabled = !VIEW;
}
function chartText(c) { const p0 = () => MC.p0;
  const b = MC.band[MC.days], b2 = MC.band[14], f = v => usd(Math.round(v/50)*50), pc = v => pct(v*100), lv = myLevels(), lines = [];
  lines.push(el("p",{},`Fra 3 settimane: più probabile fra ${f(b[1])} e ${f(b[3])} (metà dei casi), meno frequente fino a ${f(b[0])} e ${f(b[4])} (9 casi su 10). Fuori da lì, casi rari: 1 su 10. Fra 1 settimana: più probabile fra ${f(MC.band[7][1])} e ${f(MC.band[7][3])}.`));
  for (const l of lv) { const p = MC.touch(l.at); lines.push(el("p",{},`${l.t.trim()} a ${f(l.at)}: il prezzo ci arriva ${p < .005 ? "in meno di 1 percorso su 200" : "in circa il " + pc(p) + " dei percorsi"} nelle prossime 3 settimane.`)); }
  lines.push(el("p",{className:"how"},`Come è fatto: ${it(MC.n,0)} percorsi costruiti con pezzi di 3 giorni dei movimenti veri di Bitcoin a partire ${del(day(MC.since))}, senza aggiungere una tendenza al rialzo o al ribasso, ${MC.dvol ? "con la volatilità che il mercato delle opzioni si aspetta oggi (Deribit, " + Math.round(MC.dvol) + ")" : "con la volatilità degli ultimi 30 giorni"}. Le due fasce sono poi corrette con i dati: sullo storico dal 2023 (circa 715 casi per orizzonte) la fascia «più probabile» ha contenuto il prezzo metà delle volte e quella «meno frequente» 9 volte su 10${R.verifica?.byH ? "; ogni mattina il report ricontrolla le proiezioni passate e ritocca le fasce" : ""}. Perché il ventaglio è largo: dopo i crolli di inizio dicembre la volatilità attesa è alta, e Bitcoin in tre settimane può muoversi davvero tanto. Non è una previsione: dice quanto il prezzo si muove di solito, non dove andrà. Le probabilità di toccare un livello usano le chiusure giornaliere: durante il giorno il prezzo si muove di più, quindi nella realtà sono un po’ più alte. Candele: ${c?.src ?? "non disponibili, uso solo lo storico giornaliero"}${c ? ", scaricate alle " + new Date(c.at).toLocaleTimeString("it-IT",{timeZone:"Europe/Rome",hour:"2-digit",minute:"2-digit"}) : ""}.`));
  const LM = R.liqmap; if (LM?.levels?.length) { const k = n => it(n,0) + " BTC", at = new Date(LM.at), b1 = LM.bigLong, b2 = LM.bigShort, d = l => pct(100*Math.abs((l[0]+l[1])/2/p0()-1));
    lines.unshift(el("div",{className:"rev"},el("h3",{},"Dove salterebbero le posizioni con la leva",info("liquidazione","la liquidazione")),
      el("p",{textContent:`Barre rosse a destra nel grafico: long che verrebbero liquidati se il prezzo scende lì. Barre verdi: short liquidati se sale. Sono posizioni vere di Hyperliquid, lette una per una da ${it(LM.accounts,0)} conti pubblici alle ${at.toLocaleTimeString("it-IT",{timeZone:"Europe/Rome",hour:"2-digit",minute:"2-digit"})} ${del(at.toLocaleDateString("it-IT",{timeZone:"Europe/Rome",day:"numeric",month:"long"}))}${LM.coverage ? `: coprono circa il ${pct(100*LM.coverage)} delle posizioni aperte su Hyperliquid` : ""}, che a sua volta è solo una parte del mercato.`}),
      el("p",{textContent:`Entro il 15% dal prezzo, in tutto ${k(LM.longBelow)} di long sotto e ${k(LM.shortAbove)} di short sopra. ` + (b1 ? `Gruppo più grande di long: fra ${usd(b1[0])} e ${usd(b1[1])}, ${k(b1[2])}, ${d(b1)} sotto. ` : "") + (b2 ? `Gruppo più grande di short: fra ${usd(b2[0])} e ${usd(b2[1])}, ${k(b2[3])}, ${d(b2)} sopra. ` : "") + "Il prezzo tende a farsi attirare da questi gruppi, perché lì si concentrano ordini forzati; non è detto che ci arrivi."})));
  }
  const V = R.verifica; if (V?.byH && Object.keys(V.byH).length) { const t = Object.entries(V.byH).map(([h,x]) => `a ${h} ${h === "1" ? "giorno" : "giorni"} ${pct(100*x.in90)} su ${x.n}`).join(", "); lines.splice(-1,0,el("p",{},"Quante volte il prezzo vero è finito dentro la fascia «9 su 10» nelle verifiche fatte finora: " + t + ".")); }
  if (V?.analisi?.fasce?.[30]) {
    const fase = V.analisi.fase;
    const intervallo = b => `${usd(b[1])} – ${usd(b[3])}`;
    const dettagli = [
      el("h3", {textContent:"Scenari Bitcoin · 2.0"}),
      el("p", {textContent:`Prezzo di riferimento ${usd(V.prezzo_base)} del ${new Date(V.at).toLocaleString("it-IT")}.`}),
      el("p", {textContent:`Fascia centrale del prezzo finale a 7 giorni ${intervallo(V.band[7])}. A 30 giorni ${intervallo(V.analisi.fasce[30])} (stima sperimentale).`})
    ];
    if (fase) {
      const sotto = fase.sotto ?? (fase.medie ? Object.values(fase.medie).filter(m => fase.chiusura < m).length : null);
      dettagli.push(el("p", {textContent:`Chiusura settimanale del ${fase.al}: ${usd(fase.chiusura)}` + (sotto != null ? `, sotto ${sotto} medie su ${Object.keys(fase.medie || {}).length}.` : ".") + ` Ordine delle medie: ${fase.fase} (rialzista solo se prezzo > 5 > 10 > 20 > 60 > 223 settimane, ribassista con l’ordine opposto).`}));
      if (fase.medie) {
        const valori = Object.entries(fase.medie).map(([n, prezzo]) => `${n} settimane ${usd(prezzo)}`);
        dettagli.push(el("p", {textContent:"Medie mobili semplici · " + valori.join(" · ")}));
      }
    }
    lines.unshift(el("div",{className:"rev"},...dettagli));
  }
  if (V?.review?.length) lines.unshift(el("div",{className:"rev"},el("h3",{textContent:"Com’è andata ieri"}),el("ul",{},...V.review.map(t => el("li",{textContent:t})))));
  $("cv-txt").replaceChildren(...lines);
}
const zoomBy = f => { const c = CANDLES[TF], now = Date.now(), all = c?.k ?? [], [a,b] = VIEW ?? [all.length ? all[0][0] : now-60*864e5, now+21*864e5], m = (a+b)/2; VIEW = f ? [m-(m-a)*f, m+(b-m)*f] : null; drawChart(c); };
$("cv-plus").onclick = () => zoomBy(1/1.5); $("cv-minus").onclick = () => zoomBy(1.5); $("cv-reset").onclick = () => zoomBy(0); document.querySelectorAll(".ch-tf button").forEach(b => b.onclick = () => { TF = b.dataset.tf; VIEW = null; document.querySelectorAll(".ch-tf button").forEach(o => o.setAttribute("aria-pressed", o === b)); renderChart(); });
/* ---------- aggiornare l’analisi: confronta i dati di prima con quelli nuovi e dice solo le novità grosse ---------- */
const snap = () => { const sig = R.groups.flatMap(g => g.rows).reduce((a,r) => (a[r[3]] = (a[r[3]] ?? 0)+1, a), {});
  return {at:Date.now(), price:LIVE.price || price, fund:LIVE.fund, oi:(LIVE.oiB ?? 0)+(LIVE.oiY ?? 0)+(LIVE.oi ?? 0), ls:LIVE.ls?.acc ?? LIVE.ls?.by, dvol:LIVE.dvol, upd:R.updated, head:R.headline, up:sig.up ?? 0, down:sig.down ?? 0}; };
let BASE = null;
function newsOf(a, b) { const n = [], d = (x,y) => 100*(y/x-1), sg = v => (v >= 0 ? "+" : "−") + it(Math.abs(v), Math.abs(v) < 10 ? 1 : 0) + "%";
  if (a.price && b.price && Math.abs(d(a.price,b.price)) >= 1) n.push(`Prezzo ${sg(d(a.price,b.price))}: da ${usd(Math.round(a.price))} a ${usd(Math.round(b.price))}.`);
  if (a.upd !== b.upd) n.push(`È uscito un report nuovo (${new Date(b.upd).toLocaleTimeString("it-IT",{timeZone:"Europe/Rome",hour:"2-digit",minute:"2-digit"})}).` + (a.head !== b.head ? ` Il titolo ora è: «${b.head}».` : ""));
  if (a.up !== b.up || a.down !== b.down) n.push(`Segnali: al rialzo da ${a.up} a ${b.up}, al ribasso da ${a.down} a ${b.down}.`);
  if (a.fund != null && b.fund != null && (Math.sign(a.fund) !== Math.sign(b.fund) || Math.abs(b.fund-a.fund) >= 5e-6)) n.push(`Funding da ${it(100*a.fund,4)}% a ${it(100*b.fund,4)}% all’ora` + (Math.sign(a.fund) !== Math.sign(b.fund) ? ": ha cambiato segno." : "."));
  if (a.oi && b.oi && Math.abs(d(a.oi,b.oi)) >= 2) n.push(`Posizioni aperte con la leva ${sg(d(a.oi,b.oi))}: ${d(a.oi,b.oi) > 0 ? "entrano nuove scommesse" : "si chiudono posizioni, anche liquidate"}.`);
  if (a.ls != null && b.ls != null && Math.abs(b.ls-a.ls) >= .03) n.push(`Conti long da ${pct(100*a.ls)} a ${pct(100*b.ls)}.`);
  if (a.dvol && b.dvol && Math.abs(b.dvol-a.dvol) >= 3) n.push(`Volatilità attesa da ${Math.round(a.dvol)} a ${Math.round(b.dvol)}: ${b.dvol > a.dvol ? "il mercato si aspetta movimenti più grandi" : "il mercato si è calmato"}.`);
  return n; }
$("r-refresh").onclick = async () => { const btn = $("r-refresh"), box = $("news"); btn.disabled = true; btn.textContent = "Aggiorno…"; const a = BASE ?? snap();
  try { const r = await fetch("report.json?t=" + Date.now(),{cache:"no-store"}); if (r.ok) R = await r.json(); } catch {}
  CANDLES = {}; await Promise.allSettled([livePrice(), liveMarket()]); renderReport(); const b = snap(), n = newsOf(a,b); BASE = b; await renderChart();
  const since = new Date(a.at).toLocaleTimeString("it-IT",{timeZone:"Europe/Rome",hour:"2-digit",minute:"2-digit"}), dp = a.price && b.price ? 100*(b.price/a.price-1) : 0;
  box.hidden = false; box.replaceChildren(el("h3",{textContent:n.length ? `Novità grosse dalle ${since}` : `Dati aggiornati: nessuna novità grossa dalle ${since}`}), n.length ? el("ul",{},...n.map(t => el("li",{textContent:t}))) : el("p",{textContent:`Prezzo ${usd(Math.round(b.price))} (${dp >= 0 ? "+" : "−"}${it(Math.abs(dp),2)}%). Ho ricontrollato prezzo, report, funding, posizioni aperte, long e short e volatilità.`}));
  btn.disabled = false; btn.textContent = "Aggiorna i dati"; };
/* ---------- versione nuova della pagina: avviso con un pulsante, i dati restano ---------- */
const VERSION = document.querySelector('meta[name="app-version"]')?.content ?? "";
async function checkVersion() { if (!VERSION || location.protocol === "file:") return; try { const v = (await ask("version.json?t=" + Date.now())).v;
  if (v && v !== VERSION) { $("update").hidden = false; $("update-go").onclick = () => location.replace(location.pathname + "?v=" + encodeURIComponent(v) + location.hash); } } catch {} }
/* ---------- salvare e ricaricare i propri dati ---------- */
$("export").onclick = () => { const a = el("a",{href:URL.createObjectURL(new Blob([JSON.stringify(S,null,1)],{type:"application/json"})),download:"simulatore-bitcoin-" + today() + ".json"}); document.body.append(a); a.click(); a.remove(); };
function checkBackup(d) { // restituisce l’elenco dei problemi: vuoto se il file si può usare
  const bad = [], date = x => typeof x === "string" && /^\d{4}-\d\d-\d\d$/.test(x) && !isNaN(Date.parse(x)), pos = x => typeof x === "number" && isFinite(x) && x > 0, opt = x => x == null || pos(x);
  if (!d || typeof d !== "object" || Array.isArray(d)) return ["il file non contiene un salvataggio del simulatore"];
  if (!Array.isArray(d.deposits)) bad.push("manca l’elenco dei versamenti");
  else d.deposits.forEach((x,i) => { if (!x || !pos(x.amount)) bad.push("versamento " + (i+1) + ": importo non valido"); if (!x || !date(x.date)) bad.push("versamento " + (i+1) + ": data non valida"); });
  if (d.entries != null && !Array.isArray(d.entries)) bad.push("l’elenco degli ingressi non è valido");
  if (Array.isArray(d.entries)) { const ids = new Set(); d.entries.forEach((e,i) => { const k = "ingresso " + (i+1) + ": ";
    if (!e || typeof e !== "object") return bad.push(k + "non valido");
    if (e.id == null || ids.has(String(e.id))) bad.push(k + "codice mancante o ripetuto"); ids.add(String(e.id));
    if (e.type != null && !["spot","lev","short"].includes(e.type)) bad.push(k + "tipo sconosciuto");
    if (!(typeof e.amount === "number" && isFinite(e.amount) && e.amount >= 0)) bad.push(k + "importo non valido");
    if (!pos(e.price)) bad.push(k + "prezzo non valido");
    if (e.type && e.type !== "spot" && !LEVERS.includes(e.lev)) bad.push(k + "leva non valida");
    if (e.extra != null && !(typeof e.extra === "number" && e.extra >= 0)) bad.push(k + "margine aggiunto non valido");
    if (e.filled != null && !date(e.filled)) bad.push(k + "data d’ingresso non valida");
    if (!opt(e.sl) || !opt(e.tp)) bad.push(k + "stop loss o take profit non validi"); }); }
  return bad;
}
$("import").onchange = async ev => { const f = ev.target.files[0]; ev.target.value = ""; if (!f) return; let d;
  try { d = JSON.parse(await f.text()); } catch { $("io-msg").textContent = "Questo file non è un salvataggio del simulatore: il tuo piano non è stato toccato."; return; }
  const bad = checkBackup(d); if (bad.length) { $("io-msg").textContent = "File non usato, il tuo piano è rimasto com’era. Problemi: " + bad.slice(0,4).join("; ") + (bad.length > 4 ? "; e altri " + (bad.length-4) : "") + "."; return; }
  const before = localStorage.getItem(KEY); try { localStorage.setItem(KEY,JSON.stringify(d)); S.entries = null; load(); S.entries ??= fromReport(); split(); save(); render(); $("io-msg").textContent = "Dati ricaricati dal file."; }
  catch { try { if (before) localStorage.setItem(KEY,before); } catch {} load(); render(); $("io-msg").textContent = "Il file non si è potuto caricare: il tuo piano è rimasto com’era."; } };
(async () => {
  try { const r = await fetch("report.json",{cache:"no-store"}); if (!r.ok) throw 0; R = await r.json(); } catch { $("headline").textContent = "Il report non si è caricato"; $("summary").textContent = "Controlla la connessione e ricarica la pagina."; $("start").hidden = true; return; }
  price = R.price; load(); if (R.eurusd?.rate) FX = {rate:R.eurusd.rate, at:"BCE " + del(day(R.eurusd.date).replace(/ \d{4}$/,"")), live:false}; S.entries ??= fromReport(); S.target ??= 35000; $("dep-date").value = today(); $("dep-date").max = today(); split(); render(); renderFx(); if (location.hash === "#analisi") view(true);
  $("back-on").onchange = () => { S.back = $("back-on").checked ? (S.back ?? {from:"2022-01-03", months:12}) : null; save(); renderBack(); };
  $("back-from").onchange = () => { if ($("back-from").value) { S.back.from = $("back-from").value; save(); renderBack(); } }; $("back-months").onchange = () => { S.back.months = Number($("back-months").value); save(); renderBack(); };
  $("dca-on").onchange = () => { S.dca = $("dca-on").checked ? {amount:100, every:"w", from:"2020-01-01"} : null; save(); renderDca(); };
  $("dca-amount").oninput = () => { const n = parse($("dca-amount").value), bad = !good(n); $("dca-amount").setAttribute("aria-invalid",bad); if (!bad) { S.dca.amount = n; save(); renderDca(); } };
  $("dca-every").onchange = () => { S.dca.every = $("dca-every").value; save(); renderDca(); }; $("dca-from").onchange = () => { if ($("dca-from").value) { S.dca.from = $("dca-from").value; save(); renderDca(); } };
  $("eur").onchange = () => { S.eur = $("eur").checked; save(); render(); renderFx(); if (S.eur) livePrice(); };
  try { if (!localStorage.getItem("simulatore-bitcoin-ok")) { $("intro").showModal(); $("intro").addEventListener("close", () => { try { localStorage.setItem("simulatore-bitcoin-ok","1"); } catch {} }, {once:true}); } } catch {}
  $("cl-add").onclick = addClose; $("closes").addEventListener("change", ev => { if (ev.target.id !== "cl-price" && ev.target.id !== "cl-pct") renderCloses(); });
  const ro = new ResizeObserver(() => { drawDive(); drawSea(); if (capital()) drawValue(); if (MC && !$("report").hidden) drawChart(CANDLES[TF]); }); ro.observe($("cv")); ro.observe($("hero")); ro.observe($("val").parentElement); document.fonts?.ready.then(drawDive); addEventListener("visibilitychange", () => { if (!document.hidden) { livePrice(); liveMarket(); checkVersion(); } }); checkVersion(); setInterval(() => { if (!document.hidden) checkVersion(); }, 300000); addEventListener("pageshow", ev => { if (ev.persisted) { livePrice(); liveMarket(); } });
  livePrice(); liveMarket(); setInterval(() => { if (!document.hidden) livePrice(); }, 10000); setInterval(() => { if (!document.hidden) { liveMarket(); renderAlarm(); if (!busy()) renderReport(); } }, 60000);
})();
/* per le prove automatiche (tests/test_audit.py): solo lettura e calcolo, nessun dato esce dalla pagina */
window.__sim = {get VIEW() { return VIEW; }, closed, addClose, positions, backtest, dca, BYBIT, refresh, get S() { return S; }, setHist: h => { HIST = h; }, setPrice: p => { price = p; }};
}
