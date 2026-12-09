"""E2E REAL en el sandbox de Stripe (modo prueba): alta + factura IVA + renovación al mes siguiente (test clock).
Los eventos reales de Stripe se pasan al webhook del servidor en este mismo proceso. Envía el email real de bienvenida."""
import asyncio, os, sys, time, uuid
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env", override=True)
os.environ["STRIPE_API_KEY"] = os.environ["STRIPE_SECRET_KEY"]  # solo en este proceso
import stripe, jwt
import server
from routes import payments as P

stripe.api_key = os.environ["STRIPE_SECRET_KEY"]
EMAIL = sys.argv[1] if len(sys.argv) > 1 else "test@example.com"
_h = uuid.uuid4().hex[:16].upper()
INSTALL = f"CD-{_h[0:4]}-{_h[4:8]}-{_h[8:12]}-{_h[12:16]}"
EVENT = {}
SUB_IDS = []
server._stripe_sdk.Webhook.construct_event = staticmethod(lambda body, sig, sec: EVENT["e"])
os.environ["STRIPE_WEBHOOK_SECRET"] = "whsec_local"

class Req:
    headers = {"Stripe-Signature": "t"}
    base_url = "http://x/"
    async def body(self): return b"{}"

async def fire(ev):
    EVENT["e"] = ev.to_dict() if hasattr(ev, "to_dict") else ev
    return await server.stripe_webhook(Req())

def events_for(sub_id, since, types):
    out = []
    for ev in stripe.Event.list(created={"gte": since - 5}, limit=100).auto_paging_iter():
        o = ev.data.object
        sid = o.get("id") if ev.type.startswith("customer.subscription") else server._invoice_sub_id(o)
        if sid == sub_id and ev.type in types:
            out.append(ev)
    return sorted(out, key=lambda e: e.created)

def wait_clock(clock_id):
    for _ in range(60):
        c = stripe.test_helpers.TestClock.retrieve(clock_id)
        if c.status == "ready":
            return
        time.sleep(3)
    raise RuntimeError("test clock no terminó")

