def test_exact_api_contract(client, admin_auth):
    # GET /api/health
    h = client.get("/api/health")
    assert h.status_code == 200
    assert h.json() == {"status": "ok"}

    # POST /api/auth/signup
    s = client.post(
        "/api/auth/signup",
        json={"email": "user@example.com", "password": "securepassword", "name": "User"},
    )
    assert s.status_code == 201
    assert "token" in s.json() and "user" in s.json()

    # POST /api/auth/login
    l = client.post(
        "/api/auth/login",
        json={"email": "user@example.com", "password": "securepassword"},
    )
    assert l.status_code == 200
    token = l.json()["token"]
    assert "token" in l.json() and "user" in l.json()
    fan_headers = {"Authorization": f"Bearer {token}"}

    # GET /api/matches
    matches = client.get("/api/matches")
    assert matches.status_code == 200
    assert any(m["id"] == "demo" for m in matches.json())

    # POST /api/matches/:id/predictions
    pred = client.post(
        "/api/matches/demo/predictions",
        json={"innings": 1, "over": 5, "bucket": "6-10"},
        headers=fan_headers,
    )
    assert pred.status_code == 201

    # POST /api/matches/:id/simulate (admin)
    sim = client.post(
        "/api/matches/demo/simulate",
        json={"count": 3, "seed": 123},
        headers={"Authorization": f"Bearer {admin_auth['token']}"},
    )
    assert sim.status_code == 200

    # GET /api/matches/:id/balls?since=<seq>
    balls = client.get("/api/matches/demo/balls?since=0")
    assert balls.status_code == 200
    body = balls.json()
    assert "balls" in body and len(body["balls"]) == 3

    # GET /api/matches/:id/leaderboard
    lb = client.get("/api/matches/demo/leaderboard")
    assert lb.status_code == 200
    assert "leaderboard" in lb.json()

    # POST /api/matches/:id/chat
    chat = client.post(
        "/api/matches/demo/chat",
        json={"text": "Great shot!"},
        headers=fan_headers,
    )
    assert chat.status_code == 201

    # POST /api/matches/:id/ask
    ask = client.post(
        "/api/matches/demo/ask",
        json={"question": "Who is the top scorer?"},
    )
    assert ask.status_code == 200
    assert "answer" in ask.json()

    # WS /ws?matchId=demo&since=0
    with client.websocket_connect("/ws?matchId=demo&since=0") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "ball"
        assert msg["seq"] == 1
