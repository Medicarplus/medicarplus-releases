"""Resend transactional email helper with graceful fallback.

If `RESEND_API_KEY` is missing/empty, `send_license_email` becomes a no-op that
returns `(False, "resend_not_configured")`. This lets us ship the approval flow
before the user finishes setting up their Resend account.
"""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)


def _api_key() -> str:
    return (os.environ.get("RESEND_API_KEY") or "").strip()


def _sender() -> str:
    return (os.environ.get("SENDER_EMAIL") or "onboarding@resend.dev").strip()


def _reply_to() -> str:
    """Adreça on van les respostes dels mails automàtics (suport)."""
    return (os.environ.get("REPLY_TO_EMAIL") or "suport@medicarplus.es").strip()


def is_configured() -> bool:
    return bool(_api_key())


GUIDE_ATTACHMENTS = [
    {
        "pdf_name": "guia-instalacion-medicar-plus.pdf",
        "html_path": "/app/frontend/public/guia-client-installacio.html",
        "doc_kind": "guia",
        "doc_title": "Guía de Instalación",
        "doc_subtitle": "Cómo activar tu licencia MediCar Plus en 5 minutos · Windows",
    },
    # NOTA: El Manual de Usuario ja NO s'adjunta com a PDF perquè conté
    # pestanyes interactives (Empezar / Tráfico / Revisiones / Contabilidad …)
    # que no funcionen en format PDF. En lloc d'això, el correu enllaça a la
    # versió web online (https://…/manual-usuari.html) on tot funciona.
]


async def _load_attachments(
    *,
    client_name: str,
    install_id: str,
    license_key: str,
    plan: str,
    expires_at: Optional[datetime],
) -> list[tuple[str, bytes]]:
    """Genera PDFs personalitzats (portada + cos) per client i els retorna com a adjunts.

    Si la conversió falla, fa fallback al HTML original perquè el correu
    encara arribi amb documentació.
    """
    from services.pdf_builder import build_client_pdf
    from services.doc_counter import next_doc_number

    # Un únic Nº Documento per aquesta emissió (compartit entre guia i manual)
    try:
        doc_number = await next_doc_number()
    except Exception:  # noqa: BLE001
        doc_number = ""

    out: list[tuple[str, bytes]] = []
    for spec in GUIDE_ATTACHMENTS:
        pdf_bytes = await build_client_pdf(
            doc_kind=spec["doc_kind"],
            body_html_path=spec["html_path"],
            doc_title=spec["doc_title"],
            doc_subtitle=spec["doc_subtitle"],
            client_name=client_name,
            install_id=install_id,
            plan=plan,
            expires_at=expires_at,
            license_key=license_key,
            doc_number=doc_number,
        )
        if pdf_bytes:
            out.append((spec["pdf_name"], pdf_bytes))
            continue
        # Fallback: adjunta l'HTML si el PDF no es pot generar
        try:
            with open(spec["html_path"], "rb") as fh:
                fallback_name = os.path.basename(spec["html_path"])
                out.append((fallback_name, fh.read()))
        except Exception as ex:  # noqa: BLE001
            logger.warning("attachment missing: %s (%s)", spec["html_path"], ex)
    return out


def _reason_header(reason: str, plan: str) -> tuple[str, str, str, str]:
    """Devuelve (emoji, título grande, subtítulo explicativo, color hex) según motivo del email.

    Objetivo: que el cliente entienda AL INSTANTE por qué recibe este email,
    sin tener que leer tecnicismos ni interpretar la clave.
    """
    plan_up = (plan or "").upper()
    plan_nice = {"TRIAL": "Prueba gratuita", "STD": "Standard", "STANDARD": "Standard",
                 "PRM": "Premium", "PREMIUM": "Premium"}.get(plan_up, plan_up or "MediCar Plus")
    r = (reason or "activated").lower()
    if r == "renewed":
        return (
            "🔄",
            "Tu suscripción se ha renovado",
            f"Todo en orden. Hemos cobrado automáticamente la cuota de tu plan <b>{plan_nice}</b> y hemos extendido tu licencia por otro periodo. No necesitas hacer nada.",
            "#22c55e",
        )
    if r == "upgraded":
        return (
            "⬆️",
            "¡Plan actualizado con éxito!",
            f"Has cambiado a <b>{plan_nice}</b>. Ya tienes disponibles todas las funciones del nuevo plan. Al abrir MediCar Plus lo detectará automáticamente.",
            "#a855f7",
        )
    if r == "downgraded":
        return (
            "⬇️",
            "Has cambiado a un plan más básico",
            f"Tu suscripción ahora es <b>{plan_nice}</b>. La aplicación seguirá funcionando con las funciones incluidas en tu nuevo plan.",
            "#0ea5e9",
        )
    if r == "reactivated":
        return (
            "✅",
            "Bienvenido de vuelta a MediCar Plus",
            f"Tu suscripción <b>{plan_nice}</b> vuelve a estar activa. Puedes seguir usando la aplicación con normalidad.",
            "#22c55e",
        )
    # Por defecto: activación inicial (primer email)
    return (
        "🎉",
        "Bienvenido a MediCar Plus",
        f"Gracias por confiar en nosotros. Tu plan <b>{plan_nice}</b> ya está activo. En menos de 5 minutos tendrás el programa instalado y funcionando en tu centro.",
        "#f5b301",
    )


