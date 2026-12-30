from flask import Flask, jsonify
from . import models  # noqa: F401 - asegura que SQLAlchemy registre los modelos
from .cli import register_commands
from .config import Config
from .extensions import db, init_redis


def create_app(config_class: type[Config] = Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Inicializar extensiones
    db.init_app(app)
    redis_url = app.config.get("REDIS_URL")
    if redis_url:
        init_redis(redis_url)

    # Registrar blueprints
    from .routes import api_bp
    from .routes.users import users_bp

    app.register_blueprint(api_bp, url_prefix="/api")
    app.register_blueprint(users_bp, url_prefix="/api/users")

    # Comandos CLI (ej. flask create-admin)
    register_commands(app)

    # Manejo de errores JSON consistente
    @app.errorhandler(400)
    def bad_request_error(error):
        return jsonify({"error": "Bad request"}), 400

    @app.errorhandler(401)
    def unauthorized_error(error):
        return jsonify({"error": "Unauthorized"}), 401

    @app.errorhandler(403)
    def forbidden_error(error):
        return jsonify({"error": "Forbidden"}), 403

    @app.errorhandler(404)
    def not_found_error(error):
        return jsonify({"error": "Resource not found"}), 404

    @app.errorhandler(405)
    def method_not_allowed_error(error):
        return jsonify({"error": "Method not allowed"}), 405

    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        return jsonify({"error": "Internal server error"}), 500

    @app.get("/health")
    def health():
        return jsonify({"status": "ok"}), 200

    return app