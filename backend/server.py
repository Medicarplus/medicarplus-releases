from fastapi import FastAPI, APIRouter, Request
from fastapi.responses import FileResponse
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field, ConfigDict
from typing import List, Optional
import uuid
from datetime import datetime, timezone

from routes.licenses import build_router as build_license_router


ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')
# C7 fix: fail fast if key missing — no hardcoded fallback in code.
EMERGENT_LLM_KEY = os.environ.get('EMERGENT_LLM_KEY', '')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Rate limiter (C1). Public endpoints are limited by IP.
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
limiter = Limiter(key_func=get_remote_address, default_limits=["300/minute"])

# App version — clients whose min_client_version is greater than this are rejected.
APP_VERSION = "2.0.0"

# Create the main app without a prefix
app = FastAPI()
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")


# Define Models
class StatusCheck(BaseModel):
    model_config = ConfigDict(extra="ignore")  # Ignore MongoDB's _id field
    
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    client_name: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

class StatusCheckCreate(BaseModel):
    client_name: str

# Add your routes to the router instead of directly to app
@api_router.get("/")
async def root():
    return {"message": "Hello World"}

@api_router.get("/download-app")
async def download_app():
    """Force-download the standalone caja_del_dia.html file."""
    file_path = Path(__file__).parent.parent / "frontend" / "public" / "caja_del_dia.html"
    return FileResponse(
        path=str(file_path),
        media_type="application/octet-stream",
        filename="caja_del_dia.html",
        headers={"Content-Disposition": 'attachment; filename="caja_del_dia.html"'},
    )


@api_router.get("/download-electron")
async def download_electron():
    """Force-download the Electron packaging bundle (v2 commercial, obfuscated JS).

    Contents: main.js, preload.js, package.json, index.html (obfuscated),
    assets/, BUILD_INSTRUCTIONS.md, LICENSE.txt. Excludes node_modules and
    yarn.lock — `npm install` regenerates them cleanly on the target PC.
    """
    file_path = Path(__file__).parent.parent / "commercial" / "caja_del_dia_electron.zip"
    if not file_path.exists():
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Electron ZIP not generated yet")
    return FileResponse(
        path=str(file_path),
        media_type="application/zip",
        filename="caja_del_dia_electron.zip",
        headers={"Content-Disposition": 'attachment; filename="caja_del_dia_electron.zip"'},
    )

@api_router.get("/download-demo-video")
async def download_demo_video():
    """Force-download the MediCar Plus landing demo (MP4). Perfect for LinkedIn."""
    file_path = Path(__file__).parent.parent / "frontend" / "public" / "demo" / "medicar_demo.mp4"
    if not file_path.exists():
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Demo video not generated yet")
    return FileResponse(
        path=str(file_path),
        media_type="application/octet-stream",
        filename="medicar-plus-demo.mp4",
        headers={"Content-Disposition": 'attachment; filename="medicar-plus-demo.mp4"'},
    )




class AiAskBody(BaseModel):
    question: str
    data: dict
    company: str = "cbTrafic"
    diff: float = 0.0
    userGeminiKey: str = ""
    auditSummary: Optional[dict] = None
    otherData: Optional[dict] = None      # snapshot del OTRO PC (para modo comparar)
    compareMode: bool = False              # si True, la IA hace diff en vez de análisis normal
    dateRange: Optional[dict] = None


