// Die gezeichnete Tastatur: sinkt beim Tippen ein, merkt sich geprüfte Tasten und schreibt beim Anklicken mit.
const probe = {text:'', geprueft:new Set(), unten:new Set(), shift:false, altgr:false, caps:false, num:false, rollen:false, aufdruck:'', fragt:false, d:null};
const AUFDRUCK = '²³{[]}\\@€µ~|#£¤';  // nur was auf Tastenkappen wirklich steht; schreiben kann man alles
const E = 46;  // eine Tasteneinheit in Bildpunkten

// [Code, Breite, Aufschrift]; Zahlen allein sind Lücken. Zeichen kommen aus der gewählten Belegung.
const BLOECKE = [
  {x:0, y:0, reihe:[['Escape',1,'Esc'],1,['F1'],['F2'],['F3'],['F4'],.5,['F5'],['F6'],['F7'],['F8'],.5,['F9'],['F10'],['F11'],['F12']]},
  {x:0, y:1.35, reihe:[['Backquote'],['Digit1'],['Digit2'],['Digit3'],['Digit4'],['Digit5'],['Digit6'],['Digit7'],['Digit8'],['Digit9'],['Digit0'],['Minus'],['Equal'],['Backspace',2,'⟵']]},
  {x:0, y:2.35, reihe:[['Tab',1.5,'⇥ Tab'],['KeyQ'],['KeyW'],['KeyE'],['KeyR'],['KeyT'],['KeyY'],['KeyU'],['KeyI'],['KeyO'],['KeyP'],['BracketLeft'],['BracketRight']]},
  {x:0, y:3.35, reihe:[['CapsLock',1.75,'⇩ Feststell'],['KeyA'],['KeyS'],['KeyD'],['KeyF'],['KeyG'],['KeyH'],['KeyJ'],['KeyK'],['KeyL'],['Semicolon'],['Quote'],['Backslash']]},
  {x:0, y:4.35, reihe:[['ShiftLeft',1.25,'⇧'],['IntlBackslash'],['KeyZ'],['KeyX'],['KeyC'],['KeyV'],['KeyB'],['KeyN'],['KeyM'],['Comma'],['Period'],['Slash'],['ShiftRight',2.75,'⇧']]},
  {x:0, y:5.35, reihe:[['ControlLeft',1.5,'Strg'],['MetaLeft',1.25,'❖'],['AltLeft',1.25,'Alt'],['Space',6,''],['AltRight',1.25,'AltGr'],['MetaRight',1.25,'❖'],['ContextMenu',1.25,'☰'],['ControlRight',1.25,'Strg']]},
  {x:15.35, y:0, reihe:[['PrintScreen',1,'Druck'],['ScrollLock',1,'Rollen'],['Pause',1,'Pause']]},
  {x:15.35, y:1.35, reihe:[['Insert',1,'Einfg'],['Home',1,'Pos1'],['PageUp',1,'Bild ↑']]},
  {x:15.35, y:2.35, reihe:[['Delete',1,'Entf'],['End',1,'Ende'],['PageDown',1,'Bild ↓']]},
  {x:16.35, y:4.35, reihe:[['ArrowUp',1,'↑']]},
  {x:15.35, y:5.35, reihe:[['ArrowLeft',1,'←'],['ArrowDown',1,'↓'],['ArrowRight',1,'→']]},
  {x:18.7, y:1.35, reihe:[['NumLock',1,'Num'],['NumpadDivide',1,'÷'],['NumpadMultiply',1,'×'],['NumpadSubtract',1,'−']]},
  {x:18.7, y:2.35, reihe:[['Numpad7',1,'7'],['Numpad8',1,'8'],['Numpad9',1,'9'],['NumpadAdd',1,'+',2]]},
  {x:18.7, y:3.35, reihe:[['Numpad4',1,'4'],['Numpad5',1,'5'],['Numpad6',1,'6']]},
  {x:18.7, y:4.35, reihe:[['Numpad1',1,'1'],['Numpad2',1,'2'],['Numpad3',1,'3'],['NumpadEnter',1,'↵',2]]},
  {x:18.7, y:5.35, reihe:[['Numpad0',2,'0'],['NumpadDecimal',1,',']]},
];
const TASTEN = [];
for(const b of BLOECKE){ let x = b.x; for(const t of b.reihe){ if(typeof t === 'number'){ x += t; continue; }
  const [code, w=1, text, h=1] = t; TASTEN.push({code, x, y:b.y, w, h, text: text ?? (code.startsWith('F') ? code : null)}); x += w; } }
// Die große Eingabetaste der ISO-Form geht über zwei Reihen.
TASTEN.push({code:'Enter', x:13.5, y:2.35, w:1.5, h:2, text:'↵', iso:true});

