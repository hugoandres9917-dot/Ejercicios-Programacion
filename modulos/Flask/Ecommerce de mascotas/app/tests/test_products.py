# tests/test_products.py


def test_list_and_get_product_success(client, client_headers, admin_headers, sample_product):
    list_res = client.get("/api/products", headers=client_headers)
    assert list_res.status_code == 200
    products = list_res.get_json()["products"]
    assert any(p["id"] == sample_product.id for p in products)

    # Segunda lectura para ejercitar caché de listado
    list_res_cached = client.get("/api/products", headers=client_headers)
    assert list_res_cached.status_code == 200
    assert list_res_cached.get_json()["products"] == products

    detail_res = client.get(f"/api/products/{sample_product.id}", headers=client_headers)
    assert detail_res.status_code == 200
    detail_body = detail_res.get_json()["product"]
    assert detail_body["id"] == sample_product.id
    assert detail_body["sku"] == sample_product.sku

    # Segunda lectura para ejercitar caché puntual
    detail_res_cached = client.get(f"/api/products/{sample_product.id}", headers=client_headers)
    assert detail_res_cached.status_code == 200
    assert detail_res_cached.get_json()["product"] == detail_body

    # Admin puede consultar producto inactivo tras desactivarlo
    delete_res = client.delete(f"/api/products/{sample_product.id}", headers=admin_headers)
    assert delete_res.status_code == 200
    assert delete_res.get_json()["deleted"] is True

    client_hidden_res = client.get(f"/api/products/{sample_product.id}", headers=client_headers)
    assert client_hidden_res.status_code == 404
    assert "not found" in client_hidden_res.get_json()["error"].lower()

    admin_visible_res = client.get(f"/api/products/{sample_product.id}", headers=admin_headers)
    assert admin_visible_res.status_code == 200
    assert admin_visible_res.get_json()["product"]["is_active"] is False


def test_create_product_success_and_validation_errors(client, admin_headers, client_headers):
    # Client no autorizado para crear productos
    forbidden_res = client.post(
        "/api/products",
        headers=client_headers,
        json={
            "sku": "DOG-001",
            "name": "Croquetas Premium",
            "category": "alimentos",
            "price": "22.50",
            "stock": 10,
        },
    )
    assert forbidden_res.status_code == 403
    assert "error" in forbidden_res.get_json()

    # Payload JSON inválido
    invalid_json_res = client.post(
        "/api/products",
        headers=admin_headers,
        data="not-json",
        content_type="application/json",
    )
    assert invalid_json_res.status_code == 400
    assert "invalid json payload" in invalid_json_res.get_json()["error"].lower()

    # Campos obligatorios faltantes
    missing_fields_res = client.post(
        "/api/products",
        headers=admin_headers,
        json={"sku": "DOG-001"},
    )
    assert missing_fields_res.status_code == 400
    assert "required fields" in missing_fields_res.get_json()["error"].lower()

    # Precio inválido
    bad_price_res = client.post(
        "/api/products",
        headers=admin_headers,
        json={
            "sku": "DOG-001",
            "name": "Croquetas Premium",
            "category": "alimentos",
            "price": 0,
            "stock": 10,
        },
    )
    assert bad_price_res.status_code == 400
    assert "positive decimal" in bad_price_res.get_json()["error"].lower()

    # Stock negativo
    bad_stock_res = client.post(
        "/api/products",
        headers=admin_headers,
        json={
            "sku": "DOG-001",
            "name": "Croquetas Premium",
            "category": "alimentos",
            "price": "22.50",
            "stock": -3,
        },
    )
    assert bad_stock_res.status_code == 400
    assert "non-negative integer" in bad_stock_res.get_json()["error"].lower()

    # Creación exitosa (SKU se normaliza a mayúsculas)
    created_res = client.post(
        "/api/products",
        headers=admin_headers,
        json={
            "sku": "dog-001",
            "name": "Croquetas Premium",
            "description": "Saco 5kg",
            "category": "alimentos",
            "price": "22.50",
            "stock": 10,
        },
    )
    assert created_res.status_code == 201
    created = created_res.get_json()["product"]
    assert created["sku"] == "DOG-001"
    assert created["stock"] == 10

    # SKU duplicado -> 409
    dup_res = client.post(
        "/api/products",
        headers=admin_headers,
        json={
            "sku": "DOG-001",
            "name": "Otro nombre",
            "category": "alimentos",
            "price": "22.50",
            "stock": 5,
        },
    )
    assert dup_res.status_code == 409
    assert "already exists" in dup_res.get_json()["error"].lower()


def test_update_and_delete_product_errors(client, admin_headers, sample_product):
    # Producto inexistente en GET, PATCH y DELETE
    missing_get = client.get("/api/products/999999", headers=admin_headers)
    assert missing_get.status_code == 404
    assert "not found" in missing_get.get_json()["error"].lower()

    missing_patch = client.patch(
        "/api/products/999999",
        headers=admin_headers,
        json={"price": "30.00"},
    )
    assert missing_patch.status_code == 404
    assert "not found" in missing_patch.get_json()["error"].lower()

    missing_delete = client.delete("/api/products/999999", headers=admin_headers)
    assert missing_delete.status_code == 404
    assert "not found" in missing_delete.get_json()["error"].lower()

    # is_active debe ser booleano
    bad_active = client.patch(
        f"/api/products/{sample_product.id}",
        headers=admin_headers,
        json={"is_active": "yes"},
    )
    assert bad_active.status_code == 400
    assert "boolean" in bad_active.get_json()["error"].lower()

    # Actualización válida e invalidación reflejada en GET puntual
    patch_res = client.patch(
        f"/api/products/{sample_product.id}",
        headers=admin_headers,
        json={"name": "Producto Actualizado", "price": "19.99", "stock": 25},
    )
    assert patch_res.status_code == 200
    updated = patch_res.get_json()["product"]
    assert updated["name"] == "Producto Actualizado"
    assert updated["stock"] == 25

    detail_res = client.get(f"/api/products/{sample_product.id}", headers=admin_headers)
    assert detail_res.status_code == 200
    assert detail_res.get_json()["product"]["name"] == "Producto Actualizado"
    assert detail_res.get_json()["product"]["stock"] == 25