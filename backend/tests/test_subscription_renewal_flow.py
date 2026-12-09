"""Flujo de suscripción con el formato NUEVO de la API de Stripe (sin llamadas reales a Stripe ni emails)."""
import asyncio, json, os, sys, time, uuid
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
import jwt
import server
from services import mailer, admin_notifier

SENT = []
async def _fake_async(*a, **k): SENT.append(k.get("reason") or "mail"); return True, "fake"
def _fake_sync(*a, **k): return True, "fake"
mailer.send_license_email = _fake_async
mailer.send_payment_failed_email = _fake_async
mailer.send_subscription_canceled_email = _fake_async
admin_notifier.notify_payment_failed = _fake_sync
admin_notifier.notify_payment_recovered = _fake_sync

SUB_ID = "sub_TEST" + uuid.uuid4().hex[:10]
_h = uuid.uuid4().hex[:16].upper()
INSTALL = f"CD-{_h[0:4]}-{_h[4:8]}-{_h[8:12]}-{_h[12:16]}"
EMAIL = f"test+{uuid.uuid4().hex[:6]}@example.com"
STATE = {"pe": int(time.time()) + 30 * 86400, "status": "active"}

def make_sub():
    return {"id": SUB_ID, "customer": "cus_TEST", "status": STATE["status"], "cancel_at_period_end": False,
            "metadata": {"install_id": INSTALL, "package_id": "STD_MES", "customer_email": EMAIL, "company_name": "Centro Test"},
            "items": {"data": [{"id": "si_1", "current_period_end": STATE["pe"], "price": {"unit_amount": 2990}}]}}

server._stripe_sdk.Subscription.retrieve = staticmethod(lambda sid, **k: make_sub())
EVENT = {}
server._stripe_sdk.Webhook.construct_event = staticmethod(lambda body, sig, sec: EVENT["e"])
os.environ["STRIPE_WEBHOOK_SECRET"] = "whsec_test"
os.environ.setdefault("STRIPE_API_KEY", "sk_test_x")

class Req:
    headers = {"Stripe-Signature": "t"}
    base_url = "http://x/"
    async def body(self): return b"{}"

async def fire(etype, obj):
    EVENT["e"] = {"type": etype, "data": {"object": obj}}
    return await server.stripe_webhook(Req())

def inv(iid, kind="paid"):
    return {"id": iid, "customer": "cus_TEST", "customer_email": EMAIL, "amount_paid": 2990, "amount_due": 2990,
            "currency": "eur", "created": int(time.time()), "status_transitions": {"paid_at": int(time.time())},
            "parent": {"type": "subscription_details", "subscription_details": {"subscription": SUB_ID}},
            "hosted_invoice_url": "https://invoice.stripe.com/x", "invoice_pdf": "https://pdf"}

async def lic():
    return await server.db.licenses.find_one({"stripe_subscription_id": SUB_ID}, sort=[("created_at", -1)])

async def main():
    ok = 0; total = 0
    def check(name, cond):
        nonlocal ok, total; total += 1; ok += bool(cond); print(("PASS " if cond else "FAIL ") + name)
    db = server.db
    try:
        await fire("checkout.session.completed", {"mode": "subscription", "subscription": SUB_ID, "customer_email": EMAIL,
                                                  "metadata": make_sub()["metadata"]})
        l1 = await lic()
        exp_expected = STATE["pe"] + 7 * 86400
        check("alta crea licencia activa", l1 and l1["status"] == "active")
        check("caducidad = fin periodo + 7 días", l1 and l1["expires_at"] and abs(int(server._dt_parse(l1["expires_at"])) - exp_expected) < 5 if hasattr(server, "_dt_parse") else
              abs(int(__import__("datetime").datetime.fromisoformat(l1["expires_at"]).timestamp()) - exp_expected) < 5)
        check("JWT lleva exp", jwt.decode(l1["license_key"], options={"verify_signature": False}).get("exp") == exp_expected)
        check("email de alta enviado 1 vez", SENT.count("activated") == 1)
        old_key = l1["license_key"]; first_id = l1["id"]

        # Renovación: Stripe cobra el mes siguiente
        STATE["pe"] += 30 * 86400
        await fire("invoice.paid", inv("in_TEST_" + uuid.uuid4().hex[:6]))
        l2 = await lic()
        check("renovación alarga caducidad", int(jwt.decode(l2["license_key"], options={"verify_signature": False})["exp"]) == STATE["pe"] + 7 * 86400)
        check("renovación mantiene misma licencia (jti)", l2["id"] == first_id)
        check("renovación NO reenvía email de alta", SENT.count("activated") == 1)
        pay = await db.payments.find_one({"stripe_subscription_id": SUB_ID, "status": "paid"})
        check("factura cobrada registrada con suscripción", bool(pay) and pay.get("kind") == "subscription")
        check("salud de pago verde", l2.get("payment_health") == "green")

        # Clave antigua caducada pero suscripción renovada → verify OK
        secret = os.environ.get("LICENSE_SECRET", "")
        issuer = os.environ.get("LICENSE_ISSUER", "caja-del-dia-license-server")
        expired_key = jwt.encode({"iss": issuer, "sub": INSTALL, "jti": first_id, "plan": "STD", "iat": int(time.time()) - 99999,
                                  "exp": int(time.time()) - 3600}, secret, algorithm="HS256")
        from httpx import AsyncClient, ASGITransport
        async with AsyncClient(transport=ASGITransport(app=server.app), base_url="http://t") as c:
            r = await c.post("/api/licenses/verify", json={"key": expired_key, "install_id": INSTALL})
            check("clave del mes anterior sigue valiendo tras renovar", r.json().get("ok") is True)
            r2 = await c.get("/api/licenses/current", params={"install_id": INSTALL})
            check("/current devuelve la clave renovada", r2.json().get("license_key") == l2["license_key"] != old_key)

        # Cobro fallido (formato nuevo)
        await fire("invoice.payment_failed", inv("in_FAIL_" + uuid.uuid4().hex[:6]))
        l3 = await lic()
        check("cobro fallido → salud roja", l3.get("payment_health") == "red")
        check("cobro fallido → cliente avisado", "mail" in SENT)
        check("cobro fallido NO bloquea", l3["status"] == "active")

        # Caduca (se pasó el margen) y luego se recupera el cobro → misma licencia reactivada
        await db.licenses.update_one({"id": first_id}, {"$set": {"status": "expired"}})
        STATE["pe"] += 30 * 86400
        await fire("invoice.paid", inv("in_REC_" + uuid.uuid4().hex[:6]))
        l4 = await lic()
        check("cobro recuperado reactiva la misma licencia", l4["id"] == first_id and l4["status"] == "active")
        check("recuperación NO reenvía email de alta", SENT.count("activated") == 1)

        # Cancelación
        STATE["status"] = "canceled"
        await fire("customer.subscription.deleted", make_sub())
        l5 = await db.licenses.find_one({"id": first_id})
        check("cancelación revoca la licencia", l5["status"] == "revoked")
    finally:
        await db.licenses.delete_many({"stripe_subscription_id": SUB_ID})
        await db.licenses.delete_many({"install_id": INSTALL})
        await db.subscriptions.delete_many({"stripe_subscription_id": SUB_ID})
        await db.payments.delete_many({"stripe_subscription_id": SUB_ID})
        await db.admin_notifications.delete_many({"email": EMAIL})
    print(f"{ok}/{total}")

asyncio.run(main())
