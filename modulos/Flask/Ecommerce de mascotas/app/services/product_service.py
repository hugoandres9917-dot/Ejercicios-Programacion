from decimal import Decimal, InvalidOperation
from sqlalchemy.exc import IntegrityError
from ..extensions import db
from ..models import Product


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
    query = Product.query
    if not include_inactive:
        query = query.filter(Product.is_active.is_(True))
    if category and category.strip():
        query = query.filter(Product.category.ilike(category.strip()))

    products = query.order_by(Product.id.asc()).all()
    return [serialize_product(item) for item in products]


def get_product_by_id(product_id: int, include_inactive: bool = False) -> Product:
    product = db.session.get(Product, product_id)
    if not product or (not include_inactive and not product.is_active):
        raise ProductServiceError(f"Product with ID {product_id} not found.", 404)
    return product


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

    return product


def deactivate_product(product_id: int) -> Product:
    product = get_product_by_id(product_id, include_inactive=True)
    product.is_active = False
    db.session.commit()
    return product