function umriss(t, ein){
  const x = t.x*E+ein, y = t.y*E+ein, w = t.w*E-2*ein, h = t.h*E-2*ein, r = 6;
  if(!t.iso) return `M${x+r} ${y}h${w-2*r}a${r} ${r} 0 0 1 ${r} ${r}v${h-2*r}a${r} ${r} 0 0 1 -${r} ${r}h${-(w-2*r)}a${r} ${r} 0 0 1 -${r} -${r}v${-(h-2*r)}a${r} ${r} 0 0 1 ${r} -${r}z`;
  const k = .25*E;  // unten links ausgespart
  return `M${x+r} ${y}h${w-2*r}a${r} ${r} 0 0 1 ${r} ${r}v${h-2*r}a${r} ${r} 0 0 1 -${r} ${r}h${-(w-k-2*r)}a${r} ${r} 0 0 1 -${r} -${r}v${-(h-E+2*ein-2*r)}a${r} ${r} 0 0 0 -${r} -${r}h${-(k-2*r)}a${r} ${r} 0 0 1 -${r} -${r}v${-(E-2*ein-2*r)}a${r} ${r} 0 0 1 ${r} -${r}z`;
}

function zeichnen(belegung){
  const B = 22.7*E, H = 6.35*E, rand = 20, kopf = 16;
  const tasten = TASTEN.map(t => {
    const z = belegung[t.code] && [belegung[t.code][0], belegung[t.code][1], AUFDRUCK.includes(belegung[t.code][2]) ? belegung[t.code][2] : ''], cx = (t.x + t.w/2)*E, oben = t.y*E;
    let schrift;
    if(t.text !== null) schrift = `<text class="wort" x="${cx}" y="${oben + (t.h === 2 ? E : E/2) + 4}">${esc(t.text)}</text>`;
    else if(z && /^Key/.test(t.code)) schrift = `<text class="gross-t" x="${t.x*E+13}" y="${oben+22}">${esc(z[0].toUpperCase())}</text>${z[2] && z[2].toUpperCase() !== z[0].toUpperCase() ? `<text class="alt-t" x="${t.x*E+t.w*E-11}" y="${oben+t.h*E-11}">${esc(z[2])}</text>` : ''}`;
    else if(z) schrift = `<text class="klein-t" x="${t.x*E+13}" y="${oben+18}">${esc(z[1])}</text><text class="klein-t" x="${t.x*E+13}" y="${oben+34}">${esc(z[0])}</text>${z[2] ? `<text class="alt-t" x="${t.x*E+t.w*E-11}" y="${oben+t.h*E-11}">${esc(z[2])}</text>` : ''}`;
    else schrift = '';
    const an = (t.code === 'ShiftLeft' && probe.shift) || (t.code === 'AltRight' && probe.altgr) || (t.code === 'CapsLock' && probe.caps);
    return `<g class="taste${probe.geprueft.has(t.code)?' geprueft':''}${probe.unten.has(t.code)||an?' unten':''}" data-code="${t.code}">
      <path class="sockel" d="${umriss(t,2)}"/><g class="kappe"><path d="${umriss(t,5)}"/>${schrift}</g></g>`;
  }).join('');
  const lampe = (x, an, name) => `<circle class="lampe${an?' an':''}" cx="${x}" cy="${1.35*E-E*1.05}" r="3.5"/><text class="marke-k" x="${x}" y="${E*.75}">${name}</text>`;
  return `<svg class="tastatur" viewBox="${-rand} ${-rand-kopf} ${B+2*rand} ${H+2*rand+kopf}">
    <rect class="gehaeuse" x="${-rand}" y="${-rand-kopf}" width="${B+2*rand}" height="${H+2*rand+kopf}" rx="16"/>
    <text class="marke" x="0" y="-12">${esc(probe.d.geraete[0]?.hersteller || 'TASTATUR')}</text>
    ${lampe(19.2*E, probe.num, 'Num')}${lampe(20.2*E, probe.caps, 'Caps')}${lampe(21.2*E, probe.rollen, 'Rollen')}
    ${tasten}</svg>`;
}