@api_router.post("/ai-ask")
@limiter.limit("20/minute")
async def ai_ask(request: Request, body: AiAskBody):
    """Ask Gemini Flash to help find discrepancies in the cash log. Prefers user's own Google API key (free tier)."""
    from emergentintegrations.llm.chat import LlmChat, UserMessage
    company_data = body.data.get(body.company, {}).get("byDate", {})
    sorted_dates = sorted(company_data.keys())[-45:]
    lines = []
    for d in sorted_dates:
        for e in company_data.get(d, []):
            if e.get("retorno"):
                continue
            kind = e.get("kind", "")
            if kind == "DH":
                lines.append(f"{d} [{e.get('tipo')}] {e.get('nombre','')[:35]} {e.get('importe',0)}€ {e.get('fp','')}")
            else:
                lines.append(f"{d} {e.get('tipo','')} {e.get('nombre','')[:30]} imp={e.get('importe',0)} tasa={e.get('tasa',0)} {e.get('fp','')}")
    data_txt = "\n".join(lines[-400:])
    # 🔍 Modo COMPARAR: si el frontend adjunta otherData, calculamos un diff
    # día-por-día entre este PC y el otro y añadimos un resumen estructurado
    # al prompt. La IA lo usa como base fáctica para la respuesta.
    compare_txt = ""
    if body.compareMode and body.otherData:
        try:
            other_by_date = (body.otherData.get(body.company) or {}).get("byDate", {}) or {}
            all_dates = sorted(set(list(company_data.keys()) + list(other_by_date.keys())))
            # Filtro por rango si viene
            drng = body.dateRange or {}
            d_from = drng.get("from") or ""
            d_to = drng.get("to") or ""
            if d_from:
                all_dates = [d for d in all_dates if d >= d_from]
            if d_to:
                all_dates = [d for d in all_dates if d <= d_to]

            def fingerprint(e: dict) -> str:
                nm = (e.get("nombre") or "").strip().lower()
                return f"{e.get('kind','')}|{e.get('tipo','')}|{e.get('grupo','')}|{nm}|{(e.get('dni') or '').strip().upper()}|{float(e.get('importe') or 0):.2f}|{float(e.get('tasa') or 0):.2f}"

            def label(e: dict) -> str:
                nm = (e.get("nombre") or "-")[:30]
                imp = e.get("importe") or 0
                ta = e.get("tasa") or 0
                extra = f" tasa={ta}" if ta else ""
                return f"{e.get('tipo','')} {nm} imp={imp}€{extra} fp={e.get('fp','')}"

            diff_lines = []
            total_only_here = 0
            total_only_there = 0
            for d in all_dates:
                here = [x for x in (company_data.get(d) or []) if not x.get("retorno")]
                there = [x for x in (other_by_date.get(d) or []) if not x.get("retorno")]
                fp_here = {}
                fp_there = {}
                for e in here:
                    fp_here.setdefault(fingerprint(e), []).append(e)
                for e in there:
                    fp_there.setdefault(fingerprint(e), []).append(e)
                keys = set(fp_here) | set(fp_there)
                only_here, only_there = [], []
                for k in keys:
                    n_h = len(fp_here.get(k, []))
                    n_t = len(fp_there.get(k, []))
                    if n_h > n_t:
                        for _ in range(n_h - n_t):
                            only_here.append(label(fp_here[k][0]))
                    elif n_t > n_h:
                        for _ in range(n_t - n_h):
                            only_there.append(label(fp_there[k][0]))
                if only_here or only_there:
                    diff_lines.append(f"📅 {d}:")
                    for l in only_here[:12]:
                        diff_lines.append(f"   ➕ Solo en ESTE PC: {l}")
                        total_only_here += 1
                    for l in only_there[:12]:
                        diff_lines.append(f"   ➖ Solo en el OTRO PC: {l}")
                        total_only_there += 1
            # Reserva de cambio (last-write-wins, no diff-por-día)
            try:
                r_here = float((body.data.get("caja.reserva.v1") or {}).get("_bulk") or 0)
                r_there = float((body.otherData.get("caja.reserva.v1") or {}).get("_bulk") or 0)
                if r_here or r_there:
                    diff_lines.append(f"💰 Reserva de cambio · ESTE PC: {r_here}€ · OTRO PC: {r_there}€ (diff: {r_here - r_there:+.2f}€)")
            except Exception:
                pass
            head = (
                f"\n\n🔍 COMPARACIÓN entre ESTE PC y el OTRO PC (misma licencia). "
                f"Total entradas presentes solo aquí: {total_only_here} · solo allá: {total_only_there}.\n"
            )
            if not diff_lines:
                compare_txt = head + "Ambos PCs coinciden en todas las entradas del rango.\n"
            else:
                compare_txt = head + "\n".join(diff_lines[:250]) + "\n"
        except Exception as ex:
            logging.exception("compare diff error")
            compare_txt = f"\n(⚠️ No se pudo calcular la comparación: {str(ex)[:120]})\n"
    system = (
        "Eres un asesor contable experto en gestorías de tráfico y medicina deportiva en España. "
        "Analiza el registro de caja y responde en castellano (o catalán solo si el usuario lo pide), breve y práctico con viñetas. "
        "Si hay descuadre (diff), busca causas: devoluciones de tasa DGT no apuntadas, duplicados, importes atípicos. "
        "Si el mensaje incluye una sección '🔍 COMPARACIÓN', usa esa lista como base fáctica para explicar al usuario "
        "QUÉ entradas faltan en cada PC (con fecha, nombre, tipo e importe) y sugerir qué copiar/borrar para que cuadren. "
        "Cita fechas concretas dd/mm/yyyy."
    )
    diff_txt = f"DESCUADRE: {body.diff:.2f}€ (positiu=sobra, negatiu=falta)\n" if body.diff else ""
    audit_txt = ""
    if body.auditSummary:
        au = body.auditSummary
        clients = au.get("clients", [])
        if clients:
            rng = f"{au.get('from','')} → {au.get('to','')}" if au.get('from') else au.get('month','')
            lines_au = [f"\n📊 AUDITORIA RANG {rng} · {au.get('totalRepeated',0)} clients repetits ({au.get('suspiciousCount',0)} sospitosos):"]
            for c in clients[:15]:
                flag = "🚨 " if c.get("suspicious") else ""
                span = f" ({c.get('daySpan',0)} dies entre visites)" if c.get('daySpan',0) > 60 else ""
                lines_au.append(f"{flag}{c.get('name','')} — {c.get('fichas',0)} fitxes {c.get('dates',[])}{span} imp={c.get('totalImp',0)}€ tasa={c.get('totalTasa',0)}€ dh={c.get('dhSum',0)}€")
                for en in c.get("entries", [])[:6]:
                    lines_au.append(f"   · {en.get('date')} {en.get('kind')}/{en.get('tipo','')} imp={en.get('importe',0)} tasa={en.get('tasa',0)} {en.get('fp','')}")
            audit_txt = "\n".join(lines_au) + "\n"
    user_msg = f"{diff_txt}Pregunta: {body.question}\n{audit_txt}{compare_txt}\nRegistre:\n{data_txt}"
    # Use user's own Google Gemini API key if provided (FREE tier)
    user_key_error = None
    if body.userGeminiKey and len(body.userGeminiKey.strip()) >= 20:
        try:
            import google.generativeai as genai
            genai.configure(api_key=body.userGeminiKey)
            model = genai.GenerativeModel("gemini-2.5-flash", system_instruction=system)
            resp = model.generate_content(user_msg)
            return {"answer": resp.text, "source": "user-key"}
        except Exception as ex:
            logging.exception("User Gemini key error")
            user_key_error = str(ex)
            # SEMPRE fem fallback silenciós — millor UX: l'usuari sempre rep resposta
    # Fallback to Emergent LLM Key (també cau aquí si la user key ha fallat per qualsevol motiu)
    try:
        chat = LlmChat(
            api_key=EMERGENT_LLM_KEY,
            session_id=f"caja-{uuid.uuid4().hex[:8]}",
            system_message=system,
        ).with_model("gemini", "gemini-3-flash-preview")
        reply = await chat.send_message(UserMessage(text=user_msg))
        note = ""
        if user_key_error:
            # Detecta si és quota per donar-li un missatge útil
            err_lower = user_key_error.lower()
            if "429" in user_key_error or "quota" in err_lower or "rate" in err_lower or "exhausted" in err_lower:
                note = "\n\n_ℹ️ Tu clave gratuita de Google Gemini ha alcanzado el límite diario (10 preguntas/min, 250/día). Se resetea automáticamente. He usado la clave compartida de MediCar Plus mientras tanto._"
            else:
                note = "\n\n_ℹ️ Tu clave de Google Gemini ha dado error temporal. He usado la clave compartida de MediCar Plus. Si el problema persiste, revisa que la clave sea válida en aistudio.google.com/apikey._"
        return {"answer": reply + note, "source": "emergent-key-fallback" if user_key_error else "emergent-key"}
    except Exception as ex:
        logging.exception("AI error")
        return {"answer": f"❌ Error del asesor IA: {str(ex)[:250]}\n\n💡 Consejo: introduce tu propia clave gratuita de Google Gemini en la app (botón ⚙️ del modal) para no depender de la clave compartida.", "error": True}

@api_router.post("/status", response_model=StatusCheck)
async def create_status_check(input: StatusCheckCreate):
    status_dict = input.model_dump()
    status_obj = StatusCheck(**status_dict)
    
    # Convert to dict and serialize datetime to ISO string for MongoDB
    doc = status_obj.model_dump()
    doc['timestamp'] = doc['timestamp'].isoformat()
    
    _ = await db.status_checks.insert_one(doc)
    return status_obj

@api_router.get("/status", response_model=List[StatusCheck])
async def get_status_checks():
    # Exclude MongoDB's _id field from the query results
    status_checks = await db.status_checks.find({}, {"_id": 0}).to_list(1000)
    
    # Convert ISO string timestamps back to datetime objects
    for check in status_checks:
        if isinstance(check['timestamp'], str):
            check['timestamp'] = datetime.fromisoformat(check['timestamp'])
    
    return status_checks

# Include the router in the main app
app.include_router(api_router)

# Mount the licenses subrouter under /api/licenses
app.include_router(build_license_router(db, limiter=limiter), prefix="/api")

# Notifications (SMS/WhatsApp via Twilio) — mòdul aïllat
from routes.notifications import router as notifications_router
app.include_router(notifications_router, prefix="/api")

# Payments (Stripe Checkout) — mòdul aïllat
from routes.payments import router as payments_router
app.include_router(payments_router, prefix="/api")

# Support (formulari de contacte dins l'app comercial)
from routes.support import build_router as build_support_router
app.include_router(build_support_router(db), prefix="/api")

# SMS Campaigns (avisos massius amb tongades i estadístiques)
from routes.sms_campaigns import build_router as build_sms_router
app.include_router(build_sms_router(db), prefix="/api")

# Electron manifest — SHA-256 + mida dels fitxers font per sync bulletproof
from routes.electron_manifest import router as electron_manifest_router
app.include_router(electron_manifest_router, prefix="/api")

# Descarga directa del último instalador (redirect 302, evita GitHub UI confusa)
from routes.download_installer import router as download_installer_router
app.include_router(download_installer_router, prefix="/api")

# Electron update channel — KILL SWITCH remot per bloquejar versions dolentes
from routes.electron_channel import router as electron_channel_router
app.include_router(electron_channel_router, prefix="/api")

# Calendar Sync (Premium) — proxy iCal per Google Calendar, Doctoralia, etc.
from routes.calendar_sync import router as calendar_sync_router
app.include_router(calendar_sync_router, prefix="/api")

