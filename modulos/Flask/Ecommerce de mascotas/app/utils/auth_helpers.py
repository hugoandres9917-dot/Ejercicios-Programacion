from datetime import datetime, timezone
from functools import wraps
import jwt
from flask import current_app, g, jsonify, request
from ..models import User


def generate_access_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    expires_delta = current_app.config["JWT_ACCESS_TOKEN_EXPIRES"]
    payload = {
        "sub": str(user.id),
        "role": user.role,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    secret = current_app.config["SECRET_KEY"]
    token = jwt.encode(payload, secret, algorithm="HS256")
    return token.decode("utf-8") if isinstance(token, bytes) else token


def token_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        parts = auth_header.split()
        if len(parts) != 2 or parts[0].lower() != "bearer":
            return jsonify({"error": "Token is missing or invalid"}), 401

        token = parts[1]
        try:
            payload = jwt.decode(
                token,
                current_app.config["SECRET_KEY"],
                algorithms=["HS256"],
            )
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Token has expired"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "Invalid token"}), 401

        user = User.query.filter_by(id=payload.get("sub"), is_active=True).first()
        if not user:
            return jsonify({"error": "User not found or inactive"}), 401

        g.current_user = user
        return f(*args, **kwargs)

    return decorated_function


def role_required(*allowed_roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not hasattr(g, "current_user"):
                return jsonify({"error": "User not authenticated"}), 401

            if g.current_user.role not in allowed_roles:
                return jsonify({"error": "Insufficient permissions for this role"}), 403

            return f(*args, **kwargs)

        return decorated_function

    return decorator

def admin_required(f):
    @wraps(f)
    @token_required
    @role_required("admin")
    def decorated_function(*args, **kwargs):
        return f(*args, **kwargs)

    return decorated_function

