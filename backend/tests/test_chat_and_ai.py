def test_chat_moderation_and_rate_limit(client, fan_auth):
    headers = {"Authorization": f"Bearer {fan_auth['token']}"}

    # Abusive message rejected with 422
    bad = client.post(
        "/api/matches/demo/chat",
        json={"text": "You are such an idiot!"},
        headers=headers,
    )
    assert bad.status_code == 422

    # 5 valid messages succeed within 10 seconds
    for i in range(5):
        ok = client.post(
            "/api/matches/demo/chat",
            json={"text": f"Great shot number {i + 1}!"},
            headers=headers,
        )
        assert ok.status_code == 201

    # 6th message within window returns 429
    limited = client.post(
        "/api/matches/demo/chat",
        json={"text": "One too many"},
        headers=headers,
    )
    assert limited.status_code == 429

    # History persists valid messages
    history = client.get("/api/matches/demo/chat").json()
    assert len(history["messages"]) == 5


def test_ask_the_match_grounding_and_refusal(client, admin_auth):
    # Before any balls -> explicitly says cannot answer
    empty_ans = client.post("/api/matches/demo/ask", json={"question": "Who is the top scorer?"})
    assert empty_ans.status_code == 200
    assert "cannot answer" in empty_ans.json()["answer"].lower()

    # Simulate 6 balls
    client.post(
        "/api/matches/demo/simulate",
        json={"count": 6, "seed": 202},
        headers={"Authorization": f"Bearer {admin_auth['token']}"},
    )
    detail = client.get("/api/matches/demo").json()
    expected_runs = detail["current_state"]["runs"]

    score_ans = client.post("/api/matches/demo/ask", json={"question": "How many runs has the team scored?"})
    assert score_ans.status_code == 200
    assert str(expected_runs) in score_ans.json()["answer"]

    # Out-of-scope question refuses cleanly
    weather_ans = client.post("/api/matches/demo/ask", json={"question": "What is the weather humidity?"})
    assert weather_ans.status_code == 200
    assert "cannot answer" in weather_ans.json()["answer"].lower()
