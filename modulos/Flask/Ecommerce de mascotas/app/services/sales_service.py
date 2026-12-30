# app/services/sales_service.py
from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload, selectinload
from ..extensions import db
from ..models import Cart, CartItem, Invoice, InvoiceItem, Product, Return, User
from .invoice_cache import (
    get_cached_invoice_by_number,
    get_cached_invoices_list,
    invalidate_invoice_caches,
    set_cached_invoice_by_number,
    set_cached_invoices_list,
)


class SalesServiceError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _parse_positive_int(value, field_name: str) -> int:
    if isinstance(value, bool) or value is None:
        raise SalesServiceError(f"{field_name} must be a positive integer.", 400)
    try:
        parsed = int(value)
    except (ValueError, TypeError):
        raise SalesServiceError(f"Invalid {field_name} format.", 400)
    if parsed <= 0:
        raise SalesServiceError(f"{field_name} must be greater than zero.", 400)
    return parsed


def _generate_invoice_number() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
    return f"INV-{stamp}"


def _cart_options():
    return (
        selectinload(Cart.items).joinedload(CartItem.product),
    )


def _invoice_options():
    return (
        selectinload(Invoice.items).joinedload(InvoiceItem.product),
        selectinload(Invoice.returns),
    )


def _invalidate_products_cache(product_ids: list[int]) -> None:
    if not product_ids:
        return
    from .product_service import invalidate_product_caches

    for product_id in dict.fromkeys(product_ids):
        invalidate_product_caches(product_id)


def _invalidate_invoices_cache(
    invoice_id: int | None = None,
    invoice_number: str | None = None,
    user_id: int | None = None,
) -> None:
    invalidate_invoice_caches(
        invoice_id=invoice_id,
        invoice_number=invoice_number,
        user_id=user_id,
    )


def serialize_cart(cart: Cart) -> dict:
    items = []
    subtotal = Decimal("0.00")
    for item in cart.items:
        line_total = (Decimal(str(item.unit_price)) * item.quantity).quantize(Decimal("0.01"))
        subtotal += line_total
        items.append({
            "id": item.id,
            "product_id": item.product_id,
            "sku": item.product.sku if item.product else None,
            "name": item.product.name if item.product else None,
            "quantity": item.quantity,
            "unit_price": str(item.unit_price),
            "line_total": str(line_total),
        })

    return {
        "id": cart.id,
        "user_id": cart.user_id,
        "status": cart.status,
        "items": items,
        "subtotal": str(subtotal.quantize(Decimal("0.01"))),
        "created_at": cart.created_at.isoformat() if cart.created_at else None,
        "updated_at": cart.updated_at.isoformat() if cart.updated_at else None,
    }


def serialize_invoice(invoice: Invoice) -> dict:
    return {
        "id": invoice.id,
        "invoice_number": invoice.invoice_number,
        "user_id": invoice.user_id,
        "cart_id": invoice.cart_id,
        "status": invoice.status,
        "billing_address": invoice.billing_address,
        "payment_method": invoice.payment_method,
        "payment_reference": invoice.payment_reference,
        "subtotal": str(invoice.subtotal),
        "total": str(invoice.total),
        "created_at": invoice.created_at.isoformat() if invoice.created_at else None,
        "items": [
            {
                "id": item.id,
                "product_id": item.product_id,
                "sku": item.product.sku if item.product else None,
                "name": item.product.name if item.product else None,
                "quantity": item.quantity,
                "returned_quantity": item.returned_quantity,
                "unit_price": str(item.unit_price),
                "line_total": str(item.line_total),
            }
            for item in invoice.items
        ],
        "returns": [
            {
                "id": ret.id,
                "invoice_item_id": ret.invoice_item_id,
                "quantity": ret.quantity,
                "refund_amount": str(ret.refund_amount),
                "reason": ret.reason,
                "created_at": ret.created_at.isoformat() if ret.created_at else None,
            }
            for ret in invoice.returns
        ],
    }


def get_open_cart(user_id: int) -> Cart | None:
    """Solo consulta el carrito abierto del usuario (sin crear ni hacer commit)."""
    return (
        Cart.query.options(*_cart_options())
        .filter_by(user_id=user_id, status="open")
        .order_by(Cart.id.desc())
        .first()
    )


def create_cart(user_id: int) -> Cart:
    """Crea explícitamente un carrito abierto si el usuario no tiene uno."""
    existing = get_open_cart(user_id)
    if existing:
        raise SalesServiceError("User already has an open cart.", 409)

    cart = Cart(user_id=user_id, status="open")
    db.session.add(cart)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise SalesServiceError("Could not create cart due to a conflict.", 409)

    return (
        Cart.query.options(*_cart_options())
        .filter_by(id=cart.id)
        .first()
    )