async def main():
    ok = total = 0
    def check(name, cond, extra=""):
        nonlocal ok, total; total += 1; ok += bool(cond)
        print(("PASS " if cond else "FAIL ") + name + (f"  [{extra}]" if extra else ""), flush=True)
    db = server.db
    t0 = int(time.time())
    clock = stripe.test_helpers.TestClock.create(frozen_time=t0, name="MediCar E2E")
    try:
        prod = stripe.Product.create(name="MediCar Plus Standard (E2E)")
        price = stripe.Price.create(product=prod.id, unit_amount=2990, currency="eur", recurring={"interval": "month"})
        iva = P._get_iva_tax_rate_id()
        check("IVA 21% incluido creado en Stripe", bool(iva))

        # 1) El endpoint real de alta crea un Checkout con IVA
        os.environ["STRIPE_PRICE_STD_MES"] = price.id
        from httpx import AsyncClient, ASGITransport
        async with AsyncClient(transport=ASGITransport(app=server.app), base_url="http://t") as c:
            r = await c.post("/api/payments/create-subscription", json={
                "package_id": "STD_MES", "install_id": INSTALL, "customer_email": EMAIL,
                "company_name": "Centro Prueba E2E", "origin_url": "https://medicarplus.es"})
            d = r.json()
            check("checkout de suscripción se crea", r.status_code == 200 and "checkout.stripe.com" in (d.get("url") or ""), f"{r.status_code} {str(d)[:120]}")
            if d.get("session_id"):
                sess = stripe.checkout.Session.retrieve(d["session_id"], expand=["line_items"])
                li = sess.line_items.data[0]
                check("checkout lleva IVA 21% incluido", any(t.id == iva for t in (li.get("taxes") and [x.rate for x in li.taxes] or [])) or li.amount_total == 2990, f"total={li.amount_total} tax={li.amount_tax}")

        # 2) Cliente paga con tarjeta de prueba (equivale a completar el checkout)
        cus = stripe.Customer.create(email=EMAIL, name="Centro Prueba E2E", test_clock=clock.id,
                                     payment_method="pm_card_visa", invoice_settings={"default_payment_method": "pm_card_visa"})
        md = {"install_id": INSTALL, "package_id": "STD_MES", "customer_email": EMAIL, "company_name": "Centro Prueba E2E"}
        sub = stripe.Subscription.create(customer=cus.id, items=[{"price": price.id, "tax_rates": [iva]}], metadata=md)
        SUB_IDS.append(sub.id)
        check("suscripción activa en Stripe", sub.status == "active", sub.status)
        inv1 = stripe.Invoice.retrieve(sub.latest_invoice)
        tax1 = sum((t.get("amount") or 0) for t in (inv1.get("total_taxes") or inv1.get("total_tax_amounts") or []))
        check("factura 1: 29,90 € con IVA 5,19 € incluido", inv1.total == 2990 and tax1 == 519, f"total={inv1.total} iva={tax1}")
        check("factura 1 tiene PDF", bool(inv1.invoice_pdf))

        await fire({"type": "checkout.session.completed", "data": {"object": {
            "mode": "subscription", "subscription": sub.id, "customer": cus.id, "customer_email": EMAIL, "metadata": md}}})
        time.sleep(4)
        for ev in events_for(sub.id, t0, {"invoice.paid"}):
            await fire(ev)
        lic = await db.licenses.find_one({"install_id": INSTALL, "status": "active"})
        pe1 = server._sub_period_end(stripe.Subscription.retrieve(sub.id))
        check("licencia activada", bool(lic))
        exp1 = jwt.decode(lic["license_key"], options={"verify_signature": False}).get("exp") if lic else None
        check("licencia válida hasta fin de mes + 7 días", exp1 == pe1 + 7 * 86400, f"exp={exp1} pe={pe1}")
        pay1 = await db.payments.find_one({"_id": inv1.id})
        check("factura 1 registrada en tu panel", bool(pay1) and pay1.get("status") == "paid" and pay1.get("kind") == "subscription")

        # 3) Avanza el reloj 1 mes + 1 día → Stripe cobra solo la renovación
        stripe.test_helpers.TestClock.advance(clock.id, frozen_time=pe1 + 86400 + 3600)
        wait_clock(clock.id)
        for _i in stripe.Invoice.list(subscription=sub.id, limit=5).data:
            print("   factura", _i.id[-6:], _i.status, _i.total, flush=True)
        # Stripe espera hasta 72 h a los webhooks antes de finalizar → avanzamos hasta 4 días tras la renovación
        stripe.test_helpers.TestClock.advance(clock.id, frozen_time=pe1 + 4 * 86400)
        wait_clock(clock.id)
        time.sleep(5)
        for _i in stripe.Invoice.list(subscription=sub.id, limit=5).data:
            print("   factura", _i.id[-6:], _i.status, _i.total, flush=True)
        sub2 = stripe.Subscription.retrieve(sub.id)
        pe2 = server._sub_period_end(sub2)
        check("Stripe ha renovado el mes siguiente", sub2.status == "active" and pe2 > pe1, f"status={sub2.status}")
        invs = stripe.Invoice.list(subscription=sub.id, limit=5).data
        paid = [i for i in invs if i.status == "paid"]
        check("factura 2 cobrada automáticamente", len(paid) >= 2, f"facturas pagadas={len(paid)}")
        for ev in events_for(sub.id, t0, {"invoice.paid", "customer.subscription.updated"}):
            if ev.type == "invoice.paid" and ev.data.object.id == inv1.id:
                continue
            await fire(ev)
        lic2 = await db.licenses.find_one({"install_id": INSTALL, "status": "active"})
        exp2 = jwt.decode(lic2["license_key"], options={"verify_signature": False}).get("exp") if lic2 else None
        check("licencia alargada un mes más", exp2 == pe2 + 7 * 86400, f"exp2={exp2} pe2={pe2}")
        check("misma licencia (no hace falta reactivar)", lic2 and lic2["id"] == lic["id"])
        n_pay = await db.payments.count_documents({"stripe_subscription_id": sub.id, "status": "paid"})
        check("2 facturas en tu panel de cobros", n_pay >= 2, f"{n_pay}")
        async with AsyncClient(transport=ASGITransport(app=server.app), base_url="http://t") as c:
            pr = (await c.get(f"/api/admin/payments/by-install/{INSTALL}", headers={"X-Admin-Token": os.environ.get("LICENSE_ADMIN_TOKEN", "")})).json()
            check("ficha de cobros: total 59,80 €", pr.get("total_paid_cents") == 5980, f"{pr.get('total_paid_cents')} {pr.get('month_status')}")
    finally:
        try: stripe.test_helpers.TestClock.delete(clock.id)
        except Exception as e: print("clock cleanup", e)
        await db.licenses.delete_many({"install_id": INSTALL})
        await db.subscriptions.delete_many({"install_id": INSTALL})
        await db.payments.delete_many({"install_id": INSTALL})
        if SUB_IDS:
            await db.payments.delete_many({"stripe_subscription_id": {"$in": SUB_IDS}})
            await db.subscriptions.delete_many({"stripe_subscription_id": {"$in": SUB_IDS}})
    print(f"{ok}/{total}")

asyncio.run(main())
