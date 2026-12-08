"""
Vyapar Verse (VSS AI) — Email OTP Service
Enterprise SMTP & HTTPS email dispatcher for OTP verification, password resets, and audit notifications.
"""
import smtplib
import ssl
import os
import httpx
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from dotenv import load_dotenv

# Ensure .env variables are loaded from pybackend/.env, backend/.env, or project root .env
_root_dir = Path(__file__).resolve().parent.parent.parent
for _candidate in (_root_dir / "pybackend" / ".env", _root_dir / "backend" / ".env", _root_dir / ".env"):
    if _candidate.is_file():
        load_dotenv(_candidate)


def get_email_config() -> dict:
    username = (
        os.getenv("EMAIL_USERNAME")
        or os.getenv("SMTP_USER")
        or os.getenv("SMTP_USERNAME")
        or ""
    ).strip()
    password = (
        os.getenv("EMAIL_PASSWORD")
        or os.getenv("SMTP_PASS")
        or os.getenv("SMTP_PASSWORD")
        or ""
    ).replace(" ", "").strip()
    host = (os.getenv("EMAIL_HOST") or os.getenv("SMTP_HOST") or "smtp.gmail.com").strip()
    port_raw = os.getenv("EMAIL_PORT") or os.getenv("SMTP_PORT") or "587"
    try:
        port = int(port_raw)
    except (ValueError, TypeError):
        port = 587

    from_addr = (
        os.getenv("EMAIL_FROM")
        or os.getenv("SMTP_FROM")
        or (f"Vyapar Verse <{username}>" if username else "Vyapar Verse <no-reply@vyaparsarthi.com>")
    ).strip()

    resend_key = (os.getenv("RESEND_API_KEY") or "").strip()
    brevo_key = (os.getenv("BREVO_API_KEY") or "").strip()
    webhook_url = (os.getenv("EMAIL_WEBHOOK_URL") or "").strip()

    return {
        "host": host,
        "port": port,
        "username": username,
        "password": password,
        "from_addr": from_addr,
        "resend_api_key": resend_key,
        "brevo_api_key": brevo_key,
        "webhook_url": webhook_url,
    }


