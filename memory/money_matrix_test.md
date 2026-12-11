# Matriz de dinero (regresión obligatoria antes de cada release)
Ejecutar con screenshot_tool en /v2.html (page.evaluate). Usa state.byDate, dfKey(), saldoAnteriorPorCuenta, cajaFisicaAcumulada, computeTotals.
Casos: para fp en E,T,B,X: gasto 30 sin datáfono; con datáfono = 200 (cobros T); > (240); < (180); ingreso manual 50.
Esperado: gasto E resta caja; gasto T/B/X resta banco; datáfono > cobros mueve diferencia de caja a banco; < al revés; caja+banco = neto.
Casos extra: tasas en tarjeta; caso real (275,41 E, 775,48 T, gasto T 231,41, df 775,48 → caja 275,41 / banco 544,07).
Devoluciones (importe y tasa): orig T/E × devolución E/X × con/sin datáfono día1 × día2 con ventas T+datáfono. Esperado: devolución en efectivo resta caja; desde banco resta banco; el datáfono del día original no se altera.
