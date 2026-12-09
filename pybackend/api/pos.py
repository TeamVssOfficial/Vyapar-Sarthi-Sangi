"""
Vyapar Billing & Smart POS API
Smart Billing. Automatic Inventory. Digital Orders.
"""
from fastapi import APIRouter, HTTPException, Depends, UploadFile, File, Form, Query, Request, Response, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from pathlib import Path
import uuid
import json
import re
import io
import asyncio
import urllib.parse
import httpx
import pandas as pd
from sqlalchemy.orm import Session

from database.connection import get_db
from database.models import (
    User, Business, Dataset, Workbook, AuditLog,
    POSBusinessSettings, POSProduct, POSCustomer, POSBill,
    POSStockMovement, POSPaymentRecord, POSExcelSyncHistory,
    POSRestaurantMenuItem, POSOrder
)
from auth.dependencies import get_current_user, get_current_business
from config import settings
from api.datasets import load_dataset_df
from engines.reports.pos_invoice_pdf import generate_pos_invoice_pdf, generate_qr_svg

router = APIRouter(prefix="/api/pos", tags=["Vyapar Billing & Smart POS"])

POS_IMAGES_DIR = settings.STORAGE_DIR / "pos_images"
POS_INVOICES_DIR = settings.STORAGE_DIR / "pos_invoices"
POS_IMAGES_DIR.mkdir(parents=True, exist_ok=True)
POS_INVOICES_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}

# Column auto-detection synonyms for Excel/CSV product import
COLUMN_SYNONYMS = {
    "name": ["product name", "product", "item name", "item", "product title", "title", "name", "sku name", "description_short"],
    "image_url": ["image", "image url", "product image", "image path", "photo", "img", "picture", "thumbnail", "image_url"],
    "sku": ["sku", "product code", "item code", "code", "sku code", "part no"],
    "barcode": ["barcode", "ean", "upc", "gtin", "scan code"],
    "category": ["category", "cat", "group", "department", "product category", "type"],
    "brand": ["brand", "manufacturer", "make", "company"],
    "purchase_price": ["purchase price", "cost", "cost price", "buy price", "purchase rate", "cp", "unit cost"],
    "selling_price": ["selling price", "selling rate", "sale price", "price", "rate", "sp", "unit price", "amount"],
    "mrp": ["mrp", "max retail price", "list price"],
    "current_stock": ["available quantity", "quantity", "qty", "stock", "available stock", "current stock", "opening stock", "balance qty"],
    "unit": ["unit", "uom", "measure", "pack"],
    "description": ["description", "desc", "details", "notes", "remarks"],
    "supplier_name": ["supplier", "supplier name", "vendor", "vendor name", "distributor"],
    "tax_rate": ["tax", "gst", "tax rate", "gst %", "tax %"]
}


def _safe_float(val: Any, default: float = 0.0) -> float:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return default
    try:
        s = re.sub(r"(?i)₹|rs\.?|inr|/-|,", "", str(val)).strip()
        if not s or s.lower() in ("nan", "none", "null", "-", "na", "nil"):
            return default
        return float(s)
    except Exception:
        return default


def _safe_str(val: Any, default: str = "") -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return default
    s = str(val).strip()
    return default if s.lower() in ("nan", "none", "null") else s


def _get_or_create_pos_settings(db: Session, business: Business) -> POSBusinessSettings:
    s = db.query(POSBusinessSettings).filter(POSBusinessSettings.business_id == business.id).first()
    if not s:
        s = POSBusinessSettings(
            business_id=business.id,
            business_display_name=business.name,
            default_tax_rate=0.0,
            allow_negative_stock=False,
            restaurant_mode_enabled=True
        )
        db.add(s)
        db.commit()
        db.refresh(s)
    return s


