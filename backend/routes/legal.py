"""Constancia de aceptación de términos / protección de datos (evidencia legal)."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel, Field

from routes.licenses import require_admin

TERMS_VERSION = "2026-12"
# Texto exacto que el cliente ve y marca en el programa (por versión) · se usa para el justificante descargable
LEGAL_TEXTS = {
    "2026-12": {
        "datos_copias": "Soy el único responsable de mis datos y de comprobar que mis copias de seguridad están bien hechas y guardadas. MediCar Plus no responde de pérdidas de datos (borrado, avería del equipo, virus, falta de copias…).",
        "cuentas_impuestos": "Las cifras, cierres de caja e informes son una ayuda: los reviso yo (o mi gestor). MediCar Plus no es asesoría contable ni fiscal y no responde de errores en mis cuentas, impuestos o declaraciones.",
        "nube_encargado": "Autorizo que las copias de seguridad en la nube (con datos de mis clientes) se guarden en los servidores de MediCar Plus, que actúa como encargado del tratamiento (art. 28 RGPD). Yo soy el responsable de los datos de mis clientes y de tener base legal para tratarlos.",
        "limite_responsabilidad": "En cualquier caso, la responsabilidad máxima de MediCar Plus se limita al importe que haya pagado en los últimos 12 meses, salvo lo que la ley no permita limitar.",
        "terminos_privacidad": "He leído y acepto los Términos de uso (https://medicarplus.es/terminos-uso.html) y la Política de privacidad (https://medicarplus.es/privacy).",
    }
}
REQUIRED_CLAUSES = {"datos_copias", "cuentas_impuestos", "nube_encargado", "limite_responsabilidad", "terminos_privacidad"}


class AcceptBody(BaseModel):
    install_id: str = Field(..., min_length=4, max_length=80)
    terms_version: str = Field(..., max_length=20)
    clauses: List[str] = Field(..., max_length=10)
    lang: Optional[str] = Field(default=None, max_length=5)
    app_version: Optional[str] = Field(default=None, max_length=20)
    accepted_at_client: Optional[str] = Field(default=None, max_length=40)


def _ip(request: Request) -> Optional[str]:
    fwd = request.headers.get("x-forwarded-for", "")
    return (fwd.split(",")[0].strip() if fwd else None) or (request.client.host if request.client else None)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


async def record_web_consent(db: AsyncIOMotorDatabase, *, source: str, email: str, request: Request, install_id: Optional[str] = None) -> None:
    """Guarda la casilla de consentimiento marcada en formularios web (prueba / solicitud)."""
    await db.legal_acceptances.insert_one({
        "id": str(uuid.uuid4()), "source": source, "install_id": install_id, "email": (email or "").strip().lower(),
        "terms_version": TERMS_VERSION, "clauses": ["terminos_privacidad"], "email_raw": email,
        "ip": _ip(request),
        "user_agent": request.headers.get("user-agent", "")[:300], "created_at": _now(),
    })


def build_legal_router(db: AsyncIOMotorDatabase) -> APIRouter:
    router = APIRouter(prefix="/legal", tags=["legal"])

    @router.post("/accept")
    async def accept(body: AcceptBody, request: Request):
        missing = REQUIRED_CLAUSES - set(body.clauses)
        if missing:
            raise HTTPException(status_code=400, detail=f"missing_clauses:{','.join(sorted(missing))}")
        existing = await db.legal_acceptances.find_one(
            {"install_id": body.install_id, "terms_version": body.terms_version, "source": "app"}, {"_id": 0, "id": 1})
        if existing:
            return {"ok": True, "id": existing["id"], "already": True}
        doc = {
            "id": str(uuid.uuid4()), "source": "app", "install_id": body.install_id,
            "terms_version": body.terms_version, "clauses": sorted(set(body.clauses)),
            "lang": body.lang, "app_version": body.app_version, "accepted_at_client": body.accepted_at_client,
            "ip": _ip(request),
            "user_agent": request.headers.get("user-agent", "")[:300], "created_at": _now(),
        }
        await db.legal_acceptances.insert_one(doc)
        return {"ok": True, "id": doc["id"]}

    @router.get("/acceptances", dependencies=[Depends(require_admin)])
    async def list_acceptances(limit: int = Query(500, ge=1, le=2000), install_id: Optional[str] = None, email: Optional[str] = None):
        q: dict = {}
        ors = []
        if install_id:
            ors.append({"install_id": install_id})
        if email:
            ors.append({"email": email.strip().lower()})
        if ors:
            q = {"$or": ors}
        docs = await db.legal_acceptances.find(q, {"_id": 0}).sort("created_at", -1).to_list(limit)
        ids = list({d["install_id"] for d in docs if d.get("install_id")})
        lic = {}
        if ids:
            async for l in db.licenses.find({"install_id": {"$in": ids}}, {"_id": 0, "install_id": 1, "client_name": 1, "client_email": 1, "company_name": 1, "plan": 1}):
                lic[l["install_id"]] = l
        for d in docs:
            l = lic.get(d.get("install_id") or "")
            if l:
                d["client_name"] = l.get("company_name") or l.get("client_name")
                d["client_email"] = l.get("client_email")
                d["plan"] = l.get("plan")
        return {"items": docs, "terms_version": TERMS_VERSION, "texts": LEGAL_TEXTS}

    return router
