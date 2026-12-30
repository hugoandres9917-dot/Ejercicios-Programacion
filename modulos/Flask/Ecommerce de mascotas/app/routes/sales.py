 # app/routes/sales.py

from flask import Blueprint, g, jsonify, request
from ..services.sales_service import (
    SalesServiceError,
    add_item_to_cart,
    cancel_cart,
    checkout_cart,
    create_cart,
    create_return,
    delete_invoice,
    get_invoice_by_number,
    get_open_cart,
    list_carts,
    list_invoices,
    remove_cart_item,
    serialize_cart,
    serialize_invoice,
    update_cart_item,
    update_invoice,
)
from ..utils.auth_helpers import admin_required, role_required, token_required

sales_bp = Blueprint("sales", __name__)


def _get_json_dict() -> tuple[dict | None, tuple | None]:
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return None, (jsonify({"error": "Invalid JSON payload"}), 400)
    return payload, None


def _parse_optional_user_id_param() -> tuple[int | None, tuple | None]:
    raw_user_id = request.args.get("user_id")
    if raw_user_id is None:
        return None, None
    try:
        user_id = int(raw_user_id)
    except ValueError:
        return None, (jsonify({"error": "user_id must be an integer"}), 400)
    if user_id <= 0:
        return None, (jsonify({"error": "user_id must be greater than zero"}), 400)
    return user_id, None


def _invoice_payload(invoice) -> dict:
    return invoice if isinstance(invoice, dict) else serialize_invoice(invoice)


@sales_bp.get("/carts")
@token_required
def get_user_carts():
    target_user_id, err_response = _parse_optional_user_id_param()
    if err_response:
        return err_response

    carts = list_carts(g.current_user, target_user_id=target_user_id)
    return jsonify({"carts": [serialize_cart(c) for c in carts]}), 200


@sales_bp.post("/carts")
@token_required
def create_user_cart():
    try:
        cart = create_cart(g.current_user.id)
    except SalesServiceError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"cart": serialize_cart(cart)}), 201


@sales_bp.get("/carts/current")
@token_required
def current_cart():
    cart = get_open_cart(g.current_user.id)
    if not cart:
        return jsonify({"error": "No open cart found for user"}), 404

    return jsonify({"cart": serialize_cart(cart)}), 200


@sales_bp.patch("/carts/<int:cart_id>/cancel")
@token_required
def cancel_user_cart(cart_id: int):
    try:
        cart = cancel_cart(cart_id, g.current_user)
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

    return jsonify({"invoice": _invoice_payload(invoice)}), 201


@sales_bp.get("/invoices")
@token_required
def get_user_invoices():
    target_user_id, err_response = _parse_optional_user_id_param()
    if err_response:
        return err_response

    invoices = list_invoices(g.current_user, target_user_id=target_user_id)
    return jsonify({"invoices": [_invoice_payload(inv) for inv in invoices]}), 200


@sales_bp.get("/invoices/<string:invoice_number>")
@token_required
def read_invoice(invoice_number: str):
    try:
        invoice = get_invoice_by_number(invoice_number, g.current_user)
    except SalesServiceError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"invoice": _invoice_payload(invoice)}), 200


@sales_bp.route("/invoices/<int:invoice_id>", methods=["PUT", "PATCH"])
@admin_required
def edit_invoice(invoice_id: int):
    payload, err_response = _get_json_dict()
    if err_response:
        return err_response

    try:
        invoice = update_invoice(invoice_id, payload)
    except SalesServiceError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"invoice": _invoice_payload(invoice)}), 200


@sales_bp.delete("/invoices/<int:invoice_id>")
@admin_required
def remove_invoice(invoice_id: int):
    try:
        delete_invoice(invoice_id)
    except SalesServiceError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"message": "Invoice deleted successfully"}), 200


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
        "invoice": _invoice_payload(invoice),
    }), 201