// Netzplan: Hover (Zugehörigkeit, Verbindung, Änderbares) und Klick (Abbild + Einstellungen)
(() => {
  const AKTION = {start:'Starten', stopp:'Stoppen', neustart:'Neustart', aus:'Hart ausschalten'};
  const ARTEN = ['Rechner','Drucker','TV','VM','Handy','Gerät'];
  const art_ = k => k.gruppe || String(k.art||'').replace(/^\S+\s/,'').replace('Dieser ','');
  const echt = k => k.id.startsWith('lan:');
  const vorZeit = ts => { const d = Date.now()/1000 - ts; return d<90 ? 'gerade eben' : d<3600 ? `vor ${Math.round(d/60)} Min.` : d<86400 ? `vor ${Math.round(d/3600)} Std.` : `vor ${Math.round(d/86400)} Tagen`; };
  const aus = k => k.laeuft===false;

  const css = document.createElement('style');
  css.textContent = `
  #tipp{position:fixed;z-index:30;display:none;max-width:330px;background:var(--karte);border:1px solid var(--orange);border-radius:10px;padding:10px 12px;font-size:12px;line-height:1.55;pointer-events:none;box-shadow:0 6px 24px #0007}
  #tipp b{color:var(--orange)} #tipp h4{font-size:12.5px;margin-bottom:4px} #tipp .z{color:var(--dim);margin-top:6px;font-size:10.5px;letter-spacing:.06em;text-transform:uppercase}
  #tipp .r{display:flex;gap:8px} #tipp .r span:first-child{color:var(--dim);min-width:74px} #tipp .klick{margin-top:7px;color:var(--ok)}
  #detail{position:fixed;z-index:25;top:78px;right:22px;width:370px;max-height:calc(100vh - 100px);overflow:auto;background:var(--karte);border:1px solid var(--orange);border-radius:14px;padding:16px 18px;display:none;box-shadow:0 10px 40px #0009}
  #detail h3{font-size:17px;margin-right:30px} #detail .zu{position:absolute;top:10px;right:12px;padding:2px 9px}
  #detail .abbild{margin:10px 0 12px;border:1px solid var(--rand);border-radius:10px;background:var(--feld);padding:6px}
  #detail .abbild svg{width:100%;height:auto;display:block}
  #detail .tab{display:grid;grid-template-columns:96px 1fr;gap:3px 8px;font-size:12.5px;margin-bottom:10px} #detail .tab span:nth-child(odd){color:var(--dim)}
  #detail h5{font-size:11px;letter-spacing:.07em;text-transform:uppercase;color:var(--dim);margin:12px 0 6px}
  #detail label{display:block;font-size:12px;color:var(--dim);margin-top:8px}
  #detail input,#detail select{width:100%;margin-top:3px;background:var(--feld);color:var(--text);border:1px solid var(--rand);border-radius:8px;padding:6px 8px;font:inherit}
  #detail .leiste2{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}
  #detail .agenda{display:flex;flex-direction:column;gap:2px;max-height:260px;overflow:auto}
  #detail .ag{display:grid;grid-template-columns:12px minmax(0,1fr) 26px;gap:8px;align-items:center;font-size:12px;padding:4px 6px;border-radius:6px;cursor:pointer} #detail .ag:hover{background:var(--aktiv)}
  #detail .ag .led{width:8px;height:8px;border-radius:50%;background:var(--ok)} #detail .ag .led.aus{background:var(--dim)} #detail .ag .nm small{display:block;color:var(--dim);font-size:11px} #detail .ag .nm{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  #detail .ag button{padding:0 6px}
  #detail .nur{font-size:12px;color:var(--dim);margin-top:8px}`;
  document.head.appendChild(css);
  const tipp = Object.assign(document.createElement('div'), {id:'tipp'});
  const detail = Object.assign(document.createElement('div'), {id:'detail'});
  document.body.append(tipp, detail);

  // ---------- Abbild ----------
  function abbild(k){
    const a = art_(k), an = k.laeuft!==false, led = `<circle cx="262" cy="24" r="5" fill="${an?'var(--ok)':'var(--dim)'}"/>`;
    const stroke = 'stroke="var(--blau)" stroke-width="2" fill="none"', dim = 'stroke="var(--rand)" stroke-width="2" fill="none"';
    let g;
    if(a==='TV') g = `<rect x="70" y="22" width="160" height="92" rx="5" ${stroke}/><rect x="80" y="32" width="140" height="72" ${dim}/><line x1="150" y1="114" x2="150" y2="126" ${stroke}/><line x1="120" y1="128" x2="180" y2="128" ${stroke}/><text x="150" y="76" text-anchor="middle" font-size="16" fill="var(--blau)" font-weight="700">TV</text>`;
    else if(a==='Router') g = `<rect x="60" y="52" width="180" height="56" rx="7" ${stroke}/><line x1="92" y1="52" x2="82" y2="22" ${stroke}/><line x1="208" y1="52" x2="218" y2="22" ${stroke}/>${[0,1,2,3].map(i=>`<rect x="${78+i*26}" y="86" width="18" height="14" ${dim}/>`).join('')}<circle cx="190" cy="70" r="3" fill="var(--ok)"/><circle cx="204" cy="70" r="3" fill="var(--orange)"/><text x="100" y="74" text-anchor="middle" font-size="11" fill="var(--blau)" font-weight="700">LTE</text>`;
    else if(a==='Drucker') g = `<rect x="80" y="48" width="140" height="58" rx="6" ${stroke}/><rect x="100" y="28" width="100" height="22" ${dim}/><rect x="100" y="86" width="100" height="40" fill="var(--karte)" ${stroke}/><line x1="108" y1="100" x2="192" y2="100" ${dim}/><line x1="108" y1="110" x2="170" y2="110" ${dim}/>`;
    else if(a==='Handy') g = `<rect x="122" y="14" width="56" height="112" rx="9" ${stroke}/><line x1="142" y1="22" x2="158" y2="22" ${dim}/><circle cx="150" cy="116" r="4" ${dim}/>`;
    else if(a==='VM') g = `<rect x="70" y="20" width="160" height="100" rx="8" stroke-dasharray="6 5" ${stroke}/><rect x="90" y="38" width="120" height="58" rx="4" ${dim}/><text x="150" y="74" text-anchor="middle" font-size="22" fill="var(--orange)" font-weight="700">VM</text><line x1="120" y1="108" x2="180" y2="108" ${dim}/>`;
    else if(a==='Docker') g = `<rect x="86" y="30" width="128" height="80" rx="6" ${stroke}/>${[0,1,2].map(i=>`<rect x="${100+i*38}" y="50" width="28" height="40" ${dim}/>`).join('')}`;
    else if(a==='Rechner') g = `<rect x="70" y="30" width="86" height="92" rx="6" ${stroke}/><rect x="82" y="44" width="62" height="10" ${dim}/><rect x="82" y="60" width="62" height="10" ${dim}/><circle cx="113" cy="102" r="6" ${dim}/><rect x="176" y="38" width="76" height="52" rx="4" ${stroke}/><line x1="214" y1="90" x2="214" y2="106" ${stroke}/><line x1="196" y1="106" x2="232" y2="106" ${stroke}/>`;
    else g = `<rect x="100" y="30" width="100" height="80" rx="8" ${stroke}/><rect x="122" y="52" width="56" height="36" ${dim}/>${[0,1,2,3].map(i=>`<line x1="${112+i*25}" y1="30" x2="${112+i*25}" y2="20" ${dim}/><line x1="${112+i*25}" y1="110" x2="${112+i*25}" y2="120" ${dim}/>`).join('')}`;
    return `<svg viewBox="0 0 300 140" role="img" aria-label="Abbild ${esc(a)}">${g}${led}</svg>`;
  }

  // ---------- Hilfen ----------
  const nachfahren = id => { const aus = new Set([id]); let neu = true; while(neu){ neu = false; for(const q of plan.knoten) if(q.host&&aus.has(q.host)&&!aus.has(q.id)){ aus.add(q.id); neu = true; } } return aus; };
  const hostName = k => { const h = k.host && jetzt(k.host); return h ? h.name : null; };
  function wasAendern(k){
    const z = [];
    if(echt(k)) z.push('Anzeigename, Art, „läuft auf“ und Position (Klick bzw. Karte ziehen)');
    else z.push('Netz: Karte in ein anderes Netz ziehen (erst Vorschau, dann Anwenden)');
    if((k.aktionen||[]).length) z.push((k.aktionen).map(a=>AKTION[a]||a).join(' · '));
    return z;
  }
  const zeile = (a,b) => b ? `<div class="r"><span>${a}</span><span>${esc(b)}</span></div>` : '';

  // ---------- Hover ----------
  // Physische Sicht: woran hängt was direkt am Router (LAN-Port oder WLAN); VMs und Container zählen nicht, die hängen am Rechner
  function anschluesse(k){
    const m = new Map();
    for(const q of plan.knoten.filter(q=>q.netz===k.netz&&!q.synthetisch&&!aus(q)&&!(q.host&&plan.knoten.some(h=>h.id===q.host)))){
      const p = (q.verbindung||'ohne Angabe').split(' · ')[0]; (m.get(p)||m.set(p,[]).get(p)).push(q.name); }
    return [...m].sort((a,b)=>a[0].localeCompare(b[0],'de',{numeric:true}));
  }
  // Ping-Ergebnis zu einer Adresse als Text (aus der gemeinsamen Ablage der Karte)
  const pingText = ip => { const p = pr(ip); if(!p) return 'Noch nicht geprüft.';
    if(!p.ok) return '⛔ Keine Antwort (100 % Paketverlust).';
    return `✓ Erreichbar${p.avg!=null?` · Ø ${msText(p.avg)} (min ${msText(p.min)}, max ${msText(p.max)})${p.verlust?` · ${p.verlust} % Verlust`:''}`:p.ms!=null?' · '+msText(p.ms):''}`; };
  const pruefBlock = k => ECHT && k.ip && /^(lan|router):/.test(k.id) ? `<h5>Prüfen</h5><div class="leiste2"><button id="gd-ping">Ping (4×)</button>${k.synthetisch?'<button id="gd-alle">Alle Verbindungen prüfen</button>':''}</div><div class="nur" id="gd-pingerg">${esc(pingText(k.ip))}</div>` : '';
  function pingKnoepfe(k){
    const b = detail.querySelector('#gd-ping'), a = detail.querySelector('#gd-alle'), erg = detail.querySelector('#gd-pingerg');
    if(b) b.onclick = async () => { b.disabled = true; erg.textContent = 'Ping läuft …';
      try{ const r = await api('ping',{ip:k.ip}); PRUEF[k.ip] = {...r, ms:r.avg, t:Date.now()}; erg.textContent = pingText(k.ip); zeichnen(); }
      catch(f){ erg.textContent = '⛔ '+f.message; } b.disabled = false; };
    if(a) a.onclick = () => pruefeAlle();
  }
  const anschlussZeilen = k => anschluesse(k).map(([p,l])=>zeile(p, l.join(', '))).join('');
  function tippRouter(k){
    const mit = [...plan.knoten.filter(q=>q.netz===k.netz&&!q.synthetisch), ...AGENDA_AUS.filter(q=>q.netz===k.netz)], an = mit.filter(q=>!aus(q)).length, n = netz(k.netz);   // Geräte in der Agenda zählen als offline mit
    return `<h4><b>${esc(k.name)}</b> · Router</h4><div class="z">Zugehörigkeit</div>${zeile('Netz', n?`${n.name} · ${n.sub}`:'')}${zeile('Hängt an', 'Internet · '+(INTERNET.art||''))}${zeile('Adresse', [k.ip,...(k.weitere_ip||[])].filter(Boolean).join(', '))}${zeile('Mobilrufnummer', k.mobil)}${zeile('Trägt', `${mit.length} Geräte (${an} online, ${mit.length-an} offline)`)}
      <div class="z">Anschlüsse</div>${anschlussZeilen(k)}
      <div class="z">Änderbar</div><div>• Aktiv suchen an/aus, Geräte aus der Agenda nehmen</div><div class="klick">Klick: Agenda aller Geräte</div>`;
  }
  function tippKarte(k){
    if(k.synthetisch) return tippRouter(k);
    const n = netz(k.netz), h = hostName(k), kinder = plan.knoten.filter(q=>q.host===k.id).map(q=>q.name);
    const hang = h ? `${h} (${k.host_gewiss?'bestätigt':'abgeleitet'})` : n ? `${n.name} direkt` : 'keinem Netz';
    return `<h4><b>${esc(k.name)}</b> · ${esc(art_(k))}</h4>
      <div class="z">Zugehörigkeit</div>${zeile('Netz', n?`${n.name} · ${n.sub}`:'keinem Netz')}${zeile('Hängt an', hang)}${zeile('Trägt', kinder.join(', '))}
      <div class="z">Verbindung</div>${zeile('Modell', k.modell)}${zeile('Anbindung', k.verbindung)}${zeile('System', k.system)}${zeile('Adresse', k.ip)}${zeile('MAC', k.mac)}${zeile('Hersteller', k.hersteller)}${zeile('Kennungen', (k.kennungen||[]).slice(0,3).join(', '))}${zeile('Status', aus(k)?`offline · zuletzt gesehen ${vorZeit(k.zuletzt)}`:'online / erreichbar')}
      <div class="z">Änderbar</div>${wasAendern(k).map(t=>`<div>• ${esc(t)}</div>`).join('')}
      <div class="klick">Klick: Abbild und Einstellungen</div>`;
  }
  function tippKante(k, art){
    const n = netz(k.netz), h = hostName(k);
    if(art==='host') return `<h4><b>${esc(h)}</b> → <b>${esc(k.name)}</b></h4><div class="z">Zugehörigkeit</div>${zeile('Beziehung', `${k.name} läuft auf ${h}`)}
      ${zeile('Grundlage', k.host_gewiss?'bestätigt – die MAC gehört zu einer VM dieses Hosts (oder wurde von dir gesetzt)':'abgeleitet – Proxmox-Gast (MAC bc:24:11), es gibt nur einen Proxmox-Host')}
      <div class="z">Änderbar</div><div>• „Läuft auf“ in den Einstellungen der Karte (Klick auf ${esc(k.name)})</div>`;
    return `<h4><b>${esc(n?n.name:'Netz')}</b> → <b>${esc(k.name)}</b></h4><div class="z">Verbindung</div>${zeile('Anschluss', `${k.name} hängt direkt am ${n?n.name:'Netz'}`)}${zeile('Adresse', k.ip)}${zeile('Netz', n?n.sub:'')}
      <div class="z">Änderbar</div><div>• Die Anbindung (LAN-Port, WLAN) ist Sache des Routers; hier änderbar: „Läuft auf“ (wenn das Gerät eigentlich eine VM ist)</div>`;
  }
  function zeigeTipp(html, e){
    tipp.innerHTML = html; tipp.style.display = 'block';
    const b = tipp.getBoundingClientRect(), x = e.clientX+16+b.width>innerWidth ? e.clientX-16-b.width : e.clientX+16, y = Math.min(e.clientY+14, innerHeight-b.height-10);
    tipp.style.left = Math.max(8,x)+'px'; tipp.style.top = Math.max(8,y)+'px';
  }
  svg.addEventListener('pointermove', e => {
    if(zug){ tipp.style.display = 'none'; return; }
    const kn = e.target.closest?.('.knoten'), ed = e.target.dataset;
    if(kn){ const k = jetzt(kn.dataset.id); if(k) return zeigeTipp(tippKarte(k), e); }
    if(ed?.e && ed.kante){ const k = jetzt(ed.e); if(k) return zeigeTipp(tippKante(k, ed.kante), e); }
    tipp.style.display = 'none';
  });
  svg.addEventListener('pointerleave', () => tipp.style.display = 'none');
  svg.addEventListener('wheel', () => tipp.style.display = 'none', {passive:true});

  // ---------- Klick ----------
  const frei = () => aenderungen().l.length===0;
  async function sichern(id, o){
    if(!frei()) return sag('Erst die offenen Änderungen anwenden oder verwerfen, dann Einstellungen speichern.');
    const info = {...(EIN.geraeteinfo||{})}; if(o) info[id] = o; else delete info[id];
    try{ if(ECHT) EIN = await api('einstellungen', {geraeteinfo:info}); else EIN.geraeteinfo = info; await laden(); sag('Gespeichert.'); zeigeDetail(id); }
    catch(f){ sag('⛔ '+f.message); }
  }
  function zeigeDetail(id){
    const k = jetzt(id); if(!k) return schliessen();
    if(k.synthetisch) return zeigeAgenda(id);
    const n = netz(k.netz), h = hostName(k), kinder = plan.knoten.filter(q=>q.host===k.id).map(q=>q.name), o = EIN.geraeteinfo?.[id] || {};
    let form = '';
    if(echt(k)){
      const autoHost = k.hat_ueber ? k.host_auto : k.host, sperre = nachfahren(id), autoName = k.name_auto ?? k.name, autoArt = k.art_auto ? String(k.art_auto).replace(/^\S+\s/,'').replace('Dieser ','') : art_(k);
      const hosts = plan.knoten.filter(q=>q.netz===k.netz && !sperre.has(q.id));
      form = `<h5>Einstellungen</h5>
        <label>Anzeigename<input id="gd-name" maxlength="40" placeholder="${esc(autoName)}" value="${esc(o.name||'')}"></label>
        <label>Art<select id="gd-art"><option value="">automatisch (${esc(autoArt)})</option>${ARTEN.map(a=>`<option${o.art===a?' selected':''}>${a}</option>`).join('')}</select></label>
        <label>Läuft auf<select id="gd-host"><option value="__auto">automatisch${autoHost?` (${esc(jetzt(autoHost)?.name||'?')})`:' (direkt am Netz)'}</option><option value=""${'host' in o&&!o.host?' selected':''}>direkt am Netz</option>${hosts.map(q=>`<option value="${esc(q.id)}"${o.host===q.id?' selected':''}>${esc(q.name)}</option>`).join('')}</select></label>
        <div class="leiste2"><button class="voll" id="gd-ok">Speichern</button><button id="gd-zu">Zurücksetzen</button><button id="gd-pos">Position zurück</button>${aus(k)?`<button id="gd-vergessen" title="Nimmt das Gerät aus der Agenda – kommt es wieder ins Netz, wird es neu aufgenommen">Aus Agenda nehmen</button>`:''}</div>
        <div class="nur">Die Geräteerkennung liest nur passiv mit – am Gerät selbst ändert sich nichts. Name, Art und Zuordnung gelten nur in HomeNet.</div>`;
    } else {
      const akt = (k.aktionen||[]).map(a=>`<button data-akt="${a}">${AKTION[a]||a}</button>`).join('');
      form = `<h5>Einstellungen</h5>${akt?`<div class="leiste2">${akt}</div>`:''}<div class="nur">Netz ändern: Karte in ein anderes Netz ziehen, dann Vorschau und Anwenden.</div>`;
    }
    detail.innerHTML = `<button class="zu" id="gd-x" aria-label="Schließen">✕</button><h3>${esc(k.name)}</h3><small style="color:var(--dim)">${esc(k.art)}</small>
      <div class="abbild">${abbild(k)}</div>
      <div class="tab">${k.modell?`<span>Modell</span><span>${esc(k.modell)}</span>`:''}${k.verbindung?`<span>Anbindung</span><span>${esc(k.verbindung)}${k.gast?' · Gastnetz':''}</span>`:''}${k.system?`<span>System</span><span>${esc(k.system)}</span>`:''}<span>Adresse</span><span>${esc(k.ip||'–')}</span>${k.mac?`<span>MAC</span><span>${esc(k.mac)}</span>`:''}${k.hersteller?`<span>Hersteller</span><span>${esc(k.hersteller)}</span>`:''}${(k.kennungen||[]).length?`<span>Kennungen</span><span>${esc(k.kennungen.join(', '))}</span>`:''}
      <span>Netz</span><span>${esc(n?`${n.name} · ${n.sub}`:'keinem Netz')}</span><span>Hängt an</span><span>${esc(h?`${h} (${k.host_gewiss?'bestätigt':'abgeleitet'})`:(n?n.name+' direkt':'–'))}</span>
      ${kinder.length?`<span>Trägt</span><span>${esc(kinder.join(', '))}</span>`:''}<span>Status</span><span>${aus(k)?'offline':'online / erreichbar'}</span>${aus(k)&&k.zuletzt?`<span>Zuletzt</span><span>${vorZeit(k.zuletzt)}</span>`:''}</div>${pruefBlock(k)}${form}`;
    detail.style.display = 'block'; detail.dataset.id = id;
    detail.querySelector('#gd-x').onclick = schliessen;
    pingKnoepfe(k);
    const ok = detail.querySelector('#gd-ok');
    if(ok){
      ok.onclick = () => { const name = detail.querySelector('#gd-name').value.trim(), art = detail.querySelector('#gd-art').value, host = detail.querySelector('#gd-host').value, neu = {};
        if(name && name !== (k.name_auto ?? k.name)) neu.name = name; if(art) neu.art = art; if(host !== '__auto') neu.host = host;
        sichern(id, Object.keys(neu).length ? neu : null); };
      detail.querySelector('#gd-zu').onclick = () => sichern(id, null);
      const verg = detail.querySelector('#gd-vergessen'); if(verg) verg.onclick = () => vergessen(id);
      detail.querySelector('#gd-pos').onclick = async () => { const p = {...EIN.positionen}; delete p[id]; EIN.positionen = p; try{ if(ECHT) await api('einstellungen',{positionen:p}); await laden(); zeigeDetail(id); }catch(f){ sag('⛔ '+f.message); } };
    }
    detail.querySelectorAll('[data-akt]').forEach(b => b.onclick = async () => { const a = b.dataset.akt;
      if(['stopp','aus','neustart'].includes(a) && !confirm(`${AKTION[a]}: ${k.name}?`)) return;
      try{ await api('aktion',{id, aktion:a}); sag(`${AKTION[a]||a}: ${k.name} – erledigt.`); await laden(); zeigeDetail(id); }catch(f){ sag('⛔ '+f.message); } });
  }
  async function vergessen(id, danach){
    try{ await api('agenda/vergessen',{id}); await laden(); sag('Aus der Agenda genommen.'); danach ? danach() : zeigeDetail(id); }catch(f){ sag('⛔ '+f.message); }
  }
  function zeigeAgenda(id){
    const k = jetzt(id); if(!k) return schliessen();
    const n = netz(k.netz), mit = [...plan.knoten.filter(q=>q.netz===k.netz&&!q.synthetisch), ...AGENDA_AUS.filter(q=>q.netz===k.netz)].sort((a,b)=>(!aus(b))-(!aus(a))||a.name.localeCompare(b.name)), an = mit.filter(q=>!aus(q)).length;
    const zeilen = mit.map(q=>`<div class="ag"${aus(q)?'':` data-gehe="${esc(q.id)}"`}><i class="led${aus(q)?' aus':''}"></i><span class="nm">${esc(q.name)}<small>${esc(q.ip)} · ${aus(q)?'offline, zuletzt '+vorZeit(q.zuletzt):'online'}</small></span>${aus(q)?`<button data-vergessen="${esc(q.id)}" title="Aus der Agenda nehmen">✕</button>`:'<span></span>'}</div>`).join('');
    detail.innerHTML = `<button class="zu" id="gd-x" aria-label="Schließen">✕</button><h3>${esc(k.name)}</h3><small style="color:var(--dim)">Router · Agenda: alle Geräte, die dieses Netz gesehen hat</small>
      <div class="abbild">${abbild(k)}</div>
      <div class="tab"><span>Netz</span><span>${esc(n?n.sub:'')}</span><span>Hängt an</span><span>Internet · ${esc(INTERNET.art||'')}</span>${k.modell?`<span>Modell</span><span>${esc(k.modell)}</span>`:''}<span>Adresse</span><span>${esc([k.ip,...(k.weitere_ip||[])].filter(Boolean).join(', '))}</span><span>Online</span><span>${an}</span><span>Offline</span><span>${mit.length-an}</span></div>
      <h5>Anschlüsse</h5><div class="tab">${anschluesse(k).map(([p,l])=>`<span>${esc(p)}</span><span>${esc(l.join(', '))}</span>`).join('')}</div>
      ${pruefBlock(k)}
      <h5>Agenda</h5><div class="agenda">${zeilen||'<div class="nur">Noch keine Geräte gesehen.</div>'}</div>
      <h5>Suche</h5><label style="display:flex;gap:8px;align-items:center;color:var(--text)"><input type="checkbox" id="gd-suche" style="width:auto;margin:0"${EIN.suche!==false?' checked':''}> aktiv suchen (ein Ping an jede Adresse im eigenen Netz, höchstens 1× pro Minute)</label>
      <div class="leiste2"><button class="voll" id="gd-neu">Jetzt suchen</button></div>
      <div class="nur">Geräte, die ausgehen, bleiben hier stehen und tauchen automatisch wieder in der Map auf, sobald sie im Netz sind. Nach 90 Tagen ohne Sichtung fallen sie heraus.</div>`;
    detail.style.display = 'block'; detail.dataset.id = id;
    detail.querySelector('#gd-x').onclick = schliessen;
    pingKnoepfe(k);
    detail.querySelectorAll('[data-vergessen]').forEach(b => b.onclick = e => { e.stopPropagation(); vergessen(b.dataset.vergessen, () => zeigeAgenda(id)); });
    detail.querySelectorAll('[data-gehe]').forEach(r => r.onclick = () => zeigeDetail(r.dataset.gehe));
    detail.querySelector('#gd-suche').onchange = async e => { try{ EIN = await api('einstellungen',{suche:e.target.checked}); sag(e.target.checked?'Aktive Suche an.':'Aktive Suche aus – nur noch passiv.'); }catch(f){ sag('⛔ '+f.message); } };
    detail.querySelector('#gd-neu').onclick = async () => { try{ sag('Suche läuft …'); await api('agenda/suchen',{}); await laden(); sag('Suche fertig.'); zeigeAgenda(id); }catch(f){ sag('⛔ '+f.message); } };
  }
  function schliessen(){ detail.style.display = 'none'; delete detail.dataset.id; }
  addEventListener('keydown', e => { if(e.key==='Escape') schliessen(); });
  document.querySelectorAll('aside a[data-seite]').forEach(a => a.addEventListener('click', schliessen));
  window.GERAET = {klick:id => { tipp.style.display = 'none'; zeigeDetail(id); }, schliessen,
    neu: () => { const id = detail.dataset.id; if(id && !detail.contains(document.activeElement)) zeigeDetail(id); }};
})();
