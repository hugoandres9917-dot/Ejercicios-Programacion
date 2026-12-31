#conftest.py

import pytest
from werkzeug.security import generate_password_hash
from app import create_app
from app.config import Config
from app.extensions import db
from app.models import Product, User
from app.utils.auth_helpers import generate_access_token
import app.utils.cache as cache_module


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SECRET_KEY = "test-secret-key-with-at-least-32-bytes-for-hs256!"
    REDIS_URL = None
    CACHE_DEFAULT_TTL = 600


@pytest.fixture()
def app(monkeypatch):
    memory_cache = {}

    def fake_get(key):
        return memory_cache.get(key)

    def fake_set(key, value, ttl=None):
        memory_cache[key] = value

    def fake_delete(*keys):
        for k in keys:
            memory_cache.pop(k, None)

    def fake_delete_pattern(pattern):
        prefix = pattern.split("*", 1)[0]
        for k in [key for key in memory_cache if key.startswith(prefix)]:
            memory_cache.pop(k, None)

    monkeypatch.setattr(cache_module, "cache_get_json", fake_get)
    monkeypatch.setattr(cache_module, "cache_set_json", fake_set)
    monkeypatch.setattr(cache_module, "cache_delete", fake_delete)
    monkeypatch.setattr(cache_module, "cache_delete_pattern", fake_delete_pattern)

    application = create_app(TestConfig)
    with application.app_context():
        db.create_all()
        yield application
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def admin_user(app):
    with app.app_context():
        user = User(
            name="Admin Test",
            email="admin@test.local",
            password_hash=generate_password_hash("AdminPass123!"),
            role="admin",
            is_active=True,
        )
        db.session.add(user)
        db.session.commit()
        db.session.refresh(user)
        return user


@pytest.fixture()
def client_user(app):
    with app.app_context():
        user = User(
            name="Cliente Test",
            email="cliente@test.local",
            password_hash=generate_password_hash("ClientPass123!"),
            role="client",
            is_active=True,
        )
        db.session.add(user)
        db.session.commit()
        db.session.refresh(user)
        return user


@pytest.fixture()
def admin_headers(app, admin_user):
    with app.app_context():
        user = db.session.get(User, admin_user.id)
        token = generate_access_token(user)
        return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def client_headers(app, client_user):
    with app.app_context():
        user = db.session.get(User, client_user.id)
        token = generate_access_token(user)
        return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def sample_product(app):
    with app.app_context():
        product = Product(
            sku="PET-FOOD-01",
            name="Croquetas Premium",
            description="Alimento balanceado",
            category="alimentos",
            price=25.00,
            stock=10,
            is_active=True,
        )
        db.session.add(product)
        db.session.commit()
        db.session.refresh(product)
        return product