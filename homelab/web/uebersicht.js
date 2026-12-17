// Übersicht aller virtuellen Maschinen und Container: Auslastung, Start/Stopp, Verlauf, Protokoll
(() => {
const MB = b => b >= 1073741824 ? (b/1073741824).toFixed(1).replace('.',',')+' GB' : Math.round(b/1048576)+' MB';
const TITEL = {alle:'Übersicht', VM:'Virtuelle Maschinen', Container:'Container', Docker:'Docker'};
const liste = document.querySelector('#liste'), netzseite = document.querySelector('main:not(#liste)');
let sysGezeigt = null, sysZeit = 0;
let seite = null, daten = null, wahl = null, protokoll = '', vorherTicks = null, cpuRechner = null, meldung = '', uhr = null;
const verlauf = {};
// Beispielwerte, wenn die Seite ohne Dienst geöffnet wird
const gast = (name,art,laeuft,cpu,ram,max,ip,netz,info) => ({id:name, name, art, laeuft, cpu:laeuft?cpu:null, ram:laeuft?ram*1048576:0, ram_max:max*1048576, ip:laeuft?ip:'', netze:[netz], info,
  ports: art==='Docker'?['8080→80/tcp']:[], gestartet: laeuft&&art==='Docker'?new Date(Date.now()-7.5*3600e3).toISOString():''});
const seit = iso => { if(!iso) return '–'; const m = Math.max(0, Math.round((Date.now()-new Date(iso))/60000)); return m<60 ? m+' Min.' : m<2880 ? Math.floor(m/60)+' Std. '+(m%60)+' Min.' : Math.floor(m/1440)+' Tage'; };
function demo(){
  const w = x => Math.max(0, x*(.7+Math.random()*.6));
  return {hinweise:[], rechner:{name:'itlab-server', kerne:8, ram:9.4*1073741824, ram_max:16*1073741824, cpu:w(18)}, gaeste:[
    gast('Reverse-Proxy','Container',true,w(4),210,512,'10.0.30.10','DMZ','Alpine'), gast('AdGuard (DNS)','Container',true,w(1),180,512,'10.0.10.2','Heimnetz','Debian'),
    gast('Nextcloud','Docker',true,w(12),890,2048,'10.0.10.20','Heimnetz','nextcloud:stable'), gast('PostgreSQL','Container',true,w(7),640,2048,'10.0.10.5','Heimnetz','Debian'),
    gast('Home Assistant','VM',true,w(9),1850,4096,'10.0.20.10','Smart Home','2 vCPU'), gast('Windows-Test','VM',false,0,0,6144,'','Heimnetz','4 vCPU')]};
}
const balken = (p, text) => `<div class="mess">${text}<div class="balken"><i class="${p>75?'heiss':''}" style="width:${Math.min(100,p||0)}%"></i></div></div>`;
const kurve = (werte, max, farbe) => { const n=60, p=werte.map((v,i)=>`${((i+n-werte.length)/(n-1)*300).toFixed(1)},${(86-Math.min(1,v/max)*80).toFixed(1)}`).join(' '); return `<svg viewBox="0 0 300 90" preserveAspectRatio="none"><polyline points="${p}" fill="none" stroke="${farbe}" stroke-width="2" vector-effect="non-scaling-stroke"/></svg>`; };
function statuskarte(){
  const r = daten.rechner, k = document.querySelector('.stat'); if(!k) return;
  const c = cpuRechner===null?0:cpuRechner;
  k.innerHTML = `<b>${esc(r.name)}</b>${ECHT?'Dieser Rechner':'Demo-Server'}<div>CPU ${Math.round(c)} %</div><div class="balken"><i style="width:${c}%"></i></div><div>RAM ${MB(r.ram)} / ${MB(r.ram_max)}</div><div class="balken"><i style="width:${r.ram/r.ram_max*100}%"></i></div>`;
}
function zeigen(){
  if(!daten || !seite || (window.SYS && SYS[seite])) return;
  const passt = x => seite==='alle' || (seite==='Container' ? x.art==='Container'||x.art==='Docker' : seite==='Docker' ? x.art==='Docker'&&x.laeuft : x.art===seite);
  const g = daten.gaeste.filter(passt), an = g.filter(x=>x.laeuft), r = daten.rechner;
  const alt = liste.querySelector('pre'), unten = alt ? alt.scrollTop : 0, hoch = liste.scrollTop;
  const knopf = (x,a,t,titel) => `<button data-id="${esc(x.id)}" data-aktion="${a}" title="${titel}">${t}</button>`;
  const w = daten.gaeste.find(x=>x.id===wahl);
  const knopfNeu = {VM:['vm','+ Neue VM'], Container:['container','+ Neuer Container']}[seite];
  const fremd = {VM:/^Docker:/, Container:g.length?/^Docker:/:null, Docker:/^(Virtuelle Maschinen:|Proxmox)/}[seite];
  const hinweise = daten.hinweise.filter(h=>!fremd || !fremd.test(h));
  const hier = an.filter(x=>!x.fern);  // Proxmox-Gäste stecken schon im RAM ihrer VM
  liste.innerHTML = `<header><div><h1>${TITEL[seite]}</h1><p>${seite==='Docker'?'Alle laufenden Container auf einen Blick · Zeile anklicken für Verlauf und Protokoll':'Zeile anklicken für Verlauf und Protokoll'}</p></div>
  ${knopfNeu?`<button class="voll" data-neu-art="${knopfNeu[0]}" style="margin-left:auto">${knopfNeu[1]}</button>`:''}<span class="pille"${knopfNeu?' style="margin-left:0"':''}>${ECHT?'Echtbetrieb':'Demo · ändert nichts am System'}</span></header>
  ${meldung||hinweise.length?`<div class="hinweis" style="margin:0">${esc([meldung,...hinweise].filter(Boolean).join(' · '))}</div>`:''}
  <div class="kacheln"><div class="kachel"><small>Laufen</small><b style="color:var(--ok)">${an.length}<small> von ${g.length}</small></b></div>
   <div class="kachel"><small>CPU des Rechners · ${r.kerne} Kerne</small><b>${cpuRechner===null?'–':Math.round(cpuRechner)+' %'}</b><div class="balken"><i style="width:${cpuRechner||0}%"></i></div></div>
   <div class="kachel"><small>Arbeitsspeicher</small><b>${MB(r.ram)}</b><div class="balken"><i style="width:${r.ram/r.ram_max*100}%"></i></div><small>von ${MB(r.ram_max)}</small></div>
   <div class="kachel"><small>Davon in Gästen</small><b style="color:var(--blau)">${MB((hier.length?hier:an).reduce((s,x)=>s+x.ram,0))}</b></div></div>
  <div class="tafel"><table><thead><tr><th>Name</th>${seite==='Docker'?'<th>Läuft seit</th><th>Ports</th>':'<th>Art</th>'}<th>CPU</th><th>RAM</th><th>Netz</th><th>Adresse</th><th></th></tr></thead><tbody>
  ${g.map(x=>`<tr data-wahl="${esc(x.id)}" class="${x.id===wahl?'wahl':''}"><td><span class="punkt ${x.laeuft?'an':''}"></span><b>${esc(x.name)}</b><small>${esc(x.info)}</small></td>${seite==='Docker'?`<td>${esc(seit(x.gestartet))}${x.neustarts?`<small>${x.neustarts}× neu gestartet</small>`:''}</td><td>${esc((x.ports||[]).join(', ')||'–')}</td>`:`<td>${esc(x.art)}</td>`}
   <td>${balken(x.cpu, x.cpu===null?'–':x.cpu.toFixed(1).replace('.',',')+' %')}</td><td>${balken(x.ram_max?x.ram/x.ram_max*100:0, x.laeuft?MB(x.ram)+(x.ram_max?' / '+MB(x.ram_max):''):'–')}</td>
   <td>${esc(x.netze.join(', '))}</td><td>${esc(x.ip||'–')}</td><td style="text-align:right">${x.laeuft?knopf(x,'neustart','⟳','Neu starten')+knopf(x,'stopp','■','Herunterfahren')+(x.art==='VM'&&!x.fern?`<button data-anzeige="${esc(x.id)}" title="Bildschirm öffnen">Anzeige</button>`+knopf(x,'aus','⏻','Sofort ausschalten'):''):knopf(x,'start','▶','Starten')}</td></tr>`).join('') || `<tr><td colspan="8" style="color:var(--dim)">${seite==='Docker'?'Gerade läuft kein Container.':'Hier ist noch nichts.'}</td></tr>`}
  </tbody></table></div>
  ${w&&g.includes(w)?`<div class="tafel" id="einzeln"><h2>${esc(w.name)}</h2><div><small class="i">CPU in den letzten Minuten</small>${kurve((verlauf[w.id]||[]).map(v=>v[0]),100,'var(--orange)')}</div><div><small class="i">Arbeitsspeicher</small>${kurve((verlauf[w.id]||[]).map(v=>v[1]),w.ram_max||1,'var(--blau)')}</div>${w.art==='Docker'?`<pre>${(protokoll||'Noch keine Ausgaben.').replace(/\n$/,'').split('\n').map(z=>`<span>${esc(z)}</span>`).join('')}</pre>`:''}</div>`:''}`;
  liste.scrollTop = hoch; const neu = liste.querySelector('pre'); if(neu) neu.scrollTop = unten || neu.scrollHeight;
}
async function holen(){
  try{
    daten = ECHT ? await api('uebersicht') : demo();
    const t = daten.rechner.cpu_ticks;
    if(t){ if(vorherTicks){ const g=t[0]-vorherTicks[0], l=t[1]-vorherTicks[1]; if(g>0) cpuRechner=100*(1-l/g); } vorherTicks=t; } else cpuRechner = daten.rechner.cpu;
    for(const x of daten.gaeste){ (verlauf[x.id] ||= []).push([x.cpu||0, x.ram]); if(verlauf[x.id].length>60) verlauf[x.id].shift(); }
    if(wahl){ const x=daten.gaeste.find(x=>x.id===wahl); protokoll = x?.art==='Docker' ? (ECHT ? (await api('protokoll?id='+encodeURIComponent(wahl))).text : 'Starting web server …\nListening on port 80\nCron: background jobs finished\n') : ''; }
    statuskarte(); zeigen();
  }catch(e){ meldung = '⛔ '+e.message; zeigen(); }
}
async function takt(){ clearTimeout(uhr); if(ECHT||seite) await holen();
  const sp = window.SYS && SYS[seite];  // Speicher, Firewall, Einstellungen: eigene Seiten (system.js)
  if(sp && (sysGezeigt!==seite || (sp.alle && Date.now()-sysZeit > sp.alle))){ sysGezeigt = seite; sysZeit = Date.now();
    try{ await sp.zeigen(liste); }catch(e){ liste.innerHTML = `<header><div><h1>${esc(sp.titel)}</h1></div></header><div class="hinweis" style="margin:0">⛔ ${esc(e.message)}</div>`; } }
  uhr = setTimeout(takt, (window.HLTAKT||3)*1000); }
liste.addEventListener('click', async e => {
  const nn = e.target.closest('[data-neu-art]'); if(nn) return window.homelabNeu(nn.dataset.neuArt);
  const an_ = e.target.closest('[data-anzeige]');
  if(an_){ if(!ECHT){ meldung='Demo: hier würde der Bildschirm der VM aufgehen.'; return zeigen(); }
    try{ await api('anzeige',{id:an_.dataset.anzeige}); meldung=''; }catch(f){ meldung='⛔ '+f.message; } return zeigen(); }
  const b = e.target.closest('[data-aktion]');
  if(b){ const x = daten.gaeste.find(g=>g.id===b.dataset.id), a = b.dataset.aktion;
    if(a!=='start' && !confirm(`${x.name}: ${b.title}?`)) return;
    if(!ECHT){ meldung = 'Demo: hier würde jetzt wirklich geschaltet.'; return zeigen(); }
    try{ meldung = `${x.name}: ${b.title} …`; zeigen(); await api('aktion',{id:x.id, aktion:a}); meldung=''; }catch(f){ meldung='⛔ '+f.message; }
    return takt(); }
  const z = e.target.closest('[data-wahl]'); if(z){ wahl = wahl===z.dataset.wahl?null:z.dataset.wahl; protokoll=''; takt(); }
});
document.querySelectorAll('aside a[data-seite]').forEach(a => a.onclick = () => {
  document.querySelectorAll('aside a').forEach(x=>x.classList.toggle('an', x===a));
  const netz_ = a.dataset.seite==='netz'; seite = netz_?null:a.dataset.seite; meldung=''; wahl=null; sysGezeigt = null;
  netzseite.hidden = !netz_; liste.hidden = netz_;
  if(!netz_ && !(window.SYS && SYS[seite])){ if(daten) zeigen(); else liste.innerHTML = `<header><div><h1>${TITEL[seite]}</h1><p>Lädt …</p></div></header>`; }
  if(netz_){ if(ECHT && !aenderungen().l.length) laden(); anpassen(); } else takt();
});
if(ECHT) takt();
window.homelabLaden = takt;
})();
