#sale.py

from flask import Blueprint, g, jsonify, request
from ..services.sales_service import (
    SalesServiceError,
    add_item_to_cart,
    checkout_cart,
    create_return,
    get_invoice_by_number,
    get_or_create_open_cart,
    remove_cart_item,
    serialize_cart,
    serialize_invoice,
    update_cart_item,
)
from ..utils.auth_helpers import role_required, token_required

sales_bp = Blueprint("sales", __name__)


def _get_json_dict() -> tuple[dict | None, tuple | None]:
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return None, (jsonify({"error": "Invalid JSON payload"}), 400)
    return payload, None


# --- Carritos (usuario autenticado sobre su propio carrito abierto) ---


@sales_bp.get("/carts/current")
@token_required
def current_cart():
    try:
        cart = get_or_create_open_cart(g.current_user.id)
    except SalesServiceError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"cart": serialize_cart(cart)}), 200


@sales_bp.post("/carts/items")
@token_required
def add_cart_item():
    payload, err_response = _get_json_dict()
    if err_response:
        return err_response

    try:
        cart = add_item_to_cart(g.current_user.id, payload)
    except SalesServiceError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"cart": serialize_cart(cart)}), 200


@sales_bp.patch("/carts/items/<int:item_id>")
@token_required
def patch_cart_item(item_id: int):
    payload, err_response = _get_json_dict()
    if err_response:
        return err_response

    try:
        cart = update_cart_item(g.current_user.id, item_id, payload)
    except SalesServiceError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"cart": serialize_cart(cart)}), 200


@sales_bp.delete("/carts/items/<int:item_id>")
@token_required
def delete_cart_item(item_id: int):
    try:
        cart = remove_cart_item(g.current_user.id, item_id)
    except SalesServiceError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"cart": serialize_cart(cart)}), 200


# --- Checkout / Conversión a venta y Facturas ---


@sales_bp.post("/checkout")
@token_required
def checkout():
    payload, err_response = _get_json_dict()
    if err_response:
        return err_response

    try:
        invoice = checkout_cart(g.current_user.id, payload)
    except SalesServiceError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"invoice": serialize_invoice(invoice)}), 201


@sales_bp.get("/invoices/<string:invoice_number>")
@token_required
def read_invoice(invoice_number: str):
    try:
        invoice = get_invoice_by_number(invoice_number, g.current_user)
    except SalesServiceError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"invoice": serialize_invoice(invoice)}), 200


# --- Devoluciones (restringido a rol admin) ---


@sales_bp.post("/invoices/<string:invoice_number>/returns")
@token_required
@role_required("admin")
def register_return(invoice_number: str):
    payload, err_response = _get_json_dict()
    if err_response:
        return err_response

    try:
        return_record = create_return(invoice_number, payload)
        invoice = get_invoice_by_number(invoice_number, g.current_user)
    except SalesServiceError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({
        "return": {
            "id": return_record.id,
            "invoice_id": return_record.invoice_id,
            "invoice_item_id": return_record.invoice_item_id,
            "quantity": return_record.quantity,
            "refund_amount": str(return_record.refund_amount),
            "reason": return_record.reason,
            "created_at": (
                return_record.created_at.isoformat()
                if return_record.created_at
                else None
            ),
        },
        "invoice": serialize_invoice(invoice),
    }), 201