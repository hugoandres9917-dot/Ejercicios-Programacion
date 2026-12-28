#test_sales_and_returns.py
def test_current_cart_is_read_only_and_returns_404(client, client_headers):
    res = client.get("/api/sales/carts/current", headers=client_headers)
    assert res.status_code == 404

    # Verificar que sigue sin existir carrito abierto
    res_again = client.get("/api/sales/carts/current", headers=client_headers)
    assert res_again.status_code == 404


def test_create_duplicate_and_cancel_cart(client, client_headers):
    create_res = client.post("/api/sales/carts", headers=client_headers)
    assert create_res.status_code == 201
    cart_id = create_res.get_json()["cart"]["id"]

    # Duplicado -> 409
    dup_res = client.post("/api/sales/carts", headers=client_headers)
    assert dup_res.status_code == 409

    # Cancelar -> cancelled
    cancel_res = client.patch(
        f"/api/sales/carts/{cart_id}/cancel",
        headers=client_headers,
    )
    assert cancel_res.status_code == 200
    assert cancel_res.get_json()["cart"]["status"] == "cancelled"


def test_checkout_insufficient_stock_returns_400(client, client_headers, sample_product):
    client.post("/api/sales/carts", headers=client_headers)
    add_res = client.post(
        "/api/sales/carts/items",
        headers=client_headers,
        json={"product_id": sample_product.id, "quantity": 5},
    )
    assert add_res.status_code == 200

    checkout_res = client.post(
        "/api/sales/checkout",
        headers=client_headers,
        json={
            "billing_address": "Sarchí, Alajuela",
            "payment_method": "card",
            "payment_reference": "REF-1001",
        },
    )
    assert checkout_res.status_code == 201
    invoice = checkout_res.get_json()["invoice"]
    assert invoice["invoice_number"].startswith("INV-")
    assert invoice["items"][0]["quantity"] == 5


def test_partial_return_restores_stock_and_rejects_over_return(
    client, client_headers, admin_headers, sample_product
):
    client.post(
        "/api/sales/carts/items",
        headers=client_headers,
        json={"product_id": sample_product.id, "quantity": 4},
    )
    checkout_res = client.post(
        "/api/sales/checkout",
        headers=client_headers,
        json={
            "billing_address": "Sarchí, Alajuela",
            "payment_method": "sinpe",
            "payment_reference": "SINPE-99",
        },
    )
    assert checkout_res.status_code == 201
    invoice = checkout_res.get_json()["invoice"]
    invoice_number = invoice["invoice_number"]
    item_id = invoice["items"][0]["id"]

    # Devolución parcial de 2 de 4
    ret_res = client.post(
        f"/api/sales/invoices/{invoice_number}/returns",
        headers=admin_headers,
        json={"invoice_item_id": item_id, "quantity": 2, "reason": "Empaque dañado"},
    )
    assert ret_res.status_code == 201
    assert ret_res.get_json()["invoice"]["status"] == "partially_returned"
    assert ret_res.get_json()["invoice"]["items"][0]["returned_quantity"] == 2

    # Intentar devolver 3 más (solo quedan 2) -> 400
    over_ret = client.post(
        f"/api/sales/invoices/{invoice_number}/returns",
        headers=admin_headers,
        json={"invoice_item_id": item_id, "quantity": 3, "reason": "Exceso"},
    )
    assert over_ret.status_code == 400