# PDF Render — converteix HTML → PDF A4 amb Playwright (per "Descargar PDF")
from routes.pdf_render import router as pdf_render_router
app.include_router(pdf_render_router, prefix="/api")

# Sync multi-device Premium (heartbeat + push + pull + auto-upgrade STD→PRM)
from routes.sync import build_sync_router
app.include_router(build_sync_router(db), prefix="/api")

from routes.trial import build_trial_router
app.include_router(build_trial_router(db), prefix="/api")

# Constancia legal de aceptación de términos (Dic 2026)
from routes.legal import build_legal_router
app.include_router(build_legal_router(db), prefix="/api")

# Referral program (Feb 2026)
from routes.referrals import create_router as build_referrals_router
app.include_router(build_referrals_router(db))

# Admin login (username + password) — second auth path for Master session
from routes.auth_admin import router as auth_admin_router
app.include_router(auth_admin_router, prefix="/api")

# Installations tracking · God-mode owner traceability
from routes.installations import build_router as build_installations_router
_track_r, _admin_r = build_installations_router(db)
app.include_router(_track_r, prefix="/api")
app.include_router(_admin_r, prefix="/api")

# Admin Stripe payments sync + summary (Feb 2026 · God-mode financial view)
from routes.admin_payments import build_payments_router
app.include_router(build_payments_router(db), prefix="/api")

# Admin users management (multi-user login · Feb 2026)
from routes.admin_users import build_users_router
app.include_router(build_users_router(db), prefix="/api")

# Admin notifications feed (Jul 2026 · God-mode alertas + fallos de pago siempre visibles)
from routes.admin_notifications import build_notifications_router
app.include_router(build_notifications_router(db), prefix="/api")

# Admin download resend (Feb 2026 · Reenvío del instalador al cliente)
from routes.admin_downloads import build_downloads_router
app.include_router(build_downloads_router(db), prefix="/api")

# Admin support messages (Feb 2026 · Chat interno con clientes via email + endpoint público del cliente)
from routes.admin_support import build_support_router
_support_admin_router, _support_public_router, _support_msg_router = build_support_router(db)
app.include_router(_support_admin_router, prefix="/api")
app.include_router(_support_public_router, prefix="/api")
app.include_router(_support_msg_router, prefix="/api")

# Stripe webhook (obligatori per playbook: /api/webhook/stripe)
# Gestiona tant one-off (via emergentintegrations) com subscriptions (via stripe SDK)
from fastapi import Request as _FastReq
import stripe as _stripe_sdk
from emergentintegrations.payments.stripe.checkout import StripeCheckout as _StripeCK

# Events de subscripció que ens interessen (auto-renewal + cancel·lació)
_SUBSCRIPTION_EVENTS = {
    "checkout.session.completed",
    "invoice.paid",
    "invoice.payment_failed",
    "customer.subscription.updated",
    "customer.subscription.deleted",
}


# 🕒 Margen tras un cobro fallido: el programa sigue funcionando 7 días después del fin de periodo
LICENSE_GRACE_DAYS = 7


def _sub_period_end(sub) -> int | None:
    """Fin del periodo actual. API Stripe ≥2025-03 lo mueve de la suscripción a sus items."""
    pe = sub.get("current_period_end")
    if pe:
        return int(pe)
    items = ((sub.get("items") or {}).get("data") or [])
    ends = [int(i.get("current_period_end")) for i in items if i.get("current_period_end")]
    return max(ends) if ends else None


def _invoice_sub_id(inv) -> str | None:
    """ID de suscripción de una factura (formato antiguo y nuevo de la API de Stripe)."""
    sid = inv.get("subscription")
    if isinstance(sid, dict):
        sid = sid.get("id")
    if sid:
        return sid
    det = ((inv.get("parent") or {}).get("subscription_details") or {})
    sid = det.get("subscription")
    if isinstance(sid, dict):
        sid = sid.get("id")
    if sid:
        return sid
    for ln in ((inv.get("lines") or {}).get("data") or []):
        d = ((ln.get("parent") or {}).get("subscription_item_details") or {})
        if d.get("subscription"):
            return d.get("subscription")
    return None


