from datetime import datetime, timezone
import enum
from sqlalchemy import Column, Integer, String, Boolean, ForeignKey, UniqueConstraint, DateTime, Float, Enum, Index, JSON, func
from sqlalchemy.orm import relationship
from database import Base


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class ConversationStatus(str, enum.Enum):
    PENDING = "PENDING"
    ACTIVE = "ACTIVE"
    REJECTED = "REJECTED"
    CLOSED = "CLOSED"
    BLOCKED = "BLOCKED"
    EXPIRED = "EXPIRED"


class ConversationType(str, enum.Enum):
    PRODUCT = "PRODUCT"
    SUPPORT = "SUPPORT"
    SYSTEM = "SYSTEM"
    GENERAL = "GENERAL"


class NotificationType(str, enum.Enum):
    NEW_CHAT_REQUEST = "NEW_CHAT_REQUEST"
    CHAT_ACCEPTED = "CHAT_ACCEPTED"
    CHAT_REJECTED = "CHAT_REJECTED"
    NEW_MESSAGE = "NEW_MESSAGE"
    PRODUCT_SOLD = "PRODUCT_SOLD"
    BOOST_PAYMENT_SUCCESS = "BOOST_PAYMENT_SUCCESS"
    PAYMENT_FAILED = "PAYMENT_FAILED"
    SYSTEM = "SYSTEM"

class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String)
    price = Column(Integer)
    highest_price = Column(Integer, nullable=True)
    type = Column(String)
    location = Column(String)
    listed = Column(String)
    image = Column(String)
    desc = Column(String)
    status = Column(String, default="available")
    is_sold = Column(Boolean, default=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    condition = Column(String, nullable=True, default="Excellent")
    brand = Column(String, nullable=True, index=True)
    boost_status = Column(String, nullable=True, default=None)
    boost_start_date = Column(DateTime(timezone=True), nullable=True)
    boost_end_date = Column(DateTime(timezone=True), nullable=True)
    active_boost_id = Column(Integer, ForeignKey("product_boosts.id", ondelete="SET NULL"), nullable=True)
    seller = relationship("User", foreign_keys=[user_id])


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, index=True, nullable=False)
    username = Column(String, unique=True, index=True, nullable=True)
    hashed_password = Column(String, nullable=False)

    # O(1) Seller Rating & Review Aggregates
    average_rating = Column(Float, default=0.0)
    total_reviews = Column(Integer, default=0)
    rating_sum = Column(Integer, default=0)
    one_star_count = Column(Integer, default=0)
    two_star_count = Column(Integer, default=0)
    three_star_count = Column(Integer, default=0)
    four_star_count = Column(Integer, default=0)
    five_star_count = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Wishlist(Base):
    __tablename__ = "wishlists"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "product_id", name="uq_wishlist_user_product"),
    )

class Cart(Base):
    __tablename__ = "carts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "product_id", name="uq_cart_user_product"),
    )

class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    total_amount = Column(Integer, nullable=False)
    status = Column(String, default="SUCCESS")
    razorpay_order_id = Column(String, nullable=True, index=True)
    razorpay_payment_id = Column(String, nullable=True, index=True)
    razorpay_signature = Column(String, nullable=True)
    created_at = Column(String, default=lambda: datetime.utcnow().isoformat())