def _sync_product_to_inventory_json(business_id: str, product: POSProduct, movement: Optional[POSStockMovement] = None):
    """Best-effort sync with existing Inventory Studio JSON store so both modules stay aligned."""
    try:
        from api.inventory import _get_store, _save_store
        store = _get_store(business_id)
        prods = store.setdefault("products", [])
        sku_key = (product.sku or product.id).lower()
        found = None
        for p in prods:
            if p.get("id") == product.id or (product.sku and str(p.get("sku", "")).lower() == sku_key):
                found = p
                break
        stock_int = int(round(product.current_stock or 0))
        thresh = max(1, int(round(product.reorder_threshold or 10)))
        status_label = "CRITICAL_LOW" if stock_int <= max(1, thresh // 2) else ("LOW_STOCK" if stock_int <= thresh else "HEALTHY")
        if found:
            found["name"] = product.name
            found["category"] = product.category or "General Merchandise"
            found["current_stock"] = stock_int
            found["reorder_threshold"] = thresh
            found["unit_cost"] = float(product.purchase_price or product.selling_price or 0)
            found["supplier"] = product.supplier_name or found.get("supplier", "Primary Supplier")
            found["status"] = status_label
        else:
            prods.append({
                "id": product.id,
                "name": product.name,
                "sku": product.sku or f"SKU-{product.id[:6].upper()}",
                "category": product.category or "General Merchandise",
                "current_stock": stock_int,
                "reorder_threshold": thresh,
                "unit_cost": float(product.purchase_price or product.selling_price or 0),
                "supplier": product.supplier_name or "Primary Supplier",
                "status": status_label
            })
        if movement is not None:
            movs = store.setdefault("movements", [])
            movs.insert(0, {
                "id": movement.id,
                "product_id": product.id,
                "product_name": product.name,
                "type": "IN" if movement.quantity_delta >= 0 else "OUT",
                "quantity": abs(int(round(movement.quantity_delta))),
                "reason": movement.reason or movement.movement_type,
                "previous_stock": int(round(movement.previous_qty)),
                "new_stock": int(round(movement.new_qty)),
                "timestamp": datetime.utcnow().timestamp(),
                "date": datetime.utcnow().strftime("%Y-%m-%d %H:%M")
            })
            store["movements"] = movs[:200]
        _save_store(business_id, store)
    except Exception:
        pass


def _record_finance_income(business_id: str, amount: float, description: str, category: str = "POS Sales"):
    """Best-effort sync of realized offline POS payments to Finance Studio ledger."""
    if amount <= 0:
        return
    try:
        from api.finance import _get_finance_store
        store = _get_finance_store(business_id)
        entries = store.setdefault("entries", [])
        entries.insert(0, {
            "id": f"pos-{uuid.uuid4().hex[:8]}",
            "type": "INCOME",
            "category": category,
            "amount": float(amount),
            "description": description,
            "account": "Shop Counter / Offline",
            "timestamp": datetime.utcnow().timestamp(),
            "date": datetime.utcnow().strftime("%Y-%m-%d")
        })
    except Exception:
        pass


def _serialize_product(p: POSProduct) -> dict:
    thresh = p.reorder_threshold if p.reorder_threshold is not None else 10.0
    is_low = (p.current_stock or 0) <= thresh
    return {
        "id": p.id,
        "business_id": p.business_id,
        "name": p.name,
        "sku": p.sku or "",
        "barcode": p.barcode or "",
        "category": p.category or "General Merchandise",
        "brand": p.brand or "",
        "purchase_price": float(p.purchase_price or 0),
        "selling_price": float(p.selling_price or 0),
        "mrp": float(p.mrp or 0),
        "tax_rate": float(p.tax_rate or 0),
        "current_stock": float(p.current_stock or 0),
        "reorder_threshold": float(thresh),
        "unit": p.unit or "pcs",
        "description": p.description or "",
        "supplier_name": p.supplier_name or "",
        "image_url": p.image_url or "",
        "image_source": p.image_source or "none",
        "source_type": p.source_type or "manual",
        "is_active": bool(p.is_active if p.is_active is not None else True),
        "is_low_stock": is_low,
        "sales_count": int(p.sales_count or 0),
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


def _auto_detect_columns(columns: List[str]) -> Dict[str, Optional[str]]:
    mapping: Dict[str, Optional[str]] = {k: None for k in COLUMN_SYNONYMS}
    col_lower = {c: str(c).strip().lower() for c in columns}

    # First pass: exact matches
    used_cols = set()
    for field, synonyms in COLUMN_SYNONYMS.items():
        for col, cl in col_lower.items():
            if col in used_cols:
                continue
            if cl in synonyms:
                mapping[field] = col
                used_cols.add(col)
                break

    # Second pass: substring contains matches (never match Unnamed index columns!)
    for field, synonyms in COLUMN_SYNONYMS.items():
        if mapping[field]:
            continue
        for col, cl in col_lower.items():
            if col in used_cols or cl.startswith("unnamed:"):
                continue
            if any(syn in cl for syn in synonyms):
                mapping[field] = col
                used_cols.add(col)
                break

    return mapping


# =====================================================================
# 1. POS SETTINGS & DASHBOARD SUMMARY
# =====================================================================

class POSSettingsUpdate(BaseModel):
    business_display_name: Optional[str] = None
    gstin: Optional[str] = None
    address: Optional[str] = None
    phone: Optional[str] = None
    default_tax_rate: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    allow_negative_stock: Optional[bool] = None
    restaurant_mode_enabled: Optional[bool] = None


@router.get("/settings")
def get_pos_settings(
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    s = _get_or_create_pos_settings(db, business)
    return {
        "business_id": s.business_id,
        "business_display_name": s.business_display_name or business.name,
        "logo_url": s.logo_url or "",
        "gstin": s.gstin or "",
        "address": s.address or "",
        "phone": s.phone or "",
        "default_tax_rate": float(s.default_tax_rate or 0),
        "allow_negative_stock": bool(s.allow_negative_stock),
        "restaurant_mode_enabled": bool(s.restaurant_mode_enabled if s.restaurant_mode_enabled is not None else True),
    }


@router.put("/settings")
def update_pos_settings(
    req: POSSettingsUpdate,
    user: User = Depends(get_current_user),
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    s = _get_or_create_pos_settings(db, business)
    if req.business_display_name is not None:
        s.business_display_name = req.business_display_name.strip()
    if req.gstin is not None:
        s.gstin = req.gstin.strip()
    if req.address is not None:
        s.address = req.address.strip()
    if req.phone is not None:
        s.phone = req.phone.strip()
    if req.default_tax_rate is not None:
        s.default_tax_rate = float(req.default_tax_rate)
    if req.allow_negative_stock is not None:
        s.allow_negative_stock = bool(req.allow_negative_stock)
    if req.restaurant_mode_enabled is not None:
        s.restaurant_mode_enabled = bool(req.restaurant_mode_enabled)
    s.updated_at = datetime.utcnow()
    db.add(s)
    db.add(AuditLog(user_id=user.id, business_id=business.id, action="pos_settings_updated", details="Updated POS business settings"))
    db.commit()
    return get_pos_settings(business=business, db=db)


@router.get("/dashboard")
def get_pos_dashboard(
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    products = db.query(POSProduct).filter(POSProduct.business_id == business.id).all()
    bills = db.query(POSBill).filter(POSBill.business_id == business.id).all()
    customers = db.query(POSCustomer).filter(POSCustomer.business_id == business.id).all()
    orders = db.query(POSOrder).filter(POSOrder.business_id == business.id).all()

    today_str = datetime.utcnow().strftime("%Y-%m-%d")
    active_bills = [b for b in bills if b.bill_status == "CONFIRMED"]
    sales_today = sum(float(b.grand_total or 0) for b in active_bills if b.created_at and b.created_at.strftime("%Y-%m-%d") == today_str)
    total_revenue = sum(float(b.grand_total or 0) for b in active_bills)
    pending_payments = sum(float(b.balance_due or 0) for b in active_bills if b.payment_status in ("UNPAID", "PARTIALLY_PAID"))

    low_stock_products = [
        _serialize_product(p) for p in products
        if (p.is_active is None or p.is_active) and (p.current_stock or 0) <= (p.reorder_threshold or 10.0)
    ]
    new_orders_count = sum(1 for o in orders if o.status in ("NEW", "ACCEPTED", "PREPARING"))

    # Category-wise revenue breakdown for BI integration
    cat_rev: Dict[str, float] = {}
    prod_cat_map = {p.id: (p.category or "General Merchandise") for p in products}
    for b in active_bills:
        try:
            items = json.loads(b.items_json or "[]")
            for it in items:
                cat = prod_cat_map.get(it.get("product_id"), "General Merchandise")
                cat_rev[cat] = cat_rev.get(cat, 0.0) + float(it.get("line_total", 0))
        except Exception:
            pass

    recent_bills = sorted(bills, key=lambda x: x.created_at or datetime.min, reverse=True)[:10]
    best_sellers = sorted([p for p in products if p.is_active is not False], key=lambda x: x.sales_count or 0, reverse=True)[:6]

    return {
        "sales_today": round(sales_today, 2),
        "total_revenue": round(total_revenue, 2),
        "pending_payments": round(pending_payments, 2),
        "total_products": len(products),
        "total_customers": len(customers),
        "total_bills": len(active_bills),
        "low_stock_count": len(low_stock_products),
        "low_stock_alerts": low_stock_products[:10],
        "active_qr_orders": new_orders_count,
        "best_sellers": [_serialize_product(p) for p in best_sellers],
        "category_revenue": [{"category": k, "revenue": round(v, 2)} for k, v in sorted(cat_rev.items(), key=lambda x: x[1], reverse=True)],
        "recent_bills": [
            {
                "id": b.id,
                "bill_number": b.bill_number,
                "customer_name": b.customer_name,
                "grand_total": float(b.grand_total or 0),
                "payment_status": b.payment_status,
                "bill_status": b.bill_status,
                "created_at": b.created_at.isoformat() if b.created_at else None
            } for b in recent_bills
        ]
    }


# =====================================================================
# 2. PRODUCT CATALOGUE, IMAGES & MANUAL MANAGEMENT
# =====================================================================

class POSProductCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    sku: Optional[str] = None
    barcode: Optional[str] = None
    category: Optional[str] = "General Merchandise"
    brand: Optional[str] = None
    purchase_price: float = Field(default=0.0, ge=0.0)
    selling_price: float = Field(ge=0.0)
    mrp: float = Field(default=0.0, ge=0.0)
    tax_rate: float = Field(default=0.0, ge=0.0, le=100.0)
    current_stock: float = Field(default=0.0, ge=0.0)
    reorder_threshold: float = Field(default=10.0, ge=0.0)
    unit: Optional[str] = "pcs"
    description: Optional[str] = None
    supplier_name: Optional[str] = None
    image_url: Optional[str] = None


class POSProductUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    sku: Optional[str] = None
    barcode: Optional[str] = None
    category: Optional[str] = None
    brand: Optional[str] = None
    purchase_price: Optional[float] = Field(default=None, ge=0.0)
    selling_price: Optional[float] = Field(default=None, ge=0.0)
    mrp: Optional[float] = Field(default=None, ge=0.0)
    tax_rate: Optional[float] = Field(default=None, ge=0.0, le=100.0)
    current_stock: Optional[float] = Field(default=None, ge=0.0)
    reorder_threshold: Optional[float] = Field(default=None, ge=0.0)
    unit: Optional[str] = None
    description: Optional[str] = None
    supplier_name: Optional[str] = None
    image_url: Optional[str] = None
    is_active: Optional[bool] = None


@router.get("/products")
def list_pos_products(
    search: Optional[str] = None,
    category: Optional[str] = None,
    include_inactive: bool = False,
    low_stock_only: bool = False,
    sort_by: str = "recent",
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    q = db.query(POSProduct).filter(POSProduct.business_id == business.id)
    products = q.all()

    if not include_inactive:
        products = [p for p in products if p.is_active is not False]

    if category and category != "ALL":
        products = [p for p in products if (p.category or "").lower() == category.lower()]

    if search and search.strip():
        term = search.strip().lower()
        products = [
            p for p in products
            if term in (p.name or "").lower()
            or term in (p.sku or "").lower()
            or term in (p.barcode or "").lower()
            or term in (p.category or "").lower()
        ]

    if low_stock_only:
        products = [p for p in products if (p.current_stock or 0) <= (p.reorder_threshold or 10.0)]

    if sort_by == "frequently_sold":
        products.sort(key=lambda x: x.sales_count or 0, reverse=True)
    elif sort_by == "name":
        products.sort(key=lambda x: (x.name or "").lower())
    else:
        products.sort(key=lambda x: x.created_at or datetime.min, reverse=True)

    categories = sorted(list({p.category or "General Merchandise" for p in db.query(POSProduct).filter(POSProduct.business_id == business.id).all()}))

    return {
        "products": [_serialize_product(p) for p in products],
        "categories": categories,
        "total": len(products)
    }


@router.post("/products", status_code=status.HTTP_201_CREATED)
def create_pos_product(
    req: POSProductCreate,
    user: User = Depends(get_current_user),
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    sku_val = req.sku.strip() if req.sku else f"SKU-{uuid.uuid4().hex[:6].upper()}"
    if req.sku:
        existing = db.query(POSProduct).filter(
            POSProduct.business_id == business.id,
            POSProduct.sku == sku_val
        ).first()
        if existing:
            raise HTTPException(status_code=400, detail=f"Product with SKU '{sku_val}' already exists.")

    prod = POSProduct(
        business_id=business.id,
        user_id=user.id,
        name=req.name.strip(),
        sku=sku_val,
        barcode=req.barcode.strip() if req.barcode else None,
        category=(req.category or "General Merchandise").strip(),
        brand=req.brand.strip() if req.brand else None,
        purchase_price=float(req.purchase_price),
        selling_price=float(req.selling_price),
        mrp=float(req.mrp or req.selling_price),
        tax_rate=float(req.tax_rate),
        current_stock=float(req.current_stock),
        reorder_threshold=float(req.reorder_threshold),
        unit=(req.unit or "pcs").strip(),
        description=req.description,
        supplier_name=req.supplier_name,
        image_url=req.image_url.strip() if req.image_url else None,
        image_source="database" if req.image_url else "none",
        source_type="manual",
        is_active=True
    )
    db.add(prod)
    db.commit()
    db.refresh(prod)

    mov = None
    if prod.current_stock > 0:
        mov = POSStockMovement(
            business_id=business.id,
            product_id=prod.id,
            product_name=prod.name,
            sku=prod.sku,
            movement_type="MANUAL_IN",
            quantity_delta=float(prod.current_stock),
            previous_qty=0.0,
            new_qty=float(prod.current_stock),
            reference_id=prod.id,
            reason="Initial opening stock on product creation",
            performed_by_id=user.id,
            performed_by_name=user.name
        )
        db.add(mov)
        db.commit()

    _sync_product_to_inventory_json(business.id, prod, mov)
    return _serialize_product(prod)


@router.put("/products/{product_id}")
def update_pos_product(
    product_id: str,
    req: POSProductUpdate,
    user: User = Depends(get_current_user),
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    prod = db.query(POSProduct).filter(POSProduct.id == product_id, POSProduct.business_id == business.id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found")

    if req.name is not None:
        prod.name = req.name.strip()
    if req.sku is not None:
        prod.sku = req.sku.strip()
    if req.barcode is not None:
        prod.barcode = req.barcode.strip()
    if req.category is not None:
        prod.category = req.category.strip()
    if req.brand is not None:
        prod.brand = req.brand.strip()
    if req.purchase_price is not None:
        prod.purchase_price = float(req.purchase_price)
    if req.selling_price is not None:
        prod.selling_price = float(req.selling_price)
    if req.mrp is not None:
        prod.mrp = float(req.mrp)
    if req.tax_rate is not None:
        prod.tax_rate = float(req.tax_rate)
    if req.reorder_threshold is not None:
        prod.reorder_threshold = float(req.reorder_threshold)
    if req.unit is not None:
        prod.unit = req.unit.strip()
    if req.description is not None:
        prod.description = req.description
    if req.supplier_name is not None:
        prod.supplier_name = req.supplier_name
    if req.image_url is not None:
        prod.image_url = req.image_url.strip()
        if prod.image_url:
            prod.image_source = "database"
    if req.is_active is not None:
        prod.is_active = bool(req.is_active)

    mov = None
    if req.current_stock is not None and float(req.current_stock) != float(prod.current_stock or 0):
        prev_q = float(prod.current_stock or 0)
        new_q = float(req.current_stock)
        delta = new_q - prev_q
        prod.current_stock = new_q
        mov = POSStockMovement(
            business_id=business.id,
            product_id=prod.id,
            product_name=prod.name,
            sku=prod.sku,
            movement_type="ADJUSTMENT",
            quantity_delta=delta,
            previous_qty=prev_q,
            new_qty=new_q,
            reference_id=prod.id,
            reason="Manual product stock edit",
            performed_by_id=user.id,
            performed_by_name=user.name
        )
        db.add(mov)

    prod.updated_at = datetime.utcnow()
    db.add(prod)
    db.add(AuditLog(user_id=user.id, business_id=business.id, action="pos_product_updated", details=f"Updated product '{prod.name}'"))
    db.commit()
    db.refresh(prod)

    _sync_product_to_inventory_json(business.id, prod, mov)
    return _serialize_product(prod)


@router.delete("/products/{product_id}")
def delete_pos_product(
    product_id: str,
    user: User = Depends(get_current_user),
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    prod = db.query(POSProduct).filter(POSProduct.id == product_id, POSProduct.business_id == business.id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found")
    name = prod.name
    db.delete(prod)
    db.add(AuditLog(user_id=user.id, business_id=business.id, action="pos_product_deleted", details=f"Deleted product '{name}' ({product_id})"))
    db.commit()
    return {"message": f"Product '{name}' deleted successfully"}


@router.post("/products/reset")
def reset_all_pos_products(
    user: User = Depends(get_current_user),
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    """Clears all POS products and stock movements for this workspace so fresh data can be synced."""
    prods = db.query(POSProduct).filter(POSProduct.business_id == business.id).all()
    count = len(prods)
    for p in prods:
        db.delete(p)
    movs = db.query(POSStockMovement).filter(POSStockMovement.business_id == business.id).all()
    for m in movs:
        db.delete(m)

    # Also clear Inventory Studio JSON store
    try:
        from api.inventory import _INVENTORY_STORES, _save_store
        _INVENTORY_STORES[business.id] = {"products": [], "movements": []}
        _save_store(business.id)
    except Exception:
        pass

    db.add(AuditLog(user_id=user.id, business_id=business.id, action="pos_products_reset", details=f"Reset all {count} POS products & stock history"))
    db.commit()
    return {"message": f"Reset complete: cleared {count} products. Ready to sync fresh data!", "cleared_count": count}


_VEHICLE_HINTS = {
    "bmw", "bentley", "datsun", "maruti", "suzuki", "hyundai", "tata", "honda", "toyota",
    "mahindra", "kia", "audi", "mercedes", "ford", "skoda", "renault", "nissan", "volkswagen",
    "jeep", "jaguar", "volvo", "mg", "porsche", "lexus", "dealer", "individual", "car"
}


async def _lookup_online_product_image(
    client: httpx.AsyncClient,
    product_name: str,
    category: str = "",
    brand: str = ""
) -> Optional[str]:
    """Searches TheMealDB Ingredients CDN and Bing Photo Search (non-Wikipedia) for an accurate product image."""
    clean_name = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', (product_name or "").strip())
    clean_name = re.sub(r'[_-]+', ' ', clean_name).strip()
    if not clean_name:
        return None

    combined_low = f"{clean_name} {category} {brand}".lower()
    is_vehicle = any(w in combined_low.split() or w in combined_low for w in _VEHICLE_HINTS)

    # 1. For non-vehicles, try TheMealDB Ingredients CDN (clean food/grocery PNGs)
    if not is_vehicle:
        try:
            ing_url = f"https://www.themealdb.com/images/ingredients/{urllib.parse.quote(clean_name)}-Small.png"
            r1 = await client.head(ing_url, timeout=4.0)
            if r1.status_code == 200:
                return ing_url
        except Exception:
            pass

    # 2. Bing Photo Search (strictly photo-photo filter; vehicle queries include 'car' for exact model photos)
    search_q = f"{clean_name} car" if is_vehicle else f"{clean_name} product"
    try:
        b_resp = await client.get(
            "https://www.bing.com/images/search",
            params={"q": search_q, "first": 1, "qft": "+filterui:photo-photo"},
            timeout=6.0,
        )
        if b_resp.status_code == 200:
            turl_match = re.search(r'turl&quot;:&quot;(https?://[^&]+?)&quot;', b_resp.text)
            if turl_match:
                return turl_match.group(1)
            murl_match = re.search(r'murl&quot;:&quot;(https?://[^&]+?)&quot;', b_resp.text)
            if murl_match:
                return murl_match.group(1)
    except Exception:
        pass

    return None


@router.post("/products/auto-fetch-images")
async def auto_fetch_pos_product_images(
    limit: int = Query(50, ge=1, le=200),
    refresh_online: bool = Query(False),
    user: User = Depends(get_current_user),
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    """Automatically searches online for accurate product images for POS products missing images (or refreshing online_lookup)."""
    prods = (
        db.query(POSProduct)
        .filter(POSProduct.business_id == business.id, POSProduct.is_active == True)
        .all()
    )
    if refresh_online:
        targets = [p for p in prods if not (p.image_url or "").strip() or p.image_source == "online_lookup"][:limit]
    else:
        targets = [p for p in prods if not (p.image_url or "").strip()][:limit]

    if not targets:
        return {
            "message": "All active products already have images.",
            "checked_count": 0,
            "updated_count": 0,
        }

    sem = asyncio.Semaphore(5)

    async def _fetch_one(client: httpx.AsyncClient, prod: POSProduct):
        async with sem:
            url = await _lookup_online_product_image(client, prod.name, prod.category or "", prod.brand or "")
            return prod, url

    updated_count = 0
    async with httpx.AsyncClient(
        timeout=10.0,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"},
        follow_redirects=True,
    ) as client:
        results = await asyncio.gather(*[_fetch_one(client, p) for p in targets])
        for prod, img_url in results:
            if img_url:
                prod.image_url = img_url
                prod.image_source = "online_lookup"
                prod.updated_at = datetime.utcnow()
                db.add(prod)
                updated_count += 1

    if updated_count > 0:
        db.add(AuditLog(
            user_id=user.id,
            business_id=business.id,
            action="pos_auto_fetch_images",
            details=f"Auto-fetched online images for {updated_count}/{len(targets)} POS products",
        ))
        db.commit()

    return {
        "message": f"Fetched accurate online images for {updated_count} out of {len(targets)} products.",
        "checked_count": len(targets),
        "updated_count": updated_count,
    }


@router.post("/products/{product_id}/image")
async def upload_product_image(
    product_id: str,
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    prod = db.query(POSProduct).filter(POSProduct.id == product_id, POSProduct.business_id == business.id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found")

    ext = Path(file.filename or "img.png").suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTS:
        raise HTTPException(status_code=400, detail="Unsupported image format. Allowed: PNG, JPG, JPEG, WEBP, GIF.")

    content = await file.read()
    await file.close()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image size exceeds 5MB limit.")

    biz_dir = POS_IMAGES_DIR / business.id
    biz_dir.mkdir(parents=True, exist_ok=True)
    fname = f"{product_id}_{uuid.uuid4().hex[:8]}{ext}"
    (biz_dir / fname).write_bytes(content)

    img_url = f"/api/pos/images/{business.id}/{fname}"
    prod.image_url = img_url
    prod.image_source = "upload"
    prod.updated_at = datetime.utcnow()
    db.add(prod)
    db.commit()
    db.refresh(prod)

    return {"image_url": img_url, "product": _serialize_product(prod)}


@router.get("/images/{business_id}/{filename}")
def serve_pos_image(business_id: str, filename: str):
    safe_name = Path(filename).name
    target = POS_IMAGES_DIR / business_id / safe_name
    if not target.is_file():
        raise HTTPException(status_code=404, detail="Image not found")
    return FileResponse(path=str(target))


@router.post("/products/sync-from-inventory")
def sync_from_existing_inventory(
    user: User = Depends(get_current_user),
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    from api.inventory import _get_store
    store = _get_store(business.id)
    inv_products = store.get("products", [])
    imported = 0
    updated = 0
    for item in inv_products:
        sku = str(item.get("sku", "")).strip()
        name = str(item.get("name", "")).strip()
        if not name:
            continue
        existing = None
        if sku:
            existing = db.query(POSProduct).filter(POSProduct.business_id == business.id, POSProduct.sku == sku).first()
        if not existing:
            existing = db.query(POSProduct).filter(POSProduct.business_id == business.id, POSProduct.name == name).first()
        if existing:
            existing.category = item.get("category") or existing.category
            existing.supplier_name = item.get("supplier") or existing.supplier_name
            if not existing.selling_price:
                existing.selling_price = float(item.get("unit_cost", 0)) * 1.2
            db.add(existing)
            updated += 1
        else:
            unit_cost = float(item.get("unit_cost", 0))
            p = POSProduct(
                business_id=business.id,
                user_id=user.id,
                name=name,
                sku=sku or f"INV-{uuid.uuid4().hex[:6].upper()}",
                category=item.get("category", "General Merchandise"),
                purchase_price=unit_cost,
                selling_price=round(unit_cost * 1.2, 2) if unit_cost > 0 else 100.0,
                current_stock=float(item.get("current_stock", 0)),
                reorder_threshold=float(item.get("reorder_threshold", 10)),
                supplier_name=item.get("supplier"),
                source_type="inventory",
                is_active=True
            )
            db.add(p)
            imported += 1
    db.commit()
    return {"message": f"Synced from Inventory Studio: {imported} imported, {updated} updated.", "imported": imported, "updated": updated}


# =====================================================================
# 3. EXCEL / WORKBOOK PRODUCT IMPORT & SMART SYNCHRONIZATION
# =====================================================================

def _normalize_basket_df_if_needed(df: pd.DataFrame) -> pd.DataFrame:
    """
    Detects Market-Basket / Multi-Column Transaction CSVs (e.g. headers 0,1,2..21 with
    Bread, Honey, Bacon, Milk... spread across sparse columns) and melts them into
    a clean, deduplicated Product Catalogue DataFrame.
    """
    if df is None or df.empty:
        return df
    cols_str = [str(c).strip() for c in df.columns]
    numeric_or_item = sum(1 for c in cols_str if c.isdigit() or c.lower().startswith(("item", "col_", "unnamed")))
    if len(cols_str) >= 3 and numeric_or_item >= max(3, int(len(cols_str) * 0.7)):
        counts: Dict[str, int] = {}
        for col in df.columns:
            vals = df[col].dropna().astype(str).str.strip()
            for v in vals:
                if not v or v.lower() in {"nan", "none", "null", "n/a", ""}:
                    continue
                counts[v] = counts.get(v, 0) + 1
        if counts:
            rows = []
            for idx, (name, freq) in enumerate(sorted(counts.items(), key=lambda x: x[1], reverse=True)):
                clean_code = "".join(ch for ch in name if ch.isalnum())[:4].upper() or "SKU"
                rows.append({
                    "Product Name": name,
                    "SKU": f"SKU-{clean_code}-{idx + 101}",
                    "Category": "Grocery & General",
                    "Available Quantity": max(10, freq),
                    "Selling Price": 100.0
                })
            return pd.DataFrame(rows)
    return df


def _load_dataframe_from_pos_source(
    db: Session,
    business_id: str,
    dataset_id: Optional[str] = None,
    workbook_id: Optional[str] = None,
    sheet_name: Optional[str] = None,
    file_bytes: Optional[bytes] = None,
    filename: Optional[str] = None
):
    worksheets = []
    source_label = filename or "Excel Import"

    if file_bytes is not None:
        ext = Path(filename or "upload.xlsx").suffix.lower()
        if ext in (".xlsx", ".xls"):
            xl = pd.ExcelFile(io.BytesIO(file_bytes))
            worksheets = xl.sheet_names
            chosen_sheet = sheet_name if sheet_name in worksheets else worksheets[0]
            df = xl.parse(chosen_sheet)
        else:
            worksheets = ["Sheet1"]
            chosen_sheet = "Sheet1"
            df = pd.read_csv(io.BytesIO(file_bytes), on_bad_lines="skip")
        return _normalize_basket_df_if_needed(df), worksheets, chosen_sheet, source_label

    if dataset_id:
        ds = db.query(Dataset).filter(Dataset.id == dataset_id, Dataset.business_id == business_id).first()
        if not ds:
            raise HTTPException(status_code=404, detail="Dataset not found")
        df = load_dataset_df(ds.file_path, original_filename=ds.filename)
        return _normalize_basket_df_if_needed(df), ["Sheet1"], "Sheet1", ds.name

    if workbook_id:
        wb = db.query(Workbook).filter(Workbook.id == workbook_id, Workbook.business_id == business_id).first()
        if not wb:
            raise HTTPException(status_code=404, detail="Workbook not found")
        sheets = json.loads(wb.sheets_json or "[]")
        worksheets = [s.get("name", f"Sheet{i+1}") for i, s in enumerate(sheets)] or ["Sheet1"]
        chosen_sheet = sheet_name if sheet_name in worksheets else worksheets[0]
        target_sheet = next((s for s in sheets if s.get("name") == chosen_sheet), sheets[0] if sheets else None)
        if not target_sheet:
            raise HTTPException(status_code=400, detail="Workbook contains no sheets")
        rows_data = target_sheet.get("data", [])
        if not rows_data or len(rows_data) < 2:
            raise HTTPException(status_code=400, detail="Workbook sheet has no header and data rows")
        headers = [str(h or f"Col_{i}") for i, h in enumerate(rows_data[0])]
        df = pd.DataFrame(rows_data[1:], columns=headers)
        return _normalize_basket_df_if_needed(df), worksheets, chosen_sheet, wb.name

    raise HTTPException(status_code=400, detail="Provide an Excel/CSV file, dataset_id, or workbook_id.")


@router.get("/excel/sources")
def list_excel_sources(
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    datasets = db.query(Dataset).filter(Dataset.business_id == business.id).all()
    workbooks = db.query(Workbook).filter(Workbook.business_id == business.id).all()
    return {
        "datasets": [{"id": d.id, "name": d.name, "filename": d.filename, "row_count": d.row_count} for d in datasets],
        "workbooks": [{"id": w.id, "name": w.name} for w in workbooks]
    }


@router.post("/excel/preview")
async def preview_excel_product_import(
    dataset_id: Optional[str] = Form(None),
    workbook_id: Optional[str] = Form(None),
    sheet_name: Optional[str] = Form(None),
    column_mapping_json: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    file_bytes = None
    filename = None
    if file is not None:
        filename = file.filename or "products.xlsx"
        ext = Path(filename).suffix.lower()
        if ext not in (".xlsx", ".xls", ".csv", ".tsv"):
            raise HTTPException(status_code=400, detail="Supported formats: XLSX, XLS, CSV, TSV")
        file_bytes = await file.read()
        await file.close()

    df, worksheets, active_sheet, source_label = _load_dataframe_from_pos_source(
        db, business.id, dataset_id=dataset_id, workbook_id=workbook_id,
        sheet_name=sheet_name, file_bytes=file_bytes, filename=filename
    )

    if df.empty:
        raise HTTPException(status_code=400, detail="Selected worksheet has no rows.")

    columns = [str(c) for c in df.columns.tolist()]
    detected = _auto_detect_columns(columns)
    if column_mapping_json:
        try:
            custom_map = json.loads(column_mapping_json)
            for k, v in custom_map.items():
                if k in detected and (v in columns or not v):
                    detected[k] = v or None
        except Exception:
            pass

    existing_products = db.query(POSProduct).filter(POSProduct.business_id == business.id).all()
    by_sku = {str(p.sku).strip().lower(): p for p in existing_products if p.sku}
    by_name = {str(p.name).strip().lower(): p for p in existing_products if p.name}

    new_items = []
    updated_items = []
    stock_conflicts = []
    errors = []

    name_col = detected.get("name")
    if name_col:
        for idx, row in df.head(500).iterrows():
            p_name = _safe_str(row.get(name_col))
            if not p_name:
                errors.append(f"Row {idx + 2}: Missing product name")
                continue
            sku_val = _safe_str(row.get(detected["sku"])) if detected.get("sku") else ""
            match = (by_sku.get(sku_val.lower()) if sku_val else None) or by_name.get(p_name.lower())

            excel_stock = _safe_float(row.get(detected["current_stock"]), 0.0) if detected.get("current_stock") else None
            excel_price = _safe_float(row.get(detected["selling_price"]), 0.0) if detected.get("selling_price") else 0.0
            excel_img = _safe_str(row.get(detected["image_url"])) if detected.get("image_url") else ""

            if match:
                changes = []
                if excel_price > 0 and excel_price != float(match.selling_price or 0):
                    changes.append(f"Price: ₹{match.selling_price} → ₹{excel_price}")
                if excel_img and not match.image_url:
                    changes.append("Image URL added")
                if excel_stock is not None and excel_stock != float(match.current_stock or 0):
                    stock_conflicts.append({
                        "product_id": match.id,
                        "name": match.name,
                        "sku": match.sku,
                        "pos_stock": float(match.current_stock or 0),
                        "excel_stock": excel_stock
                    })
                updated_items.append({"name": p_name, "sku": sku_val or match.sku, "changes": changes or ["Metadata refresh"]})
            else:
                new_items.append({
                    "name": p_name,
                    "sku": sku_val,
                    "selling_price": excel_price,
                    "stock": excel_stock if excel_stock is not None else 0.0,
                    "image_url": excel_img
                })

    sample_rows = df.head(5).fillna("").to_dict(orient="records")

    return {
        "source_name": source_label,
        "worksheets": worksheets,
        "active_sheet": active_sheet,
        "total_rows": len(df),
        "available_columns": columns,
        "detected_mapping": detected,
        "needs_manual_mapping": not bool(name_col),
        "preview": {
            "new_count": len(new_items),
            "updated_count": len(updated_items),
            "stock_conflicts_count": len(stock_conflicts),
            "error_count": len(errors),
            "new_items": new_items[:25],
            "updated_items": updated_items[:25],
            "stock_conflicts": stock_conflicts[:25],
            "errors": errors[:20]
        },
        "sample_rows": sample_rows
    }


@router.post("/excel/apply")
async def apply_excel_product_import(
    dataset_id: Optional[str] = Form(None),
    workbook_id: Optional[str] = Form(None),
    sheet_name: Optional[str] = Form(None),
    column_mapping_json: str = Form(...),
    reconcile_stock: bool = Form(False),
    file: Optional[UploadFile] = File(None),
    user: User = Depends(get_current_user),
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    file_bytes = None
    filename = None
    if file is not None:
        filename = file.filename or "products.xlsx"
        file_bytes = await file.read()
        await file.close()

    df, worksheets, active_sheet, source_label = _load_dataframe_from_pos_source(
        db, business.id, dataset_id=dataset_id, workbook_id=workbook_id,
        sheet_name=sheet_name, file_bytes=file_bytes, filename=filename
    )

    try:
        mapping = json.loads(column_mapping_json)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid column_mapping_json")

    name_col = mapping.get("name")
    if not name_col or name_col not in df.columns:
        raise HTTPException(status_code=400, detail="Product Name column mapping is required.")

    existing_products = db.query(POSProduct).filter(POSProduct.business_id == business.id).all()
    by_sku = {str(p.sku).strip().lower(): p for p in existing_products if p.sku}
    by_name = {str(p.name).strip().lower(): p for p in existing_products if p.name}

    imported_count = 0
    updated_count = 0
    skipped_count = 0
    errors: List[str] = []

    for idx, row in df.iterrows():
        p_name = _safe_str(row.get(name_col))
        if not p_name:
            skipped_count += 1
            errors.append(f"Row {idx + 2}: Empty product name")
            continue

        sku_val = _safe_str(row.get(mapping["sku"])) if mapping.get("sku") else ""
        barcode_val = _safe_str(row.get(mapping["barcode"])) if mapping.get("barcode") else ""
        cat_val = _safe_str(row.get(mapping["category"]), "General Merchandise") if mapping.get("category") else "General Merchandise"
        brand_val = _safe_str(row.get(mapping["brand"])) if mapping.get("brand") else ""
        purchase_p = _safe_float(row.get(mapping["purchase_price"]), 0.0) if mapping.get("purchase_price") else 0.0
        selling_p = _safe_float(row.get(mapping["selling_price"]), 0.0) if mapping.get("selling_price") else 0.0
        mrp_val = _safe_float(row.get(mapping["mrp"]), selling_p) if mapping.get("mrp") else selling_p
        qty_val = _safe_float(row.get(mapping["current_stock"]), 0.0) if mapping.get("current_stock") else None
        unit_val = _safe_str(row.get(mapping["unit"]), "pcs") if mapping.get("unit") else "pcs"
        desc_val = _safe_str(row.get(mapping["description"])) if mapping.get("description") else ""
        supp_val = _safe_str(row.get(mapping["supplier_name"])) if mapping.get("supplier_name") else ""
        img_val = _safe_str(row.get(mapping["image_url"])) if mapping.get("image_url") else ""
        tax_val = _safe_float(row.get(mapping["tax_rate"]), 0.0) if mapping.get("tax_rate") else 0.0

        match = (by_sku.get(sku_val.lower()) if sku_val else None) or by_name.get(p_name.lower())

        if match:
            match.name = p_name
            if sku_val:
                match.sku = sku_val
            if barcode_val:
                match.barcode = barcode_val
            if cat_val:
                match.category = cat_val
            if brand_val:
                match.brand = brand_val
            if purchase_p > 0:
                match.purchase_price = purchase_p
            if selling_p > 0:
                match.selling_price = selling_p
            if mrp_val > 0:
                match.mrp = mrp_val
            if unit_val:
                match.unit = unit_val
            if desc_val:
                match.description = desc_val
            if supp_val:
                match.supplier_name = supp_val
            if tax_val > 0:
                match.tax_rate = tax_val

            # Image Priority Rule: 1. DB/Upload image preserved unless missing, then Excel image
            if img_val and match.image_source in ("none", "excel", None, ""):
                match.image_url = img_val
                match.image_source = "excel"

            # Stock Safety Rule: only overwrite stock if reconcile_stock is explicitly confirmed
            mov = None
            if reconcile_stock and qty_val is not None and float(qty_val) != float(match.current_stock or 0):
                prev_q = float(match.current_stock or 0)
                match.current_stock = float(qty_val)
                mov = POSStockMovement(
                    business_id=business.id,
                    product_id=match.id,
                    product_name=match.name,
                    sku=match.sku,
                    movement_type="EXCEL_SYNC",
                    quantity_delta=float(qty_val) - prev_q,
                    previous_qty=prev_q,
                    new_qty=float(qty_val),
                    reference_id=dataset_id or workbook_id or source_label,
                    reason=f"Confirmed stock reconciliation from '{source_label}'",
                    performed_by_id=user.id,
                    performed_by_name=user.name
                )
                db.add(mov)

            match.source_ref_id = dataset_id or workbook_id or match.source_ref_id
            match.source_sheet = active_sheet
            match.updated_at = datetime.utcnow()
            db.add(match)
            updated_count += 1
        else:
            new_sku = sku_val or f"SKU-{uuid.uuid4().hex[:6].upper()}"
            init_qty = float(qty_val) if qty_val is not None else 0.0
            prod = POSProduct(
                business_id=business.id,
                user_id=user.id,
                name=p_name,
                sku=new_sku,
                barcode=barcode_val or None,
                category=cat_val,
                brand=brand_val or None,
                purchase_price=purchase_p,
                selling_price=selling_p,
                mrp=mrp_val,
                tax_rate=tax_val,
                current_stock=init_qty,
                reorder_threshold=10.0,
                unit=unit_val,
                description=desc_val or None,
                supplier_name=supp_val or None,
                image_url=img_val or None,
                image_source="excel" if img_val else "none",
                source_type="excel",
                source_ref_id=dataset_id or workbook_id,
                source_sheet=active_sheet,
                is_active=True
            )
            db.add(prod)
            db.flush()
            by_sku[new_sku.lower()] = prod
            by_name[p_name.lower()] = prod

            if init_qty > 0:
                db.add(POSStockMovement(
                    business_id=business.id,
                    product_id=prod.id,
                    product_name=prod.name,
                    sku=prod.sku,
                    movement_type="EXCEL_SYNC",
                    quantity_delta=init_qty,
                    previous_qty=0.0,
                    new_qty=init_qty,
                    reference_id=dataset_id or workbook_id or source_label,
                    reason=f"Initial Excel import from '{source_label}'",
                    performed_by_id=user.id,
                    performed_by_name=user.name
                ))
            imported_count += 1

    sync_log = POSExcelSyncHistory(
        business_id=business.id,
        user_id=user.id,
        source_name=source_label,
        sheet_name=active_sheet,
        source_ref_id=dataset_id or workbook_id,
        imported_count=imported_count,
        updated_count=updated_count,
        skipped_count=skipped_count,
        error_count=len(errors),
        errors_json=json.dumps(errors[:50]),
        mapping_json=json.dumps(mapping),
        stock_reconciled=reconcile_stock
    )
    db.add(sync_log)
    db.add(AuditLog(
        user_id=user.id,
        business_id=business.id,
        action="pos_excel_sync",
        details=f"Excel sync '{source_label}': {imported_count} imported, {updated_count} updated, stock_reconciled={reconcile_stock}"
    ))
    db.commit()

    return {
        "message": f"Excel Sync Complete: {imported_count} new products imported, {updated_count} updated.",
        "imported_count": imported_count,
        "updated_count": updated_count,
        "skipped_count": skipped_count,
        "error_count": len(errors),
        "stock_reconciled": reconcile_stock,
        "sync_id": sync_log.id
    }


@router.get("/excel/history")
def get_excel_sync_history(
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    rows = db.query(POSExcelSyncHistory).filter(POSExcelSyncHistory.business_id == business.id).all()
    rows.sort(key=lambda x: x.created_at or datetime.min, reverse=True)
    return [
        {
            "id": r.id,
            "source_name": r.source_name,
            "sheet_name": r.sheet_name,
            "imported_count": r.imported_count,
            "updated_count": r.updated_count,
            "skipped_count": r.skipped_count,
            "error_count": r.error_count,
            "stock_reconciled": r.stock_reconciled,
            "created_at": r.created_at.isoformat() if r.created_at else None
        } for r in rows[:30]
    ]


# =====================================================================
# 4. MANUAL STOCK EDITING & MOVEMENT HISTORY
# =====================================================================

class ManualStockAdjustRequest(BaseModel):
    product_id: str
    action: str = Field(pattern="^(INCREASE|DECREASE|SET|DAMAGED|EXPIRED|PURCHASE)$")
    quantity: float = Field(ge=0.0)
    reason: str = Field(min_length=2, max_length=300)


@router.post("/stock/adjust")
def manual_stock_adjustment(
    req: ManualStockAdjustRequest,
    user: User = Depends(get_current_user),
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    prod = db.query(POSProduct).filter(POSProduct.id == req.product_id, POSProduct.business_id == business.id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found")

    prev_q = float(prod.current_stock or 0)
    if req.action in ("INCREASE", "PURCHASE"):
        new_q = prev_q + float(req.quantity)
        mov_type = "PURCHASE_IN" if req.action == "PURCHASE" else "MANUAL_IN"
    elif req.action in ("DECREASE", "DAMAGED", "EXPIRED"):
        new_q = prev_q - float(req.quantity)
        if new_q < 0:
            raise HTTPException(status_code=400, detail=f"Cannot reduce stock below 0 (current: {prev_q}).")
        mov_type = req.action if req.action in ("DAMAGED", "EXPIRED") else "MANUAL_OUT"
    else:  # SET
        new_q = float(req.quantity)
        mov_type = "ADJUSTMENT"

    delta = new_q - prev_q
    prod.current_stock = new_q
    prod.updated_at = datetime.utcnow()
    db.add(prod)

    mov = POSStockMovement(
        business_id=business.id,
        product_id=prod.id,
        product_name=prod.name,
        sku=prod.sku,
        movement_type=mov_type,
        quantity_delta=delta,
        previous_qty=prev_q,
        new_qty=new_q,
        reference_id=prod.id,
        reason=req.reason.strip(),
        performed_by_id=user.id,
        performed_by_name=user.name
    )
    db.add(mov)
    db.add(AuditLog(user_id=user.id, business_id=business.id, action="pos_stock_adjusted", details=f"{prod.name}: {prev_q} -> {new_q} ({req.reason})"))
    db.commit()
    db.refresh(prod)

    _sync_product_to_inventory_json(business.id, prod, mov)
    return {"product": _serialize_product(prod), "movement_id": mov.id}


@router.get("/stock/movements")
def list_stock_movements(
    product_id: Optional[str] = None,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    q = db.query(POSStockMovement).filter(POSStockMovement.business_id == business.id)
    rows = q.all()
    if product_id:
        rows = [r for r in rows if r.product_id == product_id]
    rows.sort(key=lambda x: x.created_at or datetime.min, reverse=True)
    return [
        {
            "id": r.id,
            "product_id": r.product_id,
            "product_name": r.product_name,
            "sku": r.sku,
            "movement_type": r.movement_type,
            "quantity_delta": float(r.quantity_delta),
            "previous_qty": float(r.previous_qty),
            "new_qty": float(r.new_qty),
            "reference_id": r.reference_id,
            "reason": r.reason,
            "performed_by_name": r.performed_by_name,
            "created_at": r.created_at.isoformat() if r.created_at else None
        } for r in rows[:200]
    ]


# =====================================================================
# 5. CUSTOMERS MANAGEMENT
# =====================================================================

class POSCustomerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    phone: Optional[str] = None
    email: Optional[str] = None
    gstin: Optional[str] = None
    address: Optional[str] = None
    notes: Optional[str] = None


@router.get("/customers")
def list_pos_customers(
    search: Optional[str] = None,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    rows = db.query(POSCustomer).filter(POSCustomer.business_id == business.id).all()
    if search and search.strip():
        t = search.strip().lower()
        rows = [c for c in rows if t in (c.name or "").lower() or t in (c.phone or "").lower()]
    rows.sort(key=lambda x: x.updated_at or datetime.min, reverse=True)
    return [
        {
            "id": c.id,
            "name": c.name,
            "phone": c.phone or "",
            "email": c.email or "",
            "gstin": c.gstin or "",
            "address": c.address or "",
            "total_purchases": float(c.total_purchases or 0),
            "total_bills": int(c.total_bills or 0),
            "pending_balance": float(c.pending_balance or 0),
            "created_at": c.created_at.isoformat() if c.created_at else None
        } for c in rows
    ]


@router.post("/customers", status_code=status.HTTP_201_CREATED)
def create_pos_customer(
    req: POSCustomerCreate,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    phone_clean = req.phone.strip() if req.phone else None
    if phone_clean:
        existing = db.query(POSCustomer).filter(POSCustomer.business_id == business.id, POSCustomer.phone == phone_clean).first()
        if existing:
            return {
                "id": existing.id,
                "name": existing.name,
                "phone": existing.phone or "",
                "total_purchases": float(existing.total_purchases or 0),
                "total_bills": int(existing.total_bills or 0),
                "pending_balance": float(existing.pending_balance or 0),
                "duplicate_prevented": True
            }

    cust = POSCustomer(
        business_id=business.id,
        name=req.name.strip(),
        phone=phone_clean,
        email=req.email.strip() if req.email else None,
        gstin=req.gstin.strip() if req.gstin else None,
        address=req.address,
        notes=req.notes
    )
    db.add(cust)
    db.commit()
    db.refresh(cust)
    return {
        "id": cust.id,
        "name": cust.name,
        "phone": cust.phone or "",
        "total_purchases": 0.0,
        "total_bills": 0,
        "pending_balance": 0.0
    }


@router.get("/customers/{customer_id}/history")
def get_customer_history(
    customer_id: str,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    cust = db.query(POSCustomer).filter(POSCustomer.id == customer_id, POSCustomer.business_id == business.id).first()
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")
    bills = db.query(POSBill).filter(POSBill.business_id == business.id, POSBill.customer_id == customer_id).all()
    bills.sort(key=lambda x: x.created_at or datetime.min, reverse=True)
    return {
        "customer": {
            "id": cust.id,
            "name": cust.name,
            "phone": cust.phone or "",
            "total_purchases": float(cust.total_purchases or 0),
            "pending_balance": float(cust.pending_balance or 0)
        },
        "bills": [
            {
                "id": b.id,
                "bill_number": b.bill_number,
                "grand_total": float(b.grand_total or 0),
                "amount_paid": float(b.amount_paid or 0),
                "balance_due": float(b.balance_due or 0),
                "payment_status": b.payment_status,
                "bill_status": b.bill_status,
                "created_at": b.created_at.isoformat() if b.created_at else None
            } for b in bills
        ]
    }


# =====================================================================
# 6. BILLING, IDEMPOTENT STOCK DEDUCTION & OFFLINE PAYMENTS
# =====================================================================

class BillLineItemInput(BaseModel):
    product_id: str
    qty: float = Field(gt=0.0)
    unit_price: Optional[float] = Field(default=None, ge=0.0)
    discount: float = Field(default=0.0, ge=0.0)


class CreateBillRequest(BaseModel):
    items: List[BillLineItemInput] = Field(min_length=1)
    customer_id: Optional[str] = None
    customer_name: Optional[str] = "Walk-in Customer"
    customer_phone: Optional[str] = None
    bill_discount: float = Field(default=0.0, ge=0.0)
    idempotency_key: Optional[str] = None
    # Offline payment fields (never auto-marked Paid unless owner explicitly records offline payment received)
    initial_payment_amount: float = Field(default=0.0, ge=0.0)
    payment_method: str = Field(default="NONE", pattern="^(NONE|CASH|UPI_COUNTER|CARD_MACHINE|OTHER)$")
    table_number: Optional[str] = None
    notes: Optional[str] = None


def _serialize_bill(b: POSBill) -> dict:
    return {
        "id": b.id,
        "business_id": b.business_id,
        "bill_number": b.bill_number,
        "order_id": b.order_id,
        "customer_id": b.customer_id,
        "customer_name": b.customer_name,
        "customer_phone": b.customer_phone or "",
        "items": json.loads(b.items_json or "[]"),
        "subtotal": float(b.subtotal or 0),
        "discount_total": float(b.discount_total or 0),
        "tax_total": float(b.tax_total or 0),
        "grand_total": float(b.grand_total or 0),
        "amount_paid": float(b.amount_paid or 0),
        "balance_due": float(b.balance_due or 0),
        "payment_status": b.payment_status,
        "payment_method": b.payment_method,
        "bill_status": b.bill_status,
        "stock_deducted": bool(b.stock_deducted),
        "source": b.source,
        "table_number": b.table_number or "",
        "notes": b.notes or "",
        "created_by_name": b.created_by_name or "",
        "created_at": b.created_at.isoformat() if b.created_at else None
    }


@router.post("/bills", status_code=status.HTTP_201_CREATED)
def create_pos_bill(
    req: CreateBillRequest,
    user: User = Depends(get_current_user),
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    # Idempotency guard: never create duplicate bill or deduct stock twice
    if req.idempotency_key:
        existing_bill = db.query(POSBill).filter(
            POSBill.business_id == business.id,
            POSBill.idempotency_key == req.idempotency_key
        ).first()
        if existing_bill:
            return _serialize_bill(existing_bill)

    pos_cfg = _get_or_create_pos_settings(db, business)
    allow_neg = bool(pos_cfg.allow_negative_stock)

    bill_items = []
    subtotal = 0.0
    item_discount_sum = 0.0
    tax_total = 0.0
    products_to_update = []

    for line in req.items:
        prod = db.query(POSProduct).filter(
            POSProduct.id == line.product_id,
            POSProduct.business_id == business.id
        ).first()
        if not prod:
            raise HTTPException(status_code=404, detail=f"Product '{line.product_id}' not found.")
        if prod.is_active is False:
            raise HTTPException(status_code=400, detail=f"Product '{prod.name}' is inactive.")

        avail = float(prod.current_stock or 0)
        if not allow_neg and line.qty > avail:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient stock for '{prod.name}': Available {avail:g}, Requested {line.qty:g}."
            )

        unit_price = float(line.unit_price) if line.unit_price is not None else float(prod.selling_price or 0)
        line_gross = unit_price * float(line.qty)
        line_disc = min(line_gross, float(line.discount or 0))
        taxable = max(0.0, line_gross - line_disc)
        tax_rate = float(prod.tax_rate or pos_cfg.default_tax_rate or 0)
        line_tax = round(taxable * (tax_rate / 100.0), 2)
        line_total = round(taxable + line_tax, 2)

        subtotal += line_gross
        item_discount_sum += line_disc
        tax_total += line_tax

        bill_items.append({
            "product_id": prod.id,
            "name": prod.name,
            "sku": prod.sku or "",
            "image_url": prod.image_url or "",
            "qty": float(line.qty),
            "unit": prod.unit or "pcs",
            "unit_price": unit_price,
            "discount": line_disc,
            "tax_rate": tax_rate,
            "tax_amount": line_tax,
            "line_total": line_total
        })
        products_to_update.append((prod, float(line.qty)))

    discount_total = round(item_discount_sum + float(req.bill_discount or 0), 2)
    grand_total = round(max(0.0, subtotal - discount_total + tax_total), 2)

    # Offline payment evaluation (never auto-marked Paid unless actual offline payment >= grand_total)
    paid_amt = round(min(grand_total, float(req.initial_payment_amount or 0.0)), 2)
    balance_due = round(max(0.0, grand_total - paid_amt), 2)
    if paid_amt <= 0:
        pay_status = "UNPAID"
        pay_method = "NONE"
    elif balance_due <= 0.01:
        pay_status = "PAID"
        pay_method = req.payment_method if req.payment_method != "NONE" else "CASH"
        balance_due = 0.0
    else:
        pay_status = "PARTIALLY_PAID"
        pay_method = req.payment_method if req.payment_method != "NONE" else "CASH"

    # Match or create customer (preventing duplicate phone records)
    cust = None
    c_name = (req.customer_name or "Walk-in Customer").strip()
    c_phone = req.customer_phone.strip() if req.customer_phone else None
    if req.customer_id:
        cust = db.query(POSCustomer).filter(POSCustomer.id == req.customer_id, POSCustomer.business_id == business.id).first()
    elif c_phone:
        cust = db.query(POSCustomer).filter(POSCustomer.business_id == business.id, POSCustomer.phone == c_phone).first()
        if not cust and c_name != "Walk-in Customer":
            cust = POSCustomer(business_id=business.id, name=c_name, phone=c_phone)
            db.add(cust)
            db.flush()

    existing_count = len(db.query(POSBill).filter(POSBill.business_id == business.id).all())
    bill_number = f"INV-{datetime.utcnow().strftime('%Y%m%d')}-{existing_count + 1:04d}"
    order_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"

    bill = POSBill(
        business_id=business.id,
        user_id=user.id,
        bill_number=bill_number,
        order_id=order_id,
        idempotency_key=req.idempotency_key,
        customer_id=cust.id if cust else None,
        customer_name=cust.name if cust else c_name,
        customer_phone=(cust.phone if cust else c_phone) or "",
        items_json=json.dumps(bill_items),
        subtotal=round(subtotal, 2),
        discount_total=discount_total,
        tax_total=round(tax_total, 2),
        grand_total=grand_total,
        amount_paid=paid_amt,
        balance_due=balance_due,
        payment_status=pay_status,
        payment_method=pay_method,
        bill_status="CONFIRMED",
        stock_deducted=True,
        source="POS",
        table_number=req.table_number,
        notes=req.notes,
        created_by_name=user.name
    )
    db.add(bill)
    db.flush()

    # Atomic, idempotent stock deduction
    for prod, qty_sold in products_to_update:
        unique_ref = f"SALE_{bill.id}_{prod.id}"
        already = db.query(POSStockMovement).filter(
            POSStockMovement.business_id == business.id,
            POSStockMovement.unique_ref == unique_ref
        ).first()
        if not already:
            prev_q = float(prod.current_stock or 0)
            new_q = prev_q - qty_sold
            prod.current_stock = new_q
            prod.sales_count = int(prod.sales_count or 0) + 1
            prod.updated_at = datetime.utcnow()
            db.add(prod)

            mov = POSStockMovement(
                business_id=business.id,
                product_id=prod.id,
                product_name=prod.name,
                sku=prod.sku,
                movement_type="SALE_OUT",
                quantity_delta=-qty_sold,
                previous_qty=prev_q,
                new_qty=new_q,
                reference_id=bill.id,
                unique_ref=unique_ref,
                reason=f"Sale Bill {bill_number}",
                performed_by_id=user.id,
                performed_by_name=user.name
            )
            db.add(mov)
            _sync_product_to_inventory_json(business.id, prod, mov)

    if cust:
        cust.total_purchases = float(cust.total_purchases or 0) + grand_total
        cust.total_bills = int(cust.total_bills or 0) + 1
        cust.pending_balance = float(cust.pending_balance or 0) + balance_due
        cust.updated_at = datetime.utcnow()
        db.add(cust)

    if paid_amt > 0:
        db.add(POSPaymentRecord(
            business_id=business.id,
            bill_id=bill.id,
            bill_number=bill_number,
            customer_id=cust.id if cust else None,
            amount=paid_amt,
            payment_method=pay_method,
            notes="Initial counter payment at billing",
            recorded_by_id=user.id,
            recorded_by_name=user.name
        ))
        _record_finance_income(business.id, paid_amt, f"POS Bill {bill_number} ({pay_method})")

    db.add(AuditLog(user_id=user.id, business_id=business.id, action="pos_bill_created", details=f"Created Bill {bill_number} for ₹{grand_total:.2f} ({pay_status})"))
    db.commit()
    db.refresh(bill)
    return _serialize_bill(bill)


@router.get("/bills")
def list_pos_bills(
    search: Optional[str] = None,
    payment_status: Optional[str] = None,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    rows = db.query(POSBill).filter(POSBill.business_id == business.id).all()
    if payment_status and payment_status != "ALL":
        rows = [b for b in rows if b.payment_status == payment_status]
    if search and search.strip():
        t = search.strip().lower()
        rows = [
            b for b in rows
            if t in (b.bill_number or "").lower()
            or t in (b.order_id or "").lower()
            or t in (b.customer_name or "").lower()
            or t in (b.customer_phone or "").lower()
        ]
    rows.sort(key=lambda x: x.created_at or datetime.min, reverse=True)
    return [_serialize_bill(b) for b in rows[:200]]


@router.get("/bills/{bill_id}")
def get_pos_bill(
    bill_id: str,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    bill = db.query(POSBill).filter(POSBill.id == bill_id, POSBill.business_id == business.id).first()
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found")
    payments = db.query(POSPaymentRecord).filter(POSPaymentRecord.bill_id == bill.id, POSPaymentRecord.business_id == business.id).all()
    res = _serialize_bill(bill)
    res["payments"] = [
        {
            "id": p.id,
            "amount": float(p.amount),
            "payment_method": p.payment_method,
            "notes": p.notes,
            "recorded_by_name": p.recorded_by_name,
            "created_at": p.created_at.isoformat() if p.created_at else None
        } for p in payments
    ]
    return res


class RecordOfflinePaymentRequest(BaseModel):
    amount: float = Field(gt=0.0)
    payment_method: str = Field(pattern="^(CASH|UPI_COUNTER|CARD_MACHINE|OTHER)$")
    notes: Optional[str] = None


@router.post("/bills/{bill_id}/payment")
def record_offline_payment(
    bill_id: str,
    req: RecordOfflinePaymentRequest,
    user: User = Depends(get_current_user),
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    bill = db.query(POSBill).filter(POSBill.id == bill_id, POSBill.business_id == business.id).first()
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found")
    if bill.bill_status != "CONFIRMED":
        raise HTTPException(status_code=400, detail="Cannot record payment on a cancelled/returned bill.")

    due = float(bill.balance_due or 0)
    if due <= 0:
        raise HTTPException(status_code=400, detail="Bill is already fully Paid.")

    applied = round(min(due, float(req.amount)), 2)
    bill.amount_paid = round(float(bill.amount_paid or 0) + applied, 2)
    bill.balance_due = round(max(0.0, float(bill.grand_total or 0) - bill.amount_paid), 2)
    bill.payment_status = "PAID" if bill.balance_due <= 0.01 else "PARTIALLY_PAID"
    if bill.balance_due <= 0.01:
        bill.balance_due = 0.0
    bill.payment_method = req.payment_method
    bill.updated_at = datetime.utcnow()
    db.add(bill)

    rec = POSPaymentRecord(
        business_id=business.id,
        bill_id=bill.id,
        bill_number=bill.bill_number,
        customer_id=bill.customer_id,
        amount=applied,
        payment_method=req.payment_method,
        notes=req.notes or "Manual offline counter payment",
        recorded_by_id=user.id,
        recorded_by_name=user.name
    )
    db.add(rec)

    if bill.customer_id:
        cust = db.query(POSCustomer).filter(POSCustomer.id == bill.customer_id, POSCustomer.business_id == business.id).first()
        if cust:
            cust.pending_balance = round(max(0.0, float(cust.pending_balance or 0) - applied), 2)
            db.add(cust)

    _record_finance_income(business.id, applied, f"Offline Payment for {bill.bill_number} ({req.payment_method})")
    db.add(AuditLog(user_id=user.id, business_id=business.id, action="pos_offline_payment", details=f"Recorded ₹{applied:.2f} ({req.payment_method}) for {bill.bill_number}"))
    db.commit()
    db.refresh(bill)
    return _serialize_bill(bill)


class CancelReturnBillRequest(BaseModel):
    action: str = Field(default="CANCEL", pattern="^(CANCEL|RETURN)$")
    reason: Optional[str] = "Customer cancellation / return"


@router.post("/bills/{bill_id}/cancel")
def cancel_or_return_bill(
    bill_id: str,
    req: CancelReturnBillRequest,
    user: User = Depends(get_current_user),
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    bill = db.query(POSBill).filter(POSBill.id == bill_id, POSBill.business_id == business.id).first()
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found")
    if bill.bill_status != "CONFIRMED":
        raise HTTPException(status_code=400, detail=f"Bill is already {bill.bill_status}.")

    new_status = "CANCELLED" if req.action == "CANCEL" else "RETURNED"
    mov_type = "SALE_CANCEL_IN" if req.action == "CANCEL" else "SALE_RETURN_IN"

    if bill.stock_deducted:
        items = json.loads(bill.items_json or "[]")
        for it in items:
            pid = it.get("product_id")
            qty = float(it.get("qty", 0))
            if not pid or qty <= 0:
                continue
            unique_ref = f"REV_{bill.id}_{pid}"
            already = db.query(POSStockMovement).filter(
                POSStockMovement.business_id == business.id,
                POSStockMovement.unique_ref == unique_ref
            ).first()
            if not already:
                prod = db.query(POSProduct).filter(POSProduct.id == pid, POSProduct.business_id == business.id).first()
                if prod:
                    prev_q = float(prod.current_stock or 0)
                    new_q = prev_q + qty
                    prod.current_stock = new_q
                    prod.updated_at = datetime.utcnow()
                    db.add(prod)
                    mov = POSStockMovement(
                        business_id=business.id,
                        product_id=prod.id,
                        product_name=prod.name,
                        sku=prod.sku,
                        movement_type=mov_type,
                        quantity_delta=qty,
                        previous_qty=prev_q,
                        new_qty=new_q,
                        reference_id=bill.id,
                        unique_ref=unique_ref,
                        reason=f"{new_status}: {req.reason}",
                        performed_by_id=user.id,
                        performed_by_name=user.name
                    )
                    db.add(mov)
                    _sync_product_to_inventory_json(business.id, prod, mov)

    if bill.customer_id and float(bill.balance_due or 0) > 0:
        cust = db.query(POSCustomer).filter(POSCustomer.id == bill.customer_id, POSCustomer.business_id == business.id).first()
        if cust:
            cust.pending_balance = round(max(0.0, float(cust.pending_balance or 0) - float(bill.balance_due or 0)), 2)
            db.add(cust)

    bill.bill_status = new_status
    bill.updated_at = datetime.utcnow()
    db.add(bill)
    db.add(AuditLog(user_id=user.id, business_id=business.id, action="pos_bill_reversed", details=f"{new_status} Bill {bill.bill_number}: {req.reason}"))
    db.commit()
    db.refresh(bill)
    return _serialize_bill(bill)


@router.get("/bills/{bill_id}/pdf")
def download_pos_invoice_pdf(
    bill_id: str,
    format: str = Query("a4", pattern="^(a4|80mm|58mm)$"),
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    bill = db.query(POSBill).filter(POSBill.id == bill_id, POSBill.business_id == business.id).first()
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found")

    pos_cfg = _get_or_create_pos_settings(db, business)
    out_file = POS_INVOICES_DIR / f"{bill.id}_{format}.pdf"

    generate_pos_invoice_pdf(
        output_path=out_file,
        bill=_serialize_bill(bill),
        biz_settings={
            "business_display_name": pos_cfg.business_display_name or business.name,
            "gstin": pos_cfg.gstin,
            "address": pos_cfg.address,
            "phone": pos_cfg.phone
        },
        format_size=format
    )

    return FileResponse(
        path=str(out_file),
        media_type="application/pdf",
        filename=f"{bill.bill_number}_{format}.pdf"
    )


@router.get("/bills/{bill_id}/whatsapp")
def get_whatsapp_invoice_payload(
    bill_id: str,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    """
    Prepares genuine WhatsApp invoice message & wa.me link for manual sharing.
    Never claims 'Message Sent' when no WhatsApp Business API is connected.
    """
    bill = db.query(POSBill).filter(POSBill.id == bill_id, POSBill.business_id == business.id).first()
    if not bill:
        raise HTTPException(status_code=404, detail="Bill not found")

    pos_cfg = _get_or_create_pos_settings(db, business)
    biz_name = pos_cfg.business_display_name or business.name
    items = json.loads(bill.items_json or "[]")
    item_lines = "\n".join([f"• {it['name']} x {it['qty']:g} = ₹{float(it['line_total']):,.2f}" for it in items])

    message = (
        f"*{biz_name}* — Invoice\n"
        f"Invoice No: *{bill.bill_number}*\n"
        f"Order ID: {bill.order_id}\n"
        f"Customer: {bill.customer_name}\n"
        f"--------------------\n"
        f"{item_lines}\n"
        f"--------------------\n"
        f"*Grand Total: ₹{float(bill.grand_total or 0):,.2f}*\n"
        f"Payment Status: {bill.payment_status} (Paid: ₹{float(bill.amount_paid or 0):,.2f}, Due: ₹{float(bill.balance_due or 0):,.2f})\n"
        f"Thank you for shopping with us!"
    )

    phone_digits = re.sub(r"\D", "", bill.customer_phone or "")
    if len(phone_digits) == 10:
        phone_digits = "91" + phone_digits

    import urllib.parse
    encoded_msg = urllib.parse.quote(message)
    wa_url = f"https://wa.me/{phone_digits}?text={encoded_msg}" if phone_digits else f"https://wa.me/?text={encoded_msg}"

    return {
        "whatsapp_api_connected": False,
        "mode": "manual_share",
        "message": message,
        "wa_url": wa_url,
        "note": "No automated WhatsApp Business API is connected. Use the prepared WhatsApp link to send manually and attach the downloaded PDF invoice."
    }


# =====================================================================
# 7. RESTAURANT MODE – DIGITAL MENU & QR ORDERING
# =====================================================================

class MenuItemInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    category: Optional[str] = "Main Course"
    description: Optional[str] = None
    image_url: Optional[str] = None
    is_veg: bool = True
    is_available: bool = True
    portions: List[Dict[str, Any]] = Field(default_factory=list)  # [{label, price, product_id}]
    linked_product_id: Optional[str] = None


@router.get("/menu")
def list_restaurant_menu(
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    items = db.query(POSRestaurantMenuItem).filter(POSRestaurantMenuItem.business_id == business.id).all()
    items.sort(key=lambda x: (x.category or "", x.name or ""))
    return [
        {
            "id": m.id,
            "name": m.name,
            "category": m.category,
            "description": m.description or "",
            "image_url": m.image_url or "",
            "is_veg": bool(m.is_veg),
            "is_available": bool(m.is_available),
            "portions": json.loads(m.portions_json or "[]"),
            "linked_product_id": m.linked_product_id
        } for m in items
    ]


@router.post("/menu", status_code=status.HTTP_201_CREATED)
def create_menu_item(
    req: MenuItemInput,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    portions = req.portions or [{"label": "Full", "price": 100.0, "product_id": req.linked_product_id}]
    item = POSRestaurantMenuItem(
        business_id=business.id,
        name=req.name.strip(),
        category=(req.category or "Main Course").strip(),
        description=req.description,
        image_url=req.image_url,
        is_veg=req.is_veg,
        is_available=req.is_available,
        portions_json=json.dumps(portions),
        linked_product_id=req.linked_product_id
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {
        "id": item.id,
        "name": item.name,
        "category": item.category,
        "description": item.description or "",
        "image_url": item.image_url or "",
        "is_veg": bool(item.is_veg),
        "is_available": bool(item.is_available),
        "portions": portions
    }


@router.put("/menu/{item_id}")
def update_menu_item(
    item_id: str,
    req: MenuItemInput,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    item = db.query(POSRestaurantMenuItem).filter(POSRestaurantMenuItem.id == item_id, POSRestaurantMenuItem.business_id == business.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")
    item.name = req.name.strip()
    item.category = (req.category or "Main Course").strip()
    item.description = req.description
    if req.image_url is not None:
        item.image_url = req.image_url
    item.is_veg = req.is_veg
    item.is_available = req.is_available
    if req.portions:
        item.portions_json = json.dumps(req.portions)
    item.linked_product_id = req.linked_product_id
    item.updated_at = datetime.utcnow()
    db.add(item)
    db.commit()
    return {"message": "Menu item updated", "id": item.id}


@router.delete("/menu/{item_id}")
def delete_menu_item(
    item_id: str,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    item = db.query(POSRestaurantMenuItem).filter(POSRestaurantMenuItem.id == item_id, POSRestaurantMenuItem.business_id == business.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")
    db.delete(item)
    db.commit()
    return {"message": "Menu item deleted"}


@router.post("/menu/{item_id}/image")
async def upload_menu_item_image(
    item_id: str,
    file: UploadFile = File(...),
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    item = db.query(POSRestaurantMenuItem).filter(POSRestaurantMenuItem.id == item_id, POSRestaurantMenuItem.business_id == business.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")
    ext = Path(file.filename or "food.png").suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTS:
        raise HTTPException(status_code=400, detail="Unsupported image format.")
    content = await file.read()
    await file.close()
    biz_dir = POS_IMAGES_DIR / business.id
    biz_dir.mkdir(parents=True, exist_ok=True)
    fname = f"menu_{item_id}_{uuid.uuid4().hex[:8]}{ext}"
    (biz_dir / fname).write_bytes(content)
    img_url = f"/api/pos/images/{business.id}/{fname}"
    item.image_url = img_url
    db.add(item)
    db.commit()
    return {"image_url": img_url}


@router.get("/menu/qr")
def get_restaurant_qr_code(
    request: Request,
    business: Business = Depends(get_current_business)
):
    base_url = str(request.base_url).rstrip("/")
    menu_url = f"{base_url}/app/#qr-menu/{business.id}"
    svg_str = generate_qr_svg(menu_url, size_px=240)
    return {
        "business_id": business.id,
        "menu_url": menu_url,
        "qr_svg": svg_str
    }


# --- Public No-Login QR Ordering Endpoints ---

@router.get("/public/menu/{business_id}")
def get_public_qr_menu(business_id: str, db: Session = Depends(get_db)):
    biz = db.query(Business).filter(Business.id == business_id).first()
    if not biz:
        raise HTTPException(status_code=404, detail="Restaurant not found")
    pos_cfg = db.query(POSBusinessSettings).filter(POSBusinessSettings.business_id == business_id).first()
    items = db.query(POSRestaurantMenuItem).filter(POSRestaurantMenuItem.business_id == business_id).all()
    available = [m for m in items if m.is_available is not False]
    return {
        "business_id": business_id,
        "restaurant_name": (pos_cfg.business_display_name if pos_cfg else None) or biz.name,
        "address": pos_cfg.address if pos_cfg else "",
        "phone": pos_cfg.phone if pos_cfg else "",
        "items": [
            {
                "id": m.id,
                "name": m.name,
                "category": m.category,
                "description": m.description or "",
                "image_url": m.image_url or "",
                "is_veg": bool(m.is_veg),
                "portions": json.loads(m.portions_json or "[]")
            } for m in available
        ]
    }


class PublicOrderItem(BaseModel):
    menu_item_id: str
    portion: str = "Full"
    qty: int = Field(gt=0, le=100)


class PublicOrderSubmit(BaseModel):
    customer_name: str = Field(min_length=1, max_length=120)
    customer_phone: str = Field(min_length=6, max_length=25)
    table_number: Optional[str] = None
    notes: Optional[str] = None
    idempotency_key: Optional[str] = None
    items: List[PublicOrderItem] = Field(min_length=1)


@router.post("/public/orders/{business_id}", status_code=status.HTTP_201_CREATED)
def submit_public_qr_order(business_id: str, req: PublicOrderSubmit, db: Session = Depends(get_db)):
    biz = db.query(Business).filter(Business.id == business_id).first()
    if not biz:
        raise HTTPException(status_code=404, detail="Restaurant not found")

    # Prevent duplicate order creation on double-tap
    if req.idempotency_key:
        existing = db.query(POSOrder).filter(
            POSOrder.business_id == business_id,
            POSOrder.idempotency_key == req.idempotency_key
        ).first()
        if existing:
            return {
                "order_id": existing.id,
                "order_number": existing.order_number,
                "status": existing.status,
                "total_amount": float(existing.total_amount),
                "payment_note": "Pay offline at the restaurant counter.",
                "duplicate_prevented": True
            }

    order_items = []
    total_amt = 0.0
    for it in req.items:
        m = db.query(POSRestaurantMenuItem).filter(
            POSRestaurantMenuItem.id == it.menu_item_id,
            POSRestaurantMenuItem.business_id == business_id
        ).first()
        if not m or m.is_available is False:
            raise HTTPException(status_code=400, detail="One or more selected menu items are unavailable.")
        portions = json.loads(m.portions_json or "[]")
        chosen = next((p for p in portions if str(p.get("label", "")).lower() == it.portion.lower()), portions[0] if portions else {"label": "Full", "price": 0})
        unit_price = float(chosen.get("price", 0))
        line_total = round(unit_price * it.qty, 2)
        total_amt += line_total
        order_items.append({
            "menu_item_id": m.id,
            "name": m.name,
            "portion": chosen.get("label", it.portion),
            "qty": it.qty,
            "unit_price": unit_price,
            "line_total": line_total,
            "linked_product_id": chosen.get("product_id") or m.linked_product_id,
            "image_url": m.image_url or ""
        })

    order_no = f"ORD-{datetime.utcnow().strftime('%H%M%S')}-{uuid.uuid4().hex[:4].upper()}"
    order = POSOrder(
        business_id=business_id,
        order_number=order_no,
        idempotency_key=req.idempotency_key,
        customer_name=req.customer_name.strip(),
        customer_phone=req.customer_phone.strip(),
        table_number=req.table_number.strip() if req.table_number else None,
        notes=req.notes,
        items_json=json.dumps(order_items),
        total_amount=round(total_amt, 2),
        status="NEW"
    )
    db.add(order)
    db.commit()
    db.refresh(order)

    return {
        "order_id": order.id,
        "order_number": order.order_number,
        "status": order.status,
        "total_amount": float(order.total_amount),
        "payment_note": "Order received! Payment will be collected offline at the restaurant counter."
    }


# --- Restaurant Owner Order Dashboard ---

@router.get("/orders")
def list_restaurant_orders(
    status_filter: Optional[str] = None,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    rows = db.query(POSOrder).filter(POSOrder.business_id == business.id).all()
    if status_filter and status_filter != "ALL":
        rows = [o for o in rows if o.status == status_filter]
    rows.sort(key=lambda x: x.created_at or datetime.min, reverse=True)
    return [
        {
            "id": o.id,
            "order_number": o.order_number,
            "customer_name": o.customer_name,
            "customer_phone": o.customer_phone or "",
            "table_number": o.table_number or "",
            "notes": o.notes or "",
            "items": json.loads(o.items_json or "[]"),
            "total_amount": float(o.total_amount or 0),
            "status": o.status,
            "bill_id": o.bill_id,
            "created_at": o.created_at.isoformat() if o.created_at else None
        } for o in rows[:150]
    ]


class OrderStatusUpdate(BaseModel):
    status: str = Field(pattern="^(NEW|ACCEPTED|PREPARING|READY|COMPLETED|CANCELLED)$")


@router.patch("/orders/{order_id}/status")
def update_order_status(
    order_id: str,
    req: OrderStatusUpdate,
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    order = db.query(POSOrder).filter(POSOrder.id == order_id, POSOrder.business_id == business.id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    order.status = req.status
    order.updated_at = datetime.utcnow()
    db.add(order)
    db.commit()
    return {"id": order.id, "status": order.status}


@router.post("/orders/{order_id}/convert-to-bill")
def convert_order_to_bill(
    order_id: str,
    user: User = Depends(get_current_user),
    business: Business = Depends(get_current_business),
    db: Session = Depends(get_db)
):
    order = db.query(POSOrder).filter(POSOrder.id == order_id, POSOrder.business_id == business.id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.bill_id:
        existing = db.query(POSBill).filter(POSBill.id == order.bill_id).first()
        if existing:
            return _serialize_bill(existing)

    items = json.loads(order.items_json or "[]")
    bill_items = []
    subtotal = 0.0
    for it in items:
        lt = float(it.get("line_total", 0))
        subtotal += lt
        bill_items.append({
            "product_id": it.get("linked_product_id") or it.get("menu_item_id"),
            "name": f"{it.get('name')} ({it.get('portion', 'Full')})",
            "sku": "",
            "image_url": it.get("image_url", ""),
            "qty": float(it.get("qty", 1)),
            "unit": "portion",
            "unit_price": float(it.get("unit_price", 0)),
            "discount": 0.0,
            "tax_rate": 0.0,
            "tax_amount": 0.0,
            "line_total": lt
        })
        # Deduct linked inventory if linked_product_id exists
        lpid = it.get("linked_product_id")
        if lpid:
            prod = db.query(POSProduct).filter(POSProduct.id == lpid, POSProduct.business_id == business.id).first()
            if prod:
                prev_q = float(prod.current_stock or 0)
                new_q = max(0.0, prev_q - float(it.get("qty", 1)))
                prod.current_stock = new_q
                prod.sales_count = int(prod.sales_count or 0) + 1
                db.add(prod)
                db.add(POSStockMovement(
                    business_id=business.id,
                    product_id=prod.id,
                    product_name=prod.name,
                    sku=prod.sku,
                    movement_type="SALE_OUT",
                    quantity_delta=new_q - prev_q,
                    previous_qty=prev_q,
                    new_qty=new_q,
                    reference_id=order.id,
                    reason=f"QR Order {order.order_number}"
                ))

    existing_count = len(db.query(POSBill).filter(POSBill.business_id == business.id).all())
    bill_number = f"INV-{datetime.utcnow().strftime('%Y%m%d')}-{existing_count + 1:04d}"

    bill = POSBill(
        business_id=business.id,
        user_id=user.id,
        bill_number=bill_number,
        order_id=order.order_number,
        customer_name=order.customer_name,
        customer_phone=order.customer_phone,
        items_json=json.dumps(bill_items),
        subtotal=round(subtotal, 2),
        discount_total=0.0,
        tax_total=0.0,
        grand_total=round(subtotal, 2),
        amount_paid=0.0,
        balance_due=round(subtotal, 2),
        payment_status="UNPAID",
        payment_method="NONE",
        bill_status="CONFIRMED",
        stock_deducted=True,
        source="QR_ORDER",
        table_number=order.table_number,
        created_by_name=user.name
    )
    db.add(bill)
    db.flush()

    order.bill_id = bill.id
    order.status = "COMPLETED"
    order.updated_at = datetime.utcnow()
    db.add(order)
    db.commit()
    db.refresh(bill)
    return _serialize_bill(bill)