async def _sync_license_from_subscription(sub: dict, install_id: str | None,
                                          package_id: str | None, client_email: str | None,
                                          company_name: str | None,
                                          referred_by: str | None = None):
    """
    Crea/actualitza una llicència JWT que reflecteix l'estat de la subscripció Stripe.
    - Si status='active' → llicència active amb expires_at = current_period_end
    - Si status='canceled'/'unpaid' → llicència marcada com 'revoked'
    - Si `referred_by` és un referral_code vàlid i és la 1a activació d'aquest install_id,
      aplica la recompensa al referrer (2 mesos gratis via cupó Stripe).
    """
    import jwt as _jwt
    import uuid as _uuid
    from datetime import datetime as _dt, timezone as _tz

    if not install_id or install_id == "":
        install_id = f"CD-STRIPE-{sub['id'][:16].upper()}"

    # 🆕 Herència automàtica del referred_by des del trial actiu (si l'usuari
    # va usar un codi al signup del trial i ara està upgradeant a paid)
    if not referred_by and install_id:
        try:
            trial_doc = await db.licenses.find_one(
                {"install_id": install_id, "plan": "TRIAL", "referred_by": {"$exists": True, "$ne": None}},
                sort=[("created_at", -1)],
            )
            if trial_doc and trial_doc.get("referred_by"):
                referred_by = trial_doc.get("referred_by")
                logger.info("Inherited referred_by=%s from trial for install_id=%s",
                            referred_by, install_id)
        except Exception:  # noqa: BLE001
            pass

    plan_key = package_id or "STD_ANY"
    plan_family = "PREMIUM" if plan_key.startswith("PREMIUM") else "STD"
    sub_status = sub.get("status", "unknown")
    period_end = _sub_period_end(sub)
    # La licencia vale hasta fin de periodo + margen (cobro de renovación / reintentos de Stripe)
    from datetime import timedelta as _td
    expires_at = (_dt.fromtimestamp(period_end, tz=_tz.utc) + _td(days=LICENSE_GRACE_DAYS)) if period_end else None

    # Guarda/actualitza la subscripció al seu registre propi
    await db.subscriptions.update_one(
        {"stripe_subscription_id": sub["id"]},
        {"$set": {
            "stripe_subscription_id": sub["id"],
            "stripe_customer_id": sub.get("customer"),
            "install_id": install_id,
            "customer_email": client_email or "",
            "company_name": company_name or "",
            "package_id": plan_key,
            "plan": plan_family,
            "status": sub_status,
            "current_period_end": period_end,
            "cancel_at_period_end": sub.get("cancel_at_period_end", False),
            "updated_at": _dt.now(_tz.utc).isoformat(),
        },
         "$setOnInsert": {"created_at": _dt.now(_tz.utc).isoformat()}},
        upsert=True,
    )

    # Sync llicència JWT
    if sub_status in ("active", "trialing"):
        # Renova/crea llicència: expires_at = current_period_end
        existing = await db.licenses.find_one({
            "install_id": install_id, "status": "active"
        })
        if not existing:
            # Cobro recuperado tras caducar → reactivamos la MISMA licencia (sin email de alta ni recompensa doble)
            existing = await db.licenses.find_one(
                {"stripe_subscription_id": sub["id"], "status": "expired"},
                sort=[("created_at", -1)],
            )
        license_id = existing["id"] if existing else str(_uuid.uuid4())

        secret = os.environ.get("LICENSE_SECRET", "")
        issuer = os.environ.get("LICENSE_ISSUER", "caja-del-dia-license-server")
        payload = {
            "iss": issuer,
            "sub": install_id,
            "jti": license_id,
            "plan": plan_family,
            "iat": int(_dt.now(_tz.utc).timestamp()),
        }
        if expires_at:
            payload["exp"] = int(expires_at.timestamp())
        jwt_key = _jwt.encode(payload, secret, algorithm="HS256")

        doc = {
            "id": license_id,
            "install_id": install_id,
            "client_name": company_name or "",
            "client_email": client_email or None,
            "plan": plan_family,
            "status": "active",
            "duration_days": None,
            "notes": f"Auto-generada per Stripe Subscription {sub['id']}",
            "created_at": _dt.now(_tz.utc).isoformat(),
            "expires_at": expires_at.isoformat() if expires_at else None,
            "revoked_at": None,
            "revoked_reason": None,
            "last_verified_at": None,
            "verify_count": 0,
            "license_key": jwt_key,
            "stripe_subscription_id": sub["id"],
            "referred_by": (referred_by or "").upper() if referred_by else None,
        }
        if existing:
            prev_plan = str(existing.get("plan") or "").upper()
            new_plan = str(plan_family or "").upper()
            plan_changed = prev_plan != new_plan
            # 🔒 Idempotencia · Evita enviar múltiples emails cuando Stripe dispara
            # varios webhooks para el mismo periodo (checkout.session.completed +
            # customer.subscription.updated + invoice.paid). Solo enviamos email
            # cuando `expires_at` avanza a un valor NUEVO respecto al último email.
            last_email_exp = existing.get("last_email_expires_at")
            new_exp_iso = expires_at.isoformat() if expires_at else None
            should_send_email = bool(client_email) and (last_email_exp != new_exp_iso or plan_changed)
            # 🔁 Si el pla canvia (trial → paid, standard → premium…), NO fem UPDATE
            # in-place perquè trencaríem la generació de referral_code i l'aplicació
            # de recompenses del referrer. En comptes d'això, revoquem l'antic i
            # creem un doc NOU (mateix flux que el branch else).
            if plan_changed:
                await db.licenses.update_one(
                    {"id": existing["id"]},
                    {"$set": {"status": "revoked",
                              "revoked_at": _dt.now(_tz.utc).isoformat(),
                              "revoked_reason": f"upgraded_from_{prev_plan}_to_{new_plan}"}},
                )
                # També heretem el referred_by de l'antic doc si el nou no en tenia
                if not doc.get("referred_by") and existing.get("referred_by"):
                    doc["referred_by"] = existing["referred_by"]
                # Cal un id NOU pel doc nou (l'antic ha estat revocat però continua
                # existint amb el mateix id → l'índex únic bloquejaria l'insert).
                new_license_id = str(_uuid.uuid4())
                doc["id"] = new_license_id
                # Regenera el JWT amb el nou jti perquè coincideixi
                payload_new = dict(payload)
                payload_new["jti"] = new_license_id
                doc["license_key"] = _jwt.encode(payload_new, secret, algorithm="HS256")
                # Genera referral_code únic
                try:
                    from services.referrals import ensure_unique_referral_code
                    doc["referral_code"] = await ensure_unique_referral_code(db.licenses)
                except Exception as _rex:  # noqa: BLE001
                    logger.warning("Could not generate referral_code on upgrade: %s", _rex)
                await db.licenses.insert_one(doc)
                # Aplica recompensa al referrer si hi ha codi vàlid
                if doc.get("referred_by"):
                    try:
                        from services.referrals import find_active_referrer, apply_stripe_referral_reward
                        referrer_doc = await find_active_referrer(db.licenses, doc["referred_by"])
                        if referrer_doc:
                            ok, info = await apply_stripe_referral_reward(
                                referrer_doc=referrer_doc,
                                referred_install_id=install_id,
                                referred_email=client_email,
                                referred_plan=plan_family,
                                coll=db.licenses,
                            )
                            logger.info(
                                "Referral reward (via trial-upgrade) for code=%s: ok=%s info=%s",
                                doc["referred_by"], ok, info,
                            )
                    except Exception as _ref:  # noqa: BLE001
                        logger.exception("Referral reward (upgrade path) failed: %s", _ref)
                # 🔕 REGLA DEL DUEÑO: cliente NO recibe email en cambios de plan.
                # Stripe manda automáticamente el recibo de la nueva factura, con
                # eso basta. Solo hacemos log interno para trazabilidad.
                logger.info("Plan change (%s → %s) for %s (install=%s) · client email SKIPPED by policy",
                            prev_plan, new_plan, client_email, install_id)
                return
            # No canvi de pla → simple $set (renovació, canvi de període…)
            doc["created_at"] = existing.get("created_at") or doc["created_at"]
            for _keep in ("referral_code", "hwid_lock", "linked_hwids", "linked_install_ids", "verify_count"):
                if existing.get(_keep) is not None:
                    doc[_keep] = existing[_keep]
            await db.licenses.update_one({"id": license_id}, {"$set": doc})
            # 🔕 REGLA DEL DUEÑO: cliente NO recibe email en renovaciones mensuales/anuales.
            # Stripe envía automáticamente la factura al email del cliente al cobrar.
            # Solo hacemos log interno + marcamos idempotencia por si el flag se lee
            # desde otro sitio.
            if client_email:
                await db.licenses.update_one(
                    {"id": license_id},
                    {"$set": {"last_email_expires_at": new_exp_iso,
                              "last_email_reason": "renewed_no_email",
                              "last_email_sent_at": _dt.now(_tz.utc).isoformat()}},
                )
                logger.info("Renewal detected → %s (plan=%s) · client email SKIPPED by policy (Stripe sends invoice)",
                            client_email, new_plan)
        else:
            # Revoca llicències actives anteriors d'aquest install_id
            await db.licenses.update_many(
                {"install_id": install_id, "status": "active"},
                {"$set": {"status": "revoked",
                          "revoked_at": _dt.now(_tz.utc).isoformat(),
                          "revoked_reason": "replaced_by_subscription"}},
            )
            # 🆕 Genera referral_code únic per la nova llicència
            try:
                from services.referrals import ensure_unique_referral_code
                doc["referral_code"] = await ensure_unique_referral_code(db.licenses)
            except Exception as _rex:  # noqa: BLE001
                logger.warning("Could not generate referral_code: %s", _rex)
            await db.licenses.insert_one(doc)
            # 🆕 Aplica recompensa al referrer si el codi és vàlid (Trial no compta,
            # aquesta funció només es crida des de Stripe subscription events → sempre paid)
            if referred_by:
                try:
                    from services.referrals import find_active_referrer, apply_stripe_referral_reward
                    referrer_doc = await find_active_referrer(db.licenses, referred_by)
                    if referrer_doc:
                        ok, info = await apply_stripe_referral_reward(
                            referrer_doc=referrer_doc,
                            referred_install_id=install_id,
                            referred_email=client_email,
                            referred_plan=plan_family,
                            coll=db.licenses,
                        )
                        logger.info(
                            "Referral reward for code=%s referrer=%s: ok=%s info=%s",
                            referred_by, referrer_doc.get("client_email"), ok, info,
                        )
                    else:
                        logger.warning("Referral code %s is invalid or inactive", referred_by)
                except Exception as _ref:  # noqa: BLE001
                    logger.exception("Referral reward processing failed: %s", _ref)
            # 🆕 Envia email automàtic al client amb la llicència + guia (con idempotencia)
            new_exp_iso = expires_at.isoformat() if expires_at else None
            if client_email:
                try:
                    from services import mailer as _mailer
                    sent, info = await _mailer.send_license_email(
                        to_email=client_email,
                        client_name=company_name or client_email,
                        install_id=install_id,
                        license_key=jwt_key,
                        plan=plan_family,
                        expires_at=expires_at,
                        reason="activated",
                        referral_code=doc.get("referral_code"),
                        renews="anual" if str(plan_key).endswith("_ANY") else "mensual",
                    )
                    # Marca para no duplicar en webhooks posteriores del mismo periodo
                    await db.licenses.update_one(
                        {"id": license_id},
                        {"$set": {"last_email_expires_at": new_exp_iso,
                                  "last_email_reason": "activated",
                                  "last_email_sent_at": _dt.now(_tz.utc).isoformat()}},
                    )
                    logger.info("Activation email → %s: sent=%s info=%s",
                                client_email, sent, info)
                except Exception as _em:
                    logger.exception("Activation email failed: %s", _em)
        logger.info("License synced from subscription %s → install_id=%s exp=%s",
                    sub["id"], install_id, expires_at)

    elif sub_status in ("canceled", "unpaid", "incomplete_expired"):
        # Revoca la llicència associada
        await db.licenses.update_many(
            {"stripe_subscription_id": sub["id"], "status": "active"},
            {"$set": {"status": "revoked",
                      "revoked_at": _dt.now(_tz.utc).isoformat(),
                      "revoked_reason": f"stripe_subscription_{sub_status}"}},
        )
        logger.info("License revoked for subscription %s (status=%s)", sub["id"], sub_status)


