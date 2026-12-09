import os
import json
import uuid
import hmac
import hashlib
import urllib.request
import urllib.error
from datetime import datetime, timedelta, timezone
from typing import Optional, Dict, Any, List

from database.models import (
    User, Business, SubscriptionPlan, UserSubscription,
    PaymentTransaction, TrialExtensionHistory, AdminSubscriptionAction, AIUsageLog
)
from config import settings

# Indian Standard Time (IST) is UTC + 5:30
IST_OFFSET = timezone(timedelta(hours=5, minutes=30))


def get_utc_now() -> datetime:
    """Return timezone-naive UTC now for database storage."""
    return datetime.utcnow()


def get_ist_now() -> datetime:
    """Return current time in IST."""
    return datetime.now(IST_OFFSET)


def format_to_ist_str(dt: Optional[datetime]) -> str:
    """Format any UTC datetime into an unambiguous user-facing IST string."""
    if not dt:
        return "N/A"
    # Treat naive datetime as UTC
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    ist_dt = dt.astimezone(IST_OFFSET)
    return ist_dt.strftime("%d %b %Y, %I:%M %p IST")


def to_ist_iso(dt: Optional[datetime]) -> Optional[str]:
    """Format datetime as ISO string with IST offset."""
    if not dt:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST_OFFSET).isoformat()


# Razorpay Configuration from environment
RAZORPAY_KEY_ID = os.getenv("RAZORPAY_KEY_ID", "")
RAZORPAY_KEY_SECRET = os.getenv("RAZORPAY_KEY_SECRET", "")
RAZORPAY_WEBHOOK_SECRET = os.getenv("RAZORPAY_WEBHOOK_SECRET", "")


DEFAULT_PLAN_MATRIX: Dict[str, Dict[str, Any]] = {
    "free_trial": {
        "name": "Free Trial",
        "description": "Full Evaluation Access to All VSS AI Operating Suites & Contextual Sarthi",
        "price_inr": 0.0,
        "billing_cycle": "trial",
        "is_trial": True,
        "trial_days_default": 7,
        "entitlements": {
            "modules": ["*"],
            "ai_quota_monthly": 200,
            "ai_report_quota": 30,
            "max_dataset_mb": 250,
            "max_workbooks": 25,
            "max_seats": 2,
            "ai_tier": "limited",
            "cross_module_ai": True,
            "advanced_automation": False,
            "priority_processing": False,
        },
    },
    "starter_99": {
        "name": "Starter",
        "description": "Essential shopkeeping: Basic Billing, Customers, Excel Import & Basic Data Analysis",
        "price_inr": 99.0,
        "billing_cycle": "monthly",
        "is_trial": False,
        "trial_days_default": 0,
        "entitlements": {
            "modules": ["dashboard", "pos_billing", "customers", "excel", "data_intelligence", "reports"],
            "ai_quota_monthly": 25,
            "ai_report_quota": 3,
            "max_dataset_mb": 10,
            "max_workbooks": 3,
            "max_seats": 1,
            "ai_tier": "basic",
            "cross_module_ai": False,
            "advanced_automation": False,
            "priority_processing": False,
        },
    },
    "smart_499": {
        "name": "Smart",
        "description": "Complete business platform: Billing & POS, Inventory, Finance, BI Studio, QR Menu & Limited AI",
        "price_inr": 499.0,
        "billing_cycle": "monthly",
        "is_trial": False,
        "trial_days_default": 0,
        "entitlements": {
            "modules": [
                "dashboard", "pos_billing", "inventory", "customers", "excel",
                "data_intelligence", "bi_studio", "finance", "restaurant_qr", "reports", "ml_studio"
            ],
            "ai_quota_monthly": 150,
            "ai_report_quota": 25,
            "max_dataset_mb": 100,
            "max_workbooks": 20,
            "max_seats": 2,
            "ai_tier": "limited",
            "cross_module_ai": False,
            "advanced_automation": False,
            "priority_processing": False,
        },
    },
    "pro_1999": {
        "name": "Professional",
        "description": "Established businesses: Higher AI limits, Multi-Step Workflows, Forecasting & Cross-Module AI",
        "price_inr": 1999.0,
        "billing_cycle": "monthly",
        "is_trial": False,
        "trial_days_default": 0,
        "entitlements": {
            "modules": ["*"],
            "ai_quota_monthly": 1000,
            "ai_report_quota": 150,
            "max_dataset_mb": 1024,
            "max_workbooks": 100,
            "max_seats": 5,
            "ai_tier": "advanced",
            "cross_module_ai": True,
            "advanced_automation": True,
            "priority_processing": True,
        },
    },
    "business_4999": {
        "name": "Business Premium",
        "description": "Enterprise scale: Highest AI quotas, Full Cross-Module Orchestration, Multi-User & Priority Processing",
        "price_inr": 4999.0,
        "billing_cycle": "monthly",
        "is_trial": False,
        "trial_days_default": 0,
        "entitlements": {
            "modules": ["*"],
            "ai_quota_monthly": 5000,
            "ai_report_quota": 1000,
            "max_dataset_mb": 10240,
            "max_workbooks": 500,
            "max_seats": 25,
            "ai_tier": "enterprise",
            "cross_module_ai": True,
            "advanced_automation": True,
            "priority_processing": True,
        },
    },
}


