// Systemmonitor: alle zwei Sekunden neu, die Verläufe reichen zwei Minuten zurück.
const BLAU = '#5aa0e6', PUNKTE = 60, verlauf = {}, zeiger = {};
const zone = p => p > 95 ? ROT : p > 80 ? ORANGE : GRUEN;
const merken = (name, wert) => { const v = verlauf[name] || (verlauf[name] = []); v.push(wert); if(v.length > PUNKTE) v.shift(); return v; };
const rate = b => b >= 1048576 ? (b/1048576).toFixed(1).replace('.',',')+' MB/s' : Math.round(b/1024)+' KB/s';
const dauer = s => { const t = Math.floor(s/86400), h = Math.floor(s%86400/3600), m = Math.floor(s%3600/60); return (t?t+' T ':'') + h+' h '+m+' min'; };

// Verlaufslinie(n) mit gemeinsamer Achse; unter dem Mauszeiger steht der Wert von damals.
function kurve(id, reihen, hoechst, zeige){
  const b = 600, h = 90, max = hoechst || Math.max(1, ...reihen.flatMap(r => r.werte)) * 1.1;
  const x = (i, n) => b - (n-1-i) * b/(PUNKTE-1), y = w => h - 2 - Math.min(1, w/max) * (h-8);
  const linien = reihen.map(r => `<polyline fill="none" stroke="${r.farbe}" stroke-width="2" vector-effect="non-scaling-stroke" points="${r.werte.map((w,i)=>x(i,r.werte.length).toFixed(1)+','+y(w).toFixed(1)).join(' ')}"/>`).join('');
  let marke = '', stand = `bis ${zeige(max)}`;
  const n = reihen[0].werte.length;
  if(zeiger[id] !== undefined && n > 1){
    const i = Math.max(0, Math.min(n-1, Math.round(n-1 - (1-zeiger[id])*(PUNKTE-1))));
    marke = `<line x1="${x(i,n)}" x2="${x(i,n)}" y1="0" y2="${h}" stroke="#9a9eab" stroke-width="1" vector-effect="non-scaling-stroke"/>`;
    stand = `vor ${(n-1-i)*2} s: ` + reihen.map(r => (r.name ? r.name+' ' : '') + zeige(r.werte[i])).join(' · ');
  }
  const legende = reihen.length > 1 ? reihen.map(r => `<span><i style="background:${r.farbe}"></i>${r.name}</span>`).join('') : '';
  return `<div class="kurve"><svg data-kurve="${id}" viewBox="0 0 ${b} ${h}" preserveAspectRatio="none">
    <line x1="0" x2="${b}" y1="${h-1}" y2="${h-1}" stroke="#383b47"/><line x1="0" x2="${b}" y1="${y(max/2)}" y2="${y(max/2)}" stroke="#383b47" stroke-dasharray="3 6"/>
    ${linien}${marke}</svg><div class="legende d">${legende}<span style="margin-left:auto">${stand}</span></div></div>`;
}
const balken = (anteil, farbe) => `<div class="balken"><i style="width:${Math.max(0,Math.min(100,anteil))}%;background:${farbe}"></i></div>`;
const karteM = (titel, neben, inhalt, kl='') => `<div class="k ${kl}"><h2>${titel}<small>${neben}</small></h2>${inhalt}</div>`;

