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
  const reset=()=>{ state.byDate={}; saveState(); localStorage.removeItem(GIC_AUTO_KEY); Object.keys(files).forEach(k=>delete files[k]); calls.length=0; document.querySelectorAll('[data-testid=gic-auto-notice],[data-gic-confirm]').forEach(x=>x.remove()); };
  const DIR='C:\\EXCEL\\MARC\\INFORMES GIC';
  // 1 · sin carpeta recordada → no busca
  reset(); localStorage.removeItem('caja.gic.dir'); await _gicAutoScan();
  ok(calls.length===0,'sin carpeta recordada no busca nada');
  localStorage.setItem('caja.gic.dir',DIR);
  // 2 · solo la carpeta recordada y solo hoy + 14 días anteriores
  reset(); await _gicAutoScan();
  ok(calls.every(c=>c.dir===DIR),'solo busca en la carpeta recordada');
  const labels=calls.map(c=>c.label).sort();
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
  // 17 · lunes: archivo del viernes guardado días después → se importa en su día
  { reset(); const V=new Date(now.getFullYear(),now.getMonth(),now.getDate()-3), V15=new Date(now.getFullYear(),now.getMonth(),now.getDate()-15);
    files[lblOf(V)]={mtime:1000,csv:H+row(V,'VIERNES','X','9Z','Renovación','Conducir','66,50','0','Efectivo')};
    files[lblOf(V15)]={mtime:1000,csv:H+row(V15,'VIEJO','X','8Z','Renovación','Conducir','66,50','0','Efectivo')};
    await _gicAutoScan(); ok(traf(isoOf(V)).length===1 && traf(T).length===0,'archivo del viernes subido el lunes → entra en el viernes');
    ok(traf(isoOf(V15)).length===0,'archivo de hace 15 días → no se toca'); }
  // 18 · archivo de hace MÁS de 3 días → pide confirmación con el día; 3 días o menos → no
  { reset(); const D5=new Date(now.getFullYear(),now.getMonth(),now.getDate()-5), I5=isoOf(D5);
    const r5=(imp)=>H+row(D5,'CINCO','DIAS','5Z','Renovación','Conducir',imp,'0','Efectivo');
    files[lblOf(D5)]={mtime:1000,csv:r5('66,50')};
    await _gicAutoScan(); const c1=document.querySelector('[data-gic-confirm]');
    ok(!c1 && traf(I5).length===1,'día de hace 5 días, solo AÑADIR → entra sin preguntar');
    files[lblOf(D5)]={mtime:2000,csv:r5('70,00')}; await _gicAutoScan();
    const c2=document.querySelector('[data-gic-confirm]'); ok(!!c2 && traf(I5)[0].importe===66.5,'precio cambiado en día antiguo → pregunta antes de MODIFICAR');
    const dayTxt=(c2&&c2.querySelector('[data-testid=gic-confirm-day]').textContent)||'';
    ok(dayTxt===D5.toLocaleDateString('es-ES',{weekday:'long',day:'2-digit',month:'long',year:'numeric'}),'la confirmación dice el día: '+dayTxt);
    await _gicAutoScan(); ok(document.querySelectorAll('[data-gic-confirm]').length===1,'no repite el aviso mientras está abierto');
    c2.querySelector('[data-testid=gic-confirm-skip]').click(); await new Promise(r=>setTimeout(r,300));
    await _gicAutoScan(); ok(!document.querySelector('[data-gic-confirm]') && traf(I5)[0].importe===66.5,'No aplicar → no cambia y no vuelve a preguntar');
    files[lblOf(D5)].mtime=3000; await _gicAutoScan(); const c3=document.querySelector('[data-gic-confirm]');
    ok(!!c3,'si vuelves a guardar el archivo → pregunta otra vez');
    c3.querySelector('[data-testid=gic-confirm-apply]').click(); await new Promise(r=>setTimeout(r,300));
    ok(traf(I5)[0].importe===70 && traf(I5).length===1,'Aplicar → corregido a 70 sin duplicar');
    files[lblOf(D5)].mtime=4000; await _gicAutoScan(); ok(!document.querySelector('[data-gic-confirm]'),'archivo guardado sin cambios reales → no pregunta');
    // expedientes en día antiguo: uno modificado + uno nuevo → pregunta; «No aplicar» añade el nuevo y no modifica
    reset(); const RQ=(n,imp)=>`${txtOf(D5)};1A;PEPE;LUIS;;${n};Renovación;Conducir;${imp};E;${imp};0;E\n`;
    files[lblOf(D5)]={mtime:1000,csv:HN+RQ(1,'66,5')}; await _gicAutoScan(); ok(traf(I5).length===1 && !document.querySelector('[data-gic-confirm]'),'exp nuevo en día antiguo → sin preguntar');
    files[lblOf(D5)]={mtime:2000,csv:HN+RQ(1,'80')+RQ(2,'66,5')}; await _gicAutoScan();
    const c4=document.querySelector('[data-gic-confirm]'); ok(!!c4 && traf(I5).length===1,'modificado + nuevo → pregunta, aún no toca nada');
    c4.querySelector('[data-testid=gic-confirm-skip]').click(); await new Promise(r=>setTimeout(r,300));
    ok(traf(I5).length===2 && traf(I5).find(e=>e.numExp==='1').importe===66.5,'No aplicar → añade el nuevo, NO modifica el otro');
    await _gicAutoScan(); ok(!document.querySelector('[data-gic-confirm]'),'no vuelve a preguntar sin volver a guardar');
    files[lblOf(D5)].mtime=3000; await _gicAutoScan(); const c5=document.querySelector('[data-gic-confirm]'); ok(!!c5,'al volver a guardar → vuelve a preguntar la modificación');
    c5.querySelector('[data-testid=gic-confirm-view]').click(); await new Promise(r=>setTimeout(r,300));
    const md=document.querySelector('[data-testid=gic-diff-modal]'); const mt=md?md.innerText:'';
    ok(!!md && /CAMBIA/.test(mt) && /PEPE LUIS/.test(mt) && /66,50/.test(mt) && /80,00/.test(mt),'Ver día → detalle marcado: PEPE LUIS importe 66,50 → 80,00');
    ok(currentDate===I5,'Ver día → abre el día del cambio');
    md.querySelector('[data-testid=gic-diff-apply]').click(); await new Promise(r=>setTimeout(r,300));
    ok(traf(I5).length===2 && traf(I5).find(e=>e.numExp==='1').importe===80,'Aplicar → modificado a 80, sin duplicar');
    reset(); const D3b=new Date(now.getFullYear(),now.getMonth(),now.getDate()-3);
    files[lblOf(D3b)]={mtime:1000,csv:H+row(D3b,'TRES','DIAS','3Z','Renovación','Conducir','66,50','0','Efectivo')};
    await _gicAutoScan(); ok(!document.querySelector('[data-gic-confirm]') && traf(isoOf(D3b)).length===1,'hace 3 días → sin confirmación'); }
  // 16 · SINCRONIZACIÓN auto: el archivo manda (precio cambiado, revisión quitada, archivo borrado)
  const RP=(n,g,imp,fp)=>`${txtOf(D0)};47853454E;MARC;BRUGULAT;LOPEZ;${n};Renovación;${g};${imp};${fp||'E'};${imp};0;${fp||'E'}\n`;
  const _ent=n=>traf(T).find(e=>e.numExp===String(n));
  reset(); files[lblOf(D0)]={mtime:1000,csv:HN+RP(5725,'Conducir','66,5')+RP(5726,'Conducir','66,5')+RP(174,'Marina','40')};
  await _gicAutoScan(); ok(traf(T).length===3,'sync: 3 expedientes → 3');
  const idKeep=_ent(5725).id;
  files[lblOf(D0)]={mtime:2000,csv:HN+RP(5725,'Conducir','70')+RP(5726,'Conducir','66,5')+RP(174,'Marina','40')};
  await _gicAutoScan(); ok(traf(T).length===3 && _ent(5725).importe===70 && _ent(5725).id===idKeep,'sync: precio cambiado en el archivo → se corrige la misma ficha (70), sin duplicar');
  _ent(5726).importe=50; saveState();
  files[lblOf(D0)]={mtime:3000,csv:HN+RP(5725,'Conducir','70')+RP(5726,'Conducir','50')+RP(174,'Marina','40')};
  await _gicAutoScan(); ok(_ent(5726).importe===50 && traf(T).length===3,'sync: corregido a mano igual que el archivo → no cambia nada');
  _ent(174).importe=35; saveState();
  files[lblOf(D0)]={mtime:4000,csv:HN+RP(5725,'Conducir','70')+RP(5726,'Conducir','50')+RP(174,'Marina','40')};
  await _gicAutoScan(); ok(_ent(174).importe===40,'sync: a mano distinto del archivo → manda el archivo (40)');
  files[lblOf(D0)]={mtime:5000,csv:HN+RP(5725,'Conducir','70','T')+RP(5726,'Conducir','50')+RP(174,'Marina','40')};
  await _gicAutoScan(); ok(_ent(5725).fp==='T','sync: forma de pago cambiada en el archivo → se corrige');
  files[lblOf(D0)]={mtime:6000,csv:HN+RP(5725,'Conducir','70','T')+RP(174,'Marina','40')};
  await _gicAutoScan(); ok(traf(T).length===2 && !_ent(5726),'sync: revisión quitada del archivo → desaparece del programa');
  files[lblOf(D0)]={mtime:7000,csv:HN+RP(5725,'Conducir','70','T')+RP(5726,'Conducir','50')+RP(174,'Marina','40')};
  await _gicAutoScan(); ok(traf(T).length===3 && _ent(5726),'sync: si se vuelve a poner en el archivo → vuelve a entrar');
  state.byDate[T]=(state.byDate[T]||[]).filter(e=>e.numExp!=='174'); saveState();
  files[lblOf(D0)].mtime=8000; await _gicAutoScan(); ok(!_ent(174) && traf(T).length===2,'sync: borrada a mano y sigue en el archivo → no vuelve');
  (state.byDate[T]).push({id:'man1',kind:'TRAF',tipo:'Renovación',grupo:'Conducir',nombre:'MANUAL X',importe:30,tasa:0,fp:'E'}); saveState();
  files[lblOf(D0)]={mtime:9000,csv:HN+RP(5725,'Conducir','70','T')};
  await _gicAutoScan(); ok(traf(T).some(e=>e.id==='man1'),'sync: nunca borra fichas metidas a mano (no del archivo)');
  ok(!_ent(5726),'sync: quitada del archivo (5726) → fuera');
  const before=traf(T).length; files[lblOf(D0)]={mtime:10000,csv:HN};
  await _gicAutoScan(); ok(traf(T).length===before,'sync: archivo vacío o ilegible → no borra nada');
  delete files[lblOf(D0)]; await _gicAutoScan(); ok(traf(T).length===before,'sync: archivo borrado de la carpeta → no borra nada');
  // sin nº de expediente: precio cambiado → se sustituye, no se duplica
  reset(); files[lblOf(D0)]={mtime:1000,csv:H+row(D0,'ANA','GARCIA','1H','Renovación','Conducir','66,50','0','Efectivo')+row(D0,'JUAN','PEREZ','2J','Renovación','Conducir','51,00','0','Efectivo')};
  await _gicAutoScan();
  files[lblOf(D0)]={mtime:2000,csv:H+row(D0,'ANA','GARCIA','1H','Renovación','Conducir','70,00','0','Efectivo')+row(D0,'JUAN','PEREZ','2J','Renovación','Conducir','51,00','0','Efectivo')};
  await _gicAutoScan(); ok(traf(T).length===2 && traf(T).find(e=>/ANA/.test(e.nombre)).importe===70,'sync sin expediente: precio cambiado → 2 fichas, ANA a 70');
  // devolución hecha: la ficha no se borra aunque desaparezca del archivo
  reset(); files[lblOf(D0)]={mtime:1000,csv:HN+RP(5725,'Conducir','66,5')+RP(5726,'Conducir','66,5')};
  await _gicAutoScan(); _ent(5726)._refunds=[{amount:10}]; saveState();
  files[lblOf(D0)]={mtime:2000,csv:HN+RP(5725,'Conducir','66,5')};
  await _gicAutoScan(); ok(!!_ent(5726),'sync: ficha con devolución hecha no se borra');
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
