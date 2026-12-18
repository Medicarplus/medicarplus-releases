() => {
 const y = new Date().getFullYear();
 const pad=n=>String(n).padStart(2,'0');
 const tipos=['Renovación','Expedición','Duplicado','Canje','Prórroga'];
 const grupos=['Conducción','Armas','Marina','Grúas'];
 const fps=['E','T','B'];
 const gastos=['Alquiler local','Luz','Material oficina','Gestoría','Teléfono','Limpieza'];
 let id=0; const uid=()=>'t'+(++id)+'_'+Math.random().toString(36).slice(2,7);
 const e1={byDate:{}};
 for(let m=1;m<=12;m++){ for(let d=1;d<=28;d+=2){ const k=y+'-'+pad(m)+'-'+pad(d); const arr=[];
   for(let i=0;i<8;i++) arr.push({id:uid(),kind:'TRAF',_csv:true,tipo:tipos[(i+d)%5],grupo:grupos[(i+m)%4],nombre:'TEST PACIENTE '+i+' '+d,dni:'1234567'+i+'Z',autoescola:'AUTOESC. TEST '+(i%4),importe:[43,55,25,38,43][(i+d)%5],descuento:0,tasa:[0,30.9,25.6][i%3],fp:fps[i%3],fpTasa:fps[i%3],retorno:false});
   if(d%4===1){ arr.push({id:uid(),kind:'DH',tipo:'DEBE',grupo:'-',nombre:gastos[(m+d)%6],importe:120+m*3,descuento:0,tasa:0,fp:'B',fpTasa:'',retorno:false}); }
   if(d%8===1){ arr.push({id:uid(),kind:'DH',tipo:'HABER',grupo:'-',nombre:'Ingreso extra',importe:80,descuento:0,tasa:0,fp:'E',fpTasa:'',retorno:false}); }
   if(d%6===1){ arr.push({id:uid(),kind:'PRIV',tipo:'Revisión privada',grupo:'-',nombre:'TEST PRIV '+d,importe:45,descuento:0,tasa:0,fp:'E',fpTasa:'',retorno:false}); }
   e1.byDate[k]=arr; } }
 localStorage.setItem('caja.v1',JSON.stringify(e1));
 const e2={byDate:{}};
 const t2=['Revisión náutica','Certificado PER','Revisión armas','Certificado escolar','Revisión deportiva'];
 for(let m=1;m<=12;m++){ for(let d=1;d<=28;d+=2){ const k=y+'-'+pad(m)+'-'+pad(d); const arr=[];
   for(let i=0;i<6;i++) arr.push({id:uid(),kind:'PRIV',tipo:t2[(i+d)%5],grupo:'-',nombre:'TEST CLIENTE '+i,dni:'7654321'+i+'X',importe:50+i*5,descuento:0,tasa:0,fp:fps[i%3],fpTasa:'',retorno:false});
   if(d%4===1) arr.push({id:uid(),kind:'DH',tipo:'DEBE',grupo:'-',nombre:gastos[(m+d)%6],importe:90+m,descuento:0,tasa:0,fp:'T',fpTasa:'',retorno:false});
   if(d%8===1) arr.push({id:uid(),kind:'DH',tipo:'HABER',grupo:'-',nombre:'Ingreso venta',importe:60,descuento:0,tasa:0,fp:'E',fpTasa:'',retorno:false});
   e2.byDate[k]=arr; } }
 localStorage.setItem('caja.cempla.v1',JSON.stringify(e2));
 localStorage.setItem('caja.company','trafic');
 return Object.keys(e1.byDate).length+' / '+Object.keys(e2.byDate).length;
}
