"""Stripe payments sync + summary · God-mode owner traceability.

Endpoints (all admin-only, X-Admin-Token):
  POST /api/admin/payments/sync             — sincroniza invoices de Stripe para TODAS las licencias con stripe_subscription_id
  GET  /api/admin/payments/summary          — resumen global (total facturado, nº pagos ok, nº fallidos, MRR aproximado)
  GET  /api/admin/payments/by-license/{jti} — histórico de invoices de una licencia concreta

Estrategia de sync (idempotente):
  Para cada licencia con `stripe_subscription_id`:
    1. Llamamos a stripe.Invoice.list(subscription=..., limit=100)
    2. Para cada invoice:
       - Insertamos/actualizamos en `payments` collection
       - Sumamos al `total_paid_cents` de la licencia si status=paid
       - Guardamos `last_payment_status` + `last_payment_at`
    3. Marcamos la licencia con `payment_health` (green/yellow/red):
       - green  = último pago OK
       - yellow = un pago requiere acción (past_due, etc.)
       - red    = último pago falló definitivamente

Se puede ejecutar bajo demanda desde el panel (botón "↻ Sincronizar Stripe").
Idealmente se automatiza con webhooks en el futuro; de momento este sync manual
resuelve el 100% del caso "ver quién no me ha pagado".
"""
import logging
import os
from typing import Optional
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Header

logger = logging.getLogger(__name__)