def get_or_create_open_cart(user_id: int) -> Cart:
    cart = get_open_cart(user_id)
    if cart:
        return cart

    cart = Cart(user_id=user_id, status="open")
    db.session.add(cart)
    db.session.commit()
    return (
        Cart.query.options(*_cart_options())
        .filter_by(id=cart.id)
        .first()
    )


def list_carts(current_user: User, target_user_id: int | None = None) -> list[Cart]:
    query = Cart.query.options(*_cart_options())
    if current_user.role == "admin":
        if target_user_id is not None:
            query = query.filter_by(user_id=target_user_id)
    else:
        query = query.filter_by(user_id=current_user.id)
    return query.order_by(Cart.id.desc()).all()


def cancel_cart(cart_id: int, current_user: User) -> Cart:
    cart = (
        Cart.query.options(*_cart_options())
        .filter_by(id=cart_id)
        .first()
    )
    if not cart:
        raise SalesServiceError(f"Cart with ID {cart_id} not found.", 404)

    if current_user.role != "admin" and cart.user_id != current_user.id:
        raise SalesServiceError("You do not have permission to cancel this cart.", 403)

    if cart.status != "open":
        raise SalesServiceError(f"Only open carts can be cancelled (current: {cart.status}).", 400)

    cart.status = "cancelled"
    db.session.commit()
    return cart


def add_item_to_cart(user_id: int, data: dict) -> Cart:
    product_id = _parse_positive_int(data.get("product_id"), "product_id")
    quantity = _parse_positive_int(data.get("quantity"), "quantity")

    product = db.session.get(Product, product_id)
    if not product or not product.is_active:
        raise SalesServiceError(f"Product with ID {product_id} not found or inactive.", 404)

    cart = get_or_create_open_cart(user_id)
    existing_item = CartItem.query.filter_by(cart_id=cart.id, product_id=product.id).first()

    new_quantity = quantity + (existing_item.quantity if existing_item else 0)
    if product.stock < new_quantity:
        raise SalesServiceError(
            f"Insufficient stock for product '{product.name}'. Available: {product.stock}.",
            400,
        )

    if existing_item:
        existing_item.quantity = new_quantity
        existing_item.unit_price = product.price
    else:
        existing_item = CartItem(
            cart_id=cart.id,
            product_id=product.id,
            quantity=quantity,
            unit_price=product.price,
        )
        db.session.add(existing_item)

    db.session.commit()
    return (
        Cart.query.options(*_cart_options())
        .filter_by(id=cart.id)
        .first()
    )


def update_cart_item(user_id: int, item_id: int, data: dict) -> Cart:
    quantity = _parse_positive_int(data.get("quantity"), "quantity")
    cart = Cart.query.filter_by(user_id=user_id, status="open").first()
    if not cart:
        raise SalesServiceError("No open cart found for user.", 404)

    item = CartItem.query.filter_by(id=item_id, cart_id=cart.id).first()
    if not item:
        raise SalesServiceError(f"Cart item with ID {item_id} not found.", 404)

    product = db.session.get(Product, item.product_id)
    if not product or not product.is_active:
        raise SalesServiceError("Product is no longer available.", 400)
    if product.stock < quantity:
        raise SalesServiceError(
            f"Insufficient stock for product '{product.name}'. Available: {product.stock}.",
            400,
        )

    item.quantity = quantity
    item.unit_price = product.price
    db.session.commit()
    return (
        Cart.query.options(*_cart_options())
        .filter_by(id=cart.id)
        .first()
    )


def remove_cart_item(user_id: int, item_id: int) -> Cart:
    cart = Cart.query.filter_by(user_id=user_id, status="open").first()
    if not cart:
        raise SalesServiceError("No open cart found for user.", 404)

    item = CartItem.query.filter_by(id=item_id, cart_id=cart.id).first()
    if not item:
        raise SalesServiceError(f"Cart item with ID {item_id} not found.", 404)

    db.session.delete(item)
    db.session.commit()
    return (
        Cart.query.options(*_cart_options())
        .filter_by(id=cart.id)
        .first()
    )


