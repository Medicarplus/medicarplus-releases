async () => {
  // Adversarial GIC auto-sync + money scenarios (T1 · iteration_41). Run with page.evaluate on /v2.html.
  const out=[]; let pass=0, fail=0; const r2=x=>Math.round(x*100)/100;
  const ok=(c,m)=>{ c?pass++:fail++; out.push((c?'PASS ':'FAIL ')+m); };
  const info=m=>out.push('INFO '+m);
  document.querySelectorAll('body *').forEach(el=>{ const cs=getComputedStyle(el); if(cs.position==='fixed' && /Activación de licencia/.test(el.innerText||'')) el.remove(); });
  window.confirm=()=>true;
  if(currentCompany!=='trafic') switchCompany('trafic');
  const p=n=>String(n).padStart(2,'0');
  const isoOf=dt=>`${dt.getFullYear()}-${p(dt.getMonth()+1)}-${p(dt.getDate())}`, lblOf=dt=>`${p(dt.getDate())}-${p(dt.getMonth()+1)}-${dt.getFullYear()}`, txtOf=dt=>`${p(dt.getDate())}/${p(dt.getMonth()+1)}/${dt.getFullYear()}`;
  const now=new Date(), dAgo=n=>new Date(now.getFullYear(),now.getMonth(),now.getDate()-n);
  const D0=dAgo(0), D1=dAgo(1), D5=dAgo(5); const T=isoOf(D0), Y=isoOf(D1), I5=isoOf(D5);
  const files={}; let hook=null;
  const b64=s=>btoa(unescape(encodeURIComponent(s)));
  window.appInfo=window.appInfo||{};
  window.appInfo.findGicFile=async(dir,label)=>{ if(hook) await hook(label); const f=files[label]; if(!f) return {ok:false}; return {ok:true,name:label+'.csv',mtime:f.mtime,size:f.csv.length,b64:b64(f.csv)}; };
  localStorage.setItem('caja.gic.dir','C:\\GIC');
  const HN='FECHA;DNI;NOMBRE;APELLIDO1;APELLIDO2;NÚMERO;TIPO;GRUPO;IMPORTE;FP;COBRADO;TASA;FP\n';
  const R=(dt,n,nom,imp,tasa,fp,fpt)=>`${txtOf(dt)};1X;${nom};AP;;${n};Renovación;Conducir;${imp};${fp||'E'};${imp};${tasa||0};${fpt||fp||'E'}\n`;
  const traf=iso=>(state.byDate[iso]||[]).filter(e=>e.kind==='TRAF');
  const ent=(iso,n)=>traf(iso).find(e=>e.numExp===String(n));
  const S=isoOf(dAgo(10));
  const reset=()=>{ hook=null; state.byDate={}; saveState(); localStorage.removeItem(GIC_AUTO_KEY); Object.keys(files).forEach(k=>delete files[k]); document.querySelectorAll('[data-testid=gic-auto-notice],[data-gic-confirm]').forEach(x=>x.remove()); document.querySelectorAll('[data-testid=gic-diff-modal]').forEach(x=>x.closest('.modal-back').remove());
    localStorage.removeItem(_resAdjKey()); setSaldoInicial({fecha:S,efectivo:5000,banco:80000,cambio:100}); saveCambio({_bulk:100}); setDate(T); };
  const panel=()=>{ render(); const num=t=>r2(parseFloat(String(t).replace(/[^\d,\-]/g,'').replace(',','.'))); const rows=[...document.querySelectorAll('#sumBox .row.wide, #sumBox .row')]; const v=l=>{ const r=rows.find(x=>x.textContent.includes(l)); return r?num(r.querySelector('b.num').textContent):NaN; }; return {sin:v('Caja física'), tot:v('CAJA FÍSICA TOTAL'), banco:v('CUENTA BANCO')}; };
  const sleep=ms=>new Promise(r=>setTimeout(r,ms));

  // A · FP change E→T on synced entry: money moves Caja → Banco, grand total unchanged
  reset(); let base=panel();
  files[lblOf(D0)]={mtime:1000,csv:HN+R(D0,101,'ANA','70','24,58','E','E')+R(D0,102,'LUIS','50','0','E')};
  await _gicAutoScan(); let a=panel();
  ok(r2(a.sin-base.sin)===r2(70+24.58+50),'A1 import E: caja +144,58 ('+r2(a.sin-base.sin)+')');
  files[lblOf(D0)]={mtime:2000,csv:HN+R(D0,101,'ANA','70','24,58','T','T')+R(D0,102,'LUIS','50','0','E')};
  await _gicAutoScan(); let b=panel(); const tA=computeTotals(entriesOf(T));
  ok(ent(T,101).fp==='T' && ent(T,101).fpTasa==='T' && traf(T).length===2,'A2 sync fp E→T applied without dup');
  ok(r2(a.sin-b.sin)===r2(94.58),'A3 caja física drops 94,58 ('+r2(a.sin-b.sin)+')');
  ok(r2(b.banco-a.banco)===r2(94.58),'A4 banco rises 94,58 ('+r2(b.banco-a.banco)+')');
  ok(r2(tA.byFp.T+tA.tasasByFp.T)===94.58 || r2(tA.byFp.T)===94.58,'A5 computeTotals tarjeta = 94,58 (byFp.T='+tA.byFp.T+' tasasByFp.T='+tA.tasasByFp.T+')');
  ok(r2((b.sin+b.banco))===r2(a.sin+a.banco),'A6 caja+banco unchanged by FP move');
  // tomorrow opening == today close
  { const close=r2(b.tot+b.banco); setDate(isoOf(new Date(now.getFullYear(),now.getMonth(),now.getDate()+1))); render();
    const sa=r2(parseFloat(document.querySelector('#saldoAntNum').textContent.replace(/[^\d,\-]/g,'').replace(',','.'))); ok(sa===close,'A7 saldo anterior mañana = cierre hoy ('+sa+'/'+close+')'); setDate(T); }

  // B · removal of a synced entry adjusts totals exactly
  files[lblOf(D0)]={mtime:3000,csv:HN+R(D0,101,'ANA','70','24,58','T','T')};
  await _gicAutoScan(); let c=panel();
  ok(!ent(T,102) && traf(T).length===1,'B1 exp 102 removed from file → removed');
  ok(r2(b.sin-c.sin)===50 && r2(b.banco-c.banco)===0,'B2 removal: caja −50, banco unchanged ('+r2(b.sin-c.sin)+','+r2(b.banco-c.banco)+')');

  // C · synced entry WITH refund: kept when removed; check whether sync modifies it
  reset(); files[lblOf(D0)]={mtime:1000,csv:HN+R(D0,201,'REF','66,5','24,58','E')+R(D0,202,'OTRO','66,5','0','E')};
  await _gicAutoScan(); ent(T,201)._refunds=[{amount:24.58,kind:'tasa'}]; saveState();
  files[lblOf(D0)]={mtime:2000,csv:HN+R(D0,201,'REF','80','24,58','T')+R(D0,202,'OTRO','66,5','0','E')};
  await _gicAutoScan(); info('C1 entry with refund after file change: importe='+ent(T,201).importe+' fp='+ent(T,201).fp+' (sync modifies entries that have refunds)');
  files[lblOf(D0)]={mtime:3000,csv:HN+R(D0,202,'OTRO','66,5','0','E')};
  await _gicAutoScan(); ok(!!ent(T,201),'C2 entry with refund kept when it disappears from file');

  // D · Empresa 2: switching to cempla during scan must not write auto-import into cempla
  reset(); files[lblOf(D0)]={mtime:1000,csv:HN+R(D0,301,'EMP','66,5','0','E')};
  hook=async(label)=>{ if(label===lblOf(D0) && currentCompany==='trafic') switchCompany('cempla'); };
  await _gicAutoScan(); hook=null;
  const cTraf=Object.values(state.byDate).flat().filter(e=>e._csv);
  ok(currentCompany==='cempla' && cTraf.length===0,'D1 switch to Empresa 2 mid-scan → nothing imported into cempla ('+cTraf.length+')');
  await _gicAutoScan(); ok(Object.values(state.byDate).flat().filter(e=>e._csv).length===0,'D2 scan while in Empresa 2 → nothing in cempla');
  const recD=_gicLoad()[T]; ok(!recD || !recD.mtime,'D3 auto state not marked as read while in Empresa 2');
  switchCompany('trafic'); await _gicAutoScan(); ok(traf(T).length===1,'D4 back in Empresa 1 → imported once ('+traf(T).length+')');
  // confirm notice clicked while in Empresa 2
  reset(); files[lblOf(D5)]={mtime:1000,csv:HN+R(D5,302,'OLD','66,5','0','E')}; await _gicAutoScan();
  files[lblOf(D5)]={mtime:2000,csv:HN+R(D5,302,'OLD','90','0','E')}; await _gicAutoScan();
  const cn=document.querySelector('[data-gic-confirm]'); switchCompany('cempla');
  if(cn){ cn.querySelector('[data-testid=gic-confirm-apply]').click(); await sleep(200); cn.querySelector('[data-testid=gic-confirm-skip]').click(); await sleep(200); }
  ok(!!cn && Object.values(state.byDate).flat().filter(e=>e._csv).length===0,'D5 confirm Apply/Skip clicked in Empresa 2 → cempla untouched');
  switchCompany('trafic'); ok(ent(I5,302).importe===66.5,'D6 Empresa 1 old day untouched by clicks in Empresa 2');
  document.querySelectorAll('[data-gic-confirm]').forEach(x=>x.remove());

  // E · same numExp in two different days are independent
  reset(); files[lblOf(D0)]={mtime:1000,csv:HN+R(D0,400,'DOS','66,5','0','E')}; files[lblOf(D1)]={mtime:1000,csv:HN+R(D1,400,'DOS','66,5','0','E')};
  await _gicAutoScan(); ok(traf(T).length===1 && traf(Y).length===1,'E1 same numExp on 2 days → one per day');
  files[lblOf(D1)]={mtime:2000,csv:HN+R(D1,401,'X','10','0','E')}; await _gicAutoScan();
  ok(!ent(Y,400) && ent(T,400),'E2 removing exp 400 from yesterday file keeps today');
  files[lblOf(D0)]={mtime:2000,csv:HN+R(D0,400,'DOS','99','0','E')}; await _gicAutoScan();
  ok(ent(T,400).importe===99 && traf(Y).every(e=>e.importe!==99),'E3 price change today does not touch yesterday');
  // file of day D0 containing a row of D1 with exp 401 → ignored for D1
  files[lblOf(D0)]={mtime:3000,csv:HN+R(D0,400,'DOS','99','0','E')+R(D1,401,'X','77','0','E')}; await _gicAutoScan();
  ok(ent(Y,401).importe===10 && traf(Y).length===1,'E4 other-date rows in a file never modify that other day');

  // F · numExp column partly blank
  reset(); files[lblOf(D0)]={mtime:1000,csv:HN+R(D0,501,'CON','66,5','0','E')+R(D0,'','SIN','40','0','E')+R(D0,'','SIN','40','0','E')+R(D0,'','OTRA','30','0','T')};
  await _gicAutoScan(); ok(traf(T).length===4,'F1 mixed blank numExp → 4 entries ('+traf(T).length+')');
  files[lblOf(D0)].mtime=2000; await _gicAutoScan(); ok(traf(T).length===4,'F2 resave same → no dup');
  files[lblOf(D0)]={mtime:3000,csv:HN+R(D0,501,'CON','66,5','0','E')+R(D0,'','SIN','40','0','E')+R(D0,'','OTRA','35','0','T')};
  await _gicAutoScan(); const sinN=traf(T).filter(e=>/SIN/.test(e.nombre)).length, otra=traf(T).filter(e=>/OTRA/.test(e.nombre));
  ok(traf(T).length===3 && sinN===1 && otra.length===1 && otra[0].importe===35,'F3 one blank duplicate removed + price change on blank → 3 entries ('+traf(T).length+', SIN='+sinN+', OTRA='+otra.map(x=>x.importe)+')');
  const t3=computeTotals(entriesOf(T)); ok(r2(t3.byFp.E)===106.5 && r2(t3.byFp.T)===35,'F4 totals after blank-numExp sync E=106,5 T=35 ('+t3.byFp.E+','+t3.byFp.T+')');
  // a manual (non-CSV) entry identical to a blank-exp row must never be removed
  state.byDate[T].push({id:'manF',kind:'TRAF',tipo:'Renovación',grupo:'Conducir',nombre:'SIN AP',importe:40,tasa:0,fp:'E',fpTasa:'E'}); saveState();
  files[lblOf(D0)]={mtime:4000,csv:HN+R(D0,501,'CON','66,5','0','E')+R(D0,'','OTRA','35','0','T')};
  await _gicAutoScan(); ok(traf(T).some(e=>e.id==='manF') && !traf(T).some(e=>e._csv&&/SIN/.test(e.nombre)),'F5 blank row removed from file → CSV one gone, manual identical kept');

  // G · dry-run (old-day confirmation) does not mutate real state / storage
  reset(); files[lblOf(D5)]={mtime:1000,csv:HN+R(D5,601,'DRY','66,5','0','E')+R(D5,602,'DRY2','40','0','E')}; await _gicAutoScan();
  const snapState=JSON.stringify(state.byDate[I5]), snapLS=localStorage.getItem(Object.keys(localStorage).find(k=>localStorage.getItem(k)&&localStorage.getItem(k).includes('"'+I5+'"')&&k!==GIC_AUTO_KEY)||''), snapMap=localStorage.getItem(GIC_AUTO_KEY);
  files[lblOf(D5)]={mtime:2000,csv:HN+R(D5,601,'DRY','99','0','T')+R(D5,603,'NEW','10','0','E')}; await _gicAutoScan();
  ok(!!document.querySelector('[data-gic-confirm]'),'G1 change+removal+add on old day → asks');
  ok(JSON.stringify(state.byDate[I5])===snapState && localStorage.getItem(GIC_AUTO_KEY)===snapMap,'G2 dry-run left state & GIC map untouched');
  document.querySelector('[data-testid=gic-confirm-view]').click(); await sleep(200);
  const md=document.querySelector('[data-testid=gic-diff-modal]'); const mt=md?md.innerText:'';
  ok(/CAMBIA/.test(mt)&&/SE QUITA/.test(mt)&&/NUEVA/.test(mt)&&/Tarjeta/.test(mt),'G3 diff modal lists CAMBIA / SE QUITA / NUEVA with FP');
  ok(JSON.stringify(state.byDate[I5])===snapState,'G4 opening diff view did not mutate');
  md.querySelector('[data-testid=gic-diff-close]').click(); await sleep(100);
  ok(!document.querySelector('[data-testid=gic-diff-modal]') && !!document.querySelector('[data-gic-confirm]'),'G5 close modal keeps notice');
  document.querySelector('[data-testid=gic-confirm-view]').click(); await sleep(200);
  document.querySelector('[data-testid=gic-diff-skip]').click(); await sleep(300);
  ok(traf(I5).length===3 && ent(I5,601).importe===66.5 && ent(I5,602) && ent(I5,603),'G6 diff «No aplicar» → only new added, nothing modified/removed');
  files[lblOf(D5)].mtime=3000; await _gicAutoScan();
  const c6=document.querySelector('[data-gic-confirm]'); ok(!!c6,'G7 resave → asks again');
  if(c6){ c6.querySelector('[data-testid=gic-confirm-apply]').click(); await sleep(300); }
  ok(traf(I5).length===2 && ent(I5,601).importe===99 && ent(I5,601).fp==='T' && !ent(I5,602) && ent(I5,603),'G8 Aplicar → 601 updated, 602 removed, 603 kept (no dup) ('+traf(I5).map(e=>e.numExp+':'+e.importe).join(',')+')');

  // H · same numExp twice in a file with different amounts (GIC export glitch)
  reset(); files[lblOf(D0)]={mtime:1000,csv:HN+R(D0,701,'DUP','66,5','0','E')+R(D0,701,'DUP','70','0','E')};
  await _gicAutoScan(); info('H1 same numExp twice w/ different importe → entries='+traf(T).length+' importe='+traf(T).map(e=>e.importe));
  files[lblOf(D0)].mtime=2000; await _gicAutoScan(); const n1=document.querySelectorAll('[data-testid=gic-auto-notice]').length;
  info('H2 resave same file → entries='+traf(T).length+' importe='+traf(T).map(e=>e.importe)+' notices='+n1);

  // I · DNI auto-detect vs numExp column without DNI header (5+ digit expedientes)
  reset(); const HX='FECHA;NOMBRE;APELLIDO1;APELLIDO2;NÚMERO;TIPO;GRUPO;IMPORTE;TASA;FP\n';
  const RX=n=>`${txtOf(D0)};P${n};AP;;${n};Renovación;Conducir;66,5;0;E\n`;
  await importTrafficRows(parseCSV(HX+RX(12345)+RX(12346)+RX(12347)));
  info('I1 no DNI header, 5-digit NÚMERO → dni='+traf(T).map(e=>e.dni).join(',')+' numExp='+traf(T).map(e=>e.numExp).join(','));

  // J · Reserva/cajón separation between companies
  reset(); const tr0=panel(); const resTraf=r2(reservaCambio());
  switchCompany('cempla'); localStorage.removeItem(_resAdjKey()); setSaldoInicial({fecha:S,efectivo:1000,banco:2000,cambio:50}); saveCambio({_bulk:50}); setDate(T); const ce0=panel(); const resCem=r2(reservaCambio());
  state.byDate[T]=(state.byDate[T]||[]); state.byDate[T].push({id:'cbk',kind:'DH',tipo:'DEBE',grupo:'-',nombre:'Traspaso Banco → Reserva de cambio',importe:20,fp:'X',_internal:true,_transferDir:'banco_to_reserva',_reservaSynced:true}); saveState(); saveCambio({_bulk:70});
  const ce1=panel(); ok(r2(ce1.banco)===r2(ce0.banco-20) && r2(ce1.tot)===r2(ce0.tot+20),'J1 Empresa 2 banco→cajón: banco −20, efectivo +20');
  switchCompany('trafic'); setDate(T); const tr1=panel();
  ok(r2(reservaCambio())===resTraf && tr1.tot===tr0.tot && tr1.banco===tr0.banco,'J2 Empresa 1 reserve/totals untouched by Empresa 2 transfer ('+resTraf+' vs '+resCem+')');
  switchCompany('cempla'); state.byDate={}; saveState(); localStorage.removeItem(_resAdjKey()); switchCompany('trafic');

  // K · Audit: internal transfers & free refunds excluded, client refund grouped, duplicates still shown
  reset(); state.byDate[T]=[
    {id:'k1',kind:'TRAF',_csv:true,tipo:'Renovación',grupo:'Conducir',nombre:'PEPE GOMEZ RUIZ',importe:66.5,tasa:0,fp:'E',fpTasa:'E'},
    {id:'k2',kind:'TRAF',tipo:'Renovación',grupo:'Conducir',nombre:'PEPE GOMEZ RUIZ',importe:0,tasa:0,fp:'E',fpTasa:'E'},
    {id:'k3',kind:'DH',tipo:'DEBE',grupo:'-',nombre:'Traspaso Caja → Reserva de cambio',importe:50,fp:'E',_internal:true,_transferDir:'caja_to_reserva'},
    {id:'k4',kind:'DH',tipo:'DEBE',grupo:'-',nombre:'Traspaso Caja → Reserva de cambio',importe:50,fp:'E',_internal:true,_transferDir:'caja_to_reserva'},
    {id:'k5',kind:'DH',tipo:'DEBE',grupo:'-',nombre:'Devolución libre',importe:5,fp:'E',_freeRefund:true},
    {id:'k6',kind:'DH',tipo:'DEBE',grupo:'-',nombre:'Devolución tasa',importe:24.58,fp:'E',_tasaRefund:true,refEntryId:'k7',refEntryDate:T},
    {id:'k7',kind:'TRAF',tipo:'Renovación',grupo:'Conducir',nombre:'LAURA VIDAL',importe:66.5,tasa:24.58,fp:'E',fpTasa:'E'}]; saveState();
  const au=computeAudit(T,T); const js=JSON.stringify(au);
  ok(!/Reserva de cambio/.test(js) && !/Devolución libre/.test(js),'K1 audit excludes internal transfers & free refunds');
  ok(/PEPE GOMEZ/.test(js),'K2 audit still lists real duplicate PEPE GOMEZ RUIZ');
  ok(!/LAURA VIDAL/.test(js) && !/Devoluci/.test(js.replace(/"tipo":"[^"]*"/g,'')),'K3 una sola revisión + su devolución → no se lista como posible fallo (ni la devolución sale sola)');
  info('K keys='+Object.keys(au||{}).join(','));
  reset(); state.byDate={}; saveState();
  return {pass,fail,out};
}