def ensure_default_plans(db):
    """Seed 4-tier + Free Trial subscription plans if they don't already exist."""
    try:
        for code, cfg in DEFAULT_PLAN_MATRIX.items():
            plan = db.query(SubscriptionPlan).filter(SubscriptionPlan.code == code).first()
            if not plan:
                plan = SubscriptionPlan(
                    id=str(uuid.uuid4()),
                    code=code,
                    name=cfg["name"],
                    description=cfg["description"],
                    price_inr=cfg["price_inr"],
                    billing_cycle=cfg["billing_cycle"],
                    is_trial=cfg["is_trial"],
                    trial_days_default=cfg["trial_days_default"],
                    is_active=True,
                    features_json=json.dumps(cfg["entitlements"]),
                )
                db.add(plan)
        db.commit()
    except Exception as e:
        print("Notice: Subscription plan seeding encountered:", e)


def _parse_entitlements(plan_code: str, features_json: Optional[str]) -> Dict[str, Any]:
    base = dict(DEFAULT_PLAN_MATRIX.get(plan_code, DEFAULT_PLAN_MATRIX["smart_499"])["entitlements"])
    if features_json:
        try:
            parsed = json.loads(features_json)
            if isinstance(parsed, dict):
                base.update(parsed)
            elif isinstance(parsed, list):
                base["modules"] = parsed
        except Exception:
            pass
    return base


def get_active_plans(db) -> List[Dict[str, Any]]:
    """Return all active subscription plans with full entitlement matrix."""
    ensure_default_plans(db)
    plans = db.query(SubscriptionPlan).filter(SubscriptionPlan.is_active == True).all()
    order = {"free_trial": 0, "starter_99": 1, "smart_499": 2, "pro_1999": 3, "business_4999": 4, "vyapar_business": 5}
    plans.sort(key=lambda p: (order.get(p.code, 99), float(p.price_inr or 0)))
    results = []
    for p in plans:
        ent = _parse_entitlements(p.code, p.features_json)
        results.append({
            "id": p.id,
            "code": p.code,
            "name": p.name,
            "description": p.description,
            "price_inr": float(p.price_inr),
            "billing_cycle": p.billing_cycle,
            "is_trial": bool(p.is_trial),
            "trial_days_default": int(p.trial_days_default or 7),
            "features": ent.get("modules", ["*"]),
            "entitlements": ent,
        })
    return results


def get_user_subscription(db, user_id: str) -> Optional[UserSubscription]:
    """
    Fetch user's current subscription and perform automatic expiry check.
    Gracefully transitions TRIAL_ACTIVE -> TRIAL_EXPIRED or ACTIVE -> EXPIRED if end date has passed.
    """
    subs = db.query(UserSubscription).filter(UserSubscription.user_id == str(user_id)).all()
    sub = max(subs, key=lambda s: s.created_at or datetime.min) if subs else None
    if not sub:
        return None

    now = get_utc_now()

    # Check Trial Expiry
    if sub.status == "TRIAL_ACTIVE" and sub.trial_end_date:
        if now >= sub.trial_end_date:
            sub.status = "TRIAL_EXPIRED"
            db.add(sub)
            db.commit()
            db.refresh(sub)

    # Check Paid Period Expiry
    elif sub.status == "ACTIVE" and sub.current_period_end:
        if now >= sub.current_period_end:
            sub.status = "EXPIRED"
            db.add(sub)
            db.commit()
            db.refresh(sub)

    return sub


