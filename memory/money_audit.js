() => {
  // Auditoría contable: modelo independiente "dinero real" vs todos los cálculos del programa.
  const out=[]; let pass=0, fail=0; const r2=x=>Math.round(x*100)/100;
  const chk=(c,m)=>{c?pass++:fail++; if(!c||out.length<400) out.push((c?'PASS ':'FAIL ')+m)};
  const BANK=fp=>fp!=='E';
  let n=0; const id=()=>'t'+(++n);
  const T=(imp,fp,tasa=0,fpT,desc=0)=>({id:id(),kind:'TRAF',tipo:'Renovación',grupo:'Conducción',nombre:'C'+n,importe:imp,descuento:desc,tasa,fp,fpTasa:fpT||fp});
  const P=(imp,fp,desc=0)=>({id:id(),kind:'PRIV',tipo:'Certificado',grupo:'-',nombre:'P'+n,importe:imp,descuento:desc,tasa:0,fp,fpTasa:fp});
  const H=(imp,fp)=>({id:id(),kind:'DH',tipo:'HABER',grupo:'-',nombre:'Ingreso',importe:imp,fp});
  const G=(imp,fp)=>({id:id(),kind:'DH',tipo:'DEBE',grupo:'-',nombre:'Gasto: x',importe:imp,fp});
  const FR=(imp,fp)=>({id:id(),kind:'DH',tipo:'DEBE',grupo:'-',nombre:'↩ Devolución · recibo',importe:imp,fp,_freeRefund:true});
  const IN=(imp,dir)=>({id:id(),kind:'DH',tipo:dir==='caja2banco'?'HABER':'DEBE',grupo:'-',nombre:'traspaso',importe:imp,fp:dir==='caja2banco'?'X':'E',_internal:true,_transferDir:dir});
  const HB=(imp)=>({id:id(),kind:'DH',tipo:'DEBE',grupo:'-',nombre:'Honoraris bruto',importe:imp,fp:'E',_hnBruto:true});
  const RET=(e)=>Object.assign(e,{retorno:true});
  // Refund like the modal does (kind importe/tasa), returns refund entry
  const REF=(e,origDate,kind,a,fp)=>{ if(kind==='importe'){ if(e._importeOrig==null)e._importeOrig=e.importe; e.importe=r2(e.importe-a);} else e.tasa=r2(e.tasa-a);
    (e._refunds=e._refunds||[]).push({amount:a,fp,kind}); return {id:id(),kind:'DH',tipo:'DEBE',grupo:'-',nombre:(kind==='tasa'?'↩ Devolución tasa · ':'↩ Devolución · ')+e.nombre,importe:a,fp,_tasaRefund:true,_refundKind:kind,refEntryId:e.id,refEntryDate:origDate,_origFp:kind==='importe'?e.fp:(e.fpTasa||e.fp)}; };
  // Independent truth model
  const truth=(days,dfMap)=>{ let caja=0,banco=0; const perDay={};
    Object.keys(days).sort().forEach(d=>{ let c=0,b=0,cardOrig=0;
      days[d].forEach(e=>{ if(e.retorno) return;
        if(e.kind==='DH'){
          if(e._hnBruto) return;
          if(e._internal){ const a=+e.importe; if(e._transferDir==='caja2banco'){c-=a;b+=a}else{c+=a;b-=a} return; }
          const a=+e.importe, s=e.tipo==='HABER'?1:-1; if(BANK(e.fp)) b+=s*a; else c+=s*a; return; }
        const refImp=(e._refunds||[]).filter(r=>r.kind==='importe').reduce((s,r)=>s+r.amount,0);
        const refTas=(e._refunds||[]).filter(r=>r.kind==='tasa').reduce((s,r)=>s+r.amount,0);
        const net=(+e.importe+refImp)-(+e.descuento||0), tas=(+e.tasa||0)+refTas; // dinero realmente cobrado ese día
        if(BANK(e.fp)) b+=net; else c+=net; if(e.fp==='T') cardOrig+=net;
        const ft=e.fpTasa||e.fp; if(BANK(ft)) b+=tas; else c+=tas; if(ft==='T') cardOrig+=tas; });
      const df=+(dfMap[d]||0); if(df>0){ const delta=df-cardOrig; c-=delta; b+=delta; }
      perDay[d]={c:r2(c),b:r2(b)}; caja+=c; banco+=b; });
    return {caja:r2(caja),banco:r2(banco),perDay}; };
  const DATES=['2026-11-02','2026-11-03','2026-11-04','2026-11-05','2026-11-06'];
  const END='2026-11-07';
  const runScenario=(name,build,company)=>{
    const prevC=currentCompany; currentCompany=company||'trafic';
    ['caja.reserva.v1','caja.cempla.reserva.v1','caja.saldoInicial.trafic.v1','caja.saldoInicial.cempla.v1','caja.reserva.ajustes.v1','caja.cempla.reserva.ajustes.v1'].forEach(k=>localStorage.removeItem(k));
    const {days,df}=build();
    state={byDate:JSON.parse(JSON.stringify(days))}; state.byDate[END]=[];
    localStorage.setItem(dfKey(),JSON.stringify(df||{})); saveState();
    const tr=truth(days,df||{});
    const s0=saldoAnteriorPorCuenta(DATES[0]), s=saldoAnteriorPorCuenta(END);
    const caja=r2(s.caja-s0.caja), banco=r2(s.banc-s0.banc);
    chk(caja===tr.caja && banco===tr.banco, `[${name}] SALDO caja ${caja}/${tr.caja} banco ${banco}/${tr.banco}`);
    const last=Object.keys(days).sort().pop();
    // Panel «Cierre del día» del último día (lo que ve el usuario)
    currentDate=last; render();
    const num=t=>r2(parseFloat(String(t).replace(/[^\d,\-]/g,'').replace(',','.'))||0);
    const rowsP=[...document.querySelectorAll('#sumBox .row.wide')].filter(r=>r.offsetParent!==null||true);
    const findV=lbl=>{ const r=rowsP.find(x=>x.textContent.includes(lbl)); return r?num(r.querySelector('b.num').textContent):NaN; };
    const pc=r2(findV('CAJA FÍSICA TOTAL')-s0.caja), pb=r2(findV('CUENTA BANCO')-s0.banc);
    chk(pc===tr.caja && pb===tr.banco, `[${name}] PANEL caja ${pc}/${tr.caja} banco ${pb}/${tr.banco}`);
    // per-day totals: caja+banco change == neto of the day (refunds spread over days, so sum check only)
    let sumNeto=0; Object.keys(days).forEach(d=>{ sumNeto+=computeTotals(state.byDate[d]).neto; });
    // Ledger: 570 / 572* movements
    const rows=generateLedgerEntries(DATES[0],END,currentCompany);
    let lc=0, lb=0; rows.forEach(r=>{ const da=r.debeAcct||'', ha=r.haberAcct||''; const dA=+r.debeAmt||0, hA=+r.haberAmt||0;
      if(da.startsWith('570')) lc+=dA; if(ha.startsWith('570')) lc-=hA; if(da.startsWith('572')) lb+=dA; if(ha.startsWith('572')) lb-=hA; });
    chk(r2(lc)===tr.caja && r2(lb)===tr.banco, `[${name}] LIBRETA caja ${r2(lc)}/${tr.caja} banco ${r2(lb)}/${tr.banco}`);
    // Cuadre (sin reclasificación: solo comparable cuando no hay diferencia de datáfono)
    const cq=_cuadreCajaCompute(currentCompany==='cempla'?'cempla':'trafic', DATES[0], last);
    if(build.cuadreComparable!==false){
      const cqTotal=r2(cq.cajaActual+cq.bancActual);
      chk(cqTotal===r2(tr.caja+tr.banco), `[${name}] CUADRE total ${cqTotal}/${r2(tr.caja+tr.banco)} (caja ${r2(cq.cajaActual)} banco ${r2(cq.bancActual)})`);
    }
    currentCompany=prevC;
  };
  const S=(name,fn,opts={})=>{ fn.cuadreComparable=opts.cuadre!==false; runScenario(name,fn,opts.company); };
  // ---------------- Scenarios ----------------
  S('día normal mezcla', ()=>({days:{[DATES[0]]:[T(66.5,'E',24.58,'E'),T(66.5,'T',24.58,'T'),T(40,'B'),T(55,'X',10,'E'),P(25,'E',5),P(4,'T'),H(30,'E'),G(12.5,'E'),G(231.41,'T'),G(80,'X'),G(15,'B')]}}));
  S('datáfono igual a cobros', ()=>({days:{[DATES[0]]:[T(66.5,'E'),T(66.5,'T',24.58,'T'),G(231.41,'T')]},df:{[DATES[0]]:91.08}}));
  S('caso gerente', ()=>({days:{[DATES[0]]:[T(275.41,'E'),T(775.48,'T'),G(231.41,'T')]},df:{[DATES[0]]:775.48}}));
  S('datáfono mayor (efectivo era tarjeta)', ()=>({days:{[DATES[0]]:[T(100,'E'),T(200,'T'),G(30,'T')]},df:{[DATES[0]]:240}}),{cuadre:false});
  S('datáfono menor (tarjeta era efectivo)', ()=>({days:{[DATES[0]]:[T(100,'E'),T(200,'T'),G(30,'E')]},df:{[DATES[0]]:180}}),{cuadre:false});
  S('traspasos internos', ()=>({days:{[DATES[0]]:[T(500,'E'),IN(300,'caja2banco')],[DATES[1]]:[IN(50,'banco2caja'),G(20,'E')]}}));
  S('retorno y honorario bruto no cuentan', ()=>({days:{[DATES[0]]:[T(100,'E'),RET(T(66.5,'T')),HB(900),G(10,'T')]}}));
  S('devolución sin cliente E y banco', ()=>({days:{[DATES[0]]:[T(200,'E'),T(100,'T'),FR(35,'E'),FR(20,'X'),FR(10,'T')]},df:{[DATES[0]]:100}}));
  S('devolución importe tarjeta→efectivo con datáfono', ()=>{ const o=T(66.5,'T'); const d1=[o,T(10,'E')]; const rf=REF(o,DATES[0],'importe',20,'E'); return {days:{[DATES[0]]:d1,[DATES[2]]:[rf,T(50,'T')]},df:{[DATES[0]]:66.5,[DATES[2]]:50}}; });
  S('devolución importe+tasa (casilla) a efectivo', ()=>{ const o=T(66.5,'T',40,'E'); const a=REF(o,DATES[0],'importe',20,'E'); const b=REF(o,DATES[0],'tasa',40,'E'); return {days:{[DATES[0]]:[o,T(5,'E')],[DATES[1]]:[a,b]},df:{[DATES[0]]:66.5}}; });
  S('devolución tasa tarjeta→banco', ()=>{ const o=T(66.5,'T',44.4,'T'); const a=REF(o,DATES[0],'tasa',20,'X'); return {days:{[DATES[0]]:[o],[DATES[3]]:[a]},df:{[DATES[0]]:110.9}}; });
  S('devolución importe efectivo→efectivo + descuento', ()=>{ const o=P(66.5,'E',6.5); const a=REF(o,DATES[0],'importe',10,'E'); return {days:{[DATES[0]]:[o],[DATES[1]]:[a,G(5,'E')]}}; });
  S('semana completa', ()=>{ const o1=T(66.5,'T',24.58,'T'), o2=P(40,'B'); const days={
      [DATES[0]]:[o1,T(66.5,'E',24.58,'E'),T(40,'T'),G(231.41,'T'),H(20,'E')],
      [DATES[1]]:[T(55,'E'),T(55,'T'),o2,IN(100,'caja2banco'),G(12,'E')],
      [DATES[2]]:[REF(o1,DATES[0],'importe',16.5,'E'),REF(o1,DATES[0],'tasa',24.58,'E'),T(90,'T'),FR(30,'X')],
      [DATES[3]]:[REF(o2,DATES[1],'importe',40,'X'),T(70,'E'),G(60,'B')],
      [DATES[4]]:[IN(40,'banco2caja'),T(66.5,'T'),G(9.99,'T')] };
    return {days,df:{[DATES[0]]:131.08,[DATES[1]]:55,[DATES[2]]:90,[DATES[4]]:66.5}}; });
  // Empresa 2
  S('E2 día normal + datáfono', ()=>({days:{[DATES[0]]:[P(40,'E'),P(77,'T'),P(36.5,'B'),G(20,'T'),H(10,'E')]},df:{[DATES[0]]:77}}),{company:'cempla'});
  S('E2 devolución importe tarjeta→efectivo', ()=>{ const o=P(77,'T'); const a=REF(o,DATES[0],'importe',37,'E'); return {days:{[DATES[0]]:[o],[DATES[1]]:[a,P(40,'T')]},df:{[DATES[0]]:77,[DATES[1]]:40}}; },{company:'cempla'});
  return {pass,fail,out:out.filter(x=>x.trim())};
}
