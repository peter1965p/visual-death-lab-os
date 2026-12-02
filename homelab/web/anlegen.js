// Neue VM / neuer Container anlegen: Formular, Eignungsprüfung beim Tippen, Anlegen im Hintergrund
(() => {
const dlg = document.createElement('dialog');
dlg.id = 'neu';
document.body.appendChild(dlg);
const sty = document.createElement('style');
sty.textContent = `
#neu{width:min(680px,94vw);max-height:92vh;overflow:auto;user-select:text}
#neu .raster{display:grid;grid-template-columns:150px 1fr;gap:8px 12px;align-items:center;margin:12px 0}
#neu label{color:var(--dim)}#neu input,#neu select,#neu textarea{background:var(--feld);color:var(--text);border:1px solid var(--rand);border-radius:6px;padding:6px 9px;font:inherit;width:100%}
#neu textarea{min-height:54px;resize:vertical;font-family:"JetBrains Mono","DejaVu Sans Mono",monospace;font-size:12px}
#neu small.h{grid-column:2;color:var(--dim);margin-top:-4px}
#neu .pruef{border:1px solid var(--rand);border-radius:10px;padding:6px 12px;margin:10px 0;background:var(--feld)}
#neu .pruef div{padding:5px 0;display:flex;gap:10px;border-top:1px solid var(--rand)}#neu .pruef div:first-child{border-top:0}
#neu .pruef i{font-style:normal;font-weight:700;width:16px;flex:none}#neu .pruef b{width:150px;flex:none}
#neu .ok i{color:var(--ok)}#neu .warn i{color:var(--orange)}#neu .fehler i{color:var(--fehler)}#neu .fehler span{color:var(--fehler)}
#neu .stand{padding:12px;border-radius:10px;background:var(--okbg);color:var(--ok);margin:10px 0}#neu .stand.fehler{background:var(--warnbg);color:var(--fehler)}
`;
document.head.appendChild(sty);

const VORLAGEN = {
  '': {image: '', ports: '', umgebung: '', hinweis: ''},
  nginx: {name: 'web', image: 'nginx:stable', ports: '8080:80', umgebung: '', hinweis: 'Webserver. Erreichbar unter http://localhost:8080.'},
  postgres: {name: 'datenbank', image: 'postgres:17', ports: '5432:5432', umgebung: 'POSTGRES_PASSWORD=', hinweis: 'Bitte hinter POSTGRES_PASSWORD= ein Kennwort eintragen, sonst startet der Container nicht.'},
  redis: {name: 'cache', image: 'redis:7', ports: '6379:6379', umgebung: '', hinweis: 'Schneller Zwischenspeicher.'},
  adguard: {name: 'adguard', image: 'adguard/adguardhome', ports: '3000:3000, 53:53/tcp, 53:53/udp', umgebung: '', hinweis: 'DNS-Filter. Einrichtung unter http://localhost:3000.'},
};
const zeilen = t => t.split(/[\n,]/).map(z => z.trim()).filter(Boolean);
const ICON = {ok: '✓', warn: '!', fehler: '✕'};
let art = null, zaehler = 0, uhr = null, moeglich = false, beschaeftigt = false, netzeVM = [];

const feld = id => dlg.querySelector('#f_' + id);
function anfrage(){
  if(art === 'vm') return {name: feld('name').value, cpu: feld('cpu').value, ram_mb: Math.round(parseFloat(feld('ram').value.replace(',', '.')) * 1024) || 0,
    platte_gb: feld('platte').value, iso: feld('iso').value, netz: feld('netz').value};
  return {name: feld('name').value, image: feld('image').value, ports: zeilen(feld('ports').value), umgebung: zeilen(feld('umgebung').value.replace(/,/g, '\n')),
    netz: feld('netz').value, ram_mb: feld('ram').value, neustart: feld('neustart').checked};
}
function ergebnisZeigen(erg){
  moeglich = erg.moeglich;
  dlg.querySelector('#pruef').innerHTML = erg.punkte.map(p => `<div class="${p.stufe}"><i>${ICON[p.stufe]}</i><b>${esc(p.titel)}</b><span>${esc(p.text)}</span></div>`).join('');
  dlg.querySelector('#ja_neu').disabled = !moeglich || beschaeftigt;
}
async function pruefen(){
  const mein = ++zaehler;
  dlg.querySelector('#pruef').innerHTML = '<div><i>…</i><span>Der Rechner wird geprüft …</span></div>';
  try{
    const erg = ECHT ? await api(art + '/pruefen', anfrage()) : demoErgebnis();
    if(mein !== zaehler) return;
    if(art === 'vm' && ECHT){ fuellen(feld('iso'), erg.isos, i => [i.pfad, `${i.name} (${(i.groesse / 1073741824).toFixed(1).replace('.', ',')} GB)`], 'ohne ISO (leere VM)'); netzeVM = erg.netze; }
    ergebnisZeigen(erg);
  }catch(e){
    if(mein !== zaehler) return;
    moeglich = false; dlg.querySelector('#ja_neu').disabled = true;
    dlg.querySelector('#pruef').innerHTML = `<div class="fehler"><i>✕</i><span>${esc(e.message)}</span></div>`;
  }
}
const spaeter = () => { clearTimeout(uhr); dlg.querySelector('#ja_neu').disabled = true; uhr = setTimeout(pruefen, 500); };
function fuellen(sel, liste, f, leer){
  const alt = sel.value;
  sel.innerHTML = `<option value="">${esc(leer)}</option>` + liste.map(x => { const [w, t] = f(x); return `<option value="${esc(w)}">${esc(t)}</option>`; }).join('');
  if([...sel.options].some(o => o.value === alt)) sel.value = alt;
}
const demoErgebnis = () => ({moeglich: true, isos: [], netze: ['default'], punkte: [
  {stufe: 'ok', titel: 'Virtualisierung', text: 'Demo: Die CPU kann Virtualisierung.'}, {stufe: 'ok', titel: 'Arbeitsspeicher', text: 'Demo: genug frei.'},
  {stufe: 'warn', titel: 'Hinweis', text: 'Demo: Hier würde wirklich geprüft.'}]});

async function netzeLaden(){
  if(!ECHT) return [];
  try{ return (await api('stand')).netze.filter(n => n.id.startsWith(art === 'vm' ? 'virt:' : 'docker:')).map(n => n.id.split(':')[1]); }catch(e){ return []; }
}
window.homelabNeu = async function(welche){
  art = welche; beschaeftigt = false; moeglich = false;
  const netze = await netzeLaden();
  const netzWahl = (leer) => `<select id="f_netz"><option value="${art === 'vm' ? 'default' : ''}">${leer}</option>${netze.filter(n => n !== 'default').map(n => `<option>${esc(n)}</option>`).join('')}</select>`;
  dlg.innerHTML = art === 'vm' ? `
    <h2>Neue virtuelle Maschine</h2><p style="color:var(--dim)">Der Rechner wird geprüft, bevor etwas angelegt wird.</p>
    <div class="raster">
      <label>Name</label><input id="f_name" value="vm-1" maxlength="40">
      <label>Prozessorkerne</label><input id="f_cpu" type="number" min="1" max="64" value="2">
      <label>Arbeitsspeicher (GB)</label><input id="f_ram" value="4">
      <label>Festplatte (GB)</label><input id="f_platte" type="number" min="1" max="4096" value="40"><small class="h">Wächst erst mit dem Gebrauch.</small>
      <label>Installationsabbild</label><select id="f_iso"><option value="">ohne ISO (leere VM)</option></select><small class="h">ISO-Dateien aus Downloads, ISO und Dokumente.</small>
      <label>Netz</label>${netzWahl('Standardnetz (default)')}
    </div>` : `
    <h2>Neuer Container</h2><p style="color:var(--dim)">Läuft mit Docker. Der Rechner wird geprüft, bevor etwas angelegt wird.</p>
    <div class="raster">
      <label>Vorlage</label><select id="f_vorlage"><option value="">Eigener Container</option><option value="nginx">Nginx (Webserver)</option><option value="postgres">PostgreSQL</option><option value="redis">Redis</option><option value="adguard">AdGuard Home</option></select>
      <label>Name</label><input id="f_name" value="container-1" maxlength="40">
      <label>Image</label><input id="f_image" placeholder="z. B. nginx:stable" autocomplete="off">
      <label>Ports</label><input id="f_ports" placeholder="8080:80, 53:53/udp"><small class="h">Rechner:Container, mit Komma getrennt.</small>
      <label>Umgebung</label><textarea id="f_umgebung" placeholder="NAME=Wert (eine pro Zeile)"></textarea>
      <label>Arbeitsspeicher (MB)</label><input id="f_ram" type="number" min="6" placeholder="unbegrenzt">
      <label>Netz</label>${netzWahl('Standard (bridge)')}
      <label>Neustart</label><span><input id="f_neustart" type="checkbox" checked style="width:auto"> Nach einem Neustart des Rechners wieder starten</span>
      <small class="h" id="hinweis"></small>
    </div>`;
  dlg.insertAdjacentHTML('beforeend', `<div class="pruef" id="pruef"></div><div id="stand"></div>
    <div class="leiste"><button id="nein_neu">Abbrechen</button><button class="voll" id="ja_neu" disabled>${art === 'vm' ? 'VM anlegen' : 'Container anlegen'}</button></div>`);
  dlg.querySelectorAll('input,select,textarea').forEach(x => { x.oninput = spaeter; x.onchange = spaeter; });
  const vorlage = dlg.querySelector('#f_vorlage');
  if(vorlage) vorlage.onchange = () => { const v = VORLAGEN[vorlage.value]; if(v.name) feld('name').value = v.name; feld('image').value = v.image; feld('ports').value = v.ports;
    feld('umgebung').value = v.umgebung; dlg.querySelector('#hinweis').textContent = v.hinweis; spaeter(); };
  dlg.querySelector('#nein_neu').onclick = () => dlg.close();
  dlg.querySelector('#ja_neu').onclick = anlegen;
  dlg.showModal();
  pruefen();
};
async function anlegen(){
  const stand = dlg.querySelector('#stand'), knopf = dlg.querySelector('#ja_neu');
  beschaeftigt = true; knopf.disabled = true; dlg.querySelectorAll('input,select,textarea').forEach(x => x.disabled = true);
  stand.innerHTML = '<div class="stand">Wird angelegt …</div>';
  if(!ECHT){ stand.innerHTML = '<div class="stand">Demo: hier würde jetzt wirklich angelegt.</div>'; return fertig(false); }
  try{
    const {auftrag} = await api(art + '/anlegen', anfrage());
    for(;;){
      await new Promise(r => setTimeout(r, 1500));
      const a = await api('auftrag?id=' + encodeURIComponent(auftrag));
      stand.innerHTML = `<div class="stand ${a.stand === 'fehler' ? 'fehler' : ''}">${esc(a.text)}</div>`;
      if(a.stand !== 'laeuft') return fertig(a.stand === 'fertig');
    }
  }catch(e){ stand.innerHTML = `<div class="stand fehler">${esc(e.message)}</div>`; fertig(false); }
}
function fertig(gut){
  beschaeftigt = false;
  dlg.querySelectorAll('input,select,textarea').forEach(x => x.disabled = false);
  dlg.querySelector('#nein_neu').textContent = 'Schließen';
  dlg.querySelector('#ja_neu').disabled = gut;
  if(gut && window.homelabLaden) { window.homelabLaden(); setTimeout(() => dlg.open && dlg.close(), 2500); }
}
})();