def _render_html(
    *,
    client_name: str,
    install_id: str,
    license_key: str,
    plan: str,
    expires_at: Optional[datetime],
    referral_code: Optional[str] = None,
    reason: str = "activated",
    renews: Optional[str] = None,
) -> str:
    from html import escape as _esc
    public_base = (os.environ.get("PUBLIC_APP_URL") or "https://medicarplus.es").rstrip("/")
    manual_url = f"{public_base}/manual-usuari.html"
    guia_url = f"{public_base}/guia-client-installacio.html"
    logo_url = f"{public_base}/icon-192.png"
    download_url = f"{public_base}/api/download/latest-installer"
    _emoji, big_title, subtitle, _color = _reason_header(reason, plan)
    r = (reason or "activated").lower()
    plan_up = (plan or "").upper()
    plan_nice = {"TRIAL": "Prueba gratuita", "STD": "Standard", "STANDARD": "Standard",
                 "PRM": "Premium", "PREMIUM": "Premium"}.get(plan_up, plan_up or "—")
    name = _esc(client_name or "")
    if renews:
        validity_lbl, validity_val = "Renovación", f"Automática · {renews}"
    else:
        validity_lbl = "Válida hasta"
        validity_val = expires_at.strftime("%d/%m/%Y") if expires_at else "Sin caducidad"

    NAVY, GOLD, INK, MUTED, LINE = "#0f172a", "#f5b301", "#0f172a", "#64748b", "#e2e8f0"
    FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"

    if r == "activated":
        cta_txt, cta_url = "Descargar MediCar Plus para Windows", download_url
    elif r in ("renewed", "reactivated"):
        cta_txt, cta_url = "Descargar la última versión", download_url
    else:
        cta_txt, cta_url = "Descargar MediCar Plus", download_url
    cta = f'''<table role="presentation" cellpadding="0" cellspacing="0" align="center" style="margin:0 auto"><tr>
      <td style="background:{GOLD};border-radius:10px">
        <a href="{cta_url}" style="display:inline-block;padding:16px 34px;font-family:{FONT};font-size:16px;font-weight:700;color:{NAVY};text-decoration:none;border-radius:10px">⬇&nbsp; {cta_txt}</a>
      </td></tr></table>
      <div style="text-align:center;font-family:{FONT};font-size:12px;color:{MUTED};margin-top:10px">Windows 10 / 11 · Instalación en menos de 5 minutos</div>'''

    def _step(n: int, title: str, text: str) -> str:
        return f'''<tr>
          <td valign="top" width="44" style="padding:0 0 18px 0">
            <div style="width:32px;height:32px;line-height:32px;border-radius:16px;background:{NAVY};color:{GOLD};font-family:{FONT};font-weight:800;font-size:15px;text-align:center">{n}</div>
          </td>
          <td valign="top" style="padding:4px 0 18px 0;font-family:{FONT}">
            <div style="font-size:15px;font-weight:700;color:{INK}">{title}</div>
            <div style="font-size:14px;line-height:1.55;color:#475569;margin-top:3px">{text}</div>
          </td></tr>'''

    steps_block = ""
    if r == "activated":
        steps_block = f'''
        <tr><td style="padding:8px 40px 0 40px">
          <div style="font-family:{FONT};font-size:12px;font-weight:700;letter-spacing:1.2px;text-transform:uppercase;color:{MUTED};margin-bottom:16px">Cómo empezar</div>
          <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
            {_step(1, "Descarga e instala", "Pulsa el botón de arriba y abre el archivo <b>MediCar Plus Setup</b>. Si Windows muestra un aviso, elige <i>Más información → Ejecutar de todas formas</i>.")}
            {_step(2, "Activa tu licencia", "Al abrir el programa por primera vez te pedirá la clave. <b>Cópiala</b> del recuadro de abajo y <b>pégala</b>. Se activa al instante.")}
            {_step(3, "Empieza a trabajar", "Configura los datos de tu centro y tus precios en <b>Configuración</b>. A partir de ahí, la caja, el tráfico y las estadísticas se llevan solos.")}
          </table>
        </td></tr>'''

    key_block = f'''
        <tr><td style="padding:8px 40px 0 40px">
          <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f8fafc;border:1px solid {LINE};border-radius:12px">
            <tr><td style="padding:18px 20px;font-family:{FONT}">
              <div style="font-size:12px;font-weight:700;letter-spacing:1.2px;text-transform:uppercase;color:{MUTED}">🔑 Tu clave de licencia</div>
              <div style="margin-top:10px;background:#ffffff;border:1px dashed #cbd5e1;border-radius:8px;padding:12px;font-family:'Courier New',Consolas,monospace;font-size:11px;line-height:1.5;color:{INK};word-break:break-all">{_esc(license_key or "")}</div>
              <div style="font-size:12px;color:{MUTED};margin-top:8px">Haz doble clic sobre la clave para seleccionarla y pulsa <b>Ctrl + C</b> para copiarla.</div>
              <div style="font-size:11px;color:#94a3b8;margin-top:10px">ID de instalación: <span style="font-family:'Courier New',Consolas,monospace;color:{MUTED}">{_esc(install_id or "")}</span></div>
            </td></tr>
          </table>
        </td></tr>'''

    referral_block = ""
    if plan_up in ("STD", "STANDARD", "PRM", "PREMIUM") and referral_code and r == "activated":
        share_url = f"{public_base}/?ref={referral_code}"
        referral_block = f'''
        <tr><td style="padding:24px 40px 0 40px">
          <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#fffbeb;border:1px solid #fde68a;border-radius:12px">
            <tr><td style="padding:18px 20px;font-family:{FONT}">
              <div style="font-size:15px;font-weight:700;color:{INK}">🎁 Recomienda MediCar Plus y gana meses gratis</div>
              <div style="font-size:13px;line-height:1.55;color:#475569;margin-top:4px">Por cada centro que se suscriba con tu código ganas <b>2 meses gratis</b>, y ellos 1 mes.</div>
              <div style="margin-top:12px;font-family:'Courier New',Consolas,monospace;font-size:18px;font-weight:800;letter-spacing:2px;color:#b45309">{_esc(referral_code)}</div>
              <a href="{share_url}" style="font-size:12px;color:#b45309">{share_url}</a>
            </td></tr>
          </table>
        </td></tr>'''

    return f'''<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>MediCar Plus</title></head>
<body style="margin:0;padding:0;background:#eef2f7">
<div style="display:none;max-height:0;overflow:hidden;opacity:0">{big_title} · Descarga el programa y activa tu licencia en 5 minutos.</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#eef2f7;padding:32px 12px">
  <tr><td align="center">
    <table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;background:#ffffff;border-radius:16px;overflow:hidden;box-shadow:0 4px 24px rgba(15,23,42,.08)">
      <!-- Cabecera -->
      <tr><td style="background:{NAVY};padding:26px 40px">
        <table role="presentation" cellpadding="0" cellspacing="0"><tr>
          <td valign="middle"><img src="{logo_url}" width="48" height="48" alt="MediCar Plus" style="display:block;border:0;border-radius:12px"></td>
          <td valign="middle" style="padding-left:14px;font-family:{FONT}">
            <div style="font-size:20px;font-weight:800;color:#ffffff;letter-spacing:.2px">MediCar <span style="color:{GOLD}">Plus</span></div>
            <div style="font-size:12px;color:#94a3b8;margin-top:2px">Gestión para centros de reconocimiento de conductores</div>
          </td></tr></table>
      </td></tr>
      <tr><td style="height:4px;background:{GOLD};line-height:4px;font-size:0">&nbsp;</td></tr>
      <!-- Saludo -->
      <tr><td style="padding:36px 40px 8px 40px;font-family:{FONT}">
        <h1 style="margin:0;font-size:26px;line-height:1.25;color:{INK};font-weight:800">{big_title}</h1>
        <p style="margin:16px 0 0 0;font-size:15px;line-height:1.65;color:#334155">Hola <b>{name}</b>,</p>
        <p style="margin:8px 0 0 0;font-size:15px;line-height:1.65;color:#334155">{subtitle}</p>
      </td></tr>
      <!-- Resumen del plan -->
      <tr><td style="padding:22px 40px 0 40px">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border:1px solid {LINE};border-radius:12px">
          <tr>
            <td width="50%" style="padding:16px 20px;font-family:{FONT};border-right:1px solid {LINE}">
              <div style="font-size:11px;font-weight:700;letter-spacing:1px;text-transform:uppercase;color:{MUTED}">Plan</div>
              <div style="font-size:17px;font-weight:800;color:{INK};margin-top:4px">{plan_nice}</div>
            </td>
            <td width="50%" style="padding:16px 20px;font-family:{FONT}">
              <div style="font-size:11px;font-weight:700;letter-spacing:1px;text-transform:uppercase;color:{MUTED}">{validity_lbl}</div>
              <div style="font-size:17px;font-weight:800;color:{INK};margin-top:4px">{validity_val}</div>
            </td>
          </tr>
        </table>
      </td></tr>
      <!-- Botón -->
      <tr><td style="padding:30px 40px 26px 40px">{cta}</td></tr>
      <tr><td style="padding:0 40px"><div style="height:1px;background:{LINE};line-height:1px;font-size:0">&nbsp;</div></td></tr>
      <tr><td style="height:24px;line-height:24px;font-size:0">&nbsp;</td></tr>
      {steps_block}
      {key_block}
      {referral_block}
      <!-- Ayuda -->
      <tr><td style="padding:28px 40px 8px 40px;font-family:{FONT}">
        <div style="font-size:15px;font-weight:700;color:{INK}">¿Necesitas ayuda?</div>
        <div style="font-size:14px;line-height:1.7;color:#475569;margin-top:6px">
          📘 <a href="{guia_url}" style="color:#1d4ed8;text-decoration:none">Guía de instalación</a> (también la tienes adjunta en PDF)<br>
          📗 <a href="{manual_url}" style="color:#1d4ed8;text-decoration:none">Manual de usuario</a><br>
          ✉️ Responde a este email o escríbenos a <a href="mailto:suport@medicarplus.es" style="color:#1d4ed8;text-decoration:none">suport@medicarplus.es</a>
        </div>
      </td></tr>
      <tr><td style="padding:24px 40px 34px 40px;font-family:{FONT}">
        <div style="font-size:14px;color:#334155">Gracias por confiar en nosotros,<br><b>El equipo de MediCar Plus</b></div>
      </td></tr>
      <!-- Pie -->
      <tr><td style="background:#f8fafc;border-top:1px solid {LINE};padding:20px 40px;font-family:{FONT};text-align:center">
        <div style="font-size:11px;line-height:1.6;color:#94a3b8">
          MediCar Plus · Marc Brugulat Lopez · <a href="{public_base}" style="color:#94a3b8">medicarplus.es</a><br>
          Las facturas de tu suscripción te llegan por email cada vez que se realiza el cobro.<br>
          Este email contiene tu clave personal: no la compartas.
        </div>
      </td></tr>
    </table>
  </td></tr>
</table>
</body></html>'''.strip()


