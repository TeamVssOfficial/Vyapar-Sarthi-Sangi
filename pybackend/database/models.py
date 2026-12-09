from sqlalchemy import (
    Column, String, Integer, Float, Text, DateTime, ForeignKey, Boolean
)
from sqlalchemy.orm import relationship, declarative_base
from datetime import datetime
import uuid

Base = declarative_base()


def generate_uuid():
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(100), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), default="user", nullable=False)
    is_active = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    businesses = relationship("UserBusiness", back_populates="user", cascade="all, delete-orphan")
    datasets = relationship("Dataset", back_populates="user")


class Business(Base):
    __tablename__ = "businesses"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    name = Column(String(150), nullable=False)
    industry = Column(String(100), default="General Business")
    owner_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    members = relationship("UserBusiness", back_populates="business", cascade="all, delete-orphan")
    datasets = relationship("Dataset", back_populates="business", cascade="all, delete-orphan")
    reports = relationship("Report", back_populates="business", cascade="all, delete-orphan")


class UserBusiness(Base):
    __tablename__ = "user_businesses"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(20), default="owner", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="businesses")
    business = relationship("Business", back_populates="members")


class Dataset(Base):
    __tablename__ = "datasets"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    name = Column(String(255), nullable=False)
    filename = Column(String(255), nullable=False)
    file_path = Column(String(500), nullable=False)
    file_size_bytes = Column(Integer, default=0)
    row_count = Column(Integer, default=0)
    col_count = Column(Integer, default=0)
    status = Column(String(50), default="ready")
    column_meta = Column(Text, nullable=True)  # JSON string of column types and classifications
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    business = relationship("Business", back_populates="datasets")
    user = relationship("User", back_populates="datasets")
    analyses = relationship("AnalysisResult", back_populates="dataset", cascade="all, delete-orphan")
    models = relationship("MLModel", back_populates="dataset", cascade="all, delete-orphan")
    reports = relationship("Report", back_populates="dataset", cascade="all, delete-orphan")


class AnalysisResult(Base):
    __tablename__ = "analysis_results"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    dataset_id = Column(String(36), ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    analysis_type = Column(String(50), nullable=False)  # eda, quality, bi, correlations
    result_data = Column(Text, nullable=False)  # JSON formatted string
    created_at = Column(DateTime, default=datetime.utcnow)

    dataset = relationship("Dataset", back_populates="analyses")


class MLModel(Base):
    __tablename__ = "ml_models"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    dataset_id = Column(String(36), ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(150), nullable=False)
    task_type = Column(String(50), nullable=False)  # regression, classification, forecasting, clustering
    target_column = Column(String(100), nullable=True)
    algorithm = Column(String(100), nullable=False)
    metrics_json = Column(Text, nullable=True)
    model_path = Column(String(500), nullable=True)
    status = Column(String(50), default="trained")
    created_at = Column(DateTime, default=datetime.utcnow)

    dataset = relationship("Dataset", back_populates="models")
    predictions = relationship("Prediction", back_populates="model", cascade="all, delete-orphan")


class Prediction(Base):
    __tablename__ = "predictions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    model_id = Column(String(36), ForeignKey("ml_models.id", ondelete="CASCADE"), nullable=False)
    dataset_id = Column(String(36), ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    predictions_json = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    model = relationship("MLModel", back_populates="predictions")


class Report(Base):
    __tablename__ = "reports"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False)
    dataset_id = Column(String(36), ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(200), nullable=False)
    report_type = Column(String(20), nullable=False)  # pdf, excel
    file_path = Column(String(500), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    business = relationship("Business", back_populates="reports")
    dataset = relationship("Dataset", back_populates="reports")


class AIConversation(Base):
    __tablename__ = "ai_conversations"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False)
    dataset_id = Column(String(36), ForeignKey("datasets.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(200), default="New Analysis Conversation")
    created_at = Column(DateTime, default=datetime.utcnow)

    messages = relationship("AIMessage", back_populates="conversation", cascade="all, delete-orphan")


class AIMessage(Base):
    __tablename__ = "ai_messages"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    conversation_id = Column(String(36), ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(20), nullable=False)  # user, assistant, system
    content = Column(Text, nullable=False)
    metadata_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    conversation = relationship("AIConversation", back_populates="messages")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), nullable=True)
    business_id = Column(String(36), nullable=True)
    action = Column(String(100), nullable=False)
    details = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)