def format_subscription_response(sub: Optional[UserSubscription], user: Optional[User] = None) -> Dict[str, Any]:
    """Format subscription record into standard user-facing JSON payload."""
    if not sub:
        return {
            "has_subscription": False,
            "status": "NONE",
            "plan_code": "none",
            "plan_name": "No Active Subscription",
            "is_active": False,
            "is_trial": False,
            "can_start_trial": True,
            "days_remaining": 0,
            "hours_remaining": 0,
            "trial_start_ist": None,
            "trial_end_ist": None,
            "trial_end_iso": None,
            "period_end_ist": None,
            "message": "Select Free Trial or Subscribe to Vyapar Business to activate your workspace."
        }

    now = get_utc_now()
    days_rem = 0
    hours_rem = 0
    target_end = sub.trial_end_date if sub.plan_code == "free_trial" else sub.current_period_end

    if target_end and target_end > now:
        diff = target_end - now
        days_rem = diff.days
        hours_rem = int(diff.total_seconds() // 3600)
    elif target_end and target_end <= now:
        days_rem = 0
        hours_rem = 0

    is_active = sub.status in ["TRIAL_ACTIVE", "ACTIVE"]
    is_trial = sub.plan_code == "free_trial"

    plan_display = DEFAULT_PLAN_MATRIX.get(sub.plan_code, {}).get("name") or ("Free Trial (Full Access)" if is_trial else "Vyapar Business")

    return {
        "id": sub.id,
        "has_subscription": True,
        "status": sub.status,
        "plan_code": sub.plan_code,
        "plan_name": plan_display,
        "is_active": is_active,
        "is_trial": is_trial,
        "can_start_trial": False,  # User already activated trial
        "days_remaining": days_rem,
        "hours_remaining": hours_rem,
        "trial_start_ist": format_to_ist_str(sub.trial_start_date),
        "trial_end_ist": format_to_ist_str(sub.trial_end_date),
        "trial_end_iso": to_ist_iso(sub.trial_end_date),
        "period_start_ist": format_to_ist_str(sub.current_period_start),
        "period_end_ist": format_to_ist_str(sub.current_period_end),
        "period_end_iso": to_ist_iso(sub.current_period_end),
        "auto_renew": bool(sub.auto_renew),
        "payment_method": sub.payment_method or "none",
        "last_payment_id": sub.last_payment_id
    }


def activate_free_trial(db, user_id: str, business_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Activate Free Trial for a user.
    Enforces business rule: Full-feature access, no payment required, configurable trial days.
    Prevents repeated unauthorized trials for the same user account.
    """
    ensure_default_plans(db)

    # Check existing subscriptions
    existing = db.query(UserSubscription).filter(UserSubscription.user_id == str(user_id)).first()
    if existing:
        if existing.status == "TRIAL_ACTIVE":
            return format_subscription_response(existing)
        elif existing.status in ["TRIAL_EXPIRED", "EXPIRED", "ACTIVE"]:
            raise ValueError(
                "You have already used your Free Trial. Upgrade to Vyapar Business for continuous unlimited access."
            )

    trial_plan = db.query(SubscriptionPlan).filter(SubscriptionPlan.code == "free_trial").first()
    trial_days = int(trial_plan.trial_days_default) if trial_plan and trial_plan.trial_days_default else 7

    now = get_utc_now()
    trial_end = now + timedelta(days=trial_days)

    sub = UserSubscription(
        id=str(uuid.uuid4()),
        user_id=str(user_id),
        business_id=str(business_id) if business_id else None,
        plan_id=trial_plan.id if trial_plan else None,
        plan_code="free_trial",
        status="TRIAL_ACTIVE",
        trial_start_date=now,
        trial_end_date=trial_end,
        payment_method="none",
        auto_renew=False
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)

    return format_subscription_response(sub)


def admin_modify_trial(
    db,
    admin_id: str,
    user_id: str,
    new_end_date_utc: datetime,
    reason: str = "Admin trial adjustment"
) -> Dict[str, Any]:
    """
    Company-controlled Free Trial expiry adjustment.
    Admin can extend, shorten, or set a custom expiry date for a user.
    Creates an audit log entry in TrialExtensionHistory and AdminSubscriptionAction.
    """
    now = get_utc_now()
    subs = db.query(UserSubscription).filter(UserSubscription.user_id == str(user_id)).all()
    sub = max(subs, key=lambda s: s.created_at or datetime.min) if subs else None

    previous_end_date = None
    if not sub:
        # Create subscription record if user had none
        trial_plan = db.query(SubscriptionPlan).filter(SubscriptionPlan.code == "free_trial").first()
        sub = UserSubscription(
            id=str(uuid.uuid4()),
            user_id=str(user_id),
            plan_id=trial_plan.id if trial_plan else None,
            plan_code="free_trial",
            status="TRIAL_ACTIVE" if new_end_date_utc > now else "TRIAL_EXPIRED",
            trial_start_date=now,
            trial_end_date=new_end_date_utc,
            payment_method="none"
        )
        db.add(sub)
    else:
        previous_end_date = sub.trial_end_date
        sub.trial_end_date = new_end_date_utc
        # Immediate state transition
        if new_end_date_utc > now:
            sub.status = "TRIAL_ACTIVE"
        else:
            sub.status = "TRIAL_EXPIRED"
        sub.updated_at = now
        db.add(sub)

    extension_days = 0
    if previous_end_date:
        extension_days = (new_end_date_utc.date() - previous_end_date.date()).days
    else:
        extension_days = (new_end_date_utc.date() - now.date()).days

    # Audit Log 1: TrialExtensionHistory
    history = TrialExtensionHistory(
        id=str(uuid.uuid4()),
        subscription_id=sub.id,
        user_id=str(user_id),
        admin_id=str(admin_id),
        previous_end_date=previous_end_date,
        new_end_date=new_end_date_utc,
        extension_days=extension_days,
        reason=reason,
        created_at=now
    )
    db.add(history)

    # Audit Log 2: AdminSubscriptionAction
    action = AdminSubscriptionAction(
        id=str(uuid.uuid4()),
        admin_id=str(admin_id),
        action_type="modify_trial",
        target_user_id=str(user_id),
        details_json=json.dumps({
            "previous_end_utc": previous_end_date.isoformat() if previous_end_date else None,
            "new_end_utc": new_end_date_utc.isoformat(),
            "previous_end_ist": format_to_ist_str(previous_end_date),
            "new_end_ist": format_to_ist_str(new_end_date_utc),
            "extension_days": extension_days,
            "reason": reason
        }),
        created_at=now
    )
    db.add(action)

    db.commit()
    db.refresh(sub)

    return {
        "success": True,
        "user_id": user_id,
        "subscription": format_subscription_response(sub),
        "previous_end_ist": format_to_ist_str(previous_end_date),
        "new_end_ist": format_to_ist_str(new_end_date_utc),
        "extension_days": extension_days,
        "reason": reason
    }


def admin_configure_plan(
    db,
    admin_id: str,
    plan_code: str,
    price_inr: Optional[float] = None,
    trial_days_default: Optional[int] = None,
    name: Optional[str] = None,
    description: Optional[str] = None,
    entitlements: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """Admin endpoint to update subscription plan pricing, trial duration, or entitlements without code change."""
    ensure_default_plans(db)
    plan = db.query(SubscriptionPlan).filter(SubscriptionPlan.code == plan_code).first()
    if not plan:
        raise ValueError(f"Subscription plan with code '{plan_code}' not found.")

    changes = {}
    if price_inr is not None:
        changes["old_price"] = plan.price_inr
        plan.price_inr = float(price_inr)
        changes["new_price"] = plan.price_inr

    if trial_days_default is not None:
        changes["old_trial_days"] = plan.trial_days_default
        plan.trial_days_default = int(trial_days_default)
        changes["new_trial_days"] = plan.trial_days_default

    if name:
        plan.name = name
    if description:
        plan.description = description

    if entitlements and isinstance(entitlements, dict):
        cur_ent = _parse_entitlements(plan.code, plan.features_json)
        cur_ent.update(entitlements)
        plan.features_json = json.dumps(cur_ent)
        changes["entitlements_updated"] = list(entitlements.keys())

    plan.updated_at = get_utc_now()
    db.add(plan)

    action = AdminSubscriptionAction(
        id=str(uuid.uuid4()),
        admin_id=str(admin_id),
        action_type="configure_plan",
        target_user_id=None,
        details_json=json.dumps({"plan_code": plan_code, "changes": changes}),
        created_at=get_utc_now()
    )
    db.add(action)
    db.commit()
    db.refresh(plan)

    return {
        "success": True,
        "plan_code": plan.code,
        "price_inr": float(plan.price_inr),
        "trial_days_default": int(plan.trial_days_default),
        "changes": changes
    }


def _get_razorpay_creds():
    return (
        os.getenv("RAZORPAY_KEY_ID", RAZORPAY_KEY_ID).strip(),
        os.getenv("RAZORPAY_KEY_SECRET", RAZORPAY_KEY_SECRET).strip(),
    )


def create_payment_order(db, user_id: str, business_id: Optional[str] = None, plan_code: str = "smart_499") -> Dict[str, Any]:
    """
    Create Razorpay Order for any configured paid subscription tier (starter_99, smart_499, pro_1999, business_4999).
    Uses official Razorpay SDK & configurable price from SubscriptionPlan (minimum 100 paise).
    """
    ensure_default_plans(db)
    target_code = plan_code if plan_code in DEFAULT_PLAN_MATRIX and not DEFAULT_PLAN_MATRIX[plan_code]["is_trial"] else "smart_499"
    plan = db.query(SubscriptionPlan).filter(SubscriptionPlan.code == target_code).first()
    price_inr = float(plan.price_inr) if plan else float(DEFAULT_PLAN_MATRIX[target_code]["price_inr"])
    plan_name = plan.name if plan else DEFAULT_PLAN_MATRIX[target_code]["name"]
    amount_paise = int(round(price_inr * 100))

    if amount_paise < 100:
        raise ValueError("Minimum order amount is 100 paise (₹1.00).")

    key_id, key_secret = _get_razorpay_creds()
    if not key_id or not key_secret:
        raise PermissionError("Razorpay payment gateway is not configured. Please set RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET.")

    try:
        import razorpay
        client = razorpay.Client(auth=(key_id, key_secret))
        rzp_order = client.order.create({
            "amount": amount_paise,
            "currency": "INR",
            "receipt": f"rcpt_{user_id[:8]}_{int(datetime.utcnow().timestamp())}",
            "notes": {
                "user_id": user_id,
                "plan_code": target_code
            }
        })
        order_id = rzp_order["id"]
    except Exception as e:
        err_msg = str(e)
        if "Authentication failed" in err_msg or "401" in err_msg:
            raise PermissionError(f"Razorpay authentication failed: {err_msg}")
        raise RuntimeError(f"Razorpay order creation failed: {err_msg}")

    # Store transaction in PENDING state
    tx = PaymentTransaction(
        id=str(uuid.uuid4()),
        user_id=str(user_id),
        business_id=str(business_id) if business_id else None,
        order_id=order_id,
        amount_inr=price_inr,
        currency="INR",
        status="PENDING",
        provider="razorpay",
        raw_payload_json=json.dumps({"plan_code": target_code, "plan_name": plan_name}),
        created_at=get_utc_now()
    )
    db.add(tx)
    db.commit()

    return {
        "order_id": order_id,
        "amount_paise": amount_paise,
        "price_inr": price_inr,
        "currency": "INR",
        "key_id": key_id,
        "razorpay_configured": True,
        "is_live_mode": key_id.startswith("rzp_live_"),
        "plan_code": target_code,
        "plan_name": plan_name,
        "billing_cycle": "Monthly"
    }


def verify_payment_and_activate(
    db,
    user_id: str,
    order_id: str,
    payment_id: str,
    signature: str,
    business_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Verify payment signature (HMAC-SHA256) and activate paid subscription.
    """
    if not (order_id or "").strip() or not (payment_id or "").strip():
        raise ValueError("Missing required payment verification fields (order_id, payment_id).")

    key_id, key_secret = _get_razorpay_creds()
    if not key_id or not key_secret:
        raise PermissionError("Razorpay credentials are not configured.")

    if not (signature or "").strip():
        raise ValueError("Missing razorpay_signature for payment verification.")
    payload = f"{order_id}|{payment_id}"
    expected_sig = hmac.new(
        key_secret.encode("utf-8"),
        payload.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()

    if not hmac.compare_digest(expected_sig, signature):
        tx = db.query(PaymentTransaction).filter(PaymentTransaction.order_id == order_id).first()
        if tx:
            tx.status = "FAILED"
            tx.error_reason = "Signature mismatch verification failure"
            db.add(tx)
            db.commit()
        raise ValueError("Payment verification failed: Invalid cryptographic signature.")

    # Mark transaction as SUCCESS & resolve target plan_code
    target_plan_code = "smart_499"
    tx = db.query(PaymentTransaction).filter(PaymentTransaction.order_id == order_id).first()
    if tx:
        tx.payment_id = payment_id
        tx.signature = signature
        tx.status = "SUCCESS"
        if tx.raw_payload_json:
            try:
                target_plan_code = json.loads(tx.raw_payload_json).get("plan_code") or "smart_499"
            except Exception:
                pass
        db.add(tx)

    # Activate Paid Subscription for the selected tier
    ensure_default_plans(db)
    paid_plan = db.query(SubscriptionPlan).filter(SubscriptionPlan.code == target_plan_code).first()

    now = get_utc_now()
    period_end = now + timedelta(days=30)

    sub = db.query(UserSubscription).filter(UserSubscription.user_id == str(user_id)).first()
    if not sub:
        sub = UserSubscription(
            id=str(uuid.uuid4()),
            user_id=str(user_id),
            business_id=str(business_id) if business_id else None,
            plan_id=paid_plan.id if paid_plan else None,
            plan_code=target_plan_code,
            status="ACTIVE",
            current_period_start=now,
            current_period_end=period_end,
            payment_method="razorpay" if razorpay_configured else "sandbox",
            last_payment_id=payment_id,
            auto_renew=True
        )
    else:
        sub.plan_id = paid_plan.id if paid_plan else None
        sub.plan_code = target_plan_code
        sub.status = "ACTIVE"
        sub.current_period_start = now
        sub.current_period_end = period_end
        sub.payment_method = "razorpay" if razorpay_configured else "sandbox"
        sub.last_payment_id = payment_id
        sub.auto_renew = True
        sub.updated_at = now

    db.add(sub)
    db.commit()
    db.refresh(sub)

    plan_title = paid_plan.name if paid_plan else target_plan_code
    return {
        "success": True,
        "message": f"Payment verified successfully. Welcome to {plan_title}!",
        "subscription": format_subscription_response(sub)
    }


def get_admin_metrics(db) -> Dict[str, Any]:
    """Calculate key subscription analytics for the Company Admin Dashboard."""
    ensure_default_plans(db)
    users = db.query(User).all()
    total_users = len(users)

    subscriptions = db.query(UserSubscription).all()
    sub_map = {s.user_id: s for s in subscriptions}

    active_trials = 0
    expired_trials = 0
    active_paid = 0
    unregistered_subs = 0

    now = get_utc_now()
    biz_plan = db.query(SubscriptionPlan).filter(SubscriptionPlan.code == "vyapar_business").first()
    mrr_price = float(biz_plan.price_inr) if biz_plan else 799.0

    for u in users:
        sub = sub_map.get(u.id)
        if not sub:
            unregistered_subs += 1
            continue

        if sub.status == "TRIAL_ACTIVE":
            if sub.trial_end_date and now >= sub.trial_end_date:
                expired_trials += 1
            else:
                active_trials += 1
        elif sub.status == "TRIAL_EXPIRED":
            expired_trials += 1
        elif sub.status == "ACTIVE":
            if sub.current_period_end and now >= sub.current_period_end:
                expired_trials += 1
            else:
                active_paid += 1
        else:
            expired_trials += 1

    mrr = active_paid * mrr_price

    return {
        "total_users": total_users,
        "active_trials": active_trials,
        "expired_trials": expired_trials,
        "active_paid": active_paid,
        "unregistered_subs": unregistered_subs,
        "monthly_recurring_revenue": mrr,
        "mrr_formatted": f"₹{mrr:,.2f}",
        "plans": get_active_plans(db)
    }


def admin_list_users(
    db,
    search: str = "",
    status_filter: str = "",
    page: int = 1,
    limit: int = 50
) -> Dict[str, Any]:
    """Search and filter users with detailed subscription status and trial dates for Admin table."""
    users = db.query(User).all()
    subscriptions = db.query(UserSubscription).all()
    businesses = db.query(Business).all()

    sub_map = {s.user_id: s for s in subscriptions}
    biz_map = {b.id: b for b in businesses}

    now = get_utc_now()
    rows = []

    for u in users:
        # Search filter
        if search:
            q = search.lower().strip()
            uname = (u.name or "").lower()
            uemail = (u.email or "").lower()
            if q not in uname and q not in uemail:
                continue

        sub = sub_map.get(u.id)
        status = "NO_SUBSCRIPTION"
        plan_code = "none"
        trial_end_date = None
        period_end_date = None
        days_rem = 0

        if sub:
            # Dynamic expiry check for response consistency
            if sub.status == "TRIAL_ACTIVE" and sub.trial_end_date and now >= sub.trial_end_date:
                status = "TRIAL_EXPIRED"
            elif sub.status == "ACTIVE" and sub.current_period_end and now >= sub.current_period_end:
                status = "EXPIRED"
            else:
                status = sub.status

            plan_code = sub.plan_code
            trial_end_date = sub.trial_end_date
            period_end_date = sub.current_period_end

            target_end = trial_end_date if plan_code == "free_trial" else period_end_date
            if target_end and target_end > now:
                days_rem = (target_end - now).days
            else:
                days_rem = 0

        # Status filter
        if status_filter and status_filter != "ALL":
            if status != status_filter:
                continue

        rows.append({
            "user_id": u.id,
            "name": u.name or "Unnamed User",
            "email": u.email,
            "role": u.role or "user",
            "subscription_id": sub.id if sub else None,
            "status": status,
            "plan_code": plan_code,
            "days_remaining": days_rem,
            "trial_start_ist": format_to_ist_str(sub.trial_start_date) if sub else None,
            "trial_end_ist": format_to_ist_str(trial_end_date),
            "trial_end_iso": to_ist_iso(trial_end_date),
            "period_end_ist": format_to_ist_str(period_end_date),
            "created_at_ist": format_to_ist_str(u.created_at)
        })

    # Sort: active trials & expired first
    rows.sort(key=lambda x: (0 if "TRIAL" in x["status"] else (1 if x["status"] == "ACTIVE" else 2)))

    total_count = len(rows)
    start_idx = (page - 1) * limit
    paginated = rows[start_idx:start_idx + limit]

    return {
        "total": total_count,
        "page": page,
        "limit": limit,
        "users": paginated
    }


def admin_get_extensions_log(db, limit: int = 50) -> List[Dict[str, Any]]:
    """Return chronological audit log of company-controlled trial modifications."""
    logs = db.query(TrialExtensionHistory).order_by("-created_at").limit(limit).all()
    user_ids = {l.user_id for l in logs} | {l.admin_id for l in logs}
    users = db.query(User).filter(User.id.in_(list(user_ids))).all() if user_ids else []
    user_map = {u.id: u for u in users}

    results = []
    for l in logs:
        target_u = user_map.get(l.user_id)
        admin_u = user_map.get(l.admin_id)
        results.append({
            "id": l.id,
            "timestamp_ist": format_to_ist_str(l.created_at),
            "user_email": target_u.email if target_u else l.user_id,
            "user_name": target_u.name if target_u else "User",
            "admin_email": admin_u.email if admin_u else l.admin_id,
            "previous_end_ist": format_to_ist_str(l.previous_end_date),
            "new_end_ist": format_to_ist_str(l.new_end_date),
            "extension_days": l.extension_days,
            "reason": l.reason or "No reason specified"
        })
    return results


# =====================================================================
# CENTRALIZED ENTITLEMENTS & AI QUOTA MANAGEMENT
# =====================================================================

def _current_month_key() -> str:
    return get_ist_now().strftime("%Y-%m")


def get_plan_entitlements(db, plan_code: str) -> Dict[str, Any]:
    ensure_default_plans(db)
    plan = db.query(SubscriptionPlan).filter(SubscriptionPlan.code == plan_code).first()
    if plan:
        return _parse_entitlements(plan.code, plan.features_json)
    return dict(DEFAULT_PLAN_MATRIX.get(plan_code, DEFAULT_PLAN_MATRIX["starter_99"])["entitlements"])


def get_user_entitlements_and_quota(db, user: User) -> Dict[str, Any]:
    """
    Returns effective plan_code, status, entitlements dict, and live monthly AI usage quota.
    Admin users receive full enterprise entitlements.
    """
    month_key = _current_month_key()
    is_admin = getattr(user, "role", "") == "admin"

    if is_admin:
        plan_code = "business_4999"
        sub_status = "ACTIVE"
        ent = dict(DEFAULT_PLAN_MATRIX["business_4999"]["entitlements"])
        ent["ai_quota_monthly"] = 999999
    else:
        sub = get_user_subscription(db, user.id)
        if not sub or sub.status not in ["TRIAL_ACTIVE", "ACTIVE"]:
            plan_code = sub.plan_code if sub else "none"
            sub_status = sub.status if sub else "NONE"
            ent = {
                "modules": ["dashboard", "pos_billing"],  # Local basic billing stays accessible
                "ai_quota_monthly": 0,
                "ai_report_quota": 0,
                "max_dataset_mb": 5,
                "max_workbooks": 1,
                "max_seats": 1,
                "ai_tier": "none",
                "cross_module_ai": False,
                "advanced_automation": False,
                "priority_processing": False,
            }
        else:
            plan_code = sub.plan_code
            sub_status = sub.status
            ent = get_plan_entitlements(db, plan_code)

    used_logs = db.query(AIUsageLog).filter(
        AIUsageLog.user_id == str(user.id),
        AIUsageLog.month_key == month_key,
        AIUsageLog.status == "SUCCESS"
    ).all()
    used_count = len(used_logs)
    monthly_limit = int(ent.get("ai_quota_monthly", 0))
    remaining = max(0, monthly_limit - used_count)

    return {
        "plan_code": plan_code,
        "plan_name": DEFAULT_PLAN_MATRIX.get(plan_code, {}).get("name", plan_code),
        "status": sub_status,
        "entitlements": ent,
        "ai_usage": {
            "month_key": month_key,
            "used": used_count,
            "limit": monthly_limit,
            "remaining": remaining,
            "pct_used": round((used_count / monthly_limit) * 100, 1) if monthly_limit > 0 else 100.0,
            "tokens_used": sum(int(l.total_tokens or 0) for l in used_logs),
        },
    }


def check_module_access(db, user: User, module_key: str) -> Dict[str, Any]:
    """Checks whether user's active plan permits access to a specific VSS AI module."""
    info = get_user_entitlements_and_quota(db, user)
    if getattr(user, "role", "") == "admin":
        return {"allowed": True, **info}

    sub_status = info["status"]
    if sub_status not in ["TRIAL_ACTIVE", "ACTIVE"]:
        # Preserve basic local POS billing access even if subscription expired
        if module_key == "pos_billing":
            return {"allowed": True, **info}
        return {
            "allowed": False,
            "reason": "Subscription inactive or expired. Basic local records remain preserved; upgrade to resume this module.",
            "recommended_plan": "smart_499",
            **info,
        }

    modules = info["entitlements"].get("modules", [])
    if "*" in modules or module_key in modules:
        return {"allowed": True, **info}

    recommended = "smart_499"
    if module_key in ("cross_module_ai", "advanced_automation"):
        recommended = "pro_1999"

    return {
        "allowed": False,
        "reason": f"Your current '{info['plan_name']}' plan does not include '{module_key.replace('_', ' ').title()}'. Upgrade to Smart (₹499/mo) or higher to unlock it.",
        "recommended_plan": recommended,
        **info,
    }


def check_and_log_ai_quota(
    db,
    user: User,
    business_id: Optional[str],
    module: str,
    request_type: str = "chat",
    model_used: str = "local",
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    estimated_cost_usd: float = 0.0,
    check_only: bool = False,
) -> Dict[str, Any]:
    """
    Verifies both module entitlement and monthly AI quota.
    If check_only=False and allowed, logs usage into AIUsageLog.
    """
    info = get_user_entitlements_and_quota(db, user)
    is_admin = getattr(user, "role", "") == "admin"
    month_key = info["ai_usage"]["month_key"]

    if not is_admin:
        # 1. Subscription status check
        if info["status"] not in ["TRIAL_ACTIVE", "ACTIVE"]:
            return {
                "allowed": False,
                "code": "SUBSCRIPTION_EXPIRED",
                "message": "Your subscription or Free Trial is inactive. Please activate Starter (₹99/mo) or higher to use AI assistance.",
                "recommended_plan": "starter_99",
                **info,
            }

        # 2. Cross-module / module entitlement check
        ent = info["entitlements"]
        modules = ent.get("modules", [])
        if module == "cross_module" and not ent.get("cross_module_ai", False):
            return {
                "allowed": False,
                "code": "PLAN_UPGRADE_REQUIRED",
                "message": "Cross-Module AI Analysis requires Professional (₹1,999/mo) or Business Premium (₹4,999/mo).",
                "recommended_plan": "pro_1999",
                **info,
            }
        if "*" not in modules and module not in ("general", "dashboard", "cross_module") and module not in modules:
            return {
                "allowed": False,
                "code": "MODULE_NOT_IN_PLAN",
                "message": f"AI for '{module.replace('_', ' ').title()}' is not included in your {info['plan_name']} plan. Upgrade to Smart (₹499/mo) or higher.",
                "recommended_plan": "smart_499",
                **info,
            }

        # 3. Monthly AI quota check
        if info["ai_usage"]["remaining"] <= 0:
            db.add(AIUsageLog(
                id=str(uuid.uuid4()),
                user_id=str(user.id),
                business_id=str(business_id) if business_id else None,
                plan_code=info["plan_code"],
                module=module,
                request_type=request_type,
                model_used=model_used,
                status="BLOCKED_QUOTA",
                month_key=month_key,
                created_at=get_utc_now(),
            ))
            db.commit()
            return {
                "allowed": False,
                "code": "AI_QUOTA_EXHAUSTED",
                "message": f"Monthly AI quota ({info['ai_usage']['limit']} requests) exhausted on your {info['plan_name']} plan. Upgrade your plan to continue AI assistance; your normal business operations remain unaffected.",
                "recommended_plan": "pro_1999" if info["plan_code"] in ("starter_99", "smart_499") else "business_4999",
                **info,
            }

    if not check_only:
        total_tok = int(prompt_tokens or 0) + int(completion_tokens or 0)
        db.add(AIUsageLog(
            id=str(uuid.uuid4()),
            user_id=str(user.id),
            business_id=str(business_id) if business_id else None,
            plan_code=info["plan_code"],
            module=module,
            request_type=request_type,
            model_used=model_used,
            prompt_tokens=int(prompt_tokens or 0),
            completion_tokens=int(completion_tokens or 0),
            total_tokens=total_tok,
            estimated_cost_usd=float(estimated_cost_usd or 0.0),
            status="SUCCESS",
            month_key=month_key,
            created_at=get_utc_now(),
        ))
        db.commit()
        info["ai_usage"]["used"] += 1
        info["ai_usage"]["remaining"] = max(0, info["ai_usage"]["limit"] - info["ai_usage"]["used"])

    return {"allowed": True, **info}


def admin_assign_user_plan(
    db,
    admin_id: str,
    target_user_id: str,
    plan_code: str,
    duration_days: int = 30,
    reason: str = "Admin plan assignment"
) -> Dict[str, Any]:
    """Admin action to assign or switch any user's subscription plan cleanly with audit log."""
    ensure_default_plans(db)
    plan = db.query(SubscriptionPlan).filter(SubscriptionPlan.code == plan_code).first()
    if not plan:
        raise ValueError(f"Unknown plan code: {plan_code}")

    now = get_utc_now()
    sub = db.query(UserSubscription).filter(UserSubscription.user_id == str(target_user_id)).first()
    if not sub:
        sub = UserSubscription(
            id=str(uuid.uuid4()),
            user_id=str(target_user_id),
            plan_id=plan.id,
            plan_code=plan.code,
            status="TRIAL_ACTIVE" if plan.is_trial else "ACTIVE",
            trial_start_date=now if plan.is_trial else None,
            trial_end_date=(now + timedelta(days=duration_days)) if plan.is_trial else None,
            current_period_start=None if plan.is_trial else now,
            current_period_end=None if plan.is_trial else (now + timedelta(days=duration_days)),
            payment_method="admin_comp",
            created_at=now,
            updated_at=now,
        )
    else:
        sub.plan_id = plan.id
        sub.plan_code = plan.code
        sub.status = "TRIAL_ACTIVE" if plan.is_trial else "ACTIVE"
        if plan.is_trial:
            sub.trial_start_date = now
            sub.trial_end_date = now + timedelta(days=duration_days)
        else:
            sub.current_period_start = now
            sub.current_period_end = now + timedelta(days=duration_days)
        sub.payment_method = "admin_comp"
        sub.updated_at = now

    db.add(sub)
    db.add(AdminSubscriptionAction(
        id=str(uuid.uuid4()),
        admin_id=str(admin_id),
        action_type="assign_plan",
        target_user_id=str(target_user_id),
        details_json=json.dumps({"plan_code": plan.code, "duration_days": duration_days, "reason": reason}),
        created_at=now,
    ))
    db.commit()
    db.refresh(sub)

    return {
        "success": True,
        "message": f"Assigned '{plan.name}' plan to user for {duration_days} days.",
        "subscription": format_subscription_response(sub),
    }


def get_admin_ai_usage_metrics(db) -> Dict[str, Any]:
    """Aggregates monthly AI usage, blocked quota events, module breakdown, and estimated costs."""
    month_key = _current_month_key()
    logs = db.query(AIUsageLog).filter(AIUsageLog.month_key == month_key).all()
    by_plan: Dict[str, int] = {}
    by_module: Dict[str, int] = {}
    total_tokens = 0
    total_cost_usd = 0.0
    blocked_count = 0

    for l in logs:
        if l.status == "SUCCESS":
            by_plan[l.plan_code] = by_plan.get(l.plan_code, 0) + 1
            by_module[l.module] = by_module.get(l.module, 0) + 1
            total_tokens += int(l.total_tokens or 0)
            total_cost_usd += float(l.estimated_cost_usd or 0.0)
        elif l.status in ("BLOCKED_QUOTA", "BLOCKED_PLAN"):
            blocked_count += 1

    return {
        "month_key": month_key,
        "total_ai_requests": sum(by_plan.values()),
        "blocked_requests": blocked_count,
        "total_tokens": total_tokens,
        "estimated_cost_usd": round(total_cost_usd, 4),
        "by_plan": by_plan,
        "by_module": by_module,
    }


def redeem_tester_code(
    db,
    user_id: str,
    code: str,
    plan_code: str = "business_4999",
    business_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Validates tester promo code on the backend and activates the requested tier
    for free QA/feature testing (supports switching between 99, 499, 1999, 4999).
    """
    expected_code = os.getenv("TESTER_PROMO_CODE", "Ayushpanwerisgay")
    if not code or code.strip() != expected_code:
        raise ValueError("Invalid tester activation code.")

    ensure_default_plans(db)
    target_code = plan_code if plan_code in DEFAULT_PLAN_MATRIX else "business_4999"
    plan = db.query(SubscriptionPlan).filter(SubscriptionPlan.code == target_code).first()
    if not plan:
        raise ValueError(f"Plan '{target_code}' not found.")

    now = get_utc_now()
    period_end = now + timedelta(days=365)

    subs = db.query(UserSubscription).filter(UserSubscription.user_id == str(user_id)).all()
    sub = max(subs, key=lambda s: s.created_at or datetime.min) if subs else None

    if not sub:
        sub = UserSubscription(
            id=str(uuid.uuid4()),
            user_id=str(user_id),
            business_id=str(business_id) if business_id else None,
            plan_id=plan.id,
            plan_code=plan.code,
            status="ACTIVE",
            current_period_start=now,
            current_period_end=period_end,
            payment_method="tester_code",
            last_payment_id=f"TESTER-{uuid.uuid4().hex[:8].upper()}",
            auto_renew=False,
            created_at=now,
            updated_at=now,
        )
    else:
        sub.plan_id = plan.id
        sub.plan_code = plan.code
        sub.status = "ACTIVE"
        sub.current_period_start = now
        sub.current_period_end = period_end
        sub.payment_method = "tester_code"
        sub.last_payment_id = f"TESTER-{uuid.uuid4().hex[:8].upper()}"
        sub.auto_renew = False
        sub.updated_at = now

    db.add(sub)
    db.commit()
    db.refresh(sub)

    return {
        "success": True,
        "message": f"Tester Code accepted! '{plan.name}' plan (₹{int(plan.price_inr)}/mo tier) is now active for testing.",
        "subscription": format_subscription_response(sub),
    }
