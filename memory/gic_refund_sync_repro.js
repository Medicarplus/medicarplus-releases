async () => {
  // Repro (T1 · iteration_41): auto-GIC sync vs refunds (devoluciones) already made on a synced entry.
  const out=[]; let pass=0, fail=0; const r2=x=>Math.round(x*100)/100;
  const ok=(c,m)=>{ c?pass++:fail++; out.push((c?'PASS ':'FAIL ')+m); };
  document.querySelectorAll('body *').forEach(el=>{ const cs=getComputedStyle(el); if(cs.position==='fixed' && /Activación de licencia/.test(el.innerText||'')) el.remove(); });
  window.confirm=()=>true; if(currentCompany!=='trafic') switchCompany('trafic');
  const p=n=>String(n).padStart(2,'0'); const now=new Date(); const D0=new Date(now.getFullYear(),now.getMonth(),now.getDate());
  const T=`${D0.getFullYear()}-${p(D0.getMonth()+1)}-${p(D0.getDate())}`, L=`${p(D0.getDate())}-${p(D0.getMonth()+1)}-${D0.getFullYear()}`, X=`${p(D0.getDate())}/${p(D0.getMonth()+1)}/${D0.getFullYear()}`;
  const files={}; window.appInfo=window.appInfo||{};
  window.appInfo.findGicFile=async(dir,label)=>{ const f=files[label]; if(!f) return {ok:false}; return {ok:true,name:label+'.csv',mtime:f.mtime,size:f.csv.length,b64:btoa(unescape(encodeURIComponent(f.csv)))}; };
  localStorage.setItem('caja.gic.dir','C:\\GIC');
  const reset=()=>{ state.byDate={}; saveState(); localStorage.removeItem(GIC_AUTO_KEY); Object.keys(files).forEach(k=>delete files[k]); document.querySelectorAll('[data-testid=gic-auto-notice],[data-gic-confirm]').forEach(x=>x.remove()); setDate(T); };
  // same mutation as the real refund modal (addRefund, ~line 5638)
  const refund=(e,kind,a,fp)=>{ if(kind==='importe'){ if(e._importeOrig==null) e._importeOrig=+e.importe||0; e.importe=r2((+e.importe||0)-a);} else e.tasa=r2((+e.tasa||0)-a);
    (e._refunds=e._refunds||[]).push({date:T,amount:a,fp,id:uid(),kind});
    entriesOf(T).push({id:uid(),kind:'DH',tipo:'DEBE',grupo:'-',nombre:'↩ Devolución '+e.nombre,importe:a,descuento:0,tasa:0,fp,fpTasa:'',retorno:false,_tasaRefund:true,_refundKind:kind,refEntryId:e.id,refEntryDate:T,_origFp:(kind==='importe'?e.fp:(e.fpTasa||e.fp))||'E'}); saveState(); };
  const cash=()=>{ const t=computeTotals(entriesOf(T)); return r2(t.byFp.E+t.tasasByFp.E); };
  const HN='FECHA;DNI;NOMBRE;APELLIDO1;APELLIDO2;NÚMERO;TIPO;GRUPO;IMPORTE;FP;COBRADO;TASA;FP\n';
  const RN=(n,nom,imp,tasa)=>`${X};1X;${nom};AP;;${n};Renovación;Conducir;${imp};E;${imp};${tasa};E\n`;
  // 1 · with numExp: tasa refund then GIC re-saves the file (new client added)
  reset(); files[L]={mtime:1000,csv:HN+RN(801,'ROSA','66,5','24,58')}; await _gicAutoScan();
  const e1=traf=>(state.byDate[T]||[]).find(e=>e.numExp==='801');
  refund(e1(),'tasa',24.58,'E'); const c1=cash();
  ok(c1===66.5,'1a after tasa refund caja = 66,50 ('+c1+')');
  files[L]={mtime:2000,csv:HN+RN(801,'ROSA','66,5','24,58')+RN(802,'NEW','40','0')}; await _gicAutoScan();
  const c2=cash();
  ok(r2(e1().tasa)===0,'1b sync keeps refunded tasa at 0 (got '+e1().tasa+')');
  ok(c2===r2(66.5+40),'1c caja after sync = 106,50 (got '+c2+') — refund must not be undone');
  // 2 · with numExp: importe refund
  reset(); files[L]={mtime:1000,csv:HN+RN(901,'JOSE','66,5','0')}; await _gicAutoScan();
  const e2=()=>(state.byDate[T]||[]).find(e=>e.numExp==='901'); refund(e2(),'importe',16.5,'E');
  files[L]={mtime:2000,csv:HN+RN(901,'JOSE','66,5','0')+RN(902,'NEW','40','0')}; await _gicAutoScan();
  ok(e2().importe===50 && cash()===90,'2 importe refund (66,5→50) survives sync (importe='+e2().importe+', caja='+cash()+')');
  // 3 · without numExp: tasa refund then re-save
  reset(); const H='FECHA;NOMBRE;APELLIDO1;APELLIDO2;DNI;TIPO;GRUPO;IMPORTE;TASA;FP\n'; const R=(nom,imp,tasa)=>`${X};${nom};AP;;1X;Renovación;Conducir;${imp};${tasa};E\n`;
  files[L]={mtime:1000,csv:H+R('MAR','66,5','24,58')}; await _gicAutoScan();
  refund((state.byDate[T]||[]).find(e=>/MAR/.test(e.nombre)),'tasa',24.58,'E');
  files[L]={mtime:2000,csv:H+R('MAR','66,5','24,58')+R('NEW','40','0')}; await _gicAutoScan();
  const nMar=(state.byDate[T]||[]).filter(e=>e.kind==='TRAF'&&/MAR/.test(e.nombre)).length;
  ok(nMar===1 && cash()===106.5,'3 no-numExp: refunded entry not re-imported as duplicate (MAR entries='+nMar+', caja='+cash()+')');
  // 4 · manual re-import of same CSV (no numExp) after a refund
  reset(); await importTrafficRows(parseCSV(H+R('PAU','66,5','24,58')));
  refund((state.byDate[T]||[]).find(e=>/PAU/.test(e.nombre)),'tasa',24.58,'E');
  await importTrafficRows(parseCSV(H+R('PAU','66,5','24,58')));
  const nPau=(state.byDate[T]||[]).filter(e=>e.kind==='TRAF'&&/PAU/.test(e.nombre)).length;
  ok(nPau===1,'4 manual re-import after refund does not duplicate (PAU entries='+nPau+')');
  reset(); return {pass,fail,out};
}
