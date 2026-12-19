// Die eigenen Einstellungsseiten. Jede holt ihren Stand, zeichnet Karten und schickt Änderungen zurück.
const karteS = (titel, neben, inhalt) => `<div class="k"><h2>${titel}<small>${esc(neben)}</small></h2>${inhalt}</div>`;
const zeile = (links, rechts) => `<div class="z"><span class="d">${links}</span>${rechts}</div>`;
const sch = (was, an, ziel='') => `<button class="sch ${an?'an':''}" role="switch" aria-checked="${!!an}" data-s="${was}" data-wert='${!an}' data-ziel="${esc(ziel)}"></button>`;
const knopf = (was, text, ziel='', wert=true, kl='b', sicher=false) => `<button class="${kl}" data-s="${was}" data-ziel="${esc(ziel)}" data-wert='${esc(JSON.stringify(wert))}'${sicher?' data-sicher="1"':''}>${text}</button>`;
const auswahl = (was, werte, an, ziel='') => `<select data-s="${was}" data-ziel="${esc(ziel)}">${werte.map(([w,t])=>`<option value='${esc(JSON.stringify(w))}'${String(w)===String(an)?' selected':''}>${esc(t)}</option>`).join('')}</select>`;
const schieber = (was, min, max, wert, ziel='', einheit='') => `<input type="range" min="${min}" max="${max}" value="${wert}" data-s="${was}" data-ziel="${esc(ziel)}" data-einheit="${einheit}"><span style="width:62px;text-align:right">${wert}${einheit}</span>`;
const minuten = m => m ? (m < 60 ? m+' Minuten' : (m/60)+(m===60?' Stunde':' Stunden')) : 'nie';