def _smtp_configured() -> bool:
    return bool(
        (os.environ.get("SMTP_HOST") or "").strip()
        and (os.environ.get("SMTP_USER") or "").strip()
        and (os.environ.get("SMTP_PASS") or "").strip()
    )


def _send_smtp(to_email: str, subject: str, html: str, attachments: list[tuple[str, bytes]] | None = None) -> tuple[bool, str]:
    """Envia email via SMTP (IONOS o qualsevol proveïdor SMTP) amb adjunts opcionals."""
    import smtplib
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart
    from email.mime.application import MIMEApplication

    host = os.environ.get("SMTP_HOST", "").strip()
    port = int(os.environ.get("SMTP_PORT", "587").strip() or "587")
    user = os.environ.get("SMTP_USER", "").strip()
    pw = os.environ.get("SMTP_PASS", "").strip()
    sender = os.environ.get("SMTP_FROM", user).strip()

    try:
        # Si hi ha adjunts, usem "mixed" com a wrapper i "alternative" a dins
        if attachments:
            msg = MIMEMultipart("mixed")
            body = MIMEMultipart("alternative")
            body.attach(MIMEText(html, "html", "utf-8"))
            msg.attach(body)
            for fname, data in attachments:
                subtype = "pdf" if fname.lower().endswith(".pdf") else "octet-stream"
                part = MIMEApplication(data, _subtype=subtype)
                part.add_header("Content-Disposition", "attachment", filename=fname)
                msg.attach(part)
        else:
            msg = MIMEMultipart("alternative")
            msg.attach(MIMEText(html, "html", "utf-8"))

        msg["From"] = f"MediCar Plus <{sender}>"
        msg["To"] = to_email
        msg["Subject"] = subject

        with smtplib.SMTP(host, port, timeout=15) as smtp:
            smtp.ehlo()
            smtp.starttls()
            smtp.login(user, pw)
            smtp.sendmail(sender, [to_email], msg.as_string())
        return True, "smtp_sent"
    except Exception as ex:  # noqa: BLE001
        logger.exception("SMTP send failed")
        return False, f"smtp_error: {ex}"