def _build_otp_html(otp_code: str, name: str, heading: str, action_text: str) -> str:
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="utf-8">
      <style>
        body {{ font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background-color: #F7F6F2; margin: 0; padding: 20px; color: #0C1729; }}
        .container {{ max-width: 520px; margin: 0 auto; background: #FFFFFF; border-radius: 12px; overflow: hidden; border: 1px solid #E2E8F0; box-shadow: 0 4px 12px rgba(20,35,61,0.08); }}
        .header {{ background-color: #14233D; padding: 28px 24px; text-align: center; color: #FFFFFF; }}
        .brand-badge {{ width: 40px; height: 40px; background-color: #E99A3A; color: #0C1729; border-radius: 8px; font-size: 18px; font-weight: 900; line-height: 40px; margin: 0 auto 10px; display: inline-block; }}
        .title {{ font-size: 20px; font-weight: 800; margin: 0; color: #FFFFFF; letter-spacing: -0.3px; }}
        .tagline {{ font-size: 11px; color: #94A3B8; margin-top: 4px; text-transform: uppercase; letter-spacing: 0.5px; }}
        .content {{ padding: 32px 28px; text-align: center; }}
        .greeting {{ font-size: 16px; font-weight: 700; color: #14233D; margin-bottom: 12px; }}
        .instruction {{ font-size: 13px; color: #64748B; line-height: 1.6; margin-bottom: 24px; }}
        .otp-box {{ background: #F8FAFC; border: 2px dashed #E99A3A; border-radius: 10px; padding: 18px 24px; font-size: 32px; font-weight: 900; letter-spacing: 8px; color: #14233D; margin: 0 auto 24px; display: inline-block; font-family: monospace; }}
        .expiry-notice {{ font-size: 12px; color: #DC2626; font-weight: 600; margin-bottom: 20px; }}
        .security-warning {{ font-size: 11px; color: #94A3B8; line-height: 1.5; border-top: 1px solid #F1F5F9; padding-top: 16px; }}
        .footer {{ background: #0C1729; padding: 16px 20px; text-align: center; font-size: 11px; color: #64748B; }}
      </style>
    </head>
    <body>
      <div class="container">
        <div class="header">
          <div class="brand-badge">VS</div>
          <div class="title">Vyapar Verse</div>
          <div class="tagline">Your Business. One System. One Intelligent Sarthi.</div>
        </div>
        <div class="content">
          <div class="greeting">{heading}</div>
          <div class="instruction">
            Hello {name or 'Valued Business Partner'},<br>
            Please use the following One-Time Password (OTP) to {action_text}:
          </div>
          <div class="otp-box">{otp_code}</div>
          <div class="expiry-notice">⏱ This code expires in 5 minutes.</div>
          <div class="security-warning">
            If you did not request this verification code, please ignore this email or contact support. Never share your OTP with anyone.
          </div>
        </div>
        <div class="footer">
          &copy; 2026 Vyapar Sarthi Sangi (VSS AI) &bull; Enterprise Business Operating System
        </div>
      </div>
    </body>
    </html>
    """


def send_otp_email_with_status(to_email: str, otp_code: str, name: str = "", purpose: str = "signup") -> tuple[bool, str]:
    """
    Sends an enterprise OTP email and returns (delivered: bool, reason: str).
    Tries HTTPS Resend API (if configured), then primary SMTP (587 STARTTLS),
    with automatic fallback to SMTP_SSL (port 465).
    """
    cfg = get_email_config()
    subject = "Verify Your Vyapar Verse Account — One-Time Password" if purpose == "signup" else "Password Reset Request — Vyapar Verse"
    heading = "Email Verification" if purpose == "signup" else "Reset Your Password"
    action_text = "complete your enterprise account registration" if purpose == "signup" else "reset your account password"
    html_content = _build_otp_html(otp_code, name, heading, action_text)
    plain_text = f"Your Vyapar Verse OTP verification code is: {otp_code}. Valid for 5 minutes."

    # Always log to stdout for local/server diagnostics
    print(f"\n============================================================")
    print(f"  [VSS EMAIL OTP SERVICE] => To: {to_email}")
    print(f"  Purpose: {purpose.upper()} | Generated 6-Digit OTP: >>> {otp_code} <<<")
    print(f"============================================================\n")

    # Option 1: HTTPS Email API (Brevo - 300 free emails/day, works with Gmail sender on Render)
    if cfg["brevo_api_key"]:
        try:
            sender_email = cfg["username"] or "no-reply@vyaparsarthi.com"
            resp = httpx.post(
                "https://api.brevo.com/v3/smtp/email",
                headers={"api-key": cfg["brevo_api_key"], "Content-Type": "application/json"},
                json={
                    "sender": {"name": "Vyapar Verse", "email": sender_email},
                    "to": [{"email": to_email, "name": name or to_email}],
                    "subject": subject,
                    "htmlContent": html_content,
                    "textContent": plain_text,
                },
                timeout=12.0,
            )
            if 200 <= resp.status_code < 300:
                print(f"[EMAIL_SERVICE] Dispatched OTP via Brevo HTTPS API to {to_email}")
                return True, "sent_via_brevo"
            print(f"[EMAIL_SERVICE] Brevo API returned {resp.status_code}: {resp.text}")
        except Exception as e:
            print(f"[EMAIL_SERVICE] Brevo API failed: {e}")

    # Option 2: HTTPS Email API (Resend) - never blocked by cloud SMTP firewalls
    if cfg["resend_api_key"]:
        try:
            resp = httpx.post(
                "https://api.resend.com/emails",
                headers={"Authorization": f"Bearer {cfg['resend_api_key']}", "Content-Type": "application/json"},
                json={
                    "from": cfg["from_addr"],
                    "to": [to_email],
                    "subject": subject,
                    "html": html_content,
                    "text": plain_text,
                },
                timeout=12.0,
            )
            if 200 <= resp.status_code < 300:
                print(f"[EMAIL_SERVICE] Dispatched OTP via Resend HTTPS API to {to_email}")
                return True, "sent_via_resend"
            print(f"[EMAIL_SERVICE] Resend API returned {resp.status_code}: {resp.text}")
        except Exception as e:
            print(f"[EMAIL_SERVICE] Resend API failed: {e}")

    # Option 3: HTTPS Google Apps Script / Webhook Relay
    webhook_err = None
    if cfg["webhook_url"]:
        try:
            resp = httpx.post(
                cfg["webhook_url"],
                json={"to": to_email, "subject": subject, "html": html_content, "text": plain_text},
                follow_redirects=True,
                timeout=15.0,
            )
            if 200 <= resp.status_code < 300:
                print(f"[EMAIL_SERVICE] Dispatched OTP via HTTPS Webhook to {to_email}")
                return True, "sent_via_webhook"
            webhook_err = f"Apps Script Webhook returned HTTP {resp.status_code} (check 'Who has access: Anyone' in Apps Script deployment)"
            print(f"[EMAIL_SERVICE] {webhook_err}: {resp.text[:200]}")
        except Exception as e:
            webhook_err = f"Apps Script Webhook failed: {e}"
            print(f"[EMAIL_SERVICE] {webhook_err}")

    # Option 4: SMTP (Gmail / Custom)
    if not cfg["username"] or not cfg["password"]:
        msg = webhook_err or "EMAIL_USERNAME or EMAIL_PASSWORD is not configured in environment variables."
        print(f"[EMAIL_SERVICE] {msg}")
        return False, msg

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = cfg["from_addr"]
    msg["To"] = to_email
    msg.attach(MIMEText(plain_text, "plain"))
    msg.attach(MIMEText(html_content, "html"))
    raw_msg = msg.as_string()
    envelope_sender = cfg["username"]

    last_err = None

    # Attempt primary port (e.g. 587 STARTTLS) or 465 SSL
    try:
        if cfg["port"] == 465:
            ctx = ssl.create_default_context()
            with smtplib.SMTP_SSL(cfg["host"], 465, timeout=15.0, context=ctx) as server:
                server.login(cfg["username"], cfg["password"])
                server.sendmail(envelope_sender, [to_email], raw_msg)
        else:
            with smtplib.SMTP(cfg["host"], cfg["port"], timeout=15.0) as server:
                server.ehlo()
                server.starttls(context=ssl.create_default_context())
                server.ehlo()
                server.login(cfg["username"], cfg["password"])
                server.sendmail(envelope_sender, [to_email], raw_msg)
        print(f"[EMAIL_SERVICE] Successfully dispatched OTP email to {to_email} via {cfg['host']}:{cfg['port']}")
        return True, "sent_via_smtp"
    except Exception as e:
        last_err = e
        print(f"[EMAIL_SERVICE] Primary SMTP {cfg['host']}:{cfg['port']} failed: {e}")

    # Automatic fallback to port 465 (SMTP_SSL) if primary was not 465
    if cfg["port"] != 465:
        try:
            ctx = ssl.create_default_context()
            with smtplib.SMTP_SSL(cfg["host"], 465, timeout=15.0, context=ctx) as server:
                server.login(cfg["username"], cfg["password"])
                server.sendmail(envelope_sender, [to_email], raw_msg)
            print(f"[EMAIL_SERVICE] Successfully dispatched OTP email to {to_email} via {cfg['host']}:465 (SSL fallback)")
            return True, "sent_via_smtp_ssl_465"
        except Exception as e2:
            last_err = e2
            print(f"[EMAIL_SERVICE] Fallback SMTP_SSL 465 also failed: {e2}")

    return False, f"SMTP delivery failed: {last_err}"


def send_otp_email(to_email: str, otp_code: str, name: str = "", purpose: str = "signup") -> bool:
    """Backward-compatible wrapper returning boolean delivery status."""
    delivered, _ = send_otp_email_with_status(to_email=to_email, otp_code=otp_code, name=name, purpose=purpose)
    return delivered
