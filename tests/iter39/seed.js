(withRules) => {
const E=(id,tipo,grupo,importe,tasa)=>({id,kind:'TRAF',_csv:true,tipo,grupo,nombre:'TEST_'+id,dni:'1234567'+(id%10)+'Z',importe,tasa,fp:'E'});
const byDate={
 '2026-12-01':[E(1,'Expedición','Conducción',66.5,0),E(2,'Expedició','Conducció',40,7.5)],
 '2026-12-02':[E(3,'Prórroga','Marina',55,7.5),E(4,'Pròrroga','Náutica',55,7.5)],
 '2026-12-03':[E(5,'Renovación','Marina',45,7.5),E(6,'Revisión','Armes',40,0)],
 '2026-12-04':[E(7,'Recuperación','Conducción',30,30)],
 '2026-12-05':[E(8,'Duplicado','Grues',20,0),E(9,'Canje','Conducción',66.5,0)],
 '2026-12-06':[E(10,'Inicial','Esports',50,7.5),E(11,'Periódica','Seguretat privada',40,7.5)],
 '2026-12-07':[E(12,'Expedición','Animals perillosos',40,0)],
 '2026-11-15':[E(13,'Renovación','Conducción',40,7.5)]};
localStorage.setItem('caja.v1', JSON.stringify({byDate}));
localStorage.setItem('caja.tarifas.rules.v1', JSON.stringify(withRules ? [
 {id:'r1',tipos:['Prorroga'],grupos:['Marina'],importeExacto:55,resultado:'Marina +70',ownColumn:false},
 {id:'r2',tipos:['Expedicion'],grupos:['Conduccion'],importeExacto:66.5,resultado:'Canje',ownColumn:true}] : []));
localStorage.removeItem('caja.stats.traffic.overrides.v1');
}