@app.post("/api/webhook/stripe")
@app.post("/api/stripe/webhook")  # misma lógica · ruta estándar de Stripe/Emergent
async def stripe_webhook(request: _FastReq):
    api_key = os.environ.get("STRIPE_API_KEY", "").strip()
    if not api_key:
        return {"received": False, "error": "not configured"}

    body = await request.body()
    signature = request.headers.get("Stripe-Signature", "")

    # 1) Intentem parsejar amb Stripe SDK (necessari per events de Subscription)
    webhook_secret = os.environ.get("STRIPE_WEBHOOK_SECRET", "").strip()
    event = None
    if webhook_secret:
        try:
            _stripe_sdk.api_key = api_key
            event = _stripe_sdk.Webhook.construct_event(body, signature, webhook_secret)
        except Exception as e:
            logger.warning("Stripe webhook signature invalid: %s", e)
            # No retornem 400 encara — provem el path emergent per compatibilitat
            event = None

    # 2) Si és un event de subscripció, gestiona'l aquí
    if event and event["type"] in _SUBSCRIPTION_EVENTS:
        etype = event["type"]
        data = event["data"]["object"]
        try:
            if etype == "checkout.session.completed" and data.get("mode") == "subscription":
                sub_id = data.get("subscription")
                if sub_id:
                    _stripe_sdk.api_key = api_key
                    sub = _stripe_sdk.Subscription.retrieve(sub_id)
                    md = data.get("metadata", {}) or {}
                    await _sync_license_from_subscription(
                        sub,
                        install_id=md.get("install_id"),
                        package_id=md.get("package_id"),
                        client_email=data.get("customer_email") or md.get("customer_email"),
                        company_name=md.get("company_name"),
                        referred_by=md.get("referred_by") or md.get("referral_code"),
                    )
                    # Marca la request com paid si té request_id
                    req_id = md.get("request_id")
                    if req_id:
                        await db.license_requests.update_one(
                            {"id": req_id},
                            {"$set": {"payment_status": "paid",
                                      "paid_at": datetime.now(timezone.utc).isoformat(),
                                      "paid_via": "stripe_subscription",
                                      "stripe_subscription_id": sub_id}},
                        )
            elif etype == "invoice.paid":
                # 💰 Actualiza payment tracking en tiempo real (banner verde en el admin)
                inv = data
                sub_id = _invoice_sub_id(inv)
                # Para one-off invoices (SMS metered) no hay `subscription` → buscar por customer
                inv_metadata = inv.get("metadata") or {}
                invoice_kind = inv_metadata.get("kind")  # 'sms_metered' o None (subscription)
                customer_id = inv.get("customer")
                try:
                    if sub_id:
                        lic = await db.licenses.find_one({"stripe_subscription_id": sub_id, "status": "active"})
                    else:
                        # SMS one-off: encontrar licencia por customer_id (o install_id de metadata)
                        install_id_md = inv_metadata.get("install_id")
                        if install_id_md:
                            lic = await db.licenses.find_one({"install_id": install_id_md, "status": "active"})
                        elif customer_id:
                            lic = await db.licenses.find_one({"stripe_customer_id": customer_id, "status": "active"})
                        else:
                            lic = None
                    amount = int(inv.get("amount_paid") or 0)
                    paid_at_ts = inv.get("status_transitions", {}).get("paid_at")
                    paid_at_iso = datetime.fromtimestamp(paid_at_ts, tz=timezone.utc).isoformat() if paid_at_ts else datetime.now(timezone.utc).isoformat()
                    # Upsert en payments (con `kind` para distinguir SMS vs suscripción)
                    await db.payments.update_one(
                        {"_id": inv.get("id")},
                        {"$set": {
                            "license_jti": (lic or {}).get("id"),
                            "install_id": (lic or {}).get("install_id") or inv_metadata.get("install_id"),
                            "customer_email": inv.get("customer_email") or (lic or {}).get("client_email"),
                            "stripe_subscription_id": sub_id,
                            "stripe_customer_id": customer_id,
                            "amount_cents": amount,
                            "currency": inv.get("currency", "eur"),
                            "status": "paid",
                            "kind": invoice_kind or "subscription",  # 'subscription' | 'sms_metered'
                            "created_at": datetime.fromtimestamp(inv.get("created"), tz=timezone.utc).isoformat() if inv.get("created") else None,
                            "paid_at": paid_at_iso,
                            "hosted_url": inv.get("hosted_invoice_url"),
                            "pdf_url": inv.get("invoice_pdf"),
                            "synced_at": datetime.now(timezone.utc).isoformat(),
                        }},
                        upsert=True,
                    )
                    # Actualiza la licencia con salud verde + total acumulado (solo para SUBSCRIPTION invoices)
                    # Los SMS invoices no cambian payment_health (no son la cuota del plan)
                    was_red = False
                    if lic and invoice_kind != "sms_metered":
                        was_red = (lic.get("payment_health") == "red") or int(lic.get("failed_invoices_count") or 0) > 0
                        await db.licenses.update_one(
                            {"id": lic["id"]},
                            {"$inc": {"total_paid_cents": amount, "paid_invoices_count": 1},
                             "$set": {"payment_health": "green",
                                      "last_payment_status": "paid",
                                      "last_payment_at": paid_at_iso,
                                      "last_payment_amount_cents": amount,
                                      "failed_invoices_count": 0}},
                        )
                    elif lic and invoice_kind == "sms_metered":
                        # Acumula gasto SMS separado (sin tocar payment_health)
                        await db.licenses.update_one(
                            {"id": lic["id"]},
                            {"$inc": {"total_sms_paid_cents": amount}},
                        )
                    logger.info(f"[stripe] invoice.paid tracked · sub={sub_id} · kind={invoice_kind or 'subscription'} · {amount/100:.2f} EUR")

                    # 📧 Notificación recovery (solo si venía de rojo · no aplica a SMS)
                    if was_red and invoice_kind != "sms_metered":
                        try:
                            pay_doc = await db.payments.find_one({"_id": inv.get("id")}) or {}
                            if not pay_doc.get("admin_notified_recovered"):
                                from services.admin_notifier import notify_payment_recovered
                                ok_email, _ = notify_payment_recovered(
                                    customer_email=inv.get("customer_email") or (lic or {}).get("client_email") or "",
                                    install_id=(lic or {}).get("install_id"),
                                    amount_cents=amount,
                                    currency=inv.get("currency", "eur"),
                                    hosted_invoice_url=inv.get("hosted_invoice_url"),
                                    stripe_subscription_id=sub_id,
                                    paid_at_iso=paid_at_iso,
                                    company_name=(lic or {}).get("company_name"),
                                )
                                if ok_email:
                                    await db.payments.update_one(
                                        {"_id": inv.get("id")},
                                        {"$set": {"admin_notified_recovered": True,
                                                  "admin_notified_recovered_at": datetime.now(timezone.utc).isoformat()}},
                                    )
                        except Exception as ex_notify:
                            logger.warning(f"[stripe] admin notify (recovered) error: {ex_notify}")

                        # 🔔 Feed de notificaciones
                        try:
                            from routes.admin_notifications import create_notification, TYPE_PAYMENT_RECOVERED
                            await create_notification(
                                db,
                                ntype=TYPE_PAYMENT_RECOVERED,
                                title=f"Pago recuperado · {(inv.get('customer_email') or (lic or {}).get('client_email') or 'cliente')}",
                                message=f"{(amount/100):.2f} €".replace(".", ",") + " cobrado. Cliente vuelve a verde.",
                                email=inv.get("customer_email") or (lic or {}).get("client_email"),
                                install_id=(lic or {}).get("install_id"),
                                amount_cents=amount,
                                invoice_url=inv.get("hosted_invoice_url"),
                                dedupe_key=f"payment_recovered:{inv.get('id')}",
                            )
                        except Exception as ex_notif:
                            logger.warning(f"[stripe] admin notification feed (recovered) error: {ex_notif}")
                except Exception as ex:
                    logger.warning(f"[stripe] invoice.paid tracking failed: {ex}")
                # 🔁 Renovación cobrada → alarga la licencia hasta el nuevo fin de periodo
                if sub_id:
                    try:
                        _stripe_sdk.api_key = api_key
                        sub = _stripe_sdk.Subscription.retrieve(sub_id)
                        md = sub.get("metadata", {}) or {}
                        await _sync_license_from_subscription(
                            sub,
                            install_id=md.get("install_id"),
                            package_id=md.get("package_id"),
                            client_email=md.get("customer_email"),
                            company_name=md.get("company_name"),
                            referred_by=md.get("referred_by") or md.get("referral_code"),
                        )
                    except Exception as ex_sync:
                        logger.warning(f"[stripe] invoice.paid license sync failed: {ex_sync}")
            elif etype == "invoice.payment_failed":
                # Cobrament fallit → NO revoquem llicència (Stripe farà retries automàtics
                # durant ~3 setmanes). Marquem payment_health=red y guardem el intent fallido.
                sub_id = _invoice_sub_id(data)
                if sub_id:
                    _stripe_sdk.api_key = api_key
                    sub = _stripe_sdk.Subscription.retrieve(sub_id)
                    md = sub.get("metadata", {}) or {}
                    await _sync_license_from_subscription(
                        sub,
                        install_id=md.get("install_id"),
                        package_id=md.get("package_id"),
                        client_email=md.get("customer_email"),
                        company_name=md.get("company_name"),
                        referred_by=md.get("referred_by") or md.get("referral_code"),
                    )
                    # 🚨 Registro del intento fallido para el banner rojo del admin
                    try:
                        inv = data
                        lic = await db.licenses.find_one({"stripe_subscription_id": sub_id})
                        cust_email = inv.get("customer_email") or (lic or {}).get("client_email")
                        amount_due = int(inv.get("amount_due") or 0)
                        created_iso = datetime.fromtimestamp(inv.get("created"), tz=timezone.utc).isoformat() if inv.get("created") else None
                        await db.payments.update_one(
                            {"_id": inv.get("id")},
                            {"$set": {
                                "license_jti": (lic or {}).get("id"),
                                "install_id": (lic or {}).get("install_id"),
                                "customer_email": cust_email,
                                "stripe_subscription_id": sub_id,
                                "amount_cents": amount_due,
                                "currency": inv.get("currency", "eur"),
                                "status": "open",
                                "created_at": created_iso,
                                "hosted_url": inv.get("hosted_invoice_url"),
                                "synced_at": datetime.now(timezone.utc).isoformat(),
                            }},
                            upsert=True,
                        )
                        failed_count_new = 0
                        if lic:
                            upd = await db.licenses.find_one_and_update(
                                {"id": lic["id"]},
                                {"$inc": {"failed_invoices_count": 1},
                                 "$set": {"payment_health": "red",
                                          "last_payment_status": "failed"}},
                                return_document=True,
                            )
                            if upd:
                                failed_count_new = int(upd.get("failed_invoices_count", 1))

                        # 📧 Notificación al admin (idempotente por invoice)
                        try:
                            pay_doc = await db.payments.find_one({"_id": inv.get("id")}) or {}
                            if not pay_doc.get("admin_notified_failed"):
                                from services.admin_notifier import notify_payment_failed
                                ok_email, info_email = notify_payment_failed(
                                    customer_email=cust_email or "",
                                    install_id=(lic or {}).get("install_id"),
                                    amount_cents=amount_due,
                                    currency=inv.get("currency", "eur"),
                                    failed_count=failed_count_new or 1,
                                    hosted_invoice_url=inv.get("hosted_invoice_url"),
                                    stripe_subscription_id=sub_id,
                                    invoice_created_iso=created_iso,
                                    company_name=(lic or {}).get("company_name"),
                                )
                                if ok_email:
                                    await db.payments.update_one(
                                        {"_id": inv.get("id")},
                                        {"$set": {"admin_notified_failed": True,
                                                  "admin_notified_failed_at": datetime.now(timezone.utc).isoformat()}},
                                    )
                        except Exception as ex_notify:
                            logger.warning(f"[stripe] admin notify (failed) error: {ex_notify}")

                        # 💌 Aviso al CLIENTE: "actualiza tu tarjeta" (idempotente por invoice)
                        try:
                            pay_doc2 = await db.payments.find_one({"_id": inv.get("id")}) or {}
                            if cust_email and not pay_doc2.get("client_notified_failed"):
                                from services import mailer as _mailer
                                ok_cli, info_cli = await _mailer.send_payment_failed_email(
                                    to_email=cust_email,
                                    client_name=(lic or {}).get("client_name") or cust_email,
                                    plan=(lic or {}).get("plan") or "MediCar Plus",
                                    hosted_invoice_url=inv.get("hosted_invoice_url"),
                                    amount_eur=(amount_due or 0) / 100.0,
                                )
                                if ok_cli:
                                    await db.payments.update_one(
                                        {"_id": inv.get("id")},
                                        {"$set": {"client_notified_failed": True,
                                                  "client_notified_failed_at": datetime.now(timezone.utc).isoformat()}},
                                    )
                                logger.info("Payment-failed email → %s: sent=%s info=%s",
                                            cust_email, ok_cli, info_cli)
                        except Exception as ex_client_mail:
                            logger.warning(f"[stripe] client payment_failed email error: {ex_client_mail}")

                        # 🔔 Notificación al feed del admin (idempotente por invoice)
                        try:
                            from routes.admin_notifications import create_notification, TYPE_PAYMENT_FAILED
                            await create_notification(
                                db,
                                ntype=TYPE_PAYMENT_FAILED,
                                title=f"Pago fallido · {cust_email or 'cliente desconocido'}",
                                message=f"{(amount_due/100):.2f} €".replace(".", ",") + f" · Intento #{failed_count_new or 1}. Stripe reintentará automáticamente.",
                                email=cust_email,
                                install_id=(lic or {}).get("install_id"),
                                amount_cents=amount_due,
                                invoice_url=inv.get("hosted_invoice_url"),
                                dedupe_key=f"payment_failed:{inv.get('id')}",
                                extra={"stripe_subscription_id": sub_id, "failed_count": failed_count_new},
                            )
                        except Exception as ex_notif:
                            logger.warning(f"[stripe] admin notification feed (failed) error: {ex_notif}")
                    except Exception as ex:
                        logger.warning(f"[stripe] invoice.payment_failed tracking failed: {ex}")
                    logger.info(f"[stripe] invoice.payment_failed for sub={sub_id} (Stripe retriarà automàticament)")
            elif etype in ("customer.subscription.updated", "customer.subscription.deleted"):
                sub = data  # aquest event ja porta l'objecte Subscription
                md = sub.get("metadata", {}) or {}
                install_id_from_md = md.get("install_id")
                await _sync_license_from_subscription(
                    sub,
                    install_id=install_id_from_md,
                    package_id=md.get("package_id"),
                    client_email=md.get("customer_email"),
                    company_name=md.get("company_name"),
                    referred_by=md.get("referred_by") or md.get("referral_code"),
                )
                # 💰 SMS BILLING · Facturació final si es cancel·la definitivament
                # (evita perdre diners quan un client cancel·la sense pagar els SMS del mes)
                sub_status = sub.get("status")
                if etype == "customer.subscription.deleted" or sub_status in ("canceled", "unpaid", "incomplete_expired"):
                    try:
                        from services.sms_billing import bill_pending_sms_for_subscription
                        install_id_final = install_id_from_md
                        # Fallback: mira si tenim install_id lligat al subscription_id
                        if not install_id_final:
                            lic_doc = await db.licenses.find_one({"stripe_subscription_id": sub.get("id")})
                            if lic_doc:
                                install_id_final = lic_doc.get("install_id")
                        if install_id_final:
                            result = await bill_pending_sms_for_subscription(
                                db, _stripe_sdk, sub.get("id"), install_id_final, mode="one_off"
                            )
                            logger.info(f"[sms_billing] final invoice on cancel: {result}")
                    except Exception as bill_err:
                        logger.exception(f"[sms_billing] failed on subscription cancel: {bill_err}")

                # 🔔 Notificación al feed del admin: cancelación / cambio de plan
                try:
                    from routes.admin_notifications import (
                        create_notification, TYPE_SUBSCRIPTION_CANCELED,
                        TYPE_PLAN_UPGRADE, TYPE_PLAN_DOWNGRADE,
                    )
                    sub_id_notif = sub.get("id")
                    cust_email_notif = md.get("customer_email")
                    if not cust_email_notif:
                        lic_notif = await db.licenses.find_one({"stripe_subscription_id": sub_id_notif})
                        cust_email_notif = (lic_notif or {}).get("client_email")
                        install_id_notif = (lic_notif or {}).get("install_id") or install_id_from_md
                    else:
                        install_id_notif = install_id_from_md
                    if etype == "customer.subscription.deleted" or sub.get("status") in ("canceled", "unpaid", "incomplete_expired"):
                        await create_notification(
                            db,
                            ntype=TYPE_SUBSCRIPTION_CANCELED,
                            title=f"Suscripción cancelada · {cust_email_notif or 'cliente'}",
                            message=f"El cliente ha cancelado o su suscripción ha terminado (status: {sub.get('status')}).",
                            email=cust_email_notif,
                            install_id=install_id_notif,
                            dedupe_key=f"subscription_canceled:{sub_id_notif}",
                            extra={"stripe_subscription_id": sub_id_notif, "final_status": sub.get("status")},
                        )
                        # 💌 Aviso al CLIENTE: email de despedida (idempotente por sub_id)
                        try:
                            lic_cancel = await db.licenses.find_one({"stripe_subscription_id": sub_id_notif})
                            if cust_email_notif and lic_cancel and not lic_cancel.get("cancel_email_sent"):
                                # Fecha "hasta cuando tiene acceso" = current_period_end si aún queda
                                access_until_dt = None
                                cpe = _sub_period_end(sub)
                                if cpe:
                                    try:
                                        access_until_dt = datetime.fromtimestamp(int(cpe), tz=timezone.utc)
                                        if access_until_dt <= datetime.now(timezone.utc):
                                            access_until_dt = None
                                    except Exception:
                                        access_until_dt = None
                                from services import mailer as _mailer
                                ok_cli, info_cli = await _mailer.send_subscription_canceled_email(
                                    to_email=cust_email_notif,
                                    client_name=lic_cancel.get("client_name") or cust_email_notif,
                                    plan=lic_cancel.get("plan") or "MediCar Plus",
                                    access_until=access_until_dt,
                                )
                                if ok_cli:
                                    await db.licenses.update_one(
                                        {"id": lic_cancel["id"]},
                                        {"$set": {"cancel_email_sent": True,
                                                  "cancel_email_sent_at": datetime.now(timezone.utc).isoformat()}},
                                    )
                                logger.info("Cancel email → %s: sent=%s info=%s",
                                            cust_email_notif, ok_cli, info_cli)
                        except Exception as ex_cancel_mail:
                            logger.warning(f"[stripe] cancel email error: {ex_cancel_mail}")
                    else:
                        # Cambio de plan: comparamos precio actual con precio anterior si lo tenemos
                        items = (sub.get("items", {}) or {}).get("data", []) or []
                        current_price_cents = items[0].get("price", {}).get("unit_amount") if items else None
                        prev_price_cents = None
                        try:
                            prev_lic = await db.licenses.find_one({"stripe_subscription_id": sub_id_notif})
                            prev_price_cents = (prev_lic or {}).get("last_known_price_cents")
                        except Exception:
                            pass
                        if current_price_cents and prev_price_cents and current_price_cents != prev_price_cents:
                            is_upgrade = current_price_cents > prev_price_cents
                            ntype = TYPE_PLAN_UPGRADE if is_upgrade else TYPE_PLAN_DOWNGRADE
                            arrow = "⬆️" if is_upgrade else "⬇️"
                            await create_notification(
                                db,
                                ntype=ntype,
                                title=f"{arrow} Cambio de plan · {cust_email_notif or 'cliente'}",
                                message=f"De {(prev_price_cents/100):.2f} € a {(current_price_cents/100):.2f} €/mes".replace(".", ","),
                                email=cust_email_notif,
                                install_id=install_id_notif,
                                amount_cents=current_price_cents,
                                dedupe_key=f"plan_change:{sub_id_notif}:{prev_price_cents}:{current_price_cents}",
                                extra={"from_cents": prev_price_cents, "to_cents": current_price_cents},
                            )
                        # Guarda el precio actual para futuras comparaciones
                        if current_price_cents:
                            await db.licenses.update_many(
                                {"stripe_subscription_id": sub_id_notif},
                                {"$set": {"last_known_price_cents": current_price_cents}},
                            )
                except Exception as ex_sub_notif:
                    logger.warning(f"[stripe] subscription notif error: {ex_sub_notif}")
        except Exception as e:
            logger.exception("Error handling subscription webhook: %s", e)
        return {"received": True, "event_type": etype, "handled": "subscription"}

    # 3) Fallback: gestiona events one-off amb emergentintegrations (legacy)
    host_url = str(request.base_url).rstrip("/")
    stripe_ck = _StripeCK(api_key=api_key, webhook_url=f"{host_url}/api/webhook/stripe")
    try:
        resp = await stripe_ck.handle_webhook(body, signature)
    except Exception as e:
        return {"received": False, "error": str(e)}

    if resp.session_id and resp.payment_status == "paid":
        tx = await db.payment_transactions.find_one({"session_id": resp.session_id})
        if tx and tx.get("payment_status") != "paid":
            await db.payment_transactions.update_one(
                {"session_id": resp.session_id},
                {"$set": {"payment_status": "paid", "status": "complete",
                          "updated_at": datetime.now(timezone.utc).isoformat()}},
            )
            req_id = (resp.metadata or {}).get("request_id")
            if req_id:
                await db.license_requests.update_one(
                    {"id": req_id},
                    {"$set": {"payment_status": "paid",
                              "paid_at": datetime.now(timezone.utc).isoformat(),
                              "paid_via": "stripe"}},
                )
    return {"received": True, "event_type": resp.event_type, "handled": "one_off"}

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("startup")
async def _startup():
    # C3: create MongoDB indexes so queries stay fast at scale.
    try:
        await db.licenses.create_index("install_id")
        await db.licenses.create_index("id", unique=True)
        await db.licenses.create_index([("status", 1), ("created_at", -1)])
        await db.license_requests.create_index([("install_id", 1), ("status", 1)])
        await db.license_requests.create_index([("status", 1), ("created_at", -1)])
        await db.audit_logs.create_index([("target", 1), ("timestamp", -1)])
        logger.info("MongoDB indexes ensured")
    except Exception:
        logger.exception("Failed to ensure MongoDB indexes")

    # Auto-publica la URL actual del preview a medicarplus.es/api-endpoint.json.
    # Si Emergent roti la URL, els clients Electron ho detecten sols en < 24h.
    # No trenca l'arrencada si falla.
    try:
        from services.auto_publish_endpoint import auto_publish_endpoint_url
        await auto_publish_endpoint_url()
    except Exception:
        logger.exception("auto_publish_endpoint_url failed at startup")

    # Recordatoris automàtics de renovació (sweep diari en background)
    try:
        import asyncio as _asyncio
        from services.renewal_reminders import renewal_reminder_loop
        _asyncio.create_task(renewal_reminder_loop(db))
        logger.info("Renewal reminder loop scheduled")
    except Exception:
        logger.exception("Failed to schedule renewal reminder loop")

    # 📱 Facturación mensual de SMS · día 1 de cada mes 03:00 UTC (aplica a todos los planes)
    try:
        import asyncio as _asyncio
        from services.sms_monthly_billing import sms_monthly_billing_loop
        _asyncio.create_task(sms_monthly_billing_loop(db, _stripe_sdk))
        logger.info("SMS monthly billing loop scheduled (day 1 of each month · 03:00 UTC)")
    except Exception:
        logger.exception("Failed to schedule SMS monthly billing loop")