async def send_license_email(
    *,
    to_email: str,
    client_name: str,
    install_id: str,
    license_key: str,
    plan: str,
    expires_at: Optional[datetime],
    subject_prefix: Optional[str] = None,
    referral_code: Optional[str] = None,
    reason: str = "activated",
    renews: Optional[str] = None,
) -> tuple[bool, str]:
    """Envia l'email de llicència aprovada. Intenta Resend, fallback a SMTP.

    `reason` controla la CABECERA del email para que el cliente entienda al
    instante por qué lo recibe. Valores válidos:
      - "activated"    → 🎉 activación inicial
      - "renewed"      → 🔄 renovación automática mensual/anual
      - "upgraded"     → ⬆️ cambio a plan superior
      - "downgraded"   → ⬇️ cambio a plan inferior
      - "reactivated"  → ✅ reactivación tras cancelación/pago fallido

    Returns:
        (sent, info). sent=True si algun mètode ha reeixit.
    """
    # Asunto según motivo (evita duplicar el plan en el subject como "PREMIUM (PREMIUM)")
    plan_up = (plan or "").upper()
    plan_nice = {"TRIAL": "Prueba", "STD": "Standard", "STANDARD": "Standard",
                 "PRM": "Premium", "PREMIUM": "Premium"}.get(plan_up, plan_up or "")
    r = (reason or "activated").lower()
    if r == "renewed":
        subject = f"MediCar Plus · Suscripción {plan_nice} renovada"
    elif r == "upgraded":
        subject = f"MediCar Plus · Bienvenido al plan {plan_nice} ✨"
    elif r == "downgraded":
        subject = f"MediCar Plus · Cambio de plan confirmado ({plan_nice})"
    elif r == "reactivated":
        subject = f"MediCar Plus · Suscripción {plan_nice} reactivada"
    else:  # activated (default)
        subject = f"Bienvenido a MediCar Plus · Tu licencia {plan_nice} está lista"
    # Si el llamador fuerza un subject_prefix legacy, lo respetamos (compat)
    if subject_prefix:
        # Solo añadimos plan si no está ya presente en el prefix (evita "PREMIUM (PREMIUM)")
        if plan_up and plan_up in subject_prefix.upper():
            subject = f"MediCar Plus · {subject_prefix}"
        else:
            subject = f"MediCar Plus · {subject_prefix}"
    html = _render_html(
        client_name=client_name,
        install_id=install_id,
        license_key=license_key,
        plan=plan,
        expires_at=expires_at,
        referral_code=referral_code,
        reason=reason,
        renews=renews,
    )
    attachments = await _load_attachments(
        client_name=client_name,
        install_id=install_id,
        license_key=license_key,
        plan=plan,
        expires_at=expires_at,
    )

    # 1) Prova Resend
    if is_configured():
        try:
            import base64 as _b64
            import resend  # type: ignore

            resend.api_key = _api_key()
            params: dict = {
                "from": _sender(),
                "reply_to": [_reply_to()],
                "to": [to_email],
                "subject": subject,
                "html": html,
            }
            if attachments:
                params["attachments"] = [
                    {"filename": fname, "content": _b64.b64encode(data).decode("ascii")}
                    for fname, data in attachments
                ]
            result = await asyncio.to_thread(resend.Emails.send, params)
            email_id = result.get("id") if isinstance(result, dict) else None
            return True, email_id or "resend_sent"
        except Exception as ex:  # noqa: BLE001
            logger.exception("Resend send failed, falling back to SMTP")

    # 2) Fallback SMTP
    if _smtp_configured():
        ok, info = await asyncio.to_thread(_send_smtp, to_email, subject, html, attachments)
        return ok, info

    return False, "no_mail_provider_configured"


