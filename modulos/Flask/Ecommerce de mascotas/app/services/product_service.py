from decimal import Decimal, InvalidOperation
from sqlalchemy.exc import IntegrityError
from ..extensions import db
from ..models import Product
from ..utils.cache import (
    cache_delete,
    cache_delete_pattern,
    cache_get_json,
    cache_set_json,
)

PRODUCT_DETAIL_CACHE_TTL = 600  # usa CACHE_DEFAULT_TTL o 10 min


class ProductServiceError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _parse_decimal_price(value) -> Decimal:
    if isinstance(value, bool) or value is None:
        raise ProductServiceError("Invalid price value. Must be a valid decimal number.", 400)
    try:
        price = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise ProductServiceError("Invalid price value. Must be a valid decimal number.", 400)

    if not price.is_finite() or price <= Decimal("0"):
        raise ProductServiceError("Price must be a positive decimal number.", 400)
    return price


def _parse_int_non_negative(value, field_name: str) -> int:
    if isinstance(value, bool) or value is None:
        raise ProductServiceError(f"{field_name} must be a non-negative integer.", 400)
    try:
        parsed = int(value)
    except (ValueError, TypeError):
        raise ProductServiceError(f"Invalid {field_name} format.", 400)

    if parsed < 0:
        raise ProductServiceError(f"{field_name} must be a non-negative integer.", 400)
    return parsed


def _products_list_cache_key(include_inactive: bool, category: str | None) -> str:
    normalized_category = (category or "").strip().lower() or "all"
    return f"products:list:inactive={int(include_inactive)}:cat={normalized_category}"


def _product_detail_cache_key(product_id: int, include_inactive: bool) -> str:
    return f"product:{product_id}:inactive={int(include_inactive)}"


def invalidate_product_caches(product_id: int | None = None) -> None:
    cache_delete("products:all")
    cache_delete_pattern("products:list:*")
    if product_id is not None:
        cache_delete_pattern(f"product:{product_id}:*")
        cache_delete(f"product:{product_id}")
    else:
        cache_delete_pattern("product:*")


def serialize_product(product: Product) -> dict:
    return {
        "id": product.id,
        "sku": product.sku,
        "name": product.name,
        "description": product.description,
        "category": product.category,
        "price": str(product.price),
        "stock": product.stock,
        "is_active": product.is_active,
        "created_at": product.created_at.isoformat() if product.created_at else None,
        "updated_at": product.updated_at.isoformat() if product.updated_at else None,
    }


def list_products(include_inactive: bool = False, category: str | None = None) -> list[dict]:
    cache_key = _products_list_cache_key(include_inactive, category)
    cached = cache_get_json(cache_key)
    if cached is not None:
        return cached

    query = Product.query
    if not include_inactive:
        query = query.filter(Product.is_active.is_(True))
    if category and category.strip():
        query = query.filter(Product.category.ilike(category.strip()))

    products = query.order_by(Product.id.asc()).all()
    serialized = [serialize_product(item) for item in products]
    cache_set_json(cache_key, serialized, ttl=None)  # respeta CACHE_DEFAULT_TTL
    return serialized


def get_product_by_id(product_id: int, include_inactive: bool = False) -> Product:
    product = db.session.get(Product, product_id)
    if not product or (not include_inactive and not product.is_active):
        raise ProductServiceError(f"Product with ID {product_id} not found.", 404)
    return product


def get_product_payload_by_id(product_id: int, include_inactive: bool = False) -> dict:
    cache_key = _product_detail_cache_key(product_id, include_inactive)
    cached = cache_get_json(cache_key)
    if cached is not None:
        return cached

    product = get_product_by_id(product_id, include_inactive=include_inactive)
    payload = serialize_product(product)
    cache_set_json(cache_key, payload, ttl=PRODUCT_DETAIL_CACHE_TTL)
    return payload


def create_product(data: dict) -> Product:
    sku = (data.get("sku") or "").strip().upper()
    name = (data.get("name") or "").strip()
    description = data.get("description")
    category = (data.get("category") or "").strip()

    if not sku or not name or not category:
        raise ProductServiceError("SKU, name, and category are required fields.", 400)
    if "price" not in data or "stock" not in data:
        raise ProductServiceError("Price and stock are required fields.", 400)

    price = _parse_decimal_price(data["price"])
    stock = _parse_int_non_negative(data["stock"], "Stock")
    is_active = bool(data.get("is_active", True))

    product = Product(
        sku=sku,
        name=name,
        description=description.strip() if isinstance(description, str) else None,
        category=category,
        price=price,
        stock=stock,
        is_active=is_active,
    )
    db.session.add(product)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ProductServiceError(f"Product with SKU '{sku}' already exists.", 409)

    invalidate_product_caches(product.id)
    return product


def update_product(product_id: int, data: dict) -> Product:
    product = get_product_by_id(product_id, include_inactive=True)

    if "sku" in data:
        sku = (data["sku"] or "").strip().upper()
        if not sku:
            raise ProductServiceError("SKU cannot be empty.", 400)
        product.sku = sku

    if "name" in data:
        name = (data["name"] or "").strip()
        if not name:
            raise ProductServiceError("Name cannot be empty.", 400)
        product.name = name

    if "description" in data:
        description = data["description"]
        product.description = description.strip() if isinstance(description, str) else None

    if "category" in data:
        category = (data["category"] or "").strip()
        if not category:
            raise ProductServiceError("Category cannot be empty.", 400)
        product.category = category

    if "price" in data:
        product.price = _parse_decimal_price(data["price"])

    if "stock" in data:
        product.stock = _parse_int_non_negative(data["stock"], "Stock")

    if "is_active" in data:
        if not isinstance(data["is_active"], bool):
            raise ProductServiceError("is_active must be a boolean value.", 400)
        product.is_active = data["is_active"]

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ProductServiceError(f"Product with SKU '{product.sku}' already exists.", 409)

    invalidate_product_caches(product.id)
    return product


def deactivate_product(product_id: int) -> Product:
    product = get_product_by_id(product_id, include_inactive=True)
    product.is_active = False
    db.session.commit()
    invalidate_product_caches(product.id)
    return product