const SEITEN = {
  maus: {titel:'Maus', worte:'maus zeiger touchpad doppelklick scrollen', bau: d => (d.maeuse.map(m => karteS(esc(m.name), m.touchpad?'Touchpad':'Maus',
      zeile('Zeigertempo', `<span class="z" style="flex:1">${schieber('tempo',-100,100,m.tempo,m.id)}</span>`)
      + zeile('Beschleunigung aus (flach)', sch('flach',m.flach,m.id)) + zeile('Für Linkshänder', sch('links',m.links,m.id))
      + zeile('Natürliches Scrollen', sch('natuerlich',m.natuerlich,m.id)) + zeile('Mausrad', auswahl('rad',[[0.5,'halb so schnell'],[1,'normal'],[1.5,'1,5-fach'],[2,'doppelt'],[3,'dreifach']],m.rad,m.id)))).join('') || karteS('Maus','', '<div class="d">Keine Maus gefunden.</div>'))
    + karteS('Klicken', 'alle Programme', zeile('Ein Klick öffnet Dateien', sch('einfachklick',d.einfachklick)) + zeile('Doppelklickzeit', `<span class="z" style="flex:1">${schieber('doppelklick',100,2000,d.doppelklick,'',' ms')}</span>`))},
  tastatur: {titel:'Tastatur', worte:'tastatur belegung layout wiederholung numlock', bau: d =>
      karteS('Belegung', d.layout, zeile('Am Schreibtisch', auswahl('layout',d.layouts,d.layout)) + zeile('Anmeldung und Konsole', auswahl('systemlayout',d.layouts,d.system))
        + zeile('Hier ausprobieren', '<input class="feld" placeholder="Umlaute, y und z …">'))
      + karteS('Verhalten', '', zeile('Wartezeit bis zur Wiederholung', `<span class="z" style="flex:1">${schieber('pause',150,1500,d.pause,'',' ms')}</span>`)
        + zeile('Zeichen pro Sekunde', `<span class="z" style="flex:1">${schieber('rate',2,80,d.rate)}</span>`) + zeile('Ziffernblock beim Start an', sch('numlock',d.numlock)))},
  drucker: {titel:'Drucker', worte:'drucker drucken auftrag warteschlange testseite', bau: d =>
      d.drucker.map(p => karteS(esc(p.name), p.standard?'Standard':'', `<div><span class="punkt ${p.bereit?'an':''}"></span>${p.druckt?'druckt gerade':p.bereit?'bereit':'angehalten'}</div>
        <div class="knoepfe">${p.standard?'':knopf('standard','Als Standard',p.name)}${knopf('testseite','Testseite drucken',p.name)}${knopf('entfernen','Entfernen',p.name,true,'',true)}</div>`)).join('')
      + karteS('Drucker hinzufügen', 'im Netzwerk', `<div class="d">Gesucht wird nach Druckern, die ohne Treiber funktionieren.</div><div id="funde"></div><div class="knoepfe"><button class="o" data-suche="1">Netzwerk durchsuchen</button></div>`)
      + karteS('Warteschlange', `${d.auftraege.length} Aufträge`, d.auftraege.map(a => `<div class="z"><span>${esc(a.id)} <span class="d">${esc(a.text)}</span></span>${knopf('abbrechen','Abbrechen',a.id,true,'')}</div>`).join('') || '<div class="d">Nichts in der Warteschlange.</div>')},
  bluetooth: {titel:'Bluetooth', worte:'bluetooth kopfhörer koppeln', bau: d => d.dienst===false ? karteS('Bluetooth','Dienst aus',`<div class="d">Ein Adapter ist da, der Bluetooth-Dienst läuft noch nicht.</div><div class="knoepfe">${knopf('dienst','Dienst einschalten','',true,'o')}</div>`) : !d.adapter ? karteS('Bluetooth','kein Adapter','<div class="d">In diesem Rechner steckt kein Bluetooth-Adapter. Mit einem USB-Stick erscheinen die Geräte hier.</div>') :
      karteS('Bluetooth', d.an?'an':'aus', zeile('Eingeschaltet', sch('an',d.an)) + `<div class="knoepfe">${knopf('suchen','20 Sekunden suchen','',true,'o')}</div>`)
      + karteS('Geräte', `${d.geraete.length}`, d.geraete.map(g => `<div class="z"><span><span class="punkt ${g.verbunden?'an':''}"></span>${esc(g.name)}</span><span>${!g.gekoppelt?knopf('koppeln','Koppeln',g.id):g.verbunden?knopf('trennen','Trennen',g.id):knopf('verbinden','Verbinden',g.id)} ${knopf('vergessen','Vergessen',g.id,true,'',true)}</span></div>`).join('') || '<div class="d">Noch keine Geräte.</div>')},
  benutzer: {titel:'Benutzer', worte:'benutzer konto passwort verwalter anlegen', bau: d =>
      d.benutzer.map(b => karteS(esc(b.voll || b.name), b.ich?'das bist du':'', zeile('Anmeldename', `<span>${esc(b.name)}</span>`) + zeile('Ordner', `<span>${esc(b.ordner)}</span>`)
        + zeile('Voller Name', `<span><input class="feld" value="${esc(b.voll)}" data-feld="voll-${esc(b.name)}"> <button class="b" data-name="${esc(b.name)}">Speichern</button></span>`)
        + zeile('Verwalter', sch('verwalter',b.verwalter,b.name)) + `<div class="knoepfe">${knopf('passwort','Passwort ändern',b.name)}</div>`)).join('')
      + karteS('Neuer Benutzer', '', zeile('Anmeldename', '<input class="feld" id="neu-name" placeholder="z. B. anna">') + zeile('Voller Name', '<input class="feld" id="neu-voll" placeholder="Anna Beispiel">')
        + '<div class="d">Das Passwort vergibst du danach im Terminalfenster.</div><div class="knoepfe"><button class="o" data-neu="1">Anlegen</button></div>')},
  zeit: {titel:'Datum und Sprache', worte:'datum uhr zeit zeitzone sprache region', bau: d =>
      karteS('Datum und Uhrzeit', d.zone, `<div class="gross" id="uhr">${new Date().toLocaleTimeString('de-DE')}</div>` + zeile('Zeitzone', auswahl('zone',d.zonen.map(z=>[z,z]),d.zone))
        + zeile('Uhr aus dem Netz stellen', sch('netzzeit',d.netzzeit)) + `<div class="d">${d.abgeglichen?'Mit dem Zeitserver abgeglichen.':'Noch nicht abgeglichen.'}</div>`)
      + karteS('Sprache', d.sprache, zeile('Sprache des Systems', auswahl('sprache',d.sprachen.map(s=>[s,s]),d.sprache)) + '<div class="d">Gilt nach der nächsten Anmeldung.</div>')},
  energie: {titel:'Energie', worte:'energie strom bildschirm aus schlafen ruhezustand', bau: d =>
      karteS('Am Netzteil', 'bei Nichtstun', zeile('Bildschirm ausschalten', auswahl('bildschirm',d.zeiten.map(m=>[m,minuten(m)]),d.bildschirm))
        + zeile('Rechner schlafen legen', auswahl('schlafen',d.zeiten.map(m=>[m,minuten(m)]),d.schlafen)))},
  autostart: {titel:'Autostart', worte:'autostart programme beim anmelden starten', bau: d => ['Eigene','System'].map(h => karteS(h==='Eigene'?'Deine Programme':'Vom System', 'starten beim Anmelden',
      d.eintraege.filter(e=>e.herkunft===h).map(e => zeile(esc(e.name), e.fest ? '<span class="d">gehört zum System</span>' : sch('an',e.an,e.id))).join('') || '<div class="d">Nichts eingetragen.</div>')).join('')},
  programme: {titel:'Standardprogramme', worte:'standard programm browser mail pdf öffnen mit', bau: d =>
      karteS('Womit wird geöffnet?', '', d.arten.map(a => zeile(a.name, a.wahl.length ? auswahl('programm',a.jetzt?a.wahl:[['','nicht festgelegt'],...a.wahl],a.jetzt,a.id) : '<span class="d">kein Programm da</span>')).join(''))},
};