def checkout_cart(user_id: int, data: dict) -> Invoice:
    billing_address = (data.get("billing_address") or "").strip()
    payment_method = (data.get("payment_method") or "").strip()
    payment_reference = (data.get("payment_reference") or "").strip()

    if not billing_address or not payment_method or not payment_reference:
        raise SalesServiceError(
            "billing_address, payment_method, and payment_reference are required.",
            400,
        )

    cart = (
        Cart.query.options(*_cart_options())
        .filter_by(user_id=user_id, status="open")
        .first()
    )
    if not cart or not cart.items:
        raise SalesServiceError("Cannot checkout an empty or non-existent open cart.", 400)

    product_ids = [item.product_id for item in cart.items]
    products_by_id = {
        p.id: p for p in Product.query.filter(Product.id.in_(product_ids)).all()
    }

    subtotal = Decimal("0.00")
    invoice_items_to_create = []

    for cart_item in cart.items:
        product = products_by_id.get(cart_item.product_id)
        if not product or not product.is_active:
            raise SalesServiceError(
                f"Product ID {cart_item.product_id} is unavailable.",
                400,
            )
        if product.stock < cart_item.quantity:
            raise SalesServiceError(
                f"Insufficient stock for '{product.name}'. Available: {product.stock}.",
                400,
            )

        product.stock -= cart_item.quantity
        unit_price = Decimal(str(product.price))
        line_total = (unit_price * cart_item.quantity).quantize(Decimal("0.01"))
        subtotal += line_total

        invoice_items_to_create.append(
            InvoiceItem(
                product_id=product.id,
                quantity=cart_item.quantity,
                returned_quantity=0,
                unit_price=unit_price,
                line_total=line_total,
            )
        )

    invoice = Invoice(
        invoice_number=_generate_invoice_number(),
        user_id=user_id,
        cart_id=cart.id,
        billing_address=billing_address,
        payment_method=payment_method,
        payment_reference=payment_reference,
        subtotal=subtotal.quantize(Decimal("0.01")),
        total=subtotal.quantize(Decimal("0.01")),
        status="paid",
        items=invoice_items_to_create,
    )
    cart.status = "checked_out"

    db.session.add(invoice)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise SalesServiceError("Could not complete checkout due to a conflict.", 409)

    _invalidate_products_cache(product_ids)
    _invalidate_invoices_cache(
        invoice_id=invoice.id,
        invoice_number=invoice.invoice_number,
        user_id=user_id,
    )

    return (
        Invoice.query.options(*_invoice_options())
        .filter_by(id=invoice.id)
        .first()
    )


def list_invoices(current_user: User, target_user_id: int | None = None) -> list[dict]:
    scope = "admin" if current_user.role == "admin" else "user"
    effective_user_id = target_user_id if scope == "admin" else current_user.id

    cached = get_cached_invoices_list(scope=scope, target_user_id=effective_user_id)
    if cached is not None:
        return cached

    query = Invoice.query.options(*_invoice_options())
    if scope == "admin":
        if target_user_id is not None:
            query = query.filter_by(user_id=target_user_id)
    else:
        query = query.filter_by(user_id=current_user.id)

    invoices = query.order_by(Invoice.id.desc()).all()
    serialized = [serialize_invoice(inv) for inv in invoices]
    set_cached_invoices_list(serialized, scope=scope, target_user_id=effective_user_id)
    return serialized


def get_invoice_by_number(invoice_number: str, current_user: User) -> dict:
    normalized = (invoice_number or "").strip().upper()

    cached = get_cached_invoice_by_number(normalized)
    if cached is not None:
        if current_user.role != "admin" and cached.get("user_id") != current_user.id:
            raise SalesServiceError("You do not have permission to view this invoice.", 403)
        return cached

    invoice = (
        Invoice.query.options(*_invoice_options())
        .filter_by(invoice_number=normalized)
        .first()
    )
    if not invoice:
        raise SalesServiceError(f"Invoice '{invoice_number}' not found.", 404)

    if current_user.role != "admin" and invoice.user_id != current_user.id:
        raise SalesServiceError("You do not have permission to view this invoice.", 403)

    payload = serialize_invoice(invoice)
    set_cached_invoice_by_number(
        invoice_number=invoice.invoice_number,
        payload=payload,
        invoice_id=invoice.id,
    )
    return payload