async def send_payment_failed_email(
    *,
    to_email: str,
    client_name: str,
    plan: str,
    hosted_invoice_url: Optional[str] = None,
    amount_eur: Optional[float] = None,
) -> tuple[bool, str]:
    """Envía email al cliente cuando Stripe no ha podido cobrar la renovación.

    El único CTA es 'Actualizar método de pago' apuntando al invoice hosted URL
    de Stripe (que incluye el botón para cambiar tarjeta). Cero tecnicismos.
    """
    if not to_email or "@" not in to_email:
        return False, "invalid_email"

    plan_up = (plan or "").upper()
    plan_nice = {"TRIAL": "Prueba", "STD": "Standard", "STANDARD": "Standard",
                 "PRM": "Premium", "PREMIUM": "Premium"}.get(plan_up, plan_up or "MediCar Plus")
    amount_txt = f"{amount_eur:.2f} €".replace(".", ",") if amount_eur else "la cuota de tu plan"
    cta_url = hosted_invoice_url or "https://medicarplus.es/#pricing"

    subject = f"⚠️ MediCar Plus · No hemos podido cobrar tu suscripción"
    html = f"""<!doctype html><html><body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:24px">
<div style="max-width:560px;margin:auto;background:#1e293b;border-radius:14px;padding:32px;border:2px solid #f97316">
  <div style="text-align:center;font-size:52px;line-height:1">⚠️</div>
  <h1 style="text-align:center;color:#f97316;font-size:24px;margin:12px 0 8px;font-weight:800">No hemos podido cobrar tu suscripción</h1>
  <p style="text-align:center;color:#94a3b8;font-size:12px;margin:0 0 26px;letter-spacing:.5px;text-transform:uppercase">MediCar Plus · Software profesional</p>

  <p style="color:#cbd5e1;font-size:15px;line-height:1.65;margin:0 0 12px">Hola <b>{client_name}</b>,</p>
  <p style="color:#cbd5e1;font-size:14.5px;line-height:1.65;margin:0 0 20px">
    Hemos intentado cobrar <b>{amount_txt}</b> de tu plan <b>{plan_nice}</b> pero <b>tu tarjeta ha sido rechazada</b>.
    Puede ser porque ha caducado, no tiene saldo, o tu banco la ha bloqueado por seguridad.
  </p>

  <div style="background:rgba(249,115,22,.08);border:1px solid rgba(249,115,22,.35);border-radius:10px;padding:16px 18px;margin:18px 0;color:#fed7aa;font-size:13.5px;line-height:1.6">
    <b>¿Qué pasa ahora?</b><br>
    Stripe volverá a intentar el cobro automáticamente durante las próximas 3 semanas. Para evitar que tu licencia se cancele, actualiza tu método de pago cuanto antes.
  </div>

  <div style="text-align:center;margin:26px 0">
    <a href="{cta_url}" style="display:inline-block;padding:16px 32px;background:#f97316;color:#0f172a;text-decoration:none;font-weight:800;font-size:15px;border-radius:10px;letter-spacing:.3px">💳 Actualizar mi tarjeta</a>
  </div>

  <p style="color:#94a3b8;font-size:13px;line-height:1.6;margin:20px 0 0">
    Si tienes cualquier duda, escríbenos a <a href="mailto:suport@medicarplus.es" style="color:#f97316">suport@medicarplus.es</a> o responde a este email.
    Estamos aquí para ayudarte.
  </p>

  <p style="color:#64748b;font-size:11px;margin-top:24px;padding-top:16px;border-top:1px solid #334155;line-height:1.6;text-align:center">
    Este email es una notificación transaccional relacionada con tu suscripción activa.<br>
    MediCar Plus · Marc Brugulat Lopez · <a href="https://medicarplus.es" style="color:#64748b">medicarplus.es</a>
  </p>
</div>
</body></html>"""

    if is_configured():
        try:
            import resend  # type: ignore
            resend.api_key = _api_key()
            params: dict = {
                "from": _sender(),
                "reply_to": [_reply_to()],
                "to": [to_email],
                "subject": subject,
                "html": html,
            }
            result = await asyncio.to_thread(resend.Emails.send, params)
            email_id = result.get("id") if isinstance(result, dict) else None
            return True, email_id or "resend_sent"
        except Exception:
            logger.exception("Resend send (payment_failed) failed, falling back to SMTP")

    if _smtp_configured():
        ok, info = await asyncio.to_thread(_send_smtp, to_email, subject, html, None)
        return ok, info

    return False, "no_mail_provider_configured"


