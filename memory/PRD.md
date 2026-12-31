# MediCar Plus · Product Requirements (PRD)

## Original Problem Statement
Full-stack POS and management application for medical driver-license centers.
- Zero bugs in accounting logic and data persistence.
- Flawless offline-to-cloud device syncing.
- Strict Data Integrity.
- PDF generation.
- Electron desktop app auto-updated via electron-updater + GitHub Releases.

## Architecture
- Monolithic Vanilla JS frontend inside `/app/frontend/public/v2.html` (~20k lines).
- Electron wrapper in `/app/commercial/electron/`.
- FastAPI backend in `/app/backend/` + MongoDB.
- GitHub Actions workflow for Windows installer builds.
- Separate prototype lab at `/app/tramitacion-lab/` (NOT deployed with MediCar).

## Changelog
- **2026-11-18 (tarde v2) · Refinamiento Detector**:
  - ❌ Eliminados los botones inline `➕ Etiquetar`/`✏️ Editar` y mini-modal rápido (podían llevar a categorizar descuentos puntuales). La declaración de tarifas ocurre SOLO en Configuración → Precios, que es la fuente de verdad.
  - ✅ Banner actualizado: ahora tiene botón directo **⚙️ Configurar precios** que abre `openTariffsEditor` y texto más claro distinguiendo tarifa fija vs descuento puntual.
  - ✅ Mantenida la detección automática (⚠️ N precios detectados por fila + badge 🏷️ cuando matchea una regla declarada).
- **2026-11-18 (tarde) · Detector de tarifas**:
  - **Auto-detección de variantes** en `_trafBuildDetail`: calcula `variantCount` por (tipo+grupo) y marca ⚠️ las filas que pertenecen a un servicio con 2+ precios distintos.
  - **Banner inteligente** 🤖 arriba del desglose: "Hemos detectado X precios que podrían tener una tarifa especial". Solo aparece si realmente hay algo por etiquetar.
  - **Nueva columna ETIQUETA** con botón `➕ Etiquetar` (fila sin etiqueta) o `✏️ Editar` (fila etiquetada) · mini-modal con tipo/grupo/precio precargados que crea/edita/elimina la regla en `caja.tarifas.rules.v1` con 1 clic. Match insensible a tildes para no duplicar reglas.
  - **Plataforma 100% universal**: nunca hardcodea precios ni centros. Al importar su CSV, cualquier cliente ve sus propias combinaciones y las etiqueta en segundos.
- **2026-11-18 · Estadísticas Tráfico + Desglose**:
  - Nueva **matriz de carnets de Conducción** al final de Estadísticas → Tráfico (vista anual y mensual). Filas = Clase (B, C1, D…) · Columnas = Expedición / Renovación / Recuperación · cada una subdividida en Normal / Profesional. Fila/columna de totales + KPIs. Solo cuenta entradas del grupo Conducción. Mientras el CSV de GIC no incluya las columnas nuevas de clase+profesional, muestra placeholder (fichas antiguas inalteradas).
  - Nuevo **badge 🏷️ en Desglose profesional** (`_trafBuildDetail`/`_trafDetailBlockHtml`): cuando una entrada hace match con una regla de tarifa personalizada (`caja.tarifas.rules.v1`) y el nombre resultado difiere del tipo base, se muestra la etiqueta de la regla debajo del tipo (p.ej. "+70 años", "Nocturno"). Elimina la sensación de duplicados cuando hay precios legítimamente distintos por edad/convenio.
  - Añadida pre-validación tag↔package.json en `.github/workflows/release.yml` para evitar fallos silenciosos tipo v2.3.3.
