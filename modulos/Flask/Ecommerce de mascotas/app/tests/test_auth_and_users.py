# app/tests/test_auth_and_users.py
def test_register_forces_client_role(client):
    res = client.post(
        "/api/auth/register",
        json={
            "name": "Hugo",
            "email": "hugo@test.local",
            "password": "Password123!",
            "role": "admin",
        },
    )
    assert res.status_code == 201
    data = res.get_json()
    assert data["user"]["role"] == "client"


def test_login_invalid_credentials_returns_401(client):
    res = client.post(
        "/api/auth/login",
        json={"email": "noexiste@test.local", "password": "wrong"},
    )
    assert res.status_code == 401


def test_users_crud_requires_admin(client, client_headers):
    res_no_token = client.get("/api/users")
    assert res_no_token.status_code == 401

    res_client = client.get("/api/users", headers=client_headers)
    assert res_client.status_code == 403


def test_admin_can_create_edit_and_not_self_delete(client, admin_headers, admin_user):
    create_res = client.post(
        "/api/users",
        headers=admin_headers,
        json={
            "name": "Segundo Admin",
            "email": "admin2@test.local",
            "password": "AdminPass123!",
            "role": "admin",
        },
    )
    assert create_res.status_code == 201
    created_id = create_res.get_json()["user"]["id"]
    assert create_res.get_json()["user"]["role"] == "admin"

    patch_res = client.patch(
        f"/api/users/{created_id}",
        headers=admin_headers,
        json={"name": "Admin Editado"},
    )
    assert patch_res.status_code == 200
    assert patch_res.get_json()["user"]["name"] == "Admin Editado"

    self_del = client.delete(f"/api/users/{admin_user.id}", headers=admin_headers)
    assert self_del.status_code == 400

    del_res = client.delete(f"/api/users/{created_id}", headers=admin_headers)
    assert del_res.status_code == 200