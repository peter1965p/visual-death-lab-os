// Die eigenen Einstellungsseiten. Jede holt ihren Stand, zeichnet Karten und schickt Änderungen zurück.
const karteS = (titel, neben, inhalt) => `<div class="k"><h2>${titel}<small>${esc(neben)}</small></h2>${inhalt}</div>`;
const zeile = (links, rechts) => `<div class="z"><span class="d">${links}</span>${rechts}</div>`;
const sch = (was, an, ziel='') => `<button class="sch ${an?'an':''}" role="switch" aria-checked="${!!an}" data-s="${was}" data-wert='${!an}' data-ziel="${esc(ziel)}"></button>`;
const knopf = (was, text, ziel='', wert=true, kl='b', sicher=false) => `<button class="${kl}" data-s="${was}" data-ziel="${esc(ziel)}" data-wert='${esc(JSON.stringify(wert))}'${sicher?' data-sicher="1"':''}>${text}</button>`;
const auswahl = (was, werte, an, ziel='') => `<select data-s="${was}" data-ziel="${esc(ziel)}">${werte.map(([w,t])=>`<option value='${esc(JSON.stringify(w))}'${String(w)===String(an)?' selected':''}>${esc(t)}</option>`).join('')}</select>`;
const schieber = (was, min, max, wert, ziel='', einheit='') => `<input type="range" min="${min}" max="${max}" value="${wert}" data-s="${was}" data-ziel="${esc(ziel)}" data-einheit="${einheit}"><span style="width:62px;text-align:right">${wert}${einheit}</span>`;
const minuten = m => m ? (m < 60 ? m+' Minuten' : (m/60)+(m===60?' Stunde':' Stunden')) : 'nie';

