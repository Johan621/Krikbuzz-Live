def test_signup_and_login_flow(client):
    signup = client.post(
        "/api/auth/signup",
        json={"email": "alice@example.com", "password": "password123", "name": "Alice"},
    )
    assert signup.status_code == 201
    data = signup.json()
    assert "token" in data
    assert data["user"]["email"] == "alice@example.com"
    assert data["user"]["role"] == "fan"

    # Duplicate email rejected
    dup = client.post(
        "/api/auth/signup",
        json={"email": "alice@example.com", "password": "password123", "name": "Alice"},
    )
    assert dup.status_code == 409

    # Wrong password rejected
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "wrongpassword"},
    )
    assert bad_login.status_code == 401

    # Valid login succeeds
    login = client.post(
        "/api/auth/login",
        json={"email": "alice@example.com", "password": "password123"},
    )
    assert login.status_code == 200
    token = login.json()["token"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "alice@example.com"


def test_role_authorization_on_simulate(client, fan_auth, admin_auth):
    # Unauthenticated -> 401
    r0 = client.post("/api/matches/demo/simulate")
    assert r0.status_code == 401

    # Fan -> 403
    r1 = client.post(
        "/api/matches/demo/simulate",
        headers={"Authorization": f"Bearer {fan_auth['token']}"},
    )
    assert r1.status_code == 403

    # Admin -> 200
    r2 = client.post(
        "/api/matches/demo/simulate",
        json={"count": 2, "seed": 42},
        headers={"Authorization": f"Bearer {admin_auth['token']}"},
    )
    assert r2.status_code == 200
    assert r2.json()["count"] == 2