function monitorBauen(m){
  const c = m.cpu, s = m.speicher, ram = s.gesamt ? 100*s.belegt/s.gesamt : 0;
  const fakten = [[c.modell, `${m.kerne.length} Threads`], [c.ghz ? c.ghz.toFixed(2).replace('.',',')+' GHz' : '–', `Takt, Boost bis ${c.max ? String(c.max).replace('.',',') : '?'} GHz`],
    [c.boost === null ? '–' : c.boost ? 'an' : 'aus', 'Boost'], [esc(c.regler || '–'), 'Regler'], [m.last.join(' / '), 'Last 1 / 5 / 15 min'], [dauer(m.laufzeit), 'läuft seit'], [esc(m.kernel), 'Kernel']];
  const kopf = `<div class="k ganz fakten">${fakten.map(([w,t]) => `<div><b>${esc(w)}</b><span class="d">${t}</span></div>`).join('')}
    ${m.schalter ? `<div><span>${schalter('leistung', c.regler==='performance')}</span><span class="d">Volle Leistung</span></div>` : ''}</div>`;

  const kerne = `<div class="kerne">${m.kerne.map((k,i) => `<div><span>${k.last}%</span><div class="saeule"><i style="height:${k.last}%;background:${zone(k.last)}"></i></div><b>${i}</b><span class="d">${k.ghz ? k.ghz.toFixed(1).replace('.',',') : '–'}</span></div>`).join('')}</div>`;
  const prozessor = karteM('Prozessor', `${c.last} % · GHz je Thread`, (c.ghz ? `<div><b class="takt" style="color:${zone(100*c.ghz/c.max)}">${c.ghz.toFixed(2).replace('.',',')} GHz</b> <span class="d">gerade, im Mittel</span></div>` : '') + kerne + kurve('cpu', [{werte: merken('cpu', c.last), farbe: BLAU}], 100, w => Math.round(w)+' %'), 'zwei');

  const temp = karteM('Temperaturen', '°C', m.temperaturen.map(t => `<div class="z"><span style="width:90px">${t.name}</span>${balken(100*t.grad/t.grenze, zone(100*t.grad/t.grenze))}<b style="width:48px;text-align:right">${t.grad} °C</b></div>`).join('') || '<div class="d">Keine Fühler gefunden</div>');

  const speicher = karteM('Arbeitsspeicher', `${GB(s.gesamt)}`, `<div class="gross" style="color:${zone(ram)}">${Math.round(ram)} % <small>${GB(s.belegt)} belegt · davon Puffer frei: ${GB(s.cache)}</small></div>
    ${balken(ram, zone(ram))}<div class="z"><span class="d">Auslagerung</span><span class="d">${GB(s.swap)} von ${GB(s.swap_gesamt)}</span></div>${balken(s.swap_gesamt ? 100*s.swap/s.swap_gesamt : 0, zone(s.swap_gesamt ? 100*s.swap/s.swap_gesamt : 0))}
    ${kurve('ram', [{werte: merken('ram', ram), farbe: BLAU}], 100, w => Math.round(w)+' %')}`);

  const netz = karteM('Netzwerk', 'echte Karten', m.netz.map(n => `<div class="z"><span>${esc(n.name)}</span><span><span style="color:${BLAU}">↓ ${rate(n.rein)}</span> &nbsp; <span style="color:${ORANGE}">↑ ${rate(n.raus)}</span></span></div>
    ${kurve('n-'+n.name, [{name:'↓', werte: merken('nr-'+n.name, n.rein), farbe: BLAU}, {name:'↑', werte: merken('na-'+n.name, n.raus), farbe: ORANGE}], 0, rate)}`).join(''));

  const platten = karteM('Platten', 'Durchsatz', m.platten.map(p => `<div class="z"><span>${esc(p.name)} <span class="d">${esc(p.modell)}</span></span><span><span style="color:${BLAU}">${rate(p.rein)}</span> &nbsp; <span style="color:${ORANGE}">${rate(p.raus)}</span></span></div>
    ${kurve('p-'+p.name, [{name:'lesen', werte: merken('pr-'+p.name, p.rein), farbe: BLAU}, {name:'schreiben', werte: merken('pa-'+p.name, p.raus), farbe: ORANGE}], 0, rate)}`).join(''));

  const liste = (titel, zeilen, wert) => karteM(titel, 'größte zuerst', `<table>${zeilen.map(p => `<tr><td>${esc(p.name)}${p.anzahl>1 ? ` <span class="d">× ${p.anzahl}</span>` : ''}</td><td>${wert(p)}</td></tr>`).join('') || '<tr><td class="d">wird gemessen …</td></tr>'}</table>`);
  return kopf + prozessor + temp + speicher + netz + platten
    + liste('Fresser: Prozessor', m.prozesse.cpu, p => p.cpu.toFixed(1).replace('.',',')+' %') + liste('Fresser: Speicher', m.prozesse.ram, p => GB(p.ram));
}

async function monitor(){
  const e = $('#monitor'); if(e.hidden || document.hidden) return;
  try{ const m = await api('monitor'); e.innerHTML = monitorBauen(m); }
  catch(f){ e.innerHTML = `<div class="k ganz"><div class="f">${esc(f.message)}</div></div>`; }
}
document.addEventListener('mousemove', e => { const s = e.target.closest && e.target.closest('svg[data-kurve]'); for(const k in zeiger) if(!s || k !== s.dataset.kurve) delete zeiger[k];
  if(s){ const r = s.getBoundingClientRect(); zeiger[s.dataset.kurve] = (e.clientX - r.left)/r.width; } });
setInterval(monitor, 2000);
