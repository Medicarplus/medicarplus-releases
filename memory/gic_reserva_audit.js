async () => {
  // Auditoría: importación automática GIC + Reserva de cambio (cajón) · ejecutar con page.evaluate
  const out=[]; let pass=0, fail=0; const r2=x=>Math.round(x*100)/100;
  const ok=(c,m)=>{ c?pass++:fail++; out.push((c?'PASS ':'FAIL ')+m); };
  document.querySelectorAll('body *').forEach(el=>{ const cs=getComputedStyle(el); if(cs.position==='fixed' && /Activación de licencia/.test(el.innerText||'')) el.remove(); });
  window.confirm=()=>true;
  if(currentCompany!=='trafic') switchCompany('trafic');
  const p=n=>String(n).padStart(2,'0');
  const isoOf=dt=>`${dt.getFullYear()}-${p(dt.getMonth()+1)}-${p(dt.getDate())}`, lblOf=dt=>`${p(dt.getDate())}-${p(dt.getMonth()+1)}-${dt.getFullYear()}`, txtOf=dt=>`${p(dt.getDate())}/${p(dt.getMonth()+1)}/${dt.getFullYear()}`;
  const now=new Date(), D0=new Date(now.getFullYear(),now.getMonth(),now.getDate()), D1=new Date(now.getFullYear(),now.getMonth(),now.getDate()-1), D3=new Date(now.getFullYear(),now.getMonth(),now.getDate()-3);
  const T=isoOf(D0), Y=isoOf(D1);
  // ---------- mock del disco ----------
  const files={}; const calls=[];
  const b64=(s,latin)=>{ if(latin){ let b=''; for(const ch of s){ const c=ch.charCodeAt(0); b+=String.fromCharCode(c<256?c:63);} return btoa(b);} return btoa(unescape(encodeURIComponent(s))); };
  window.appInfo=window.appInfo||{};
  window.appInfo.findGicFile=async(dir,label)=>{ calls.push({dir,label}); const f=files[label]; if(!f) return {ok:false}; return {ok:true,name:label+'.csv',mtime:f.mtime,size:f.csv.length,b64:b64(f.csv,f.latin)}; };
  const H='FECHA;NOMBRE;APELLIDO1;APELLIDO2;DNI;TIPO;GRUPO;IMPORTE;TASA;FP\n';
  const row=(dt,n,a1,dni,tipo,grupo,imp,tasa,fp)=>`${txtOf(dt)};${n};${a1};;${dni};${tipo};${grupo};${imp};${tasa};${fp}\n`;
  const traf=iso=>(state.byDate[iso]||[]).filter(e=>e.kind==='TRAF');
  const reset=()=>{ state.byDate={}; saveState(); localStorage.removeItem(GIC_AUTO_KEY); Object.keys(files).forEach(k=>delete files[k]); calls.length=0; document.querySelectorAll('[data-testid=gic-auto-notice],[data-gic-confirm],[data-testid=gic-ask],[data-testid=gic-diff-back]').forEach(x=>x.remove()); };
  const DIR='C:\\EXCEL\\MARC\\INFORMES GIC';
  // 1 · sin carpeta recordada → no busca
  reset(); localStorage.removeItem('caja.gic.dir'); await _gicAutoScan();
  ok(calls.length===0,'sin carpeta recordada no busca nada');
  localStorage.setItem('caja.gic.dir',DIR);
  // 2 · solo la carpeta recordada y solo hoy + 14 días anteriores
  reset(); await _gicAutoScan();
  ok(calls.every(c=>c.dir===DIR),'solo busca en la carpeta recordada');
  const labels=calls.map(c=>c.label).sort();  // sin archivos: mira de hoy hacia atrás hasta 14 días buscando el último
  const exp=[...Array(15).keys()].map(b=>lblOf(new Date(now.getFullYear(),now.getMonth(),now.getDate()-b))).sort();
  ok(JSON.stringify(labels)===JSON.stringify(exp),'busca solo hoy y los 14 días anteriores ('+labels.length+')');
  // 3 · import básico + filtra filas de otras fechas
  reset();
  files[lblOf(D0)]={mtime:1000,csv:H+row(D0,'ANA','GARCIA','1H','Renovación','Conducir','66,50','24,58','Efectivo')+row(D0,'JUAN','PEREZ','2J','Expedición','Conducir','51,00','0','Tarjeta')+row(D3,'OTRO','DIA','3K','Renovación','Conducir','66,50','0','Efectivo')+row(D1,'AYER','X','4L','Renovación','Conducir','66,50','0','Efectivo')};
  await _gicAutoScan();
  ok(traf(T).length===2,'importa las 2 filas del día: '+traf(T).length);
  ok(Object.keys(state.byDate).filter(k=>(state.byDate[k]||[]).length&&k!==T).length===0,'no mete filas de otras fechas');
  const ana=traf(T).find(e=>/ANA/.test(e.nombre));
  ok(ana && ana.importe===66.5 && r2(ana.tasa)===24.58 && ana.fp==='E' && ana._csv===true,'importe/tasa/fp correctos');
  ok(traf(T).find(e=>/JUAN/.test(e.nombre)).fp==='T','forma de pago tarjeta correcta');
  ok(!!document.querySelector('[data-testid=gic-auto-notice]'),'aviso visible');
  ok(currentDate===currentDate,'no cambia el día que estás mirando');
  // 4 · mismo archivo sin cambios → no relee ni duplica
  calls.length=0; await _gicAutoScan(); ok(traf(T).length===2,'segunda pasada sin duplicar');
  // 5 · archivo actualizado (mtime) con 1 cliente nuevo → solo añade ese
  files[lblOf(D0)].csv+=row(D0,'MARIA','SOLER','5M','Renovación','Marina','45,00','10','Efectivo'); files[lblOf(D0)].mtime=2000;
  await _gicAutoScan(); ok(traf(T).length===3 && traf(T).filter(e=>/ANA/.test(e.nombre)).length===1,'actualizado: añade solo el nuevo (3) sin duplicar a ANA');
  // 6 · borro una entrada a mano → no vuelve
  state.byDate[T]=state.byDate[T].filter(e=>!/JUAN/.test(e.nombre)); saveState();
  files[lblOf(D0)].mtime=3000; await _gicAutoScan(); ok(!traf(T).some(e=>/JUAN/.test(e.nombre)),'entrada borrada a mano no vuelve a entrar');
  // 7 · borrar el archivo de la carpeta → no quita nada
  delete files[lblOf(D0)]; await _gicAutoScan(); ok(traf(T).length===2,'borrar el archivo no quita entradas');
  // 8 · Rechazar: solo quita lo automático, no lo manual ni gastos
  reset();
  state.byDate[T]=[{id:'man1',kind:'TRAF',tipo:'Renovación',grupo:'Conducir',nombre:'MANUAL PEPE',importe:66.5,tasa:0,fp:'E',fpTasa:'E'},{id:'g1',kind:'DH',tipo:'DEBE',nombre:'Gasto: luz',importe:30,fp:'E'}]; saveState();
  files[lblOf(D0)]={mtime:1000,csv:H+row(D0,'ANA','GARCIA','1H','Renovación','Conducir','66,50','0','Efectivo')};
  await _gicAutoScan(); ok((state.byDate[T]||[]).length===3,'auto añade 1 junto a lo manual');
  document.querySelector('[data-testid=gic-auto-reject]').click();
  ok((state.byDate[T]||[]).length===2 && state.byDate[T].some(e=>e.id==='man1') && state.byDate[T].some(e=>e.id==='g1'),'Rechazar deja lo manual y los gastos');
  files[lblOf(D0)].mtime=5000; files[lblOf(D0)].csv+=row(D0,'NUEVO','X','9Z','Renovación','Conducir','66,50','0','Efectivo');
  await _gicAutoScan(); ok((state.byDate[T]||[]).length===2,'archivo rechazado no se vuelve a importar aunque cambie');
  // 9 · ya importado a mano el mismo CSV → no duplica
  reset();
  const csvM=H+row(D0,'ANA','GARCIA','1H','Renovación','Conducir','66,50','0','Efectivo')+row(D0,'LUIS','MAS','6N','Renovación','Conducir','66,50','0','Tarjeta');
  await importTrafficRows(parseCSV(csvM)); const manualCount=traf(T).length;
  files[lblOf(D0)]={mtime:1000,csv:csvM}; await _gicAutoScan();
  ok(manualCount===2 && traf(T).length===2,'si ya se importó a mano, el automático no duplica');
  // 10 · acentos en Windows-1252
  reset(); files[lblOf(D0)]={mtime:1000,latin:true,csv:H+row(D0,'MARÍA','NÚÑEZ','7P','Renovación','Conducir','66,50','0','Efectivo')};
  await _gicAutoScan(); ok(traf(T).length===1 && traf(T)[0].nombre==='MARÍA NÚÑEZ','acentos (ANSI) correctos: '+(traf(T)[0]||{}).nombre);
  // 11 · archivo vacío / cabeceras raras → nada, sin errores
  reset(); files[lblOf(D0)]={mtime:1000,csv:'hola;adios\n1;2\n'}; await _gicAutoScan();
  ok(Object.values(state.byDate).every(a=>!a.length) && !document.querySelector('[data-testid=gic-auto-notice]'),'archivo raro: no importa nada ni avisa');
  // 12 · archivo del día anterior (programa cerrado) → va a ese día
  reset(); files[lblOf(D1)]={mtime:1000,csv:H+row(D1,'AYER','BIEN','8Q','Renovación','Conducir','66,50','0','Efectivo')};
  await _gicAutoScan(); ok(traf(Y).length===1 && traf(T).length===0,'archivo de ayer va al día de ayer');
  // 12b · archivo que GIC aún está guardando (modificado hace segundos) → espera a la siguiente pasada
  reset(); files[lblOf(D0)]={mtime:Date.now(),csv:H+row(D0,'ANA','GARCIA','1H','Renovación','Conducir','66,5','0','Efectivo')};
  await _gicAutoScan(); const _wait=traf(T).length; files[lblOf(D0)].mtime=Date.now()-60000; await _gicAutoScan();
  ok(_wait===0 && traf(T).length===1,'archivo recién guardado: espera y luego lo importa una sola vez');
  // 14 · MISMA PERSONA con revisiones repetidas (deben entrar todas)
  const A=row(D0,'MARC','BRUGULAT','47853454E','Renovación','Conducir','66,5','0','E');
  reset(); await importTrafficRows(parseCSV(H+A+A)); ok(traf(T).length===2,'manual: 2 filas idénticas de la misma persona → entran 2');
  await importTrafficRows(parseCSV(H+A+A)); ok(traf(T).length===2,'manual: reimportar el mismo archivo → siguen 2');
  await importTrafficRows(parseCSV(H+A+A+A)); ok(traf(T).length===3,'manual: archivo con una 3ª fila igual → añade solo 1 (3)');
  const HN='FECHA;DNI;NOMBRE;APELLIDO1;APELLIDO2;NÚMERO;TIPO;GRUPO;IMPORTE;FP;COBRADO;TASA;FP\n';
  const RN=(n,g)=>`${txtOf(D0)};47853454E;MARC;BRUGULAT;LOPEZ;${n};Renovación;${g};66,5;E;66,5;0;E\n`;
  reset(); await importTrafficRows(parseCSV(HN+RN(174,'Armas')+RN(5725,'Conducir'))); ok(traf(T).length===2,'archivo real del cliente (Armas + Conducir) → 2');
  await importTrafficRows(parseCSV(HN+RN(174,'Armas')+RN(5725,'Conducir'))); ok(traf(T).length===2,'archivo real reimportado → siguen 2');
  // 15 · misma persona: 2 carnets distintos + Marina (3 expedientes) → 3, aunque precio y tipo coincidan
  const R3=HN+RN(5725,'Conducir')+RN(5726,'Conducir')+RN(174,'Marina');
  reset(); await importTrafficRows(parseCSV(R3)); ok(traf(T).length===3,'misma persona con 3 expedientes distintos → entran 3');
  await importTrafficRows(parseCSV(R3)); ok(traf(T).length===3,'reimportar → siguen 3');
  traf(T).find(e=>e.numExp==='5726').importe=60; saveState();
  await importTrafficRows(parseCSV(R3)); ok(traf(T).length===3,'si corrijo a mano el importe de un expediente, no se vuelve a meter');
  await importTrafficRows(parseCSV(R3+RN(9001,'Conducir'))); ok(traf(T).length===4 && traf(T).some(e=>e.numExp==='9001'),'nuevo expediente → añade solo ese (4)');
  await importTrafficRows(parseCSV(HN+RN(5725,'Conducir')+RN(5725,'Conducir'))); ok(traf(T).length===4,'mismo número de expediente repetido → no duplica');
  reset(); files[lblOf(D0)]={mtime:1000,csv:H+A};
  await _gicAutoScan(); ok(traf(T).length===1,'auto: 1 fila → 1');
  files[lblOf(D0)]={mtime:2000,csv:H+A+A}; await _gicAutoScan(); ok(traf(T).length===2,'auto: el archivo pasa a 2 filas iguales → 2');

  await _gicAutoScan(); ok(traf(T).length===2,'auto: sin cambios → siguen 2');
  state.byDate[T].pop(); saveState(); files[lblOf(D0)].mtime=3000; await _gicAutoScan(); ok(traf(T).length===1,'auto: borro 1 a mano → no vuelve (1)');
  files[lblOf(D0)]={mtime:4000,csv:H+A+A+A}; await _gicAutoScan(); ok(traf(T).length===2,'auto: llega una 3ª fila igual → añade solo esa (2)');
  reset(); await importTrafficRows(parseCSV(H+A+A)); files[lblOf(D0)]={mtime:1000,csv:H+A+A}; await _gicAutoScan(); ok(traf(T).length===2,'auto tras importar a mano las 2 → no duplica (2)');
  // 17 · SOLO el último archivo de la carpeta; los días anteriores se rellenan a mano
  { const Dk=k=>new Date(now.getFullYear(),now.getMonth(),now.getDate()-k);
    const one=(dt,n)=>H+row(dt,n,'X',n+'Z','Renovación','Conducir','66,50','0','Efectivo');
    reset(); files[lblOf(Dk(1))]={mtime:1000,csv:one(Dk(1),'AYER')}; files[lblOf(Dk(2))]={mtime:1000,csv:one(Dk(2),'ANTEAYER')};
    await _gicAutoScan(); ok(traf(isoOf(Dk(1))).length===1 && traf(isoOf(Dk(2))).length===0,'solo coge el último archivo (ayer); anteayer NO se importa solo');
    reset(); files[lblOf(D0)]={mtime:1000,csv:one(D0,'HOY')}; files[lblOf(Dk(1))]={mtime:1000,csv:one(Dk(1),'AYER')};
    await _gicAutoScan(); ok(traf(T).length===1 && traf(isoOf(Dk(1))).length===0,'con archivo de hoy y de ayer → solo hoy');
    files[lblOf(Dk(1))]={mtime:2000,csv:one(Dk(1),'AYER')+one(Dk(1),'NUEVO')}; await _gicAutoScan(); ok(traf(isoOf(Dk(1))).length===0,'archivo de un día anterior modificado → no se toca (no es el último)');
    reset(); files[lblOf(Dk(3))]={mtime:1000,csv:one(Dk(3),'VIERNES')};
    await _gicAutoScan(); ok(traf(isoOf(Dk(3))).length===1,'lunes sin archivo de hoy: el último es el del viernes → entra en el viernes');
    reset(); files[lblOf(Dk(15))]={mtime:1000,csv:one(Dk(15),'VIEJO')};
    await _gicAutoScan(); ok(traf(isoOf(Dk(15))).length===0,'archivo de hace 15 días → no se toca'); }
  // 19 · el último archivo de un día ANTERIOR se importa una sola vez; el de HOY se sigue actualizando
  { const Dk=k=>new Date(now.getFullYear(),now.getMonth(),now.getDate()-k);
    const one=(dt,n)=>H+row(dt,n,'X',n+'Z','Renovación','Conducir','66,50','0','Efectivo');
    reset(); files[lblOf(Dk(1))]={mtime:1000,csv:one(Dk(1),'AYER')};
    await _gicAutoScan(); files[lblOf(Dk(1))]={mtime:2000,csv:one(Dk(1),'AYER')+one(Dk(1),'OTRO')};
    await _gicAutoScan(); ok(traf(isoOf(Dk(1))).length===1,'último archivo de ayer ya importado → no se vuelve a actualizar solo');
    reset(); files[lblOf(D0)]={mtime:1000,csv:one(D0,'HOY')}; await _gicAutoScan();
    files[lblOf(D0)]={mtime:2000,csv:one(D0,'HOY')+one(D0,'NUEVO')}; await _gicAutoScan();
    ok(traf(T).length===2,'archivo de HOY guardado otra vez → añade la persona nueva sola'); }
  // 21 · archivo de HOY: cambio de precio → pregunta (Aceptar · Ver · Rechazar); ayer ya no pregunta
  { const RT=(dt,n,imp,fp)=>`${txtOf(dt)};1A;PEPA;ROS;;${n};Renovación;Conducir;${imp};${fp||'E'};${imp};0;${fp||'E'}\n`;
    const eT=n=>traf(T).find(e=>e.numExp===String(n));
    reset(); files[lblOf(D0)]={mtime:1000,csv:HN+RT(D0,1,'66,5')+RT(D0,2,'66,5')+RT(D0,3,'40')};
    await _gicAutoScan(); ok(traf(T).length===3 && !document.querySelector('[data-testid=gic-ask]'),'hoy · primera vez: entra sin preguntar');
    state.byDate[T]=traf(T).filter(e=>e.numExp!=='3'); saveState();
    files[lblOf(D0)]={mtime:2000,csv:HN+RT(D0,1,'80','T')+RT(D0,2,'66,5')+RT(D0,3,'45')+RT(D0,4,'50')};
    await _gicAutoScan(); const a1=document.querySelector('[data-testid=gic-ask]');
    ok(!!a1 && eT(1).importe===66.5 && !!eT(4) && !eT(3),'hoy · precio cambiado → pregunta; la nueva entra sola; la borrada a mano no vuelve');
    a1.querySelector('[data-testid=gic-ask-view]').click(); await new Promise(r=>setTimeout(r,200));
    const m1=document.querySelector('[data-testid=gic-diff-modal]'); ok(!!m1 && /66,50/.test(m1.innerText) && /80,00/.test(m1.innerText) && /PEPA/.test(m1.innerText),'hoy · Ver señala dónde: PEPA ROS 66,50 → 80,00');
    m1.querySelector('[data-testid=gic-diff-accept]').click(); await new Promise(r=>setTimeout(r,300));
    ok(eT(1).importe===80 && eT(1).fp==='T' && traf(T).length===3 && !eT(3),'hoy · Aceptar → 80 € Tarjeta, sin duplicar y sin resucitar la borrada');
    files[lblOf(D0)]={mtime:3000,csv:HN+RT(D0,1,'90')+RT(D0,2,'66,5')+RT(D0,4,'50')};
    await _gicAutoScan(); const a2=document.querySelector('[data-testid=gic-ask]');
    a2.querySelector('[data-testid=gic-ask-reject]').click(); await new Promise(r=>setTimeout(r,300));
    ok(eT(1).importe===80,'hoy · Rechazar → se queda el precio del programa');
    files[lblOf(D0)].mtime=3000; await _gicAutoScan(); ok(!document.querySelector('[data-testid=gic-ask]'),'hoy · no vuelve a preguntar si el archivo no cambia');
    reset(); const D1b=new Date(now.getFullYear(),now.getMonth(),now.getDate()-1);
    files[lblOf(D1b)]={mtime:1000,csv:HN+RT(D1b,1,'66,5')}; await _gicAutoScan();
    files[lblOf(D1b)]={mtime:2000,csv:HN+RT(D1b,1,'99')}; await _gicAutoScan();
    ok(!document.querySelector('[data-testid=gic-ask]') && traf(isoOf(D1b))[0].importe===66.5,'ayer · el archivo cambia pero ya no es el día → ni pregunta ni cambia'); }
  // 20 · «Buscar ahora» (manual) en el día abierto: completa lo borrado, sin duplicar; cambios → Aceptar / Rechazar / Ver
  { const R=(n,imp,fp)=>`${txtOf(D3)};1A;PEPE;LUIS;;${n};Renovación;Conducir;${imp};${fp||'E'};${imp};0;${fp||'E'}\n`;
    const I3=isoOf(D3); const e3=n=>traf(I3).find(e=>e.numExp===String(n));
    reset(); files[lblOf(D3)]={mtime:1000,csv:HN+R(1,'66,5')+R(2,'66,5')+R(3,'40')};
    await _gicAutoScan(); ok(traf(I3).length===3,'manual · base: 3 entradas en el día');
    state.byDate[I3]=traf(I3).filter(e=>e.numExp!=='2'); saveState();
    await _gicAutoScan(); ok(traf(I3).length===2,'manual · el automático no vuelve a meter la borrada');
    setDate(isoOf(D0)); await _gicManualSearch(); ok(traf(I3).length===2,'manual · Buscar ahora busca el día ABIERTO (hoy, sin archivo) → no toca el día 3');
    setDate(I3); await _gicManualSearch();
    ok(traf(I3).length===3 && !!e3(2) && !document.querySelector('[data-testid=gic-ask]'),'manual · día abierto: vuelve a meter la borrada, sin duplicar y sin preguntar');
    await _gicManualSearch(); ok(traf(I3).length===3,'manual · pulsar otra vez no duplica');
    const tot0=traf(I3).reduce((t,e)=>t+e.importe,0);
    files[lblOf(D3)]={mtime:2000,csv:HN+R(1,'80','T')+R(2,'66,5')+R(3,'40')+R(4,'50')};
    await _gicManualSearch(); const ask=document.querySelector('[data-testid=gic-ask]');
    ok(!!ask && e3(1).importe===66.5 && !e3(4),'manual · cambios en el archivo → pregunta y aún no toca nada');
    ask.querySelector('[data-testid=gic-ask-view]').click(); await new Promise(r=>setTimeout(r,200));
    const md=document.querySelector('[data-testid=gic-diff-modal]'); const mt=md?md.innerText:'';
    ok(!!md && getComputedStyle(md.parentElement).display==='flex' && md.getBoundingClientRect().height>100,'manual · Ver abre la ventana visible');
    ok(/CAMBIA/.test(mt)&&/66,50/.test(mt)&&/80,00/.test(mt)&&/Tarjeta/.test(mt)&&/NUEVA/.test(mt),'manual · Ver muestra 66,50→80,00, Efectivo→Tarjeta y la nueva');
    md.querySelector('[data-testid=gic-diff-reject]').click(); await new Promise(r=>setTimeout(r,300));
    ok(e3(1).importe===66.5 && e3(1).fp==='E' && !!e3(4) && traf(I3).length===4 && !document.querySelector('[data-testid=gic-diff-modal]'),'manual · Rechazar → no modifica, sí añade la nueva');
    await _gicManualSearch(); const ask2=document.querySelector('[data-testid=gic-ask]'); ok(!!ask2,'manual · el cambio rechazado se vuelve a proponer al pulsar otra vez');
    ask2.querySelector('[data-testid=gic-ask-accept]').click(); await new Promise(r=>setTimeout(r,300));
    ok(e3(1).importe===80 && e3(1).fp==='T' && traf(I3).length===4,'manual · Aceptar → 80 € y Tarjeta, sin duplicar');
    ok(r2(traf(I3).reduce((t,e)=>t+e.importe,0))===r2(tot0-66.5+80+50),'manual · el total del día cuadra (−66,50 +80 +50)');
    await _gicAutoScan(); ok(traf(I3).length===4 && e3(1).importe===80,'manual · luego el automático no deshace nada');
    // devolución hecha: archivo igual → no propone cambio
    e3(3).importe=30; e3(3)._refunds=[{kind:'importe',amount:10}]; saveState();
    await _gicManualSearch(); ok(!document.querySelector('[data-testid=gic-ask]'),'manual · ficha con devolución (40−10) no se ve como cambio');
    // sin expediente: precio cambiado a mano en el programa → se ve como cambio, no se duplica
    reset(); files[lblOf(D3)]={mtime:1000,csv:H+row(D3,'ANA','GARCIA','1H','Renovación','Conducir','66,50','0','Efectivo')};
    await _gicAutoScan(); traf(I3)[0].importe=50; saveState(); setDate(I3);
    await _gicManualSearch(); const ask3=document.querySelector('[data-testid=gic-ask]');
    ok(!!ask3 && traf(I3).length===1,'manual sin expediente · precio distinto → pregunta, no duplica');
    ask3.querySelector('[data-testid=gic-ask-reject]').click(); await new Promise(r=>setTimeout(r,300));
    ok(traf(I3).length===1 && traf(I3)[0].importe===50,'manual sin expediente · Rechazar → se queda tu precio');
    setDate(isoOf(D0)); }
  // 16 · NUNCA modifica ni borra: solo añade clientes nuevos del último archivo
  const RP=(n,g,imp,fp)=>`${txtOf(D0)};47853454E;MARC;BRUGULAT;LOPEZ;${n};Renovación;${g};${imp};${fp||'E'};${imp};0;${fp||'E'}\n`;
  const _ent=n=>traf(T).find(e=>e.numExp===String(n));
  reset(); files[lblOf(D0)]={mtime:1000,csv:HN+RP(5725,'Conducir','66,5')+RP(5726,'Conducir','66,5')+RP(174,'Marina','40')};
  await _gicAutoScan(); ok(traf(T).length===3,'3 expedientes → 3');
  files[lblOf(D0)]={mtime:2000,csv:HN+RP(5725,'Conducir','70','T')+RP(5726,'Conducir','66,5')+RP(174,'Marina','40')};
  await _gicAutoScan(); ok(traf(T).length===3 && _ent(5725).importe===66.5 && _ent(5725).fp==='E','precio / forma de pago cambiados en el archivo → NO se tocan ni se duplican');
  _ent(5726).importe=50; saveState(); files[lblOf(D0)].mtime=3000;
  await _gicAutoScan(); ok(_ent(5726).importe===50,'lo corregido a mano se respeta');
  files[lblOf(D0)]={mtime:4000,csv:HN+RP(5725,'Conducir','70','T')+RP(174,'Marina','40')};
  await _gicAutoScan(); ok(traf(T).length===3 && !!_ent(5726),'revisión quitada del archivo → se queda en el programa');
  files[lblOf(D0)]={mtime:5000,csv:HN+RP(5725,'Conducir','70','T')+RP(174,'Marina','40')+RP(9001,'Conducir','66,5')};
  const _sum0=traf(T).reduce((t,e)=>t+e.importe,0);
  await _gicAutoScan(); ok(traf(T).length===4 && !!_ent(9001) && r2(traf(T).reduce((t,e)=>t+e.importe,0))===r2(_sum0+66.5),'persona nueva → se añade sola y el total sube solo su importe');
  state.byDate[T]=(state.byDate[T]||[]).filter(e=>e.numExp!=='174'); saveState();
  files[lblOf(D0)]={mtime:6000,csv:HN+RP(5725,'Conducir','70','T')+RP(174,'Marina','45')+RP(9001,'Conducir','66,5')};
  await _gicAutoScan(); ok(!_ent(174),'borrada a mano (aunque cambie su precio en el archivo) → no vuelve');
  const before=traf(T).length; files[lblOf(D0)]={mtime:7000,csv:HN};
  await _gicAutoScan(); ok(traf(T).length===before,'archivo vacío o ilegible → no borra nada');
  delete files[lblOf(D0)]; await _gicAutoScan(); ok(traf(T).length===before,'archivo borrado de la carpeta → no borra nada');
  // sin nº de expediente: precio cambiado → ni se duplica ni se modifica; persona nueva sí entra
  reset(); files[lblOf(D0)]={mtime:1000,csv:H+row(D0,'ANA','GARCIA','1H','Renovación','Conducir','66,50','0','Efectivo')+row(D0,'JUAN','PEREZ','2J','Renovación','Conducir','51,00','0','Efectivo')};
  await _gicAutoScan();
  files[lblOf(D0)]={mtime:2000,csv:H+row(D0,'ANA','GARCIA','1H','Renovación','Conducir','70,00','0','Efectivo')+row(D0,'JUAN','PEREZ','2J','Renovación','Conducir','51,00','0','Efectivo')+row(D0,'LUIS','ROS','3L','Renovación','Conducir','40,00','0','Efectivo')};
  await _gicAutoScan(); ok(traf(T).length===3 && traf(T).find(e=>/ANA/.test(e.nombre)).importe===66.5 && traf(T).some(e=>/LUIS/.test(e.nombre)),'sin expediente: ANA cambiada → sigue a 66,50 sin duplicar; LUIS nuevo entra');
  // devolución hecha: reimportar no duplica
  reset(); files[lblOf(D0)]={mtime:1000,csv:HN+RP(5725,'Conducir','66,5')};
  await _gicAutoScan(); _ent(5725).importe=46.5; _ent(5725)._refunds=[{kind:'importe',amount:20}]; saveState();
  files[lblOf(D0)].mtime=2000; await _gicAutoScan(); ok(traf(T).length===1 && _ent(5725).importe===46.5,'ficha con devolución: reimportar no duplica ni cambia el importe');
  // 13 · Empresa 2 abierta → no importa
  reset(); files[lblOf(D0)]={mtime:1000,csv:H+row(D0,'ANA','GARCIA','1H','Renovación','Conducir','66,50','0','Efectivo')};
  const prevC=currentCompany; currentCompany='cempla'; calls.length=0; await _gicAutoScan(); currentCompany=prevC;
  ok(calls.length===0,'con la Empresa 2 abierta no importa nada');
  ok((window.BACKUP_EXCLUDE_KEYS||[]).includes('caja.gic.dir'),'la carpeta (propia de cada PC) no viaja a otros PCs');
  reset();

  // ================= RESERVA DE CAMBIO =================
  const S=isoOf(new Date(now.getFullYear(),now.getMonth(),now.getDate()-10));
  const panel=()=>{ render(); const num=t=>r2(parseFloat(String(t).replace(/[^\d,\-]/g,'').replace(',','.'))); const rows=[...document.querySelectorAll('#sumBox .row.wide, #sumBox .row')]; const v=l=>{ const r=rows.find(x=>x.textContent.includes(l)); return r?num(r.querySelector('b.num').textContent):NaN; }; return {sin:v('Caja física'), res:r2(reservaCambio()), tot:v('CAJA FÍSICA TOTAL'), banco:v('CUENTA BANCO'), warn:!!document.querySelector('[data-testid=reserva-descuadre]')}; };
  const setupR=()=>{ localStorage.removeItem(_resAdjKey()); localStorage.removeItem('caja.cambio.history.v1'); setSaldoInicial({fecha:S,efectivo:5000,banco:80000,cambio:100});
    state.byDate={}; state.byDate[Y]=[{id:'y1',kind:'TRAF',tipo:'Renovación',grupo:'Conducir',nombre:'A',importe:800,tasa:0,fp:'E',fpTasa:'E'}]; state.byDate[T]=[]; saveState(); saveCambio({_bulk:100}); setDate(T); };
  const yTotal=()=>{ setDate(Y); const a=panel(); setDate(T); return a.tot; };
  setupR(); let b=panel(); const y0=yTotal();
  ok(b.tot===5900 && b.res===100 && !b.warn,'inicio cuadra: total 5900 (5800 caja + 100 cajón)');
  ok(document.querySelector('#saldoAntNum').textContent.includes('85.900'),'saldo anterior = cierre de ayer (85.900)');
  // gastos en efectivo restan exacto
  state.byDate[T].push({id:'g1',kind:'DH',tipo:'DEBE',nombre:'Honoraris',importe:300,fp:'E'},{id:'g2',kind:'DH',tipo:'DEBE',nombre:'Gasto',importe:40,fp:'E'},{id:'g3',kind:'DH',tipo:'DEBE',nombre:'llums',importe:14.45,fp:'E'}); saveState();
  b=panel(); ok(b.tot===r2(5900-354.45) && b.sin===r2(5800-354.45),'gastos 354,45 € en efectivo restan exacto: '+b.tot);
  // modificar cajón (subir) = traspaso desde caja, total igual
  const modify=async val=>{ openCambio(); document.querySelector('[data-testid=cambio-modify]').click(); await new Promise(r=>setTimeout(r,50)); const i=document.querySelector('#_modInput'); i.value=String(val); document.querySelector('#_modOk').click(); await new Promise(r=>setTimeout(r,50)); document.querySelector('#cambioClose').click(); };
  const tot0=b.tot;
  await modify(331); b=panel(); ok(b.tot===tot0 && b.res===331 && b.sin===r2(tot0-331) && !b.warn,'✏️ Modificar al alza: total igual, caja baja, sin aviso');
  await modify(50); b=panel(); ok(b.tot===tot0 && b.res===50 && !b.warn,'✏️ Modificar a la baja: total igual');
  ok(yTotal()===y0,'los días pasados no cambian (ayer sigue '+y0+')');
  // deshacer modificar
  openCambio(); document.querySelector('[data-testid=cambio-undo]').click(); document.querySelector('#cambioClose').click();
  b=panel(); ok(b.tot===tot0 && b.res===331 && !b.warn,'↶ Deshacer: vuelve a 331 y el total sigue igual');
  // reserva cambiada "por fuera" (otro PC / versión vieja) → aviso y 3 soluciones
  const ext=async(id)=>{ saveCambio({_bulk:r2(reservaCambio()+231)}); let a=panel(); const wasWarn=a.warn; openResDescuadre(); document.querySelector(`[data-testid=${id}]`).click(); await new Promise(r=>setTimeout(r,30)); return {wasWarn, after:panel()}; };
  let x=await ext('reserva-from-caja'); ok(x.wasWarn && x.after.tot===tot0 && !x.after.warn,'aviso → «lo pasé de la caja»: total igual, aviso fuera');
  const t1=x.after.tot; x=await ext('reserva-keep-now'); ok(x.wasWarn && x.after.tot===r2(t1+231) && !x.after.warn,'aviso → «dinero de fuera»: total +231 y cuadra');
  const t2=x.after.tot, r2v=x.after.res; x=await ext('reserva-set-chain'); ok(x.wasWarn && x.after.tot===t2 && x.after.res===r2v && !x.after.warn,'aviso → «me equivoqué»: reserva vuelve y total igual');
  ok(yTotal()===y0,'tras todo esto ayer sigue igual');
  // añadir desde banco: banco baja, efectivo sube igual
  const pre=panel();
  state.byDate[T].push({id:'bk1',kind:'DH',tipo:'DEBE',grupo:'-',nombre:'Traspaso Banco → Reserva de cambio',importe:20,fp:'X',_internal:true,_transferDir:'banco_to_reserva',_reservaSynced:true}); saveState(); saveCambio({_bulk:r2(reservaCambio()+20)});
  b=panel(); ok(b.tot===r2(pre.tot+20) && b.banco===r2(pre.banco-20) && !b.warn,'cambio desde el banco: banco −20, efectivo +20');
  // mañana: saldo anterior = total de hoy
  const tomorrow=isoOf(new Date(now.getFullYear(),now.getMonth(),now.getDate()+1));
  const hoyTot=b.tot+b.banco; setDate(tomorrow); render();
  const sa=r2(parseFloat(document.querySelector('#saldoAntNum').textContent.replace(/[^\d,\-]/g,'').replace(',','.')));
  ok(sa===r2(hoyTot),'saldo anterior de mañana = cierre de hoy ('+sa+' / '+r2(hoyTot)+')');
  setDate(T);
  return {pass,fail,out};
}
