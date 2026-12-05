from datetime import datetime
from typing import Optional, List, Union, Dict
from pydantic import BaseModel, EmailStr, field_validator



class UserRegister(BaseModel):
    email: EmailStr
    password: str
    username: Optional[str] = None

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        if len(value) < 8 or len(value.encode("utf-8")) > 72:
            raise ValueError("Password must be at least 8 characters and at most 72 UTF-8 bytes.")
        return value



class UserLogin(BaseModel):
    email: EmailStr
    password: str


class PaymentVerifyRequest(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str
    mode: Optional[str] = None
    product_id: Optional[int] = None


class PaymentFailureRequest(BaseModel):
    razorpay_order_id: Optional[str] = None
    error_description: Optional[str] = None
    mode: Optional[str] = None
    product_id: Optional[int] = None


class ProductCreate(BaseModel):
    title: str
    price: int
    type: str
    location: str
    desc: str
    condition: Optional[str] = "Excellent"
    brand: Optional[str] = None


class ProductUpdate(BaseModel):
    title: Optional[str] = None
    price: Optional[int] = None
    type: Optional[str] = None
    location: Optional[str] = None
    desc: Optional[str] = None
    condition: Optional[str] = None
    brand: Optional[str] = None


class ProductResponse(BaseModel):
    id: int
    title: str
    price: int
    highest_price: int
    current_price: int
    is_price_drop: bool
    savings: int
    discount_percentage: int
    type: str
    category: str
    location: str
    listed: str
    image: str
    desc: str
    raw_desc: Optional[str] = None
    condition: str
    brand: Optional[str] = None
    is_brand_new: bool
    status: str
    is_sold: bool
    user_id: Optional[int] = None
    seller_id: Optional[int] = None
    seller_name: Optional[str] = None
    is_wishlisted: Optional[bool] = None
    boost_status: Optional[str] = None
    boost_start_date: Optional[Union[datetime, str]] = None
    boost_end_date: Optional[Union[datetime, str]] = None
    active_boost_id: Optional[int] = None
    is_active_boost: Optional[bool] = False
    seller_rating: Optional[float] = 0.0
    seller_reviews_count: Optional[int] = 0
    seller_rating_distribution: Optional[Dict[str, int]] = None
    seller_joined_date: Optional[str] = None

    class Config:
        from_attributes = True


class OrderItemResponse(BaseModel):
    id: int
    order_id: int
    product_id: Optional[int] = None
    price: int
    title: Optional[str] = None
    snapshot_product_title: Optional[str] = None
    snapshot_brand: Optional[str] = None
    snapshot_category: Optional[str] = None
    snapshot_condition: Optional[str] = None
    snapshot_price_paid: Optional[int] = None
    snapshot_original_price: Optional[int] = None
    snapshot_location: Optional[str] = None
    snapshot_description: Optional[str] = None
    snapshot_primary_image: Optional[str] = None
    snapshot_image_urls: Optional[str] = None
    snapshot_seller_name: Optional[str] = None
    snapshot_seller_id: Optional[int] = None
    snapshot_purchase_time: Optional[str] = None

    class Config:
        from_attributes = True


class PurchaseHistoryItem(BaseModel):
    order_id: int
    order_date: str
    payment_id: str
    payment_method: str
    payment_status: str
    order_status: str
    product_id: Optional[int] = None
    product_title: str
    brand: str
    category: str
    condition: str
    current_product_status: str  # 'available', 'sold', or 'deleted'
    current_product_image: str
    purchased_price: int
    original_price: int
    quantity: int
    seller_id: Optional[int] = None
    seller_name: str
    seller_profile_image: Optional[str] = None
    location: str

    # Immutable snapshot values
    snapshot_product_title: str
    snapshot_brand: str
    snapshot_category: str
    snapshot_condition: str
    snapshot_price_paid: int
    snapshot_original_price: int
    snapshot_location: str
    snapshot_description: str
    snapshot_primary_image: str
    snapshot_image_urls: str
    snapshot_seller_name: str
    snapshot_seller_id: Optional[int] = None
    snapshot_purchase_time: str
    product_exists: bool
    is_sold: bool

    class Config:
        from_attributes = True


class PaymentResponse(BaseModel):
    id: int
    payment_type: str
    amount: int
    currency: str
    payment_gateway: str
    payment_id: str
    razorpay_order_id: str
    status: str
    created_at: Optional[Union[datetime, str]] = None

    class Config:
        from_attributes = True


class ProductBoostResponse(BaseModel):
    id: int
    product_id: int
    seller_id: int
    payment_id: int
    boost_plan: str
    amount_paid: int
    boost_start_date: Optional[Union[datetime, str]] = None
    boost_end_date: Optional[Union[datetime, str]] = None
    status: str
    created_at: Optional[Union[datetime, str]] = None

    class Config:
        from_attributes = True


class BoostInitiateResponse(BaseModel):
    razorpay_order_id: str
    razorpay_key_id: str
    amount: int
    currency: str
    amount_inr: int
    key: str
    id: str


class BoostVerifyRequest(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


class SellerReviewCreate(BaseModel):
    order_item_id: int
    rating: int
    review_text: Optional[str] = None


class SellerReviewUpdate(BaseModel):
    rating: int
    review_text: Optional[str] = None


class SellerReviewResponse(BaseModel):
    id: int
    order_item_id: int
    seller_id: int
    buyer_id: int
    buyer_name: str
    rating: int
    review_text: Optional[str] = None
    created_at: Optional[Union[datetime, str]] = None
    updated_at: Optional[Union[datetime, str]] = None
    verified_purchase: bool = True

    class Config:
        from_attributes = True


class RatingDistribution(BaseModel):
    five_stars: int
    four_stars: int
    three_stars: int
    two_stars: int
    one_star: int


class SellerReviewsAggregateResponse(BaseModel):
    average_rating: float
    total_reviews: int
    rating_sum: int
    distribution: Dict[str, int]
    recent_reviews: List[SellerReviewResponse]


# ---------------------------------------------------------------------------
# Chat & Notification Schemas
# ---------------------------------------------------------------------------

class ConversationCreate(BaseModel):
    """Payload to initiate a new conversation (buyer -> seller about a product)."""
    product_id: int
    initial_message: str


class MessageCreate(BaseModel):
    """Payload to send a message inside an existing conversation."""
    conversation_id: int
    content: str


class MessageResponse(BaseModel):
    id: int
    conversation_id: int
    sender_id: int
    sender_name: Optional[str] = None
    content: str
    created_at: Optional[datetime] = None
    is_read: bool

    class Config:
        from_attributes = True


class ConversationDetailResponse(BaseModel):
    """Full conversation detail including lazily-loaded messages."""
    id: int
    conversation_type: str
    buyer_id: int
    buyer_name: Optional[str] = None
    seller_id: int
    seller_name: Optional[str] = None
    product_id: Optional[int] = None
    status: str
    created_at: Optional[datetime] = None
    accepted_at: Optional[datetime] = None
    rejected_at: Optional[datetime] = None
    # Immutable product snapshot
    product_title: Optional[str] = None
    product_thumbnail: Optional[str] = None
    product_price: Optional[int] = None
    # Unread counts (relative to the requesting user — resolved in route)
    my_unread_count: Optional[int] = 0
    messages: Optional[List[MessageResponse]] = []

    class Config:
        from_attributes = True


class ConversationListItem(BaseModel):
    """Lightweight conversation preview for the inbox list."""
    id: int
    conversation_type: str
    other_party_id: int
    other_party_name: Optional[str] = None
    product_id: Optional[int] = None
    status: str
    created_at: Optional[datetime] = None
    # Immutable product snapshot
    product_title: Optional[str] = None
    product_thumbnail: Optional[str] = None
    product_price: Optional[int] = None
    # Denormalized preview
    last_message: Optional[str] = None
    last_message_time: Optional[datetime] = None
    my_unread_count: int = 0

    class Config:
        from_attributes = True


class PaginatedConversations(BaseModel):
    items: List[ConversationListItem]
    total: int
    page: int
    page_size: int
    has_next: bool


class NotificationResponse(BaseModel):
    id: int
    user_id: int
    type: str
    title: str
    body: str
    reference_id: Optional[int] = None
    is_read: bool
    created_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class PaginatedNotifications(BaseModel):
    items: List[NotificationResponse]
    total: int
    unread_count: int
    page: int
    page_size: int
    has_next: bool