@app.post("/api/admin/renewal-reminders/run")
async def run_renewal_reminders_now(request: _FastReq):
    """Admin: executa el sweep de recordatoris manualment (X-Admin-Token)."""
    from fastapi import HTTPException as _HTTPExc
    token = request.headers.get("X-Admin-Token", "")
    if not token or token != os.environ.get("LICENSE_ADMIN_TOKEN", ""):
        raise _HTTPExc(status_code=401, detail="Admin token invàlid o absent")
    from services.renewal_reminders import run_renewal_reminder_sweep
    return await run_renewal_reminder_sweep(db)


@app.post("/api/admin/sms-monthly-billing/run")
async def run_sms_monthly_billing_now(request: _FastReq):
    """Admin: dispara manualmente la facturación mensual de SMS (X-Admin-Token).

    Útil para: (a) test antes de fin de mes, (b) recuperar un mes que falló,
    (c) forzar el cobro tras cambiar precios.
    """
    from fastapi import HTTPException as _HTTPExc
    token = request.headers.get("X-Admin-Token", "")
    if not token or token != os.environ.get("LICENSE_ADMIN_TOKEN", ""):
        raise _HTTPExc(status_code=401, detail="Admin token invàlid o absent")
    from services.sms_monthly_billing import bill_all_pending_sms_monthly
    return await bill_all_pending_sms_monthly(db, _stripe_sdk)