def _admin_ok(x_admin_token: Optional[str]) -> None:
    expected = os.environ.get("LICENSE_ADMIN_TOKEN", "")
    if not expected or x_admin_token != expected:
        raise HTTPException(status_code=401, detail="unauthorized")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def build_payments_router(db):
    router = APIRouter(prefix="/admin/payments", tags=["admin-payments"])

    @router.post("/sync")
    async def sync_stripe_payments(x_admin_token: Optional[str] = Header(None)):
        """Sincroniza invoices de Stripe para todas las licencias con subscription activa."""
        _admin_ok(x_admin_token)
        try:
            import stripe as stripe_sdk
        except ImportError:
            raise HTTPException(status_code=503, detail="Stripe SDK no instalado")
        api_key = os.environ.get("STRIPE_SECRET_KEY") or os.environ.get("STRIPE_API_KEY") or ""
        if not api_key:
            raise HTTPException(status_code=503, detail="STRIPE_SECRET_KEY no configurado")
        stripe_sdk.api_key = api_key

        stats = {
            "licenses_processed": 0,
            "invoices_synced": 0,
            "total_paid_eur": 0.0,
            "errors": [],
            "green": 0,
            "yellow": 0,
            "red": 0,
            "no_data": 0,
        }

        cursor = db.licenses.find({
            "stripe_subscription_id": {"$exists": True, "$nin": [None, ""]},
        })
        async for lic in cursor:
            stats["licenses_processed"] += 1
            sub_id = lic.get("stripe_subscription_id")
            jti = lic.get("id")
            try:
                invoices_resp = stripe_sdk.Invoice.list(subscription=sub_id, limit=100)
                lic_total_cents = 0
                paid_count = 0
                failed_count = 0
                last_status = None
                last_paid_at = None
                last_amount = None
                for inv in invoices_resp.data:
                    inv_id = inv.get("id")
                    amount = int(inv.get("amount_paid") or 0)
                    currency = inv.get("currency", "eur")
                    status = inv.get("status")  # paid, open, void, uncollectible
                    created = inv.get("created")
                    paid_at = inv.get("status_transitions", {}).get("paid_at")
                    period_end = inv.get("period_end")
                    hosted_url = inv.get("hosted_invoice_url")
                    pdf_url = inv.get("invoice_pdf")
                    # Upsert en `payments`
                    await db.payments.update_one(
                        {"_id": inv_id},
                        {"$set": {
                            "license_jti": jti,
                            "install_id": lic.get("install_id"),
                            "customer_email": lic.get("client_email"),
                            "stripe_subscription_id": sub_id,
                            "stripe_customer_id": lic.get("stripe_customer_id"),
                            "amount_cents": amount,
                            "currency": currency,
                            "status": status,
                            "created_at": datetime.fromtimestamp(created, tz=timezone.utc).isoformat() if created else None,
                            "paid_at": datetime.fromtimestamp(paid_at, tz=timezone.utc).isoformat() if paid_at else None,
                            "period_end": datetime.fromtimestamp(period_end, tz=timezone.utc).isoformat() if period_end else None,
                            "hosted_url": hosted_url,
                            "pdf_url": pdf_url,
                            "synced_at": _now_iso(),
                        }},
                        upsert=True,
                    )
                    stats["invoices_synced"] += 1
                    if status == "paid":
                        lic_total_cents += amount
                        paid_count += 1
                    elif status in ("open", "uncollectible"):
                        failed_count += 1
                    if last_status is None:
                        last_status = status
                        last_paid_at = paid_at
                        last_amount = amount
                # Salud del pago
                if failed_count > 0 and (last_status != "paid"):
                    health = "red"
                elif last_status == "open":
                    health = "yellow"
                elif last_status == "paid":
                    health = "green"
                else:
                    health = "no_data"
                stats[health] += 1
                stats["total_paid_eur"] += lic_total_cents / 100.0

                await db.licenses.update_one(
                    {"id": jti},
                    {"$set": {
                        "total_paid_cents": lic_total_cents,
                        "paid_invoices_count": paid_count,
                        "failed_invoices_count": failed_count,
                        "last_payment_status": last_status,
                        "last_payment_at": datetime.fromtimestamp(last_paid_at, tz=timezone.utc).isoformat() if last_paid_at else None,
                        "last_payment_amount_cents": last_amount,
                        "payment_health": health,
                        "payments_synced_at": _now_iso(),
                    }},
                )
            except stripe_sdk.error.StripeError as ex:
                stats["errors"].append(f"{sub_id}: {ex.user_message or str(ex)}")
                logger.warning("stripe sync failed for %s: %s", sub_id, ex)
            except Exception as ex:
                stats["errors"].append(f"{sub_id}: {ex}")

        return {"ok": True, **stats}

    @router.get("/summary")
    async def payments_summary(x_admin_token: Optional[str] = Header(None)):
        """Resumen global de pagos (para el panel)."""
        _admin_ok(x_admin_token)
        # Total facturado
        pipeline = [
            {"$match": {"status": "paid"}},
            {"$group": {"_id": None, "total_cents": {"$sum": "$amount_cents"}, "count": {"$sum": 1}}},
        ]
        total = 0
        count_paid = 0
        async for d in db.payments.aggregate(pipeline):
            total = d.get("total_cents", 0)
            count_paid = d.get("count", 0)

        count_failed = await db.payments.count_documents({"status": {"$in": ["open", "uncollectible"]}})

        # Salud por licencia
        health_stats = {}
        for h in ("green", "yellow", "red", "no_data"):
            health_stats[h] = await db.licenses.count_documents({"payment_health": h})

        # Últimos 10 pagos
        latest = []
        async for p in db.payments.find({}, {"_id": 1, "license_jti": 1, "customer_email": 1,
                                              "amount_cents": 1, "currency": 1, "status": 1,
                                              "paid_at": 1, "created_at": 1, "hosted_url": 1}).sort("created_at", -1).limit(20):
            latest.append({
                "invoice_id": p.get("_id"),
                "license_jti": p.get("license_jti"),
                "customer_email": p.get("customer_email"),
                "amount_cents": p.get("amount_cents"),
                "currency": p.get("currency"),
                "status": p.get("status"),
                "paid_at": p.get("paid_at"),
                "created_at": p.get("created_at"),
                "hosted_url": p.get("hosted_url"),
            })

        return {
            "total_paid_cents": total,
            "total_paid_eur": round(total / 100.0, 2),
            "invoices_paid": count_paid,
            "invoices_failed_or_open": count_failed,
            "licenses_by_health": health_stats,
            "latest_invoices": latest,
        }

    @router.get("/by-license/{jti}")
    async def payments_by_license(jti: str, x_admin_token: Optional[str] = Header(None)):
        """Histórico de pagos de una licencia concreta."""
        _admin_ok(x_admin_token)
        rows = []
        async for p in db.payments.find({"license_jti": jti}).sort("created_at", -1):
            rows.append({
                "invoice_id": p.get("_id"),
                "amount_cents": p.get("amount_cents"),
                "currency": p.get("currency"),
                "status": p.get("status"),
                "created_at": p.get("created_at"),
                "paid_at": p.get("paid_at"),
                "period_end": p.get("period_end"),
                "hosted_url": p.get("hosted_url"),
                "pdf_url": p.get("pdf_url"),
            })
        return {"invoices": rows, "total": len(rows)}

    @router.get("/search")
    async def search_payments(
        q: str = "",
        limit: int = 50,
        x_admin_token: Optional[str] = Header(None),
    ):
        """Busca pagos por install_id, email, client_name o license_key.

        Devuelve para cada match:
        - Datos del cliente (nombre, email, plan, health, install_id)
        - Lista COMPLETA de invoices asociados (paid + failed/open)
        - Totales acumulados
        """
        _admin_ok(x_admin_token)
        import re as _re
        q = (q or "").strip()
        if not q or len(q) < 2:
            return {"results": [], "total": 0, "note": "query too short (min 2 chars)"}

        rx = _re.compile(_re.escape(q), _re.IGNORECASE)

        # 1) Match en licenses (por email, install_id, name, license_key)
        lic_query = {
            "$or": [
                {"client_email": {"$regex": rx}},
                {"install_id": {"$regex": rx}},
                {"client_name": {"$regex": rx}},
                {"company_name": {"$regex": rx}},
                {"license_key": {"$regex": rx}},
                {"id": {"$regex": rx}},
            ]
        }
        matched_licenses = []
        async for lic in db.licenses.find(lic_query).limit(limit):
            matched_licenses.append(lic)

        # 2) Match en payments (email/subscription_id) que no vinieron por license
        matched_pay_jtis = {lic.get("id") for lic in matched_licenses}
        pay_query = {
            "$or": [
                {"customer_email": {"$regex": rx}},
                {"install_id": {"$regex": rx}},
                {"stripe_subscription_id": {"$regex": rx}},
                {"_id": {"$regex": rx}},
            ]
        }
        extra_emails = set()
        async for p in db.payments.find(pay_query).limit(limit):
            if p.get("license_jti") not in matched_pay_jtis and p.get("customer_email"):
                extra_emails.add(p.get("customer_email"))

        # Añade licencias por email extra
        if extra_emails:
            async for lic in db.licenses.find({"client_email": {"$in": list(extra_emails)}}):
                if lic.get("id") not in matched_pay_jtis:
                    matched_licenses.append(lic)
                    matched_pay_jtis.add(lic.get("id"))

        # 3) Enriquecer cada licencia con sus invoices (separando plan vs SMS)
        results = []
        for lic in matched_licenses:
            invoices = []
            total_paid_cents = 0
            total_sms_cents = 0
            failed_count = 0
            async for p in db.payments.find({
                "$or": [
                    {"license_jti": lic.get("id")},
                    {"customer_email": lic.get("client_email")} if lic.get("client_email") else {"_id": "__none__"},
                    {"install_id": lic.get("install_id")} if lic.get("install_id") else {"_id": "__none__"},
                ]
            }).sort("created_at", -1):
                inv_kind = p.get("kind") or "subscription"
                inv = {
                    "invoice_id": p.get("_id"),
                    "amount_cents": p.get("amount_cents"),
                    "currency": p.get("currency"),
                    "status": p.get("status"),
                    "kind": inv_kind,  # 'subscription' | 'sms_metered'
                    "created_at": p.get("created_at"),
                    "paid_at": p.get("paid_at"),
                    "hosted_url": p.get("hosted_url"),
                    "pdf_url": p.get("pdf_url"),
                }
                invoices.append(inv)
                if p.get("status") == "paid":
                    if inv_kind == "sms_metered":
                        total_sms_cents += int(p.get("amount_cents") or 0)
                    else:
                        total_paid_cents += int(p.get("amount_cents") or 0)
                elif p.get("status") in ("open", "uncollectible"):
                    failed_count += 1

            results.append({
                "license_jti": lic.get("id"),
                "install_id": lic.get("install_id"),
                "client_email": lic.get("client_email"),
                "client_name": lic.get("client_name"),
                "company_name": lic.get("company_name"),
                "plan": lic.get("plan") or lic.get("plan_family"),
                "status": lic.get("status"),
                "payment_health": lic.get("payment_health"),
                "expires_at": lic.get("expires_at"),
                "stripe_customer_id": lic.get("stripe_customer_id"),
                "stripe_subscription_id": lic.get("stripe_subscription_id"),
                "total_paid_cents": total_paid_cents,
                "total_paid_eur": round(total_paid_cents / 100.0, 2),
                "total_sms_cents": total_sms_cents,
                "total_sms_eur": round(total_sms_cents / 100.0, 2),
                "invoice_count": len(invoices),
                "failed_count": failed_count,
                "invoices": invoices,
            })

        return {"results": results, "total": len(results), "query": q}

    @router.get("/by-install/{install_id}")
    async def payments_by_install(install_id: str, x_admin_token: Optional[str] = Header(None)):
        """Cobros de un cliente para su ficha: estado del mes actual + histórico de facturas."""
        _admin_ok(x_admin_token)
        lic_ids, sub_ids = [], set()
        async for lic in db.licenses.find({"install_id": install_id}, {"id": 1, "stripe_subscription_id": 1}):
            if lic.get("id"):
                lic_ids.append(lic["id"])
            if lic.get("stripe_subscription_id"):
                sub_ids.add(lic["stripe_subscription_id"])
        sub = await db.subscriptions.find_one({"install_id": install_id}, {"_id": 0}, sort=[("updated_at", -1)])
        if sub and sub.get("stripe_subscription_id"):
            sub_ids.add(sub["stripe_subscription_id"])
        ors = [{"install_id": install_id}]
        if lic_ids:
            ors.append({"license_jti": {"$in": lic_ids}})
        if sub_ids:
            ors.append({"stripe_subscription_id": {"$in": list(sub_ids)}})
        invoices = []
        async for p in db.payments.find({"$or": ors}).sort("created_at", -1).limit(60):
            invoices.append({
                "invoice_id": p.get("_id"),
                "kind": p.get("kind") or "subscription",
                "amount_cents": int(p.get("amount_cents") or 0),
                "status": p.get("status"),
                "created_at": p.get("created_at"),
                "paid_at": p.get("paid_at"),
                "hosted_url": p.get("hosted_url"),
                "pdf_url": p.get("pdf_url"),
            })
        month_prefix = datetime.now(timezone.utc).strftime("%Y-%m")
        sub_inv = [i for i in invoices if i["kind"] != "sms_metered"]
        paid_month = next((i for i in sub_inv if i["status"] == "paid" and str(i.get("paid_at") or "").startswith(month_prefix)), None)
        failed_open = next((i for i in sub_inv if i["status"] in ("open", "uncollectible")), None)
        last_paid = next((i for i in sub_inv if i["status"] == "paid"), None)
        pkg = (sub or {}).get("package_id") or ""
        if not sub:
            month_status = "no_subscription"
        elif (sub.get("status") in ("canceled", "unpaid", "incomplete_expired")):
            month_status = "canceled"
        elif failed_open and (not last_paid or str(failed_open.get("created_at") or "") > str(last_paid.get("paid_at") or "")):
            month_status = "failed"
        elif paid_month:
            month_status = "paid"
        elif pkg.endswith("_ANY") and last_paid:
            month_status = "paid_yearly"
        else:
            month_status = "pending"
        lic_doc = await db.licenses.find_one({"install_id": install_id}, {"failed_invoices_count": 1, "payment_health": 1},
                                             sort=[("created_at", -1)])
        return {
            "month_status": month_status,
            "paid_this_month": paid_month,
            "failed_invoice": failed_open if month_status == "failed" else None,
            "failed_count": int((lic_doc or {}).get("failed_invoices_count") or 0),
            "subscription": {
                "package_id": pkg,
                "status": (sub or {}).get("status"),
                "current_period_end": (sub or {}).get("current_period_end"),
                "cancel_at_period_end": bool((sub or {}).get("cancel_at_period_end")),
            } if sub else None,
            "total_paid_cents": sum(i["amount_cents"] for i in invoices if i["status"] == "paid"),
            "invoices": invoices,
        }

    return router
