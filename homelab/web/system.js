// Speicher & Sicherung, Firewall und Einstellungen – echte Daten vom Dienst, im Demo-Modus Beispielwerte
(() => {
const SYS = window.SYS = {};
const GB = b => b >= 1e12 ? (b/1e12).toFixed(2).replace('.',',')+' TB' : b >= 1e9 ? (b/1e9).toFixed(1).replace('.',',')+' GB' : Math.round(b/1e6)+' MB';
const tage = t => t===null||t===undefined ? '–' : t < 1 ? 'heute' : t < 2 ? 'gestern' : 'vor '+Math.round(t)+' Tagen';
const datum = s => s ? new Date(s*1000).toLocaleString('de-DE',{dateStyle:'medium',timeStyle:'short'}) : '–';
const kopf = (titel, text) => `<header><div><h1>${titel}</h1><p>${text}</p></div><span class="pille">${ECHT?'Echtbetrieb':'Demo · Beispielwerte'}</span></header>`;
const hinweise = h => h&&h.length ? `<div class="hinweis" style="margin:0">${esc(h.join(' · '))}</div>` : '';
const balken = p => `<div class="mess"><div class="balken"><i class="${p>85?'heiss':''}" style="width:${Math.min(100,p||0)}%"></i></div></div>`;
const kachel = (klein, gross, farbe, zusatz) => `<div class="kachel"><small>${klein}</small><b${farbe?` style="color:var(--${farbe})"`:''}>${gross}</b>${zusatz?`<small>${zusatz}</small>`:''}</div>`;
let meldung = '';
const sag = t => { meldung = t; };

// ---------- Speicher & Sicherung ----------
const DEMO_SPEICHER = {platten:[{name:'nvme0n1',modell:'Samsung PM981',groesse:256e9,art:'NVMe',teile:[{name:'nvme0n1p2',groesse:2e9,dateisystem:'vfat',label:'',eingehaengt:['/boot']},{name:'nvme0n1p3',groesse:236e9,dateisystem:'btrfs',label:'',eingehaengt:['/','/home']}]},
  {name:'sda',modell:'Seagate ST1000DM010',groesse:1e12,art:'HDD',teile:[{name:'sda1',groesse:1e12,dateisystem:'ext4',label:'dev',eingehaengt:['/home/peter/Dev']}]}],
  dateisysteme:[{geraet:'/dev/nvme0n1p3',typ:'btrfs',groesse:236e9,belegt:18e9,frei:218e9,pfad:'/',prozent:7.6},{geraet:'/dev/sda1',typ:'ext4',groesse:1e12,belegt:200e9,frei:800e9,pfad:'/home/peter/Dev',prozent:20}],
  docker:[{typ:'Images',anzahl:'4',aktiv:'2',groesse:'1.2GB',freigebbar:'300MB (25%)'},{typ:'Local Volumes',anzahl:'3',aktiv:'2',groesse:'640MB',freigebbar:'0B (0%)'}],
  sicherungen:[{pfad:'/home/peter/Dev/umzug',vorhanden:true,eintraege:416,letzte:Date.now()/1000-86400*2,alter_tage:2}],zeitplaene:[{name:'snapper-cleanup.timer',dienst:'snapper-cleanup.service',zeile:''}],hinweise:[]};
SYS.speicher = {titel:'Speicher & Sicherung', alle:15000, async zeigen(el){
  const d = ECHT ? await api('speicher') : DEMO_SPEICHER;
  const frei = d.dateisysteme.reduce((s,x)=>s+x.frei,0), neu = d.sicherungen.filter(s=>s.vorhanden&&s.alter_tage!==null).sort((a,b)=>a.alter_tage-b.alter_tage)[0];
  const stufe = t => t<=7?['ok','aktuell']:t<=30?['orange','älter']:['fehler','veraltet'];
  const st = neu ? stufe(neu.alter_tage) : ['fehler','keine'];
  el.innerHTML = kopf('Speicher & Sicherung','Platten, Belegung, Docker-Platzbedarf und wie frisch deine Sicherungen sind · nur lesend') + hinweise(d.hinweise) +
  `<div class="kacheln">${kachel('Platten',d.platten.length,'blau',d.platten.map(p=>p.art).join(' · '))}${kachel('Frei insgesamt',GB(frei),'ok')}
   ${kachel('Letzte Sicherung',neu?tage(neu.alter_tage):'keine',st[0],neu?esc(neu.pfad):'Ordner unter Einstellungen wählen')}
   ${kachel('Zeitpläne',d.zeitplaene.length,'blau','Sicherungs-Timer im System')}</div>
  <div class="tafel"><table><thead><tr><th>Platte</th><th>Art</th><th>Größe</th><th>Aufteilung</th></tr></thead><tbody>${d.platten.map(p=>`<tr style="cursor:default"><td><b>${esc(p.name)}</b><small>${esc(p.modell)}</small></td><td>${p.art}</td><td>${GB(p.groesse)}</td>
   <td>${p.teile.map(t=>`<small style="display:inline;margin-right:14px">${esc(t.name)} · ${esc(t.dateisystem||'leer')}${t.label?' „'+esc(t.label)+'“':''}${t.eingehaengt.length?' → '+esc(t.eingehaengt[0])+(t.eingehaengt.length>1?' +'+(t.eingehaengt.length-1):''):''}</small>`).join('')}</td></tr>`).join('')}</tbody></table></div>
  <div class="tafel"><table><thead><tr><th>Eingehängt</th><th>Gerät</th><th>Typ</th><th>Belegung</th><th>Frei</th></tr></thead><tbody>${d.dateisysteme.map(x=>`<tr style="cursor:default"><td><b>${esc(x.pfad)}</b></td><td>${esc(x.geraet)}</td><td>${esc(x.typ)}</td>
   <td style="min-width:200px"><div style="display:flex;gap:10px;align-items:center">${balken(x.prozent)}<span>${String(x.prozent).replace('.',',')} %</span></div></td><td>${GB(x.frei)} von ${GB(x.groesse)}</td></tr>`).join('')}</tbody></table></div>
  ${d.docker?`<div class="tafel"><table><thead><tr><th>Docker</th><th>Anzahl</th><th>Aktiv</th><th>Größe</th><th>Freigebbar</th></tr></thead><tbody>${d.docker.map(x=>`<tr style="cursor:default"><td><b>${esc(x.typ)}</b></td><td>${esc(x.anzahl)}</td><td>${esc(x.aktiv)}</td><td>${esc(x.groesse)}</td><td>${esc(x.freigebbar)}</td></tr>`).join('')}</tbody></table></div>`:''}
  <div class="tafel"><table><thead><tr><th>Sicherungsordner</th><th>Letzte Änderung</th><th>Alter</th><th>Zustand</th><th></th></tr></thead><tbody>${d.sicherungen.map(s=>{ const z = !s.vorhanden?['fehler','nicht gefunden']:s.alter_tage===null?['orange','leer']:stufe(s.alter_tage);
   return `<tr style="cursor:default"><td><b>${esc(s.pfad)}</b>${s.vorhanden?`<small>${s.eintraege} Einträge geprüft</small>`:''}</td><td>${s.vorhanden?datum(s.letzte):'–'}</td><td>${s.vorhanden?tage(s.alter_tage):'–'}</td><td><span class="badge ${z[0]}">${z[1]}</span></td><td></td></tr>`; }).join('')}
   ${d.zeitplaene.map(z=>`<tr style="cursor:default"><td><b>${esc(z.name)}</b><small>löst ${esc(z.dienst)} aus</small></td><td colspan="3"><small style="display:inline">${esc(z.zeile)}</small></td><td><span class="badge blau">Zeitplan</span></td></tr>`).join('')}</tbody></table></div>
  <div style="margin-top:4px"><button data-sys="zu-einstellungen">Sicherungsordner ändern …</button></div>`;
}};

// ---------- Firewall ----------
const DEMO_FW = {dienste:[{name:'ufw',installiert:true,aktiv:true,beim_start:true},{name:'firewalld',installiert:false,aktiv:false,beim_start:false},{name:'nftables',installiert:true,aktiv:false,beim_start:false}],
  ports:[{protokoll:'tcp',port:22,bereich:'alle',wer:'alle Adressen · die Firewall entscheidet, ob es durchkommt',adresse:'0.0.0.0',programme:['sshd'],dienst:'SSH'},{protokoll:'tcp',port:631,bereich:'lokal',wer:'nur dieser Rechner',adresse:'127.0.0.1',programme:['cupsd'],dienst:'Druckdienst (CUPS)'}],
  regeln:'',offen:1,wirksam:['ufw'],hinweise:[],ufw_schaltbar:true};
let fwRegeln = '';
SYS.firewall = {titel:'Firewall', alle:10000, async zeigen(el){
  const d = ECHT ? await api('firewall') : DEMO_FW;
  const lokal = d.ports.filter(p=>p.bereich==='lokal').length, ufw = d.dienste.find(x=>x.name==='ufw');
  const farbe = {alle:'orange', netz:'blau', multicast:'dim', lokal:'ok'}, text = {alle:'alle Adressen', netz:'ein Netz', multicast:'Multicast', lokal:'nur lokal'};
  el.innerHTML = kopf('Firewall','Was schützt diesen Rechner, und welche Ports hören auf das Netz · Ein/Aus fragt per polkit nach deinem Passwort') + hinweise([meldung,...d.hinweise].filter(Boolean)) +
  `<div class="kacheln">${kachel('Schutz',d.wirksam.length?esc(d.wirksam.join(', ')):'keine',d.wirksam.length?'ok':'fehler',d.wirksam.length?'läuft':'es läuft keine Firewall')}
   ${kachel('Ports auf allen Adressen',d.offen,'orange','die Firewall entscheidet, was durchkommt')}${kachel('Nur lokal',lokal,'ok','von außen nicht erreichbar')}${kachel('Ports gesamt',d.ports.length,'blau')}</div>
  <div class="tafel" style="padding:12px 16px"><div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">${d.dienste.map(x=>`<span class="badge ${x.aktiv?'ok':x.installiert?'dim':'dim'}">${esc(x.name)} · ${x.aktiv?'aktiv':x.installiert?'aus':'nicht installiert'}${x.installiert&&x.beim_start?' · beim Start':''}</span>`).join('')}
   <span style="margin-left:auto;display:flex;gap:8px">${d.ufw_schaltbar?`<button data-sys="fw-regeln">Regeln anzeigen</button><button class="${ufw&&ufw.aktiv?'':'voll'}" data-sys="fw-schalten" data-an="${ufw&&ufw.aktiv?'0':'1'}">${ufw&&ufw.aktiv?'ufw ausschalten':'ufw einschalten'}</button>`:''}</span></div>
   ${fwRegeln?`<pre style="margin-top:10px;background:#16181d;color:#e7e8ec;border-radius:8px;padding:10px 12px;max-height:240px;overflow:auto;font:12px/1.5 monospace;user-select:text">${esc(fwRegeln)}</pre>`:''}</div>
  <div class="tafel"><table><thead><tr><th>Erreichbar für</th><th>Port</th><th>Dienst</th><th>Programm</th><th>Adresse</th></tr></thead><tbody>${d.ports.map(p=>`<tr style="cursor:default"><td><span class="badge ${farbe[p.bereich]||'dim'}">${text[p.bereich]||p.bereich}</span></td>
   <td><b>${p.port}</b> <small style="display:inline">${p.protokoll}</small></td><td>${esc(p.dienst||'–')}</td><td>${esc(p.programme.join(', ')||'–')}</td><td><small style="display:inline">${esc(p.adresse||'alle')}</small></td></tr>`).join('')}</tbody></table></div>`;
}};

// ---------- Einstellungen ----------
const DEMO_EIN = {takt:3,geraete:true,suche:true,libvirt:'qemu:///system',design:'dunkel',sicherungsordner:[],libvirt_env:false};
function anwenden(e){
  window.HLTAKT = e.takt;
  const hell = e.design==='hell', r = document.documentElement;
  if(r.classList.contains('hell') !== hell){ r.classList.toggle('hell', hell); const l=document.querySelector('#logo'), t=document.querySelector('#thema');
    if(l) l.src = hell?'logo-blau.png':'logo-hell.png'; if(t) t.textContent = hell?'☾ Dunkles Design':'☀ Helles Design'; }
}
SYS.einstellungen = {titel:'Einstellungen', async zeigen(el){
  const e = ECHT ? await api('einstellungen') : DEMO_EIN;
  el.innerHTML = kopf('Einstellungen','Gelten sofort und bleiben gespeichert (~/.config/visual-death-homelab/)') +
  `<div class="tafel" style="padding:16px 20px"><form id="einForm" style="display:grid;grid-template-columns:260px 1fr;gap:16px 20px;align-items:center;user-select:text">
   <label>Aktualisierungstakt<br><small style="color:var(--dim)">wie oft Listen und Auslastung neu geladen werden</small></label>
   <select name="takt" style="max-width:360px">${[1,2,3,5,10,30,60].map(v=>`<option value="${v}"${e.takt===v?' selected':''}>${v} Sekunde${v>1?'n':''}</option>`).join('')}</select>
   <label>Geräteerkennung<br><small style="color:var(--dim)">Rechner, Drucker und Handys im Heimnetz anzeigen (nur passiv)</small></label>
   <label style="display:flex;gap:8px;align-items:center"><input type="checkbox" name="geraete"${e.geraete?' checked':''}> im Netzplan zeigen</label>
   <label style="display:flex;gap:8px;align-items:center;margin-top:6px"><input type="checkbox" name="suche"${e.suche?' checked':''}> aktiv suchen (ein Ping an jede Adresse im eigenen Netz, höchstens 1× pro Minute)</label>
   <label>Proxmox &amp; Dashboard<br><small style="color:var(--dim)">SSH-Name: VM- und Container-Listen vom Proxmox-Host. Mit Container-Nummer zusätzlich Anbindung (WLAN/LAN, Mbit/s) und System der Geräte vom Päffgen-Dashboard; die Zugangsdaten bleiben im Container</small></label>
   <span style="display:flex;gap:8px;align-items:center;flex-wrap:wrap"><input name="dash_ssh" value="${(e.dashboard_ssh||'').replace(/[^A-Za-z0-9_.@-]/g,'')}" placeholder="SSH-Name, z. B. pve" style="width:200px"> Container <input name="dash_ct" type="number" min="0" value="${e.dashboard_ct||''}" placeholder="102" style="width:90px"> <small style="color:var(--dim)">leer = aus</small></span>
   <label>Quelle der virtuellen Maschinen<br><small style="color:var(--dim)">${e.libvirt_env?'Die Umgebungsvariable HOMELAB_LIBVIRT ist gesetzt und geht vor.':'System = libvirtd, Benutzer-Sitzung = VMs, die unter deinem Konto laufen'}</small></label>
   <select name="libvirt" style="max-width:360px"${e.libvirt_env?' disabled':''}><option value="qemu:///system"${e.libvirt==='qemu:///system'?' selected':''}>System (qemu:///system)</option><option value="qemu:///session"${e.libvirt==='qemu:///session'?' selected':''}>Benutzer-Sitzung (qemu:///session)</option></select>
   <label>Design</label>
   <select name="design" style="max-width:360px"><option value="dunkel"${e.design==='dunkel'?' selected':''}>Dunkel</option><option value="hell"${e.design==='hell'?' selected':''}>Hell</option></select>
   <label>Sicherungsordner<br><small style="color:var(--dim)">ein Pfad pro Zeile; Speicher & Sicherung zeigt, wie frisch sie sind</small></label>
   <textarea name="ordner" rows="4" style="width:100%;max-width:560px;font:12px monospace;background:var(--feld);color:var(--text);border:1px solid var(--rand);border-radius:8px;padding:8px" placeholder="/home/peter/Dev/umzug">${esc(e.sicherungsordner.join('\n'))}</textarea>
   <span></span><span style="display:flex;gap:10px;align-items:center"><button class="voll" type="submit">Speichern</button><button type="button" data-sys="ein-standard">Auf Standard</button><small id="einMeld" style="color:var(--dim)"></small></span></form></div>
  <div class="tafel" style="padding:14px 20px;line-height:1.7"><b>Über</b><br><small style="display:inline">Visual Death HomeNet · Geräteerkennung, Netzplan, Übersicht, Speicher & Sicherung, Firewall</small></div>`;
  const f = el.querySelector('#einForm');
  f.onsubmit = async ev => { ev.preventDefault(); const m = el.querySelector('#einMeld'), w = new FormData(f);
    const neu = {takt:+w.get('takt'), geraete:w.has('geraete'), suche:w.has('suche'), design:w.get('design'), dashboard_ssh:String(w.get('dash_ssh')||'').trim(), dashboard_ct:+(w.get('dash_ct')||0), sicherungsordner:String(w.get('ordner')||'').split('\n').map(s=>s.trim()).filter(Boolean)};
    if(!e.libvirt_env) neu.libvirt = w.get('libvirt');
    try{ const r = ECHT ? await api('einstellungen', neu) : {...DEMO_EIN, ...neu}; anwenden(r); m.style.color='var(--ok)'; m.textContent='Gespeichert.';
      if(ECHT && typeof laden==='function') laden(); }catch(x){ m.style.color='var(--fehler)'; m.textContent='⛔ '+x.message; } };
}};

// ---------- Klicks der drei Seiten ----------
document.querySelector('#liste').addEventListener('click', async ev => {
  const b = ev.target.closest('[data-sys]'); if(!b) return; const a = b.dataset.sys;
  if(a==='zu-einstellungen') return document.querySelector('aside a[data-seite="einstellungen"]').click();
  if(a==='ein-standard'){ const f=document.querySelector('#einForm'); f.takt.value=3; f.geraete.checked=true; f.suche.checked=true; f.design.value='dunkel'; f.ordner.value=''; f.dash_ssh.value=''; f.dash_ct.value=''; if(!f.libvirt.disabled) f.libvirt.value='qemu:///system'; return; }
  if(a==='fw-regeln'){ if(!ECHT){ fwRegeln='Demo: hier stünden die Regeln von ufw.'; return SYS.firewall.zeigen(document.querySelector('#liste')); }
    try{ sag('Passwort wird abgefragt …'); await SYS.firewall.zeigen(document.querySelector('#liste')); fwRegeln = (await api('firewall/regeln',{})).text; sag(''); }catch(x){ sag('⛔ '+x.message); }
    return SYS.firewall.zeigen(document.querySelector('#liste')); }
  if(a==='fw-schalten'){ const an = b.dataset.an==='1';
    if(!confirm(an?'Firewall (ufw) einschalten?':'Firewall (ufw) ausschalten? Der Rechner ist danach im Netz ungeschützt.')) return;
    if(!ECHT){ sag('Demo: hier würde jetzt wirklich geschaltet.'); return SYS.firewall.zeigen(document.querySelector('#liste')); }
    try{ sag('Passwort wird abgefragt …'); await SYS.firewall.zeigen(document.querySelector('#liste')); sag((await api('firewall/schalten',{an})).meldung); }catch(x){ sag('⛔ '+x.message); }
    return SYS.firewall.zeigen(document.querySelector('#liste')); }
});
if(ECHT) api('einstellungen').then(anwenden).catch(()=>{});

// ---------- Selbstupdate ----------
const knopfUpdate = document.createElement('button');
knopfUpdate.className = 'voll'; knopfUpdate.hidden = true; knopfUpdate.style.margin = '10px 0 0';
document.querySelector('.stat').after(knopfUpdate);
async function updateSuchen(){
  const s = await api('update'), v = document.querySelector('aside button[disabled]');
  if(v) v.textContent = 'Version '+s.version;
  knopfUpdate.hidden = !s.neu; knopfUpdate.textContent = '⬆ Update '+s.neu+' installieren';
}
knopfUpdate.onclick = async () => {
  knopfUpdate.disabled = true; knopfUpdate.textContent = 'Update läuft …';
  try{ const r = await api('update/einspielen', {});
    knopfUpdate.textContent = r.neustart ? 'HomeNet startet neu …' : 'Fertig – bitte neu starten'; }
  catch(f){ knopfUpdate.disabled = false; knopfUpdate.textContent = '⛔ Nochmal versuchen'; knopfUpdate.title = f.message; }
};
if(ECHT){ updateSuchen().catch(()=>{}); setInterval(()=>updateSuchen().catch(()=>{}), 3600e3); }
})();