function druckerKarte(p){
  const i = p.info || {}, meldungen = i.meldungen || [];
  const lage = meldungen.length ? meldungen.join(', ') : p.druckt ? 'druckt gerade' : p.bereit ? 'bereit' : 'angehalten';
  const toner = (i.toner||[]).map(t => { const farbe = t.stand <= t.knapp ? ROT : t.stand <= t.knapp+15 ? ORANGE : GRUEN;
    return `<div class="z"><span class="d">${esc(t.name)}</span><b style="color:${farbe}">${t.stand} %</b></div>${balken(t.stand, farbe)}`; }).join('');
  return karteS(esc(p.name), p.standard?'Standard':'', `<div><span class="punkt ${p.bereit && !meldungen.length?'an':''}"></span>${esc(lage)}</div>
    ${i.modell?zeile('Modell', `<span>${esc(i.modell)}</span>`):''}${i.ip?zeile('Adresse', `<span>${esc(i.ip)}</span>`):''}${toner}
    ${p.optionen.map(o => zeile(o.titel, auswahl('option', o.wahl.map(([w,t])=>[[o.id,w],t]), [o.id,o.jetzt], p.name))).join('')}
    <div class="knoepfe">${i.ip?knopf('webseite','Druckerseite öffnen',p.name,true,'o'):''}${p.standard?'':knopf('standard','Als Standard',p.name)}${knopf('testseite','Testseite drucken',p.name)}${knopf('entfernen','Entfernen',p.name,true,'',true)}</div>`);
}
const SEITEN = {
  anzeige: {titel:'Anzeige', worte:'bildschirm monitor auflösung drehen anordnung helligkeit', bau: d => {
    const an = d.bildschirme.filter(b=>b.an).sort((a,b)=>a.x-b.x);
    return karteS('Anordnung', 'von links nach rechts', `<div class="reihe">${an.map((b,i) => `<div class="schirm${b.haupt?' haupt':''}"><b>${esc(b.name)}</b><span class="d">${b.haupt?'Hauptbildschirm':'&nbsp;'}</span>${i?`<button class="b" data-was="nach_links" data-wert="1" data-ziel="${esc(b.name)}">◀ nach links</button>`:''}${b.haupt?'':`<button class="b" data-was="haupt" data-wert="1" data-ziel="${esc(b.name)}">Zum Hauptbildschirm</button>`}</div>`).join('')}</div>`)
      + d.bildschirme.map(b => karteS(esc(b.name), b.an?'an':'aus', zeile('Eingeschaltet', schalter('bildschirm_an', b.an, b.name))
        + (b.an ? zeile('Auflösung', wahl('modus', b.modi.map(m=>[m.id,`${m.groesse} · ${m.hz} Hz`]), b.modus, b.name)) + zeile('Skalierung', wahl('skala',[1,1.25,1.5,1.75,2].map(s=>[s,Math.round(s*100)+' %']), b.skala, b.name))
          + zeile('Drehung', wahl('drehung', [['none','normal'],['left','nach links'],['right','nach rechts'],['inverted','auf dem Kopf']], b.drehung, b.name)) : ''))).join('')
      + (d.helligkeit.length ? karteS('Helligkeit','', d.helligkeit.map(h=>zeile(esc(h.name), `<span class="z" style="flex:1">${regler('helligkeit',h.wert,h.id)}</span>`)).join('')) : ''); }},
  klang: {titel:'Klang', quelle:'tonseite', worte:'ton lautstärke mikrofon lautsprecher headset soundkarte profil hdmi', bau: d =>
      ['ausgabe','eingabe'].map(a => karteS(a==='ausgabe'?'Ausgabe':'Mikrofon', `${d[a].length}`, d[a].map(g => `<div class="z"><span><span class="punkt ${g.standard?'an':''}"></span>${esc(g.name)}</span>${g.standard?'<span class="d">Standard</span>':`<button class="b" data-was="standard" data-wert="1" data-ziel="${esc(g.id)}">Benutzen</button>`}</div><div class="z">${regler('lautstaerke',Math.min(100,g.laut),g.id)}<span class="d">Ton an</span>${schalter('stumm_um',!g.stumm,g.id)}</div>`).join('') || '<div class="d">Nichts gefunden.</div>')).join('')
      + karteS('Soundkarten', 'Profil je Gerät', d.karten.map(k => zeile(esc(k.name), wahl('profil', k.profile, k.profil, k.id))).join(''))},
  netzwerk: {titel:'Netzwerk', quelle:'netzseite', bereich:'netz', worte:'netzwerk verbindung ip adresse dns gateway wlan lan', bau: d =>
      d.verbindungen.map(v => karteS(esc(v.name), v.art + (v.karte?' · '+v.karte:' · nicht aktiv'), v.teil_von ? `<div class="d">Gehört zur Brücke ${esc(v.teil_von)}; die Adresse stellst du dort ein.</div>` :
        `${v.jetzt?zeile('Gerade', `<span>${esc(v.jetzt)}${v.jetzt_gateway?' · über '+esc(v.jetzt_gateway):''}</span>`):''}
         <form data-netz="${esc(v.id)}">${zeile('Adresse', `<select name="methode"><option value="auto"${v.methode==='auto'?' selected':''}>automatisch (DHCP)</option><option value="manual"${v.methode==='manual'?' selected':''}>fest</option></select>`)}
         ${zeile('Feste Adresse', `<input class="feld" name="adresse" value="${esc(v.adresse)}" placeholder="192.168.1.20/24">`)}${zeile('Gateway', `<input class="feld" name="gateway" value="${esc(v.gateway)}" placeholder="192.168.1.1">`)}${zeile('DNS', `<input class="feld" name="dns" value="${esc(v.dns)}" placeholder="leer = vom Router">`)}
         <div class="knoepfe"><button class="o">Übernehmen</button></div></form>${zeile('Automatisch verbinden', sch('auto',v.auto,v.id))}`
        + (v.karte?'':`<div class="knoepfe">${knopf('verbinden','Verbinden',v.id)}${knopf('loeschen','Löschen',v.id,true,'',true)}</div>`))).join('')
      + (d.wlan===null ? '' : karteS('WLAN in der Nähe', d.wlan?'an':'aus', d.funde.map(f => `<div class="z"><span>${esc(f.ssid)} <span class="d">${f.staerke} %${f.offen?' · offen':''}</span></span>${knopf('wlan_verbinden','Verbinden',f.ssid)}</div>`).join('') + `<div class="d">Das WLAN-Passwort tippst du im Terminalfenster.</div><div class="knoepfe">${knopf('suchen','Neu suchen')}</div>`))},
  maus: {titel:'Maus', worte:'maus zeiger touchpad doppelklick scrollen', bau: d => (d.maeuse.map(m => karteS(esc(m.name), m.touchpad?'Touchpad':'Maus',
      zeile('Zeigertempo', `<span class="z" style="flex:1">${schieber('tempo',-100,100,m.tempo,m.id)}</span>`)
      + zeile('Beschleunigung aus (flach)', sch('flach',m.flach,m.id)) + zeile('Für Linkshänder', sch('links',m.links,m.id))
      + zeile('Natürliches Scrollen', sch('natuerlich',m.natuerlich,m.id)) + zeile('Mausrad', auswahl('rad',[[0.5,'halb so schnell'],[1,'normal'],[1.5,'1,5-fach'],[2,'doppelt'],[3,'dreifach']],m.rad,m.id)))).join('') || karteS('Maus','', '<div class="d">Keine Maus gefunden.</div>'))
    + karteS('Klicken', 'alle Programme', zeile('Ein Klick öffnet Dateien', sch('einfachklick',d.einfachklick)) + zeile('Doppelklickzeit', `<span class="z" style="flex:1">${schieber('doppelklick',100,2000,d.doppelklick,'',' ms')}</span>`))},
  tastatur: {titel:'Tastatur', worte:'tastatur belegung layout wiederholung numlock', bau: d =>
      tastaturKarten(d) + karteS('Belegung', d.layout, zeile('Am Schreibtisch', auswahl('layout',d.layouts,d.layout)) + zeile('Anmeldung und Konsole', auswahl('systemlayout',d.layouts,d.system)))
      + karteS('Verhalten', '', zeile('Wartezeit bis zur Wiederholung', `<span class="z" style="flex:1">${schieber('pause',150,1500,d.pause,'',' ms')}</span>`)
        + zeile('Zeichen pro Sekunde', `<span class="z" style="flex:1">${schieber('rate',2,80,d.rate)}</span>`) + zeile('Ziffernblock beim Start an', sch('numlock',d.numlock)))},
  drucker: {titel:'Drucker', worte:'drucker drucken auftrag warteschlange testseite', bau: d =>
      d.drucker.map(druckerKarte).join('')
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

let stand = '';
// Drucker, Bluetooth und Benutzer ändern sich auch von selbst: nur neu zeichnen, wenn sich wirklich etwas getan hat.
setInterval(async () => {
  if(!['drucker','bluetooth','benutzer'].includes(seite) || document.hidden || document.querySelector('#seite input.feld:focus')) return;
  try{ const name = seite, d = await api(name); if(seite === name && JSON.stringify(d) !== stand) seiteZeigen(); }catch(f){}
}, 4000);
async function seiteZeigen(){
  const name = seite, s = SEITEN[name], e = $('#seite'); if(!s) return;
  try{ const d = await api(s.quelle||name); if(seite !== name) return;
    // Wer gerade in ein Feld tippt, dem wird die Seite nicht unter den Fingern neu gebaut.
    if(e.contains(document.activeElement) && document.activeElement.matches('input.feld, textarea.feld') && !e.dataset.neu) return;
    const funde = $('#funde')?.innerHTML; stand = JSON.stringify(d); e.innerHTML = s.bau(d); if(funde && $('#funde')) $('#funde').innerHTML = funde; }
  catch(f){ e.innerHTML = karteS(s.titel, '', `<div class="f">${esc(f.message)}</div>`); }
}
async function tun(was, wert, ziel){
  try{ melde(''); await api('setzen', {bereich: SEITEN[seite].bereich||seite, was, wert, ziel}); }
  catch(f){ melde('⛔ '+f.message); }
  // Passwortfragen laufen nebenher, deshalb später noch einmal nachsehen.
  setTimeout(seiteZeigen, 500); setTimeout(seiteZeigen, was==='suchen' ? 21000 : 6000);
}
document.addEventListener('click', async e => {
  const t = e.target;
  if(t.dataset.suche){ $('#funde').innerHTML = '<div class="d">Suche läuft …</div>';
    try{ const r = await api('druckersuche'); $('#funde').innerHTML = r.dienst===false ? `<div class="d">Zum Suchen braucht es den Suchdienst (Avahi).</div><div class="knoepfe">${knopf('suchdienst','Suchdienst einschalten')}</div>` : r.funde.map(f => `<div class="z"><span>${esc(f.name)}</span><span><input class="feld" value="${esc(f.name.replace(/[^A-Za-z0-9_-]+/g,'_').slice(0,40).replace(/^_+|_+$/g,''))}"> <button class="b" data-hinzu="${esc(f.uri)}">Hinzufügen</button> ${f.ip?knopf('webseite','Druckerseite',f.uri):''}</span></div>`).join('') || '<div class="d">Keinen gefunden.</div>'; }
    catch(f){ $('#funde').innerHTML = `<div class="f">${esc(f.message)}</div>`; } return; }
  if(t.dataset.hinzu){ const n = t.previousElementSibling.value.trim(), uri = t.dataset.hinzu; t.textContent = 'Wird eingerichtet …'; t.disabled = true;
    await tun('neu', n, uri); $('#funde') && ($('#funde').innerHTML = ''); return; }
  if(t.dataset.neu) return tun('neu', $('#neu-voll').value.trim(), $('#neu-name').value.trim());
  if(t.dataset.name) return tun('vollername', t.previousElementSibling.value.trim(), t.dataset.name);
  const b = t.closest('button[data-s]'); if(!b) return;
  if(b.dataset.sicher && !b.dataset.gefragt){ b.dataset.gefragt = 1; b.textContent = 'Wirklich?'; return; }
  tun(b.dataset.s, JSON.parse(b.dataset.wert), b.dataset.ziel);
});
document.addEventListener('submit', async e => {
  const f = e.target.closest('form[data-netz]'); if(!f) return; e.preventDefault(); document.activeElement.blur();
  try{ melde(''); const a = await api('setzen', {was:'ip', wert:Object.fromEntries(new FormData(f)), ziel:f.dataset.netz}); if(a.bedenkzeit) bedenken(a.bedenkzeit); }
  catch(x){ melde('⛔ '+x.message); }
});
document.addEventListener('change', e => { const t = e.target; if(!t.dataset.s) return;
  tun(t.dataset.s, t.type==='range' ? Number(t.value) : JSON.parse(t.value), t.dataset.ziel); });
document.addEventListener('input', e => { if(e.target.dataset.s && e.target.type==='range') e.target.nextElementSibling.textContent = e.target.value + e.target.dataset.einheit; });
setInterval(() => { const u = $('#uhr'); if(u) u.textContent = new Date().toLocaleTimeString('de-DE'); }, 1000);