async function seiteZeigen(){
  const name = seite, s = SEITEN[name], e = $('#seite'); if(!s) return;
  try{ const d = await api(name); if(seite !== name) return; e.innerHTML = s.bau(d); }
  catch(f){ e.innerHTML = karteS(s.titel, '', `<div class="f">${esc(f.message)}</div>`); }
}
async function tun(was, wert, ziel){
  try{ melde(''); await api('setzen', {bereich: seite, was, wert, ziel}); }
  catch(f){ melde('⛔ '+f.message); }
  // Passwortfragen laufen nebenher, deshalb später noch einmal nachsehen.
  setTimeout(seiteZeigen, 500); setTimeout(seiteZeigen, was==='suchen' ? 21000 : 6000);
}
document.addEventListener('click', async e => {
  const t = e.target;
  if(t.dataset.suche){ $('#funde').innerHTML = '<div class="d">Suche läuft …</div>';
    try{ const r = await api('druckersuche'); $('#funde').innerHTML = r.dienst===false ? `<div class="d">Zum Suchen braucht es den Suchdienst (Avahi).</div><div class="knoepfe">${knopf('suchdienst','Suchdienst einschalten')}</div>` : r.funde.map(f => `<div class="z"><span>${esc(f.name)}</span><span><input class="feld" value="${esc(f.name.replace(/[^A-Za-z0-9_-]+/g,'_').slice(0,40))}"> <button class="b" data-hinzu="${esc(f.uri)}">Hinzufügen</button></span></div>`).join('') || '<div class="d">Keinen gefunden.</div>'; }
    catch(f){ $('#funde').innerHTML = `<div class="f">${esc(f.message)}</div>`; } return; }
  if(t.dataset.hinzu) return tun('neu', t.previousElementSibling.value.trim(), t.dataset.hinzu);
  if(t.dataset.neu) return tun('neu', $('#neu-voll').value.trim(), $('#neu-name').value.trim());
  if(t.dataset.name) return tun('vollername', t.previousElementSibling.value.trim(), t.dataset.name);
  const b = t.closest('button[data-s]'); if(!b) return;
  if(b.dataset.sicher && !b.dataset.gefragt){ b.dataset.gefragt = 1; b.textContent = 'Wirklich?'; return; }
  tun(b.dataset.s, JSON.parse(b.dataset.wert), b.dataset.ziel);
});
document.addEventListener('change', e => { const t = e.target; if(!t.dataset.s) return;
  tun(t.dataset.s, t.type==='range' ? Number(t.value) : JSON.parse(t.value), t.dataset.ziel); });
document.addEventListener('input', e => { if(e.target.dataset.s && e.target.type==='range') e.target.nextElementSibling.textContent = e.target.value + e.target.dataset.einheit; });
setInterval(() => { const u = $('#uhr'); if(u) u.textContent = new Date().toLocaleTimeString('de-DE'); }, 1000);