class OTPVerification(Base):
    __tablename__ = "otp_verifications"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    email = Column(String(255), index=True, nullable=False)
    otp_hash = Column(String(255), nullable=False)
    otp_type = Column(String(50), default="signup")  # 'signup', 'forgot_password'
    attempts = Column(Integer, default=0)
    expires_at = Column(DateTime, nullable=False)
    is_used = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class Workbook(Base):
    __tablename__ = "workbooks"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=True, index=True)
    dataset_id = Column(String(36), ForeignKey("datasets.id", ondelete="SET NULL"), nullable=True, index=True)
    name = Column(String(255), nullable=False, default="Untitled Workbook")
    template_type = Column(String(64), nullable=True, default="blank")
    sheets_json = Column(Text, nullable=False, default="[]")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class SubscriptionPlan(Base):
    __tablename__ = "subscription_plans"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    code = Column(String(50), unique=True, index=True, nullable=False)  # 'free_trial', 'vyapar_business', 'enterprise'
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    price_inr = Column(Float, default=0.0, nullable=False)
    billing_cycle = Column(String(50), default="monthly", nullable=False)  # 'trial', 'monthly', 'yearly'
    is_trial = Column(Boolean, default=False, nullable=False)
    trial_days_default = Column(Integer, default=7, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    features_json = Column(Text, default='["*"]', nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class UserSubscription(Base):
    __tablename__ = "user_subscriptions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="SET NULL"), nullable=True, index=True)
    plan_id = Column(String(36), ForeignKey("subscription_plans.id", ondelete="SET NULL"), nullable=True)
    plan_code = Column(String(50), default="free_trial", nullable=False)
    status = Column(String(50), default="TRIAL_ACTIVE", nullable=False)  # TRIAL_ACTIVE, TRIAL_EXPIRED, ACTIVE, EXPIRED, CANCELLED, PENDING_PAYMENT
    trial_start_date = Column(DateTime, nullable=True)
    trial_end_date = Column(DateTime, nullable=True)
    current_period_start = Column(DateTime, nullable=True)
    current_period_end = Column(DateTime, nullable=True)
    auto_renew = Column(Boolean, default=False)
    payment_method = Column(String(50), default="none")  # none, razorpay, admin_comp
    last_payment_id = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class PaymentTransaction(Base):
    __tablename__ = "payment_transactions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="SET NULL"), nullable=True)
    subscription_id = Column(String(36), ForeignKey("user_subscriptions.id", ondelete="SET NULL"), nullable=True)
    order_id = Column(String(100), nullable=False, index=True)
    payment_id = Column(String(100), nullable=True, index=True)
    signature = Column(String(255), nullable=True)
    amount_inr = Column(Float, nullable=False)
    currency = Column(String(10), default="INR")
    status = Column(String(50), default="PENDING", nullable=False)  # PENDING, SUCCESS, FAILED, CANCELLED
    provider = Column(String(50), default="razorpay", nullable=False)
    error_reason = Column(Text, nullable=True)
    raw_payload_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class TrialExtensionHistory(Base):
    __tablename__ = "trial_extension_history"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    subscription_id = Column(String(36), ForeignKey("user_subscriptions.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    admin_id = Column(String(36), nullable=False)
    previous_end_date = Column(DateTime, nullable=True)
    new_end_date = Column(DateTime, nullable=False)
    extension_days = Column(Integer, default=0)
    reason = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class AdminSubscriptionAction(Base):
    __tablename__ = "admin_subscription_actions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    admin_id = Column(String(36), nullable=False, index=True)
    action_type = Column(String(50), nullable=False)  # modify_trial, configure_plan, manual_activate, revoke_access
    target_user_id = Column(String(36), nullable=True, index=True)
    details_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


# =====================================================================
# VYAPAR BILLING & SMART POS MODELS
# =====================================================================

class POSBusinessSettings(Base):
    __tablename__ = "pos_business_settings"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    business_display_name = Column(String(150), nullable=True)
    logo_url = Column(String(500), nullable=True)
    gstin = Column(String(50), nullable=True)
    address = Column(Text, nullable=True)
    phone = Column(String(30), nullable=True)
    default_tax_rate = Column(Float, default=0.0)
    allow_negative_stock = Column(Boolean, default=False)
    restaurant_mode_enabled = Column(Boolean, default=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class POSProduct(Base):
    __tablename__ = "pos_products"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), nullable=True)
    name = Column(String(200), nullable=False, index=True)
    sku = Column(String(80), nullable=True, index=True)
    barcode = Column(String(80), nullable=True, index=True)
    category = Column(String(120), default="General Merchandise")
    brand = Column(String(120), nullable=True)
    purchase_price = Column(Float, default=0.0)
    selling_price = Column(Float, default=0.0, nullable=False)
    mrp = Column(Float, default=0.0)
    tax_rate = Column(Float, default=0.0)
    current_stock = Column(Float, default=0.0)
    reorder_threshold = Column(Float, default=10.0)
    unit = Column(String(30), default="pcs")
    description = Column(Text, nullable=True)
    supplier_name = Column(String(150), nullable=True)
    image_url = Column(Text, nullable=True)
    image_source = Column(String(30), default="none")  # database, excel, upload, none
    source_type = Column(String(30), default="manual")  # manual, excel, inventory, workbook
    source_ref_id = Column(String(100), nullable=True)
    source_sheet = Column(String(100), nullable=True)
    is_active = Column(Boolean, default=True)
    sales_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class POSCustomer(Base):
    __tablename__ = "pos_customers"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(150), nullable=False)
    phone = Column(String(30), nullable=True, index=True)
    email = Column(String(200), nullable=True)
    gstin = Column(String(50), nullable=True)
    address = Column(Text, nullable=True)
    notes = Column(Text, nullable=True)
    total_purchases = Column(Float, default=0.0)
    total_bills = Column(Integer, default=0)
    pending_balance = Column(Float, default=0.0)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class POSBill(Base):
    __tablename__ = "pos_bills"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), nullable=True)
    bill_number = Column(String(60), nullable=False, index=True)
    order_id = Column(String(60), nullable=False, index=True)
    idempotency_key = Column(String(100), nullable=True, index=True)
    customer_id = Column(String(36), nullable=True, index=True)
    customer_name = Column(String(150), default="Walk-in Customer")
    customer_phone = Column(String(30), nullable=True)
    items_json = Column(Text, nullable=False, default="[]")
    subtotal = Column(Float, default=0.0)
    discount_total = Column(Float, default=0.0)
    tax_total = Column(Float, default=0.0)
    grand_total = Column(Float, default=0.0)
    amount_paid = Column(Float, default=0.0)
    balance_due = Column(Float, default=0.0)
    payment_status = Column(String(30), default="UNPAID")  # PAID, PARTIALLY_PAID, UNPAID
    payment_method = Column(String(30), default="NONE")    # CASH, UPI_COUNTER, CARD_MACHINE, OTHER, NONE
    bill_status = Column(String(30), default="CONFIRMED")  # CONFIRMED, CANCELLED, RETURNED
    stock_deducted = Column(Boolean, default=False)
    source = Column(String(30), default="POS")             # POS, QR_ORDER
    table_number = Column(String(30), nullable=True)
    notes = Column(Text, nullable=True)
    created_by_name = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class POSStockMovement(Base):
    __tablename__ = "pos_stock_movements"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id = Column(String(36), nullable=False, index=True)
    product_name = Column(String(200), nullable=False)
    sku = Column(String(80), nullable=True)
    movement_type = Column(String(40), nullable=False)  # SALE_OUT, SALE_RETURN_IN, SALE_CANCEL_IN, MANUAL_IN, MANUAL_OUT, ADJUSTMENT, EXCEL_SYNC, DAMAGED, EXPIRED, PURCHASE_IN
    quantity_delta = Column(Float, nullable=False)
    previous_qty = Column(Float, nullable=False)
    new_qty = Column(Float, nullable=False)
    reference_id = Column(String(100), nullable=True)
    unique_ref = Column(String(120), nullable=True, index=True)
    reason = Column(Text, nullable=True)
    performed_by_id = Column(String(36), nullable=True)
    performed_by_name = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class POSPaymentRecord(Base):
    __tablename__ = "pos_payment_records"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    bill_id = Column(String(36), nullable=False, index=True)
    bill_number = Column(String(60), nullable=False)
    customer_id = Column(String(36), nullable=True)
    amount = Column(Float, nullable=False)
    payment_method = Column(String(30), nullable=False)  # CASH, UPI_COUNTER, CARD_MACHINE, OTHER
    notes = Column(Text, nullable=True)
    recorded_by_id = Column(String(36), nullable=True)
    recorded_by_name = Column(String(100), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class POSExcelSyncHistory(Base):
    __tablename__ = "pos_excel_sync_history"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String(36), nullable=True)
    source_name = Column(String(255), nullable=False)
    sheet_name = Column(String(120), nullable=True)
    source_ref_id = Column(String(100), nullable=True)
    imported_count = Column(Integer, default=0)
    updated_count = Column(Integer, default=0)
    skipped_count = Column(Integer, default=0)
    error_count = Column(Integer, default=0)
    errors_json = Column(Text, default="[]")
    mapping_json = Column(Text, default="{}")
    stock_reconciled = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class POSRestaurantMenuItem(Base):
    __tablename__ = "pos_restaurant_menu_items"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(200), nullable=False)
    category = Column(String(100), default="Main Course")
    description = Column(Text, nullable=True)
    image_url = Column(Text, nullable=True)
    is_veg = Column(Boolean, default=True)
    is_available = Column(Boolean, default=True)
    portions_json = Column(Text, nullable=False, default="[]")  # [{label, price, product_id}]
    linked_product_id = Column(String(36), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class POSOrder(Base):
    __tablename__ = "pos_orders"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="CASCADE"), nullable=False, index=True)
    order_number = Column(String(60), nullable=False, index=True)
    idempotency_key = Column(String(100), nullable=True, index=True)
    customer_name = Column(String(150), nullable=False)
    customer_phone = Column(String(30), nullable=True)
    table_number = Column(String(30), nullable=True)
    notes = Column(Text, nullable=True)
    items_json = Column(Text, nullable=False, default="[]")
    total_amount = Column(Float, default=0.0)
    status = Column(String(30), default="NEW")  # NEW, ACCEPTED, PREPARING, READY, COMPLETED, CANCELLED
    bill_id = Column(String(36), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AIUsageLog(Base):
    __tablename__ = "ai_usage_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    business_id = Column(String(36), ForeignKey("businesses.id", ondelete="SET NULL"), nullable=True, index=True)
    plan_code = Column(String(50), default="free_trial", nullable=False)
    module = Column(String(60), default="dashboard", nullable=False, index=True)
    request_type = Column(String(60), default="chat", nullable=False)
    model_used = Column(String(120), nullable=True)
    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    estimated_cost_usd = Column(Float, default=0.0)
    status = Column(String(30), default="SUCCESS")  # SUCCESS, BLOCKED_QUOTA, BLOCKED_PLAN, FAILED
    month_key = Column(String(10), nullable=False, index=True)  # e.g. '2026-12'
    created_at = Column(DateTime, default=datetime.utcnow)