async def send_subscription_canceled_email(
    *,
    to_email: str,
    client_name: str,
    plan: str,
    access_until: Optional[datetime] = None,
) -> tuple[bool, str]:
    """Email de despedida cuando la suscripción termina definitivamente.

    Tono amable, sin culpar. Le decimos hasta cuándo tiene acceso y le damos
    un link para volver cuando quiera. Sin tecnicismos, sin clave.
    """
    if not to_email or "@" not in to_email:
        return False, "invalid_email"

    plan_up = (plan or "").upper()
    plan_nice = {"TRIAL": "Prueba", "STD": "Standard", "STANDARD": "Standard",
                 "PRM": "Premium", "PREMIUM": "Premium"}.get(plan_up, plan_up or "MediCar Plus")
    if access_until:
        until_txt = access_until.strftime("%d/%m/%Y")
        access_line = f"Podrás seguir usando MediCar Plus hasta el <b>{until_txt}</b> con normalidad."
    else:
        access_line = "El acceso a MediCar Plus ha terminado. Tus datos locales siguen en tu ordenador."

    subject = "MediCar Plus · Suscripción cancelada"
    html = f"""<!doctype html><html><body style="font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:24px">
<div style="max-width:560px;margin:auto;background:#1e293b;border-radius:14px;padding:32px;border:2px solid #64748b">
  <div style="text-align:center;font-size:52px;line-height:1">👋</div>
  <h1 style="text-align:center;color:#e2e8f0;font-size:22px;margin:12px 0 8px;font-weight:800">Suscripción cancelada</h1>
  <p style="text-align:center;color:#94a3b8;font-size:12px;margin:0 0 24px;letter-spacing:.5px;text-transform:uppercase">MediCar Plus · Software profesional</p>

  <p style="color:#cbd5e1;font-size:15px;line-height:1.65;margin:0 0 12px">Hola <b>{client_name}</b>,</p>
  <p style="color:#cbd5e1;font-size:14.5px;line-height:1.65;margin:0 0 18px">
    Confirmamos que tu suscripción <b>{plan_nice}</b> se ha cancelado. Gracias por haber confiado en nosotros durante este tiempo.<br><br>
    {access_line}
  </p>

  <div style="background:rgba(148,163,184,.08);border:1px solid rgba(148,163,184,.25);border-radius:10px;padding:14px 16px;margin:18px 0;color:#cbd5e1;font-size:13px;line-height:1.6">
    <b>Cuando quieras volver</b>, solo tienes que activar una nueva suscripción desde <a href="https://medicarplus.es/#pricing" style="color:#f5b301">medicarplus.es</a>. Recuperarás el acceso al instante y con los mismos datos que tenías.
  </div>

  <div style="text-align:center;margin:24px 0">
    <a href="https://medicarplus.es/#pricing" style="display:inline-block;padding:14px 28px;background:#f5b301;color:#0f172a;text-decoration:none;font-weight:800;font-size:14px;border-radius:10px">Ver planes</a>
  </div>

  <p style="color:#64748b;font-size:11px;margin-top:24px;padding-top:16px;border-top:1px solid #334155;line-height:1.6;text-align:center">
    ¿Nos cuentas por qué te vas? Nos ayuda a mejorar: <a href="mailto:suport@medicarplus.es" style="color:#64748b">suport@medicarplus.es</a><br>
    <span style="color:#475569">MediCar Plus · Marc Brugulat Lopez · <a href="https://medicarplus.es" style="color:#475569">medicarplus.es</a></span>
  </p>
</div>
</body></html>"""

    if is_configured():
        try:
            import resend  # type: ignore
            resend.api_key = _api_key()
            params: dict = {
                "from": _sender(),
                "reply_to": [_reply_to()],
                "to": [to_email],
                "subject": subject,
                "html": html,
            }
            result = await asyncio.to_thread(resend.Emails.send, params)
            email_id = result.get("id") if isinstance(result, dict) else None
            return True, email_id or "resend_sent"
        except Exception:
            logger.exception("Resend send (subscription_canceled) failed, falling back to SMTP")

    if _smtp_configured():
        ok, info = await asyncio.to_thread(_send_smtp, to_email, subject, html, None)
        return ok, info

    return False, "no_mail_provider_configured"


