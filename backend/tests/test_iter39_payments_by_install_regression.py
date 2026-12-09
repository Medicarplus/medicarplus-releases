# Iter39 regression: admin payments by-install month_status, license verify, subscription enabled, mailer render
import os
import secrets
import uuid
from datetime import datetime, timezone, timedelta

import pytest
import requests
from pymongo import MongoClient
from dotenv import dotenv_values

ENV = dotenv_values("/app/backend/.env")
FENV = dotenv_values("/app/frontend/.env")
BASE_URL = FENV["REACT_APP_BACKEND_URL"].rstrip("/")
TOKEN = ENV.get("LICENSE_ADMIN_TOKEN")
db = MongoClient(ENV["MONGO_URL"])[ENV["DB_NAME"]]

CREATED = []  # (collection, filter)


def _iid():
    h = secrets.token_hex(8).upper()
    return "CD-" + "-".join(h[i:i + 4] for i in range(0, 16, 4))


def _now(delta_days=0):
    return (datetime.now(timezone.utc) + timedelta(days=delta_days)).isoformat()


def _seed(install_id, sub_status="active", pkg="STD_MONTH", payments=(), with_sub=True):
    jti = "TEST_" + uuid.uuid4().hex
    db.licenses.insert_one({"id": jti, "install_id": install_id, "client_email": "TEST_x@example.com",
                            "stripe_subscription_id": "sub_TEST_" + install_id, "created_at": _now(),
                            "failed_invoices_count": 0})
    CREATED.append(("licenses", {"id": jti}))
    if with_sub:
        db.subscriptions.insert_one({"install_id": install_id, "stripe_subscription_id": "sub_TEST_" + install_id,
                                     "status": sub_status, "package_id": pkg, "updated_at": _now()})
        CREATED.append(("subscriptions", {"install_id": install_id}))
    for i, (status, created_days, paid_days) in enumerate(payments):
        pid = f"in_TEST_{install_id}_{i}"
        db.payments.insert_one({"_id": pid, "install_id": install_id, "license_jti": jti, "status": status,
                                "amount_cents": 2990, "created_at": _now(created_days),
                                "paid_at": _now(paid_days) if paid_days is not None else None})
        CREATED.append(("payments", {"_id": pid}))
    return jti


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    yield
    for coll, flt in CREATED:
        db[coll].delete_many(flt)


def _get(iid, token=True):
    h = {"X-Admin-Token": TOKEN} if token else {}
    return requests.get(f"{BASE_URL}/api/admin/payments/by-install/{iid}", headers=h, timeout=20)


class TestByInstall:
    def test_requires_token(self):
        assert _get(_iid(), token=False).status_code == 401
        r = requests.get(f"{BASE_URL}/api/admin/payments/by-install/{_iid()}",
                         headers={"X-Admin-Token": "wrong"}, timeout=20)
        assert r.status_code == 401

    def test_no_subscription(self):
        r = _get(_iid())
        assert r.status_code == 200
        assert r.json()["month_status"] == "no_subscription"

    def test_paid(self):
        iid = _iid()
        _seed(iid, payments=[("paid", 0, 0)])
        d = _get(iid).json()
        assert d["month_status"] == "paid", d
        assert d["total_paid_cents"] == 2990
        assert d["paid_this_month"]["invoice_id"].startswith("in_TEST_")

    def test_pending(self):
        iid = _iid()
        _seed(iid, payments=[("paid", -40, -40)])
        assert _get(iid).json()["month_status"] == "pending"

    def test_failed(self):
        iid = _iid()
        _seed(iid, payments=[("paid", -40, -40), ("open", 0, None)])
        d = _get(iid).json()
        assert d["month_status"] == "failed", d
        assert d["failed_invoice"] is not None

    def test_failed_then_recovered(self):
        iid = _iid()
        # open invoice created earlier, then a newer paid one -> paid
        _seed(iid, payments=[("open", -1, None), ("paid", 0, 0)])
        assert _get(iid).json()["month_status"] == "paid"

    def test_paid_yearly(self):
        iid = _iid()
        _seed(iid, pkg="STD_ANY", payments=[("paid", -100, -100)])
        assert _get(iid).json()["month_status"] == "paid_yearly"

    def test_canceled(self):
        iid = _iid()
        _seed(iid, sub_status="canceled", payments=[("paid", 0, 0)])
        assert _get(iid).json()["month_status"] == "canceled"


class TestPublic:
    def test_verify_invalid_key(self):
        r = requests.post(f"{BASE_URL}/api/licenses/verify",
                          json={"key": "invalid.key.value", "install_id": _iid()}, timeout=20)
        assert r.status_code == 200, r.text
        assert r.json().get("ok") is False

    def test_subscription_enabled(self):
        r = requests.get(f"{BASE_URL}/api/payments/subscription/enabled", timeout=20)
        assert r.status_code == 200
        assert isinstance(r.json(), dict)


class TestMailer:
    @pytest.mark.parametrize("reason", ["activated", "renewed", "upgraded"])
    def test_render(self, reason):
        import sys
        sys.path.insert(0, "/app/backend")
        from services.mailer import _render_html
        html = _render_html(client_name="X", install_id="CD-AB12-CD34-EF56-GH78", license_key="k", plan="STD",
                            expires_at=None, referral_code="MC-AB12-CD34", reason=reason, renews="mensual")
        assert isinstance(html, str) and len(html) > 500
        if reason == "activated":
            assert "Bienvenido a MediCar Plus" in html
            assert "Automática · mensual" in html
            assert "/api/download/latest-installer" in html
            assert "icon-192.png" in html
