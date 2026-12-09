"""E2E REAL sandbox Stripe · cancelación: (a) cancela al final del periodo → sigue activo; (b) fin de suscripción → licencia cortada + email."""
import asyncio, os, sys, time, uuid
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env", override=True)
os.environ["STRIPE_API_KEY"] = os.environ["STRIPE_SECRET_KEY"]
import stripe
import server
from routes import payments as P
from services import mailer

stripe.api_key = os.environ["STRIPE_SECRET_KEY"]
EMAIL = sys.argv[1] if len(sys.argv) > 1 else "test@example.com"
_h = uuid.uuid4().hex[:16].upper()
INSTALL = f"CD-{_h[0:4]}-{_h[4:8]}-{_h[8:12]}-{_h[12:16]}"
EVENT, SUB_IDS, MAILS = {}, [], []
server._stripe_sdk.Webhook.construct_event = staticmethod(lambda body, sig, sec: EVENT["e"])
os.environ["STRIPE_WEBHOOK_SECRET"] = "whsec_local"
_orig_cancel_mail = mailer.send_subscription_canceled_email
async def _spy(*a, **k):
    r = await _orig_cancel_mail(*a, **k); MAILS.append(r); return r
mailer.send_subscription_canceled_email = _spy

class Req:
    headers = {"Stripe-Signature": "t"}
    base_url = "http://x/"
    async def body(self): return b"{}"

async def fire(ev):
    EVENT["e"] = ev.to_dict() if hasattr(ev, "to_dict") else ev
    return await server.stripe_webhook(Req())

def last_event(sub_id, etype, since):
    for _ in range(10):
        evs = [e for e in stripe.Event.list(type=etype, created={"gte": since - 5}, limit=20).data if e.data.object.get("id") == sub_id]
        if evs:
            return evs[0]
        time.sleep(2)
    return None

async def main():
    ok = total = 0
    def check(n, c, x=""):
        nonlocal ok, total; total += 1; ok += bool(c); print(("PASS " if c else "FAIL ") + n + (f"  [{x}]" if x else ""), flush=True)
    db = server.db; t0 = int(time.time())
    try:
        prod = stripe.Product.create(name="MediCar Plus Standard (E2E cancel)")
        price = stripe.Price.create(product=prod.id, unit_amount=2990, currency="eur", recurring={"interval": "month"})
        cus = stripe.Customer.create(email=EMAIL, name="Centro Prueba Cancelación", payment_method="pm_card_visa",
                                     invoice_settings={"default_payment_method": "pm_card_visa"})
        md = {"install_id": INSTALL, "package_id": "STD_MES", "customer_email": EMAIL, "company_name": "Centro Prueba Cancelación"}
        sub = stripe.Subscription.create(customer=cus.id, items=[{"price": price.id, "tax_rates": [P._get_iva_tax_rate_id()]}], metadata=md)
        SUB_IDS.append(sub.id)
        await fire({"type": "checkout.session.completed", "data": {"object": {"mode": "subscription", "subscription": sub.id,
                    "customer": cus.id, "customer_email": EMAIL, "metadata": md}}})
        lic = await db.licenses.find_one({"install_id": INSTALL, "status": "active"})
        check("alta: licencia activa", bool(lic))

        # (a) el cliente pulsa «Cancelar» en Gestionar suscripción → cancela al final del mes
        stripe.Subscription.modify(sub.id, cancel_at_period_end=True)
        ev = last_event(sub.id, "customer.subscription.updated", t0)
        check("Stripe avisa de la cancelación programada", bool(ev))
        if ev: await fire(ev)
        lic_a = await db.licenses.find_one({"id": lic["id"]})
        check("sigue pudiendo trabajar hasta fin del mes pagado", lic_a["status"] == "active")
        subdoc = await db.subscriptions.find_one({"stripe_subscription_id": sub.id})
        check("panel: marcada «se cancelará al final del periodo»", bool(subdoc and subdoc.get("cancel_at_period_end")))

        # (b) llega el fin del periodo → Stripe termina la suscripción
        stripe.Subscription.cancel(sub.id)
        ev2 = last_event(sub.id, "customer.subscription.deleted", t0)
        check("Stripe avisa del fin de la suscripción", bool(ev2))
        if ev2: await fire(ev2)
        lic_b = await db.licenses.find_one({"id": lic["id"]})
        check("licencia cortada (revocada)", lic_b["status"] == "revoked", lic_b["status"])
        from httpx import AsyncClient, ASGITransport
        async with AsyncClient(transport=ASGITransport(app=server.app), base_url="http://t") as c:
            v = (await c.post("/api/licenses/verify", json={"key": lic["license_key"], "install_id": INSTALL})).json()
            check("el programa ya no acepta la clave", v.get("ok") is False, v.get("reason"))
            cur = await c.get("/api/licenses/current", params={"install_id": INSTALL})
            check("no hay licencia activa para el cliente", cur.status_code == 404 or not (cur.json() or {}).get("license_key"), cur.status_code)
        check("email de despedida enviado al cliente", bool(MAILS) and MAILS[0][0] is True, str(MAILS[:1]))
    finally:
        await db.licenses.delete_many({"install_id": INSTALL})
        await db.subscriptions.delete_many({"install_id": INSTALL})
        if SUB_IDS:
            await db.payments.delete_many({"stripe_subscription_id": {"$in": SUB_IDS}})
            await db.subscriptions.delete_many({"stripe_subscription_id": {"$in": SUB_IDS}})
    print(f"{ok}/{total}")

asyncio.run(main())
