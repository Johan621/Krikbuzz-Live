from app.services.prediction_service import calculate_points


def test_prediction_bucket_scoring_math():
    assert calculate_points("0-5", 3) == (10, "0-5", True)
    assert calculate_points("0-5", 7) == (3, "6-10", False)
    assert calculate_points("0-5", 14) == (0, "11+", False)
    assert calculate_points("6-10", 6) == (10, "6-10", True)
    assert calculate_points("6-10", 12) == (3, "11+", False)
    assert calculate_points("11+", 11) == (10, "11+", True)
    assert calculate_points("11+", 2) == (0, "0-5", False)


def test_prediction_lifecycle_duplicate_and_locking(client, fan_auth, admin_auth):
    headers = {"Authorization": f"Bearer {fan_auth['token']}"}

    # Submit prediction for over 1 before over 1 begins
    r1 = client.post(
        "/api/matches/demo/predictions",
        json={"innings": 1, "over": 1, "bucket": "6-10"},
        headers=headers,
    )
    assert r1.status_code == 201
    assert r1.json()["status"] == "submitted"

    # Duplicate rejected at DB constraint level -> 409
    dup = client.post(
        "/api/matches/demo/predictions",
        json={"innings": 1, "over": 1, "bucket": "11+"},
        headers=headers,
    )
    assert dup.status_code == 409

    # Simulate 1 ball -> over 1 starts -> prediction automatically locks
    client.post(
        "/api/matches/demo/simulate",
        json={"count": 1, "seed": 5},
        headers={"Authorization": f"Bearer {admin_auth['token']}"},
    )
    mine = client.get("/api/matches/demo/predictions/me", headers=headers).json()
    assert mine[0]["status"] == "locked"

    # Another user trying to submit for over 1 after it started -> 409
    fan2 = client.post(
        "/api/auth/signup",
        json={"email": "fan2@example.com", "password": "securepassword", "name": "Fan Two"},
    ).json()
    late = client.post(
        "/api/matches/demo/predictions",
        json={"innings": 1, "over": 1, "bucket": "0-5"},
        headers={"Authorization": f"Bearer {fan2['token']}"},
    )
    assert late.status_code == 409

    # Simulate enough balls to complete over 1 (up to 10 balls handles any extras)
    for step in range(10):
        client.post(
            "/api/matches/demo/simulate",
            json={"count": 1, "seed": 50 + step},
            headers={"Authorization": f"Bearer {admin_auth['token']}"},
        )
        m = client.get("/api/matches/demo").json()
        if m["current_state"]["legal_balls"] >= 6:
            break

    # Prediction should now be scored and visible on leaderboard
    mine_after = client.get("/api/matches/demo/predictions/me", headers=headers).json()
    assert mine_after[0]["status"] == "scored"
    assert mine_after[0]["points"] in (0, 3, 10)

    lb = client.get("/api/matches/demo/leaderboard", headers=headers).json()
    assert len(lb["leaderboard"]) == 1
    assert lb["leaderboard"][0]["username"] == "Fan One"
    assert lb["leaderboard"][0]["is_current_user"] is True
