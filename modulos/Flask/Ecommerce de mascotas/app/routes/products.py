# products.py
from flask import Blueprint, g, jsonify, request
from ..services.product_service import (
    ProductServiceError,
    create_product,
    deactivate_product,
    get_product_payload_by_id,
    list_products,
    serialize_product,
    update_product,
)
from ..utils.auth_helpers import role_required, token_required

products_bp = Blueprint("products", __name__)


@products_bp.get("")
@token_required
def get_all_products():
    include_inactive = (g.current_user.role == "admin") and (
        request.args.get("include_inactive") == "true"
    )
    category = request.args.get("category")
    items = list_products(include_inactive=include_inactive, category=category)
    return jsonify({"products": items}), 200


@products_bp.get("/<int:product_id>")
@token_required
def get_single_product(product_id: int):
    include_inactive = g.current_user.role == "admin"
    try:
        payload = get_product_payload_by_id(
            product_id,
            include_inactive=include_inactive,
        )
    except ProductServiceError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"product": payload}), 200


@products_bp.post("")
@token_required
@role_required("admin")
def create_new_product():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Invalid JSON payload"}), 400

    try:
        product = create_product(payload)
    except ProductServiceError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"product": serialize_product(product)}), 201


@products_bp.put("/<int:product_id>")
@products_bp.patch("/<int:product_id>")
@token_required
@role_required("admin")
def modify_product(product_id: int):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Invalid JSON payload"}), 400

    try:
        product = update_product(product_id, payload)
    except ProductServiceError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"product": serialize_product(product)}), 200


@products_bp.delete("/<int:product_id>")
@token_required
@role_required("admin")
def remove_product(product_id: int):
    try:
        product = deactivate_product(product_id)
    except ProductServiceError as exc:
        return jsonify({"error": exc.message}), exc.status_code

    return jsonify({"product": serialize_product(product), "deleted": True}), 200