- **2026-11-17 · CI/CD fix**: Bumped `commercial/electron/package.json` to **2.3.4**. Root cause of silent 1m 11s failure: package.json mismatch con tag.
- **2026-11-09 · Round 2 (after user feedback)**:
  - Modal Editar entrada: added **TIPO** dropdown (Renovación/Expedición/Canje/Duplicado/Prórroga/Recuperación/Revisión/Periódica/Inicial/Obtención) alongside Grupo and Concepto. Only for TRAF entries.
  - AI prompt: REMOVED hardcoded "66,50€ Expedición Conducción = Canje" default. The AI now reads EACH user's `caja.tarifas.rules.v1` from their own localStorage. If no rules exist, the AI is informed and is more cautious. No server-side assumptions.
- **2026-11-09 · Round 1**: 4 CSV/AI/UI bug fixes (bank transactions mis-classification, edit fields, AI pricing rules injection, Grupo column in detail modals).

## Pending backlog
- **P1**: Export "Honorarios y Gastos" to Excel (.xlsx).
- **P2**: Burn-in Spanish subtitles on MP4 demo video.
- **P2**: Excel export for monthly Cuadre de Caja.
- **P2**: "Posponer 30 días" for inactive-client warnings.
- **P2**: Alerta Trimestre IRPF.
- **P2**: iMac `.dmg` installer.
- **P2**: Migrate Stripe to LIVE mode.
- **P3**: WhatsApp Business API integration.

## Critical rules
- **NEVER refactor `v2.html`** — use search_replace only.
- Always run `node commercial/build/obfuscate.js` after any JS edit in `v2.html`.
- `/app/tramitacion-lab/` lives in parallel and must NOT be mixed with MediCar.
- NEVER hardcode a specific user's business rules in the app (e.g., "66,50€ = Canje"). Each client has their own `caja.tarifas.rules.v1` in localStorage.

## Dic 2026 · 5 pautas "+70 MARINA" (estadísticas)
1. Fix: precio configurable ("Marina +70") se perdía (se convertía en "Marina"). Ahora aparece como etiqueta 🏷️ en Desglose profesional. Reglas también casan grupo canónico (Náutica→Marina).
2. Estadísticas Tráfico + Informe anual agrupan tipos: Expedición/Obtención/Inicial/Canje → Obtención; Renovación/Prórroga/Revisión/Periódica → Renovación; Recuperación. Otros tipos → "Otros" (solo Tráfico stats). Panel principal sin cambios. Helper global `window._trafGroup3`, `window._canonGrupo`.
3. Etiquetas de reglas (Canje, Marina +70) solo en Desglose profesional; cuentan dentro de su tipo base arriba.
4. Botón "Recuento de tasas" en tarjeta Tasas DGT (N × tasa = subtotal).
5. Estadísticas Tráfico abre en vista mensual del mes actual; Informe anual abre en mes actual (fix título PDF mes off-by-one).
- Overrides manuales de tabla Tráfico ahora usan clave 'G:<tipo>' (los antiguos por tipo separado se ignoran).
- Pendiente: publicar release v2.3.5 (package.json ya en 2.3.5).
- Dic 2026: Informe anual muestra etiquetas de reglas (🏷️ Canje, Marina +70) dentro de su tipo: línea 'incluye' en Facturación por categoría y en celdas de 'Desglose por grupo y tipo' (gc.labels).
- Dic 2026: eliminado Canje fijo (seed + fallback 66,50€) · cada centro configura sus reglas. _canonGrupo reconoce catalán (Armes, Grues, Esports, Seguretat, Animals perillosos). 14/14 tests reglas multi-grupo.
- Dic 2026: v2.3.5 ya existía en GitHub → versión subida a 2.3.6 para la release.
- Dic 2026: Tráfico vista mensual · fila TOTAL del mes siempre visible + día a día plegable (botón 'Ver día a día').
- Dic 2026: gráficos Tráfico encuadrados (grid minmax(0,..), barras min-width:0, etiquetas con elipsis, sin solapar el número con el título).
- Dic 2026: v2.3.6 ya existía → versión 2.3.7.
- Dic 2026: v2.3.7 falló (tag creado sobre commit con 2.3.6, antes de Save to Github) → versión 2.3.8.
- Dic 2026: casilla 'Mostrar como columna propia en estadísticas' (rule.ownColumn, desmarcada por defecto) → la regla sale como tipo propio en tabla+gráfico Tráfico e Informe anual (restado de su tipo base). Matriz de carnets sigue usando tipo base. Helper window._isOwnColumnLabel.
- Dic 2026: Desglose profesional (Tráfico) con desplegable 'Grupo' (Todos por defecto); filtra filas y recalcula TOTAL <GRUPO>.
- Dic 2026: v2.3.8 ya usada por el usuario → versión 2.3.9 (incluye columna propia + filtro grupo).
- Dic 2026: workflow release ya no falla por versión: sincroniza package.json con el tag (npm version). v2.3.9 falló por orden (push antes del bump).