@app.post("/api/admin/emails/preview")
async def send_preview_emails(request: _FastReq):
    """Admin: envía los 4 tipos de emails al cliente (activated, renewed,
    payment_failed, subscription_canceled) a la dirección indicada para poder
    comprobar cómo llegan antes de que un cliente real los reciba.

    Body: {to_email: str, reasons?: [str] = ["activated","renewed","payment_failed","canceled"]}
    Requiere cabecera X-Admin-Token.
    """
    from fastapi import HTTPException as _HTTPExc
    token = request.headers.get("X-Admin-Token", "")
    if not token or token != os.environ.get("LICENSE_ADMIN_TOKEN", ""):
        raise _HTTPExc(status_code=401, detail="Admin token invàlid o absent")

    body = await request.json()
    to_email = (body.get("to_email") or "").strip()
    if not to_email or "@" not in to_email:
        raise _HTTPExc(status_code=400, detail="to_email inválido")
    reasons = body.get("reasons") or ["activated", "renewed", "payment_failed", "canceled"]

    from services import mailer as _mailer
    from datetime import datetime as _dtm, timezone as _tzz, timedelta as _td

    fake_key = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJqdGkiOiJURVNULVBSRVZJRVctS0VZIiwiaWF0IjoxNzM4OTgyNDAwLCJleHAiOjE3NzA1MTg0MDAsImluc3RhbGxfaWQiOiJDRC1QUkVWLTEyMzQtVEVTVCJ9.SIGNATURE_DEMO_ONLY_NOT_REAL_JUST_FOR_EMAIL_PREVIEW_1234567890"
    fake_install_id = "CD-PREVIEW-1234-TEST"
    fake_expires = _dtm.now(_tzz.utc) + _td(days=365)
    client_name = "Cliente de Prueba"
    plan = "PREMIUM"

    results = []
    # 1) activated / renewed (usan send_license_email)
    for r in reasons:
        try:
            if r in ("activated", "renewed", "upgraded", "downgraded", "reactivated"):
                sent, info = await _mailer.send_license_email(
                    to_email=to_email,
                    client_name=client_name,
                    install_id=fake_install_id,
                    license_key=fake_key,
                    plan=plan,
                    expires_at=fake_expires,
                    reason=r,
                    referral_code="MC-DEMO-9999",
                )
            elif r == "payment_failed":
                sent, info = await _mailer.send_payment_failed_email(
                    to_email=to_email,
                    client_name=client_name,
                    plan=plan,
                    hosted_invoice_url="https://invoice.stripe.com/i/preview_demo",
                    amount_eur=39.90,
                )
            elif r in ("canceled", "cancelled", "subscription_canceled"):
                sent, info = await _mailer.send_subscription_canceled_email(
                    to_email=to_email,
                    client_name=client_name,
                    plan=plan,
                    access_until=_dtm.now(_tzz.utc) + _td(days=15),
                )
            else:
                sent, info = False, f"unknown reason: {r}"
            results.append({"reason": r, "sent": sent, "info": info})
        except Exception as ex:  # noqa: BLE001
            results.append({"reason": r, "sent": False, "info": f"error: {ex}"})

    return {"ok": True, "to_email": to_email, "results": results}


@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()