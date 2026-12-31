#users.py
from flask import Blueprint, g, jsonify, request
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash
from ..extensions import db
from ..models import User
from ..utils.auth_helpers import admin_required

users_bp = Blueprint("users", __name__, url_prefix="/users")

ALLOWED_ROLES = {"client", "admin"}


def _serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "role": user.role,
        "is_active": user.is_active,
    }


@users_bp.get("")
@admin_required
def list_users():
    users = User.query.order_by(User.id).all()
    return jsonify({"users": [_serialize_user(u) for u in users]}), 200


@users_bp.get("/<int:user_id>")
@admin_required
def get_user(user_id: int):
    user = db.session.get(User, user_id)
    if not user:
        return jsonify({"error": "User not found"}), 404
    return jsonify({"user": _serialize_user(user)}), 200


@users_bp.post("")
@admin_required
def create_user_as_admin():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON payload"}), 400

    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    role = (data.get("role") or "admin").strip().lower()
    is_active = bool(data.get("is_active", True))

    if not name or not email or not password:
        return jsonify({"error": "Name, email, and password are required"}), 400

    if role not in ALLOWED_ROLES:
        return jsonify({"error": "Invalid role. Allowed roles: client, admin"}), 400

    if User.query.filter_by(email=email).first():
        return jsonify({"error": "Email already registered"}), 409

    user = User(
        name=name,
        email=email,
        password_hash=generate_password_hash(password),
        role=role,
        is_active=is_active,
    )

    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "Could not create user"}), 409

    return jsonify({"message": "User created successfully","user": _serialize_user(user),}), 201


@users_bp.route("/<int:user_id>", methods=["PUT", "PATCH"])
@admin_required
def update_user(user_id: int):
    user = db.session.get(User, user_id)
    if not user:
        return jsonify({"error": "User not found"}), 404

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid JSON payload"}), 400
    
    is_self = g.current_user.id == user.id

    if "name" in data and data["name"] is not None:
        cleaned_name = str(data["name"]).strip()
        if not cleaned_name:
            return jsonify({"error": "Name cannot be empty"}), 400
        user.name = cleaned_name

    if "email" in data and data["email"] is not None:
        cleaned_email = str(data["email"]).strip().lower()
        if not cleaned_email:
            return jsonify({"error": "Email cannot be empty"}), 400
        existing = User.query.filter(User.email == cleaned_email, User.id != user_id).first()
        if existing:
            return jsonify({"error": "Email already in use"}), 409
        user.email = cleaned_email

    if "role" in data and data["role"] is not None:
        cleaned_role = str(data["role"]).strip().lower()
        if cleaned_role not in ALLOWED_ROLES:
            return jsonify({"error": "Invalid role. Allowed roles: client, admin"}), 400
        if is_self and cleaned_role != user.role:
            return jsonify ({"error": "Admins cannot change their own role"}), 400
        user.role = cleaned_role

    if "is_active" in data:
        if not isinstance(data["is_active"], bool):
            return jsonify({"error": "is_active must be a boolean"}), 400
        if is_self and data["is_active"] is False:
            return jsonify({"error": "Admins cannot deactivate their own account"}), 400
            
        user.is_active = data["is_active"]

    if "password" in data and data["password"]:
        user.password_hash = generate_password_hash(str(data["password"]))

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "Could not update user"}), 409

    return jsonify({
        "message": "User updated successfully",
        "user": _serialize_user(user),
    }), 200


@users_bp.delete("/<int:user_id>")
@admin_required
def delete_user(user_id: int):
    user = db.session.get(User, user_id)
    if not user:
        return jsonify({"error": "User not found"}), 404

    if g.current_user.id == user.id:
        return jsonify({"error": "Admins cannot delete their own account"}), 400

    db.session.delete(user)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return jsonify({"error": "Cannot delete user with associated records"}), 409

    return jsonify({"message": "User deleted successfully"}), 200