## Dic 2026 · Revisión pagos/suscripciones (Stripe)
- Fix API Stripe nueva (2025-03+ / SDK 14.4.1 clover): current_period_end en items (`_sub_period_end`), subscription de factura en parent.subscription_details (`_invoice_sub_id`).
- Fix rama `invoice.paid` duplicada (la 2ª era inalcanzable) → ahora invoice.paid registra pago Y alarga licencia.
- Licencia = fin de periodo + 7 días de margen (LICENSE_GRACE_DAYS). Cobro recuperado tras caducar reactiva la misma licencia (sin email de alta ni recompensa doble).
- /api/licenses/verify ya no rechaza por exp del JWT: manda expires_at de la BD. Cliente (pollAutoUpgrade) sustituye en silencio la clave renovada (misma jti) y recarga si estaba caducada.
- IVA 21% INCLUIDO: TaxRate get-or-create (metadata medicar_iva21_inclusive) en line_items de Checkout y en InvoiceItems SMS → factura muestra base + IVA.
- Test: backend/tests/test_subscription_renewal_flow.py (17/17, simulado, sin Stripe real).
- Pendiente usuario (cuenta live): Dashboard Stripe → emails a clientes (pagos correctos + facturas), datos fiscales emisor en facturas, Customer Portal activado, Smart Retries, webhook con eventos checkout.session.completed, invoice.paid, invoice.payment_failed, customer.subscription.updated/deleted, claves live + Price IDs.
- Dic 2026: Ficha cliente (admin.html openDetail) con bloque "💳 Cobros": estado del mes (pagado / pendiente / falló tarjeta / anual al día / cancelada / sin suscripción) + histórico de facturas con PDF. Endpoint GET /api/admin/payments/by-install/{install_id} (X-Admin-Token).
- Dic 2026: Email de bienvenida rediseñado (mailer._render_html): tema claro profesional, logo icon-192.png, resumen plan + "Renovación automática · mensual/anual" (param renews), botón descarga, 3 pasos, clave, referidos, ayuda, pie. Asunto "Bienvenido a MediCar Plus · Tu licencia X está lista".
- Dic 2026: Auditoría · clic en una ficha abre ventana del día encima (window._auditDayPopup) con la ficha remarcada; 'Volver a la auditoría' / Esc no la cierran; 'Ir a este día en la caja' sí.
- Dic 2026: Regresión iter39 OK (backend 17/17 + 13/13). Arreglos: ownColumn también para tipo CSV crudo 'Canje'; Informe anual agrupa grupos con _canonGrupo (Náutica→Marina, catalán); -0,00 € eliminado (fmt + Descuentos + Total año gastos); etiquetas gráfico TIPOS con acentos y sin cortar; verify usa exp del JWT si la BD no tiene expires_at.
- Dic 2026: tipo CSV crudo igual al nombre de una regla (ej. 'Canje') también recibe etiqueta 🏷️ en desglose/Informe anual cuando la casilla está desmarcada.
- Dic 2026: E2E REAL en sandbox Stripe (tests/e2e_stripe_sandbox_subscription.py) 15/15: checkout con IVA, factura 29,90 (IVA 5,19), licencia, renovación automática mes 2 vía test clock, ficha cobros 59,80. Alias webhook /api/stripe/webhook (si un webhook falla, Stripe retrasa el cobro de renovación hasta 72h). stripe_init ejecutado (sandbox Emergent, STRIPE_SECRET_KEY en .env; la app sigue usando STRIPE_API_KEY + STRIPE_PRICE_*).
- Dic 2026: E2E cancelación sandbox Stripe 9/9 (cancel_at_period_end sigue activo; deleted → revocada + email despedida). Landing precios mejorada (formato 29,90 €, IVA incluido, equivalente mensual anual, taglines, botones alineados, franja confianza 4 puntos). Auditoría solo Premium también en la web. package.json → 2.4.1.
- Dic 2026: Trial = todo Premium (isPremiumLicense ya lo hacía); web lo indica.
- Dic 2026: FIX gasto con tarjeta + datáfono manual restaba de CAJA en vez de BANCO. Delta datáfono ahora = df − cobros tarjeta (byFp.T + debeByFp.T [+tasas]) en panel diario, saldoAnteriorPorCuenta, cajaFisicaAcumulada, historial caja (12024), cuadre (bancTDay = df − gastosT) y caja live. Libreta e Informe anual ya eran correctos. Recalcula saldos históricos automáticamente.
- Dic 2026: MATRIZ DINERO (23/23 PASS) ejecutada en v2.html vía page.evaluate: gastos e ingresos manuales en E/T/B/X × sin datáfono / datáfono = / > / < cobros tarjeta, tasas en tarjeta, caso real gerente, varios gastos. Invariante: caja+banco del día = neto; gasto tarjeta/bizum/transf resta de banco, efectivo de caja; cajaFisicaAcumulada = saldoAnteriorPorCuenta. REPETIR ANTES DE CADA RELEASE (ver memory/money_matrix_test.md).
- Dic 2026 (doc "CONFIGURACIO PREUS I CHIPS DEVOLUCIO"):
  1) Reglas de precios separadas por empresa: E1 `caja.tarifas.rules.v1`, E2 `caja.cempla.tarifas.rules.v1` (window._tariffKey/_getTariffRules(company)/_saveTariffRules(rules,company)/_matchTariffRule(e,company)). Editor usa empresa activa y muestra insignia. E2 reglas aplican en Estadísticas E2 e Informe anual (cempla). Incluidas en copias/sync.
  2) Chips de Revisiones (E1 y E2) sin precio en la etiqueta (stripPrice en chips-config; precio sigue en data-preu / rosca).
  3) Nuevo chip rojo «↩ Devolución» en E1 (data-role=importe-refund) → openTasaRefund('importe'): devuelve importe de cualquier servicio, guarda _importeOrig (las reglas de precio siguen reconociéndolo), _refundKind.
  FIX contable: devoluciones con datáfono manual movían dinero de Caja a Banco. computeTotals añade t.cardAdj/t.cardAdjTasa y TODAS las comparaciones con datáfono las usan (cierre, saldo, caja física, cuadre, historial, libreta/exports, informe anual). Matriz 37/37 PASS.
  4) Muestra visual de colores de pestañas: /pestanas-ejemplos.html (A,B,C,D + mayúsculas). PENDIENTE elección del usuario.
  5) Devolución E1: casilla «Devolver también la tasa DGT» (toda o parte) → 2 asientos separados (importe + tasa), cada uno con su F.Pago original. Probado: caja/banco correctos.
  6) Devolución «Sin cliente (recibo, otro…)»: DEBE _freeRefund, sale de la F.Pago elegida, cuenta 708, etiqueta ↩ DEVOLUCIÓN. Probado caja/banco.
  7) Pestañas estilo B (rellenas verde/azul/rojo) en MAYÚSCULAS (CSS .tabs button[data-tab]).
  8) AUDITORÍA CONTABLE /app/memory/money_audit.js (ejecutar con page.evaluate): modelo independiente de dinero real vs SALDO, PANEL cierre, LIBRETA (570/572) y CUADRE en 15 escenarios E1/E2 → 58/58 PASS. Encontrado y corregido: Libreta registraba las fichas con importe ya reducido por devoluciones (doble resta) → ahora usa importe original + asiento 708 el día de la devolución.
  NOTA: responder SIEMPRE en español al usuario (también en el resumen final).
  9) Nada cortado: .modal con max-height 94vh + scroll (pantalla); Devolución recoge la lista al elegir cliente (botón Cambiar cliente); PDFs: printHtml detecta @page A4 landscape y _pdfViaHtml2pdf captura todo el ancho (CAP_W) + evita partir filas. Probado PDF Tráfico e Informe anual.
  10) Copias: caja.lang y caja.billing.email.v1 ya no excluidos; nube incluye mb.*. Prueba ida/vuelta 31 claves (ambas empresas, precios, chips, config, saldos, reserva, IRPF, plantillas, calendarios, privacidad) → idéntico. Excluidas a propósito: licencia/install_id (van en metadatos de migración), claves de terceros (Gemini/Twilio), cachés, empresa abierta.
  11) Novedades v2.4.2 (CHANGELOG) para cliente; versión web fallback 2.4.2 · build 11.12. package.json 2.4.2.
  12) Versión final publicada como v2.4.3 (package.json + CHANGELOG).
  13) Empresa 2: oculto chip «Devolución tasa DGT»; solo el rojo «↩ Devolución» (importe/sin cliente).
  14) Versión v2.4.4 (incluye chip E2 solo Devolución).
  15) v2.4.5: Reserva de cambio · ajustes sin asiento registrados (caja.reserva.ajustes.v1 / cempla), cadena histórica _resChainEnd incluye ajustes, aviso 'reserva-descuadre' + modal openResDescuadre (registrar ajuste / corregir). Caso real cliente: 5932,64 → 5809,19 explicado (+231 reserva sin asiento).
  16) v2.4.5: Modificar reserva = traspaso Caja↔Reserva (entrada _internal caja_to_reserva/reserva_to_caja, total efectivo constante). Modal descuadre: opción recomendada 'lo pasé de la caja' (_resMoveEntry). Caso cliente → 5578,19 ✓.
  17) v2.4.5: Auto-import GIC (Electron): IPC gic-find-file (main.js) + preload findGicFile; carpeta = última usada en Importar CSV (caja.gic.dir, excluida de copias/sync); escanea hoy y 2 días previos al abrir y cada 5 min; solo filas de esa fecha; firmas en caja.gic.auto.v1 (no reimporta borrados); Rechazar quita ids y marca rejected. Probado con mock.
  18) Pruebas finales v2.4.5: /app/memory/gic_reserva_audit.js 35/35 (GIC auto + Reserva cambio), money_audit.js 58/58, main.js gic-find-file probado en node (solo carpeta exacta, sin subcarpetas, nombre exacto, rechaza rutas raras). EJECUTAR AMBOS antes de cada release (cada uno en sesión limpia).
  19) GIC auto: espera 20 s desde la última modificación del archivo (evita leerlo a medio guardar). Sync entre PCs ya deduplica por huella (_mergeArrays/_entryFingerprint). Tests 36/36 + 58/58.
  20) Verificado separación E1/E2 del cajón de cambio (cajón, ajustes, traspasos y aviso por empresa) 9/9.
  21) v2.4.6: aviso cajón con desglose (inicio+entradas−salidas vs cajón) y opción recomendada 'lo apuntado está bien'; Auto GIC: indicador de carpeta + 'Buscar ahora' (gic-auto-status/gic-scan-now) y aviso cuando el archivo no trae clientes nuevos. Causa probable de 'no lo detecta': carpeta no recordada (se guarda al importar a mano con v2.4.5+) o clientes ya importados a mano.
  22) v2.4.7: FIX import CSV: la duplicidad ahora compara también GRUPO y NÚMERO de expediente (e.numExp). Antes 2 revisiones misma persona/tipo/importe con distinto grupo (Armas/Conducir) se tomaban como duplicadas.
  23) v2.4.7: duplicados por CONTEO (cada entrada existente tapa solo 1 fila); filas idénticas de la misma persona entran todas; auto-import con multiconjunto de firmas. gic_reserva_audit 47/47.
  24) v2.4.7: el NÚMERO de expediente manda: mismo nº = misma revisión (duplicado aunque se haya editado); nº distinto = otra revisión siempre. Sin nº: conteo por campos. gic_reserva_audit 52/52.
  25) v2.4.7: Auditoría excluye traspasos caja/cajón/banco y devoluciones SIN cliente; devoluciones a cliente se agrupan con su ficha (sin alterar categoría). Probado.
  26) v2.4.7: Auto-import GIC sincroniza: el archivo manda (precio/FP/tipo cambiados se corrigen en la misma ficha por nº expediente; revisión quitada del archivo se quita del programa salvo si tiene devoluciones; borrar archivo o archivo vacío no borra nada; borrada a mano no vuelve; fichas manuales nunca se tocan). Test memory/gic_reserva_audit.js 66/0.
  27) v2.4.7: Auto-import GIC revisa hoy + 14 días anteriores (GIC_DAYS_BACK) por nombre de archivo; avisos apilados por día. Test 68/0.
  28) v2.4.7: Auto-import en días de hace >3 días: si MODIFICA o QUITA fichas pide confirmación con el día (añadir no pregunta). 'Ver día' abre el día + detalle antes→después con Aplicar/No aplicar. 'No aplicar' añade solo nuevas con nº expediente y vuelve a preguntar al volver a guardar. Test 85/0.
  29) v2.4.7 revisión final (iteration_41): sync GIC respeta devoluciones ya hechas (importe/tasa del archivo − devuelto; _importeOrig actualizado); columna NÚMERO excluida de autodetección DNI; Auditoría no lista cliente con 1 sola revisión + su devolución; guardas Empresa 1 en auto-import (cambio de empresa a mitad). Tests: gic_reserva 85/0, money 58/0, gic_sync_adversarial 38/0, gic_refund_sync_repro 6/0.
  30) v2.4.7 CAMBIO DE CRITERIO (usuario): auto-import GIC coge SOLO el último archivo con fecha (hoy→14 días atrás) y SOLO AÑADE clientes nuevos. Nunca modifica precios/FP ni borra (eliminada sincronización, confirmación >3 días y Ver día). Días anteriores se rellenan a mano. Sin nº expediente, fila de misma persona/concepto/grupo con precio cambiado se ignora. Test gic_reserva_audit 67/0, money 58/0.
  31) v2.4.7: Gastos por categoría (_catGasto) ampliado con sinónimos ES/CA: paga extra/doble/horas extra/sou → Nóminas; nueva categoría 'Regalos y atenciones' (paneras, cestas, embutidos, árbol Navidad); pilas/correos → Material; supermercados sin pista → Otros/Varios; líneas a 0,00 € ocultas. Test 26/26 conceptos.
  32) v2.4.7: Legal — pantalla de aceptación (5 casillas) en activación para clientes nuevos; constancia en backend /api/legal/accept + admin.html sección 'Aceptaciones legales' (GET /api/legal/acceptances, X-Admin-Token); consentimientos web (trial/request) también registrados. terminos-uso.html reescrito (encargado tratamiento art.28, cuentas/impuestos, límite responsabilidad 12 meses, subencargados). PrivacyPage en castellano y corregida (copia nube sí envía datos), cookies/LSSICE. PDF: _pdfSmartBreaks (sin cortes de bloques ni títulos huérfanos, sin página en blanco final). Stats E2: gastos DEBE ya no cuentan como revisiones. Verificado: PDF sintético, Informe anual E1, Estadísticas E2. NO verificados individualmente el resto de PDFs (mismo motor). PENDIENTE: NIF del titular en aviso legal; redeploy web para activar /api/legal.
  33) Versión subida a 2.4.8 (la 2.4.7 ya estaba publicada).
  34) v2.4.8: (1) «Buscar ahora» = búsqueda MANUAL del día abierto (_gicManualSearch): completa lo que falte aunque se borrara a mano, sin duplicar; si hay cambios (por nº expediente o misma persona/concepto/grupo) aviso Aceptar/Ver/Rechazar; Ver = ventana propia z-index máx con antes→después; Rechazar añade nuevas y no modifica. Auto: último archivo; si no es de hoy solo 1 vez; el de hoy cada 5 min solo añade. (2) Admin: sección '⚖️ Protección de datos firmada' por cliente + justificante imprimible/PDF (GET /api/legal/acceptances?install_id&email, devuelve texts por versión). (3) Lista 'Entradas del día' crece hasta el final del Histórico (_fitEntriesBox). Tests gic 85/0, money 58/0.
  35) v2.4.8: archivo de HOY modificado hoy → si cambian precios/datos de fichas importadas, aviso Aceptar/Ver/Rechazar (modsOnly: no resucita borradas). Archivo de días anteriores: no pregunta. Tests gic 92/0, money 58/0.
  36) v2.4.9 (la 2.4.8 ya publicada): Buscar ahora en días ANTERIORES solo completa revisiones que falten; nunca propone ni cambia precios (se corrigen a mano). Solo HOY se proponen cambios (Aceptar/Ver/Rechazar). Versión package.json 2.4.9. Tests gic 87/0, money 58/0.
  37) v2.5.0: Buscar ahora con archivo recién guardado → indica los segundos exactos (máx 20) y lo lee solo al terminar, sin volver a pulsar.
  38) REGLA: antes de dar instrucciones de publicar, subir SIEMPRE package.json a la versión siguiente de la última publicada por el usuario. Última publicada: 2.4.9 → preparada 2.5.0.
  39) v2.5.0: aviso de cambios (hoy y Buscar ahora) SOLO si cambia dinero (importe, tasa, FP, FP tasa). Cambios solo de nombre/DNI/grupo no preguntan ni se aplican. Tests gic 88/0, money 58/0.
  40) Precios por centro: _centerPriceProfile (últimos 120 días, por concepto·grupo, tasas) + _descuadrePistas reemplazan las pistas fijas (66,50/25/4…) del Cuadre y del prompt IA; el Asesor IA recibe los precios habituales del propio centro. Probado con 2 centros distintos y subida de precio. money 58/0.
  41) v2.5.1: Novedades 2.5.1 (funcionalidades). Antes de publicar, comprobar última release con: curl https://api.github.com/repos/Medicarplus/medicarplus-releases/releases?per_page=3 (v2.5.0 ya publicada el 18/12).
  42) v2.5.2: PDF fix — fila hueco con colspan real (colspan=99 creaba columnas fantasma y aplastaba tablas: Autoescuelas), cabecera de tabla repetida tras salto, selects/inputs del PDF toman el valor actual del original (salía 'Vista anual' en mensual), cabecera anual sin cortar palabras. Verificado: Autoescuelas mes/año, Tráfico mes.

## 31/12/2026 · v2.5.3 (preparada, no publicada)
- v2.5.2 YA publicada en GitHub (verificado).
- PDF Autoescuelas mensual ahora en vertical (anual sigue horizontal).
- _pdfViaHtml2pdf: si el contenido excede <=30% de una página, se reduce para caber en una sola.
- Causa reportada: PDF horizontal impreso con impresora en Vertical -> se ve diminuto; para informes horizontales elegir "Horizontal" al imprimir.
- PDF: selector Vertical/Horizontal en cada descarga (recomienda Horizontal solo si hay columnas de meses). Motor: SVG con tamaño fijo, windowWidth real, docs largos por tramos (antes salían en blanco), quita ▸/Clic/columnas vacías, conserva puntos de color de leyenda, € duplicado E2 corregido. Harness: /app/tests/pdf_orient/run_pdfs.py (44 PDFs OK).