async def send_referral_notification_email(
    *,
    referrer_email: str,
    referrer_name: str,
    referred_display_name: str,
    referred_plan: str,
    total_referrals: int,
    months_earned_total: int,
) -> tuple[bool, str]:
    """
    Envia un email al REFERRER quan un dels seus referits paga la 1a subscripció.

    L'email confirma la recompensa (+2 mesos gratis) i mostra estadístiques del programa.
    Funciona amb Resend + SMTP fallback (idèntic a send_license_email).
    """
    if not referrer_email or "@" not in referrer_email:
        return False, "invalid_referrer_email"

    subject = f"🎉 MediCar Plus · ¡Has ganado 2 meses gratis! · Ref: {referred_display_name}"
    # Bloc HTML simple i clar
    html = f"""<!doctype html><html><body style="font-family:Segoe UI,Arial,sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:24px">
<div style="max-width:560px;margin:auto;background:#1e293b;border-radius:14px;padding:32px;border:1px solid #334155">
  <div style="text-align:center;font-size:52px;line-height:1">🎁</div>
  <h1 style="text-align:center;color:#fbbf24;font-size:24px;margin:12px 0 8px">¡Enhorabuena, {referrer_name or 'cliente'}!</h1>
  <p style="text-align:center;color:#94a3b8;font-size:14px;margin:0 0 26px">Tu programa de referidos MediCar Plus da sus frutos.</p>

  <div style="background:linear-gradient(135deg,rgba(34,197,94,.15),rgba(34,197,94,.05));border:2px solid #22c55e;border-radius:12px;padding:20px;margin:22px 0;text-align:center">
    <div style="font-size:13px;color:#a7f3d0;font-weight:700;letter-spacing:.5px;text-transform:uppercase">Recompensa aplicada</div>
    <div style="font-size:28px;color:#4ade80;font-weight:900;margin:8px 0">+2 meses gratis</div>
    <div style="font-size:13px;color:#bbf7d0">Aplicados automáticamente a tu suscripción MediCar Plus. Tu próximo cobro se retrasa 2 meses.</div>
  </div>

  <div style="background:rgba(59,130,246,.08);border:1px solid rgba(59,130,246,.25);border-radius:10px;padding:16px;margin:18px 0">
    <div style="font-size:13px;color:#bfdbfe;font-weight:700;margin-bottom:6px">👥 Cliente referido</div>
    <div style="color:#e2e8f0;font-size:14px;line-height:1.6">
      <b>{referred_display_name}</b> ha activado su suscripción <b style="color:#f5b301">{referred_plan}</b>.<br>
      <span style="color:#94a3b8;font-size:12px">Le hemos aplicado también <b>1 mes gratis</b> (nuestro incentivo por venir de tu recomendación).</span>
    </div>
  </div>

  <div style="display:flex;gap:12px;margin:22px 0">
    <div style="flex:1;background:#0b1121;border-radius:10px;padding:14px;text-align:center;border:1px solid #334155">
      <div style="font-size:11px;color:#94a3b8;text-transform:uppercase;letter-spacing:.5px">Total referidos</div>
      <div style="font-size:26px;color:#f5b301;font-weight:900;margin-top:4px">{total_referrals}</div>
    </div>
    <div style="flex:1;background:#0b1121;border-radius:10px;padding:14px;text-align:center;border:1px solid #334155">
      <div style="font-size:11px;color:#94a3b8;text-transform:uppercase;letter-spacing:.5px">Meses ganados</div>
      <div style="font-size:26px;color:#4ade80;font-weight:900;margin-top:4px">+{months_earned_total}</div>
    </div>
  </div>

  <p style="color:#cbd5e1;font-size:13px;line-height:1.6;margin:20px 0 4px">
    Sigue compartiendo tu enlace para acumular más meses gratis. Cada nuevo cliente que pague te suma <b>2 meses adicionales</b>.
  </p>
  <p style="color:#94a3b8;font-size:12px;line-height:1.5;margin:8px 0 0">
    Puedes ver tu código y estadísticas en cualquier momento desde la propia aplicación MediCar Plus, en el modal <b>Información de licencia</b> (esquina superior derecha).
  </p>

  <hr style="border:0;border-top:1px solid #334155;margin:26px 0 16px">
  <div style="text-align:center;color:#64748b;font-size:11px;line-height:1.5">
    ¿Preguntas? <a href="mailto:suport@medicarplus.es" style="color:#f5b301">suport@medicarplus.es</a><br>
    Este email es una notificación transaccional relacionada con tu suscripción activa.
  </div>
</div>
</body></html>"""

    # Envia via el mateix pipeline (Resend + fallback SMTP), sense adjunts.
    if is_configured():
        try:
            import base64 as _b64  # noqa: F401
            import resend  # type: ignore
            resend.api_key = _api_key()
            params: dict = {
                "from": _sender(),
                "reply_to": [_reply_to()],
                "to": [referrer_email],
                "subject": subject,
                "html": html,
            }
            result = await asyncio.to_thread(resend.Emails.send, params)
            email_id = result.get("id") if isinstance(result, dict) else None
            return True, email_id or "resend_sent"
        except Exception as ex:  # noqa: BLE001
            logger.exception("Resend send (referral notif) failed, falling back to SMTP")

    if _smtp_configured():
        ok, info = await asyncio.to_thread(_send_smtp, referrer_email, subject, html, None)
        return ok, info

    return False, "no_mail_provider_configured"