class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, index=True)
    order_id = Column(Integer, ForeignKey("orders.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    price = Column(Integer, nullable=False)
    title = Column(String, nullable=True)

    # Immutable Purchase Snapshots
    snapshot_product_title = Column(String, nullable=True)
    snapshot_brand = Column(String, nullable=True)
    snapshot_category = Column(String, nullable=True)
    snapshot_condition = Column(String, nullable=True)
    snapshot_price_paid = Column(Integer, nullable=True)
    snapshot_original_price = Column(Integer, nullable=True)
    snapshot_location = Column(String, nullable=True)
    snapshot_description = Column(String, nullable=True)
    snapshot_primary_image = Column(String, nullable=True)
    snapshot_image_urls = Column(String, nullable=True)  # JSON string of image URLs
    snapshot_seller_name = Column(String, nullable=True)
    snapshot_seller_id = Column(Integer, nullable=True)
    snapshot_purchase_time = Column(String, nullable=True)


class PendingPayment(Base):
    __tablename__ = "pending_payments"

    provider_order_id = Column(String, primary_key=True)
    provider_payment_id = Column(String, unique=True, nullable=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    kind = Column(String, nullable=False)
    amount = Column(Integer, nullable=False)
    items = Column(JSON, nullable=False)
    completed_id = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    reconcile_after = Column(DateTime(timezone=True), nullable=False,
                             server_default=func.now(), index=True)


class ListingReservation(Base):
    __tablename__ = "listing_reservations"

    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), primary_key=True)
    provider_order_id = Column(String, ForeignKey("pending_payments.provider_order_id"), nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)


class PaymentEvent(Base):
    __tablename__ = "payment_events"

    payment_id = Column(String, primary_key=True)
    event_id = Column(String, unique=True, nullable=True)
    provider_order_id = Column(String, nullable=False, index=True)
    status = Column(String, nullable=False, default="queued")
    refund_id = Column(String, nullable=True)
    attempts = Column(Integer, nullable=False, default=0)
    next_attempt = Column(DateTime(timezone=True), nullable=False,
                          default=lambda: datetime.now(timezone.utc), index=True)


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, index=True)
    payment_type = Column(String, nullable=False, index=True)  # 'checkout', 'boost', 'subscription'
    amount = Column(Integer, nullable=False)
    currency = Column(String, default="INR", nullable=False)
    payment_gateway = Column(String, default="Razorpay", nullable=False)
    payment_id = Column(String, nullable=False, index=True)
    razorpay_order_id = Column(String, nullable=False, index=True)
    status = Column(String, default="SUCCESS", nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class ProductBoost(Base):
    __tablename__ = "product_boosts"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    seller_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    payment_id = Column(Integer, ForeignKey("payments.id"), nullable=False, index=True)
    boost_plan = Column(String, default="basic", nullable=False)
    amount_paid = Column(Integer, nullable=False)
    boost_start_date = Column(DateTime(timezone=True), nullable=False)
    boost_end_date = Column(DateTime(timezone=True), nullable=False)
    status = Column(String, default="active", nullable=False)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    product = relationship("Product", foreign_keys=[product_id])
    seller = relationship("User", foreign_keys=[seller_id])
    payment_record = relationship("Payment", foreign_keys=[payment_id])


class SellerReview(Base):
    __tablename__ = "seller_reviews"

    id = Column(Integer, primary_key=True, index=True)
    order_item_id = Column(Integer, ForeignKey("order_items.id"), unique=True, nullable=False, index=True)
    seller_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    buyer_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    rating = Column(Integer, nullable=False)
    review_text = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    verified_purchase = Column(Boolean, default=True)

    # Future-ready extensible columns
    seller_reply = Column(String, nullable=True)
    seller_reply_created_at = Column(DateTime(timezone=True), nullable=True)
    likes_count = Column(Integer, default=0)
    photos_json = Column(String, nullable=True)
    is_moderated = Column(Boolean, default=False)
    report_count = Column(Integer, default=0)

    order_item = relationship("OrderItem", foreign_keys=[order_item_id])
    seller = relationship("User", foreign_keys=[seller_id])
    buyer = relationship("User", foreign_keys=[buyer_id])


# ─── Chat System ───────────────────────────────────────────────────────────────

from sqlalchemy import Enum as SAEnum, Text


class Conversation(Base):
    __tablename__ = "conversations"

    id                  = Column(Integer, primary_key=True, index=True)
    conversation_type   = Column(SAEnum(ConversationType), default=ConversationType.PRODUCT, nullable=False)
    buyer_id            = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    seller_id           = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id          = Column(Integer, ForeignKey("products.id", ondelete="SET NULL"), nullable=True, index=True)
    status              = Column(SAEnum(ConversationStatus), default=ConversationStatus.PENDING, nullable=False)
    created_at          = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    accepted_at         = Column(DateTime(timezone=True), nullable=True)
    rejected_at         = Column(DateTime(timezone=True), nullable=True)

    # Immutable product snapshot
    product_title       = Column(String, nullable=True)
    product_thumbnail   = Column(String, nullable=True)
    product_price       = Column(Integer, nullable=True)

    # Denormalised preview fields (avoids N+1 on list views)
    last_message        = Column(Text, nullable=True)
    last_message_time   = Column(DateTime(timezone=True), nullable=True)
    last_sender_id      = Column(Integer, nullable=True)
    buyer_unread_count  = Column(Integer, default=0)
    seller_unread_count = Column(Integer, default=0)

    buyer    = relationship("User", foreign_keys=[buyer_id])
    seller_u = relationship("User", foreign_keys=[seller_id])
    product  = relationship("Product", foreign_keys=[product_id])
    messages = relationship("Message", back_populates="conversation", cascade="all, delete-orphan")

    __table_args__ = (
        UniqueConstraint("buyer_id", "seller_id", "product_id", name="uq_conv_buyer_seller_product"),
    )


class Message(Base):
    __tablename__ = "messages"

    id              = Column(Integer, primary_key=True, index=True)
    conversation_id = Column(Integer, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True)
    sender_id       = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    content         = Column(Text, nullable=False)
    is_read         = Column(Boolean, default=False)
    created_at      = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    conversation = relationship("Conversation", back_populates="messages")
    sender       = relationship("User", foreign_keys=[sender_id])


class Notification(Base):
    __tablename__ = "notifications"

    id           = Column(Integer, primary_key=True, index=True)
    user_id      = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    type         = Column(SAEnum(NotificationType), nullable=False)
    title        = Column(String, nullable=False)
    body         = Column(Text, nullable=True)
    reference_id = Column(Integer, nullable=True)
    is_read      = Column(Boolean, default=False)
    created_at   = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    user = relationship("User", foreign_keys=[user_id])