function tastaturKarten(d){
  probe.d = d;
  const g = d.geraete, name = c => (d.layouts.find(l => l[0] === c) || [c, c])[1];
  const angeschlossen = g.length ? g.map(t => `<div><b>${esc(t.name)}</b> <span class="d">${esc(t.kennung)}</span></div>`).join('') : '<div class="d">Keine Tastatur erkannt.</div>';
  return `<div class="k ganz"><h2>Angeschlossen<small>${g.length} Tastatur${g.length===1?'':'en'}</small></h2>${angeschlossen}
      <div class="z"><span>Empfohlene Belegung: <b style="color:#f5a623">${esc(name(d.empfohlen))}</b> <span class="d">– passt zu deiner Systemsprache</span></span>
        ${d.layout === d.empfohlen ? '<span style="color:#3ddc5a">✓ ist eingestellt</span>' : knopf('layout', name(d.empfohlen)+' einstellen', '', d.empfohlen, 'o')}</div>
      <div class="z"><span class="d">${probe.fragt ? '<b style="color:#f5a623">Jetzt die Taste drücken, auf der ein Z steht …</b>' : probe.aufdruck || 'Die Tastatur verrät nicht, welche Sprache aufgedruckt ist.'}</span><button class="b" data-probe="fragen">Aufdruck prüfen</button></div></div>
    <div class="k ganz"><h2>Probier es aus<small>${esc(name(d.layout))} · <span id="zaehler">${zaehlen()}</span></small></h2>
      <textarea class="feld" id="probefeld" rows="2" placeholder="Tipp los oder klick auf die Tasten – Umlaute, y und z, @ und € …">${esc(probe.text)}</textarea>
      <div id="brett">${zeichnen(d.belegung)}</div>
      <div class="z"><span class="d">Gedrückte Tasten leuchten orange, geprüfte bleiben neongrün.</span><button class="b" data-probe="neu">Test zurücksetzen</button></div></div>`;
}
const zaehlen = () => `${TASTEN.filter(t => probe.geprueft.has(t.code)).length} von ${TASTEN.length} Tasten geprüft`;
const brettNeu = () => { const b = $('#brett'); if(b && probe.d){ b.innerHTML = zeichnen(probe.d.belegung); $('#zaehler').textContent = zaehlen(); } };

function schreiben(code){
  const f = $('#probefeld'), z = probe.d.belegung[code];
  let neu = null;
  if(code === 'Backspace'){ f.value = f.value.slice(0, -1); probe.text = f.value; return; }
  if(code === 'ShiftLeft' || code === 'ShiftRight'){ probe.shift = !probe.shift; return; }
  if(code === 'AltRight'){ probe.altgr = !probe.altgr; return; }
  if(code === 'CapsLock'){ probe.caps = !probe.caps; return; }
  if(code === 'Enter' || code === 'NumpadEnter') neu = '\n';
  else if(code === 'Space') neu = ' ';
  else if(code === 'Tab') neu = '\t';
  else if(z){ const gross = probe.shift !== (probe.caps && /^Key|^Semicolon|^Quote|^BracketLeft/.test(code)); neu = probe.altgr ? (z[2] || '') : z[gross ? 1 : 0]; probe.shift = probe.altgr = false; }
  else if(code.startsWith('Numpad')) neu = TASTEN.find(t => t.code === code).text.replace('÷','/').replace('×','*').replace('−','-');
  if(neu !== null){ f.value += neu; probe.text = f.value; }
}

document.addEventListener('keydown', e => {
  if(seite !== 'tastatur' || !probe.d || e.target.matches('input')) return;
  if(probe.fragt){ e.preventDefault(); probe.fragt = false;
    const art = {KeyY:'QWERTZ – deutsch oder schweizerisch beschriftet ✓', KeyZ:'QWERTY – englisch beschriftet', KeyW:'AZERTY – französisch beschriftet'}[e.code];
    probe.aufdruck = art ? `Aufdruck erkannt: ${art}` : 'Das war keine Taste, an der ich den Aufdruck erkenne.'; seiteZeigen(); return; }
  if(e.target.id !== 'probefeld' || /^(F\d+|Tab|Alt|Meta|Context)/.test(e.code)) e.preventDefault();
  probe.unten.add(e.code); probe.geprueft.add(e.code); brettNeu();
});
document.addEventListener('keyup', e => { if(seite !== 'tastatur') return; probe.geprueft.add(e.code); probe.unten.delete(e.code); brettNeu(); });
window.addEventListener('blur', () => { probe.unten.clear(); brettNeu(); });
// Die Lämpchen kommen vom Rechner selbst, so stimmen sie auch, wenn anderswo umgeschaltet wurde.
async function lampenLesen(){
  if(seite !== 'tastatur' || document.hidden || !probe.d) return;
  try{ const l = await api('lampen');
    if(l.numlock !== probe.num || l.capslock !== probe.caps || l.scrolllock !== probe.rollen){ probe.num = l.numlock; probe.caps = l.capslock; probe.rollen = l.scrolllock; brettNeu(); }
  }catch(f){}
}
setInterval(lampenLesen, 700);
document.addEventListener('keyup', e => { if(/Lock$/.test(e.code)) setTimeout(lampenLesen, 80); });
document.addEventListener('input', e => { if(e.target.id === 'probefeld') probe.text = e.target.value; });
document.addEventListener('mousedown', e => { const t = e.target.closest && e.target.closest('g.taste'); if(!t) return; e.preventDefault(); schreiben(t.dataset.code); probe.unten.add(t.dataset.code); brettNeu(); });
document.addEventListener('mouseup', () => { if(seite === 'tastatur' && probe.unten.size){ probe.unten.clear(); brettNeu(); } });
document.addEventListener('click', e => { const was = e.target.dataset && e.target.dataset.probe; if(!was) return;
  if(was === 'fragen') probe.fragt = true;
  if(was === 'neu'){ probe.geprueft.clear(); probe.text = ''; probe.aufdruck = ''; }
  e.target.blur(); seiteZeigen(); });