def update_invoice(invoice_id: int, data: dict) -> Invoice:
    invoice = (
        Invoice.query.options(*_invoice_options())
        .filter_by(id=invoice_id)
        .first()
    )
    if not invoice:
        raise SalesServiceError(f"Invoice with ID {invoice_id} not found.", 404)

    if "billing_address" in data and data["billing_address"] is not None:
        cleaned = str(data["billing_address"]).strip()
        if not cleaned:
            raise SalesServiceError("billing_address cannot be empty.", 400)
        invoice.billing_address = cleaned

    if "status" in data and data["status"] is not None:
        blocked_direct_statuses = {"returned", "cancelled"}
        allowed_manual_statuses = {"paid", "partially_returned"}
        cleaned_status = str(data["status"]).strip().lower()

        if cleaned_status in blocked_direct_statuses:
            raise SalesServiceError(
                f"Status '{cleaned_status}' cannot be set directly via update_invoice; "
                "use the returns or cancellation workflow.",
                400,
            )

        if cleaned_status not in allowed_manual_statuses:
            raise SalesServiceError(
                f"Invalid invoice status. Allowed: {', '.join(sorted(allowed_manual_statuses))}.",
                400,
            )

        if invoice.status in blocked_direct_statuses and cleaned_status != invoice.status:
            raise SalesServiceError(
                f"Cannot change status of a {invoice.status} invoice.",
                409,
            )

        invoice.status = cleaned_status

    db.session.commit()
    _invalidate_invoices_cache(
        invoice_id=invoice.id,
        invoice_number=invoice.invoice_number,
        user_id=invoice.user_id,
    )
    return invoice


def delete_invoice(invoice_id: int) -> None:
    invoice = (
        Invoice.query.options(*_invoice_options())
        .filter_by(id=invoice_id)
        .first()
    )
    if not invoice:
        raise SalesServiceError(f"Invoice with ID {invoice_id} not found.", 404)

    if invoice.returns:
        raise SalesServiceError(
            "Cannot delete an invoice that has associated returns.",
            409,
        )

    invoice_number = invoice.invoice_number
    user_id = invoice.user_id
    product_ids = [item.product_id for item in invoice.items]
    products_by_id = (
        {p.id: p for p in Product.query.filter(Product.id.in_(product_ids)).all()}
        if product_ids
        else {}
    )

    restored_product_ids = []
    for item in invoice.items:
        pending_qty = item.quantity - item.returned_quantity
        if pending_qty > 0:
            product = products_by_id.get(item.product_id)
            if product:
                product.stock += pending_qty
                restored_product_ids.append(product.id)

    db.session.delete(invoice)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise SalesServiceError("Could not delete invoice due to a conflict.", 409)

    _invalidate_products_cache(restored_product_ids)
    _invalidate_invoices_cache(
        invoice_id=invoice_id,
        invoice_number=invoice_number,
        user_id=user_id,
    )


def create_return(invoice_number: str, data: dict) -> Return:
    normalized = (invoice_number or "").strip().upper()
    invoice = (
        Invoice.query.options(*_invoice_options())
        .filter_by(invoice_number=normalized)
        .first()
    )
    if not invoice:
        raise SalesServiceError(f"Invoice '{invoice_number}' not found.", 404)

    invoice_item_id = _parse_positive_int(data.get("invoice_item_id"), "invoice_item_id")
    quantity = _parse_positive_int(data.get("quantity"), "quantity")
    reason = (data.get("reason") or "").strip()
    if not reason:
        raise SalesServiceError("Return reason is required.", 400)

    invoice_item = InvoiceItem.query.filter_by(id=invoice_item_id, invoice_id=invoice.id).first()
    if not invoice_item:
        raise SalesServiceError("Invoice item not found in this invoice.", 404)

    available_to_return = invoice_item.quantity - invoice_item.returned_quantity
    if quantity > available_to_return:
        raise SalesServiceError(
            f"Cannot return {quantity} units. Remaining returnable quantity: {available_to_return}.",
            400,
        )

    product = db.session.get(Product, invoice_item.product_id)
    if product:
        product.stock += quantity

    invoice_item.returned_quantity += quantity
    refund_amount = (Decimal(str(invoice_item.unit_price)) * quantity).quantize(Decimal("0.01"))

    return_record = Return(
        invoice_id=invoice.id,
        invoice_item_id=invoice_item.id,
        quantity=quantity,
        refund_amount=refund_amount,
        reason=reason,
    )
    db.session.add(return_record)

    all_returned = all(item.returned_quantity == item.quantity for item in invoice.items)
    invoice.status = "returned" if all_returned else "partially_returned"

    db.session.commit()
    _invalidate_products_cache([invoice_item.product_id])
    _invalidate_invoices_cache(
        invoice_id=invoice.id,
        invoice_number=invoice.invoice_number,
        user_id=invoice.user_id,
    )
    return return_record