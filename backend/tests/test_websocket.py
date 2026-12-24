import asyncio
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.websocket.manager import ConnectionManager


def test_websocket_replay_ordering_and_no_duplicates(client: TestClient, admin_auth: dict):
    # Generate 6 balls before connecting
    resp = client.post(
        "/api/matches/demo/simulate",
        json={"count": 6, "seed": 77},
        headers={"Authorization": f"Bearer {admin_auth['token']}"},
    )
    assert resp.status_code == 200

    # Connect with since=2 -> should replay seq 3, 4, 5, 6 in ascending order
    with client.websocket_connect("/ws?matchId=demo&since=2") as ws:
        received = []
        while True:
            msg = ws.receive_json()
            if msg["type"] == "sync":
                assert msg["replayed"] == 4
                assert msg["last_seq"] == 6
                break
            if msg["type"] == "ball":
                received.append(msg["seq"])

        assert received == [3, 4, 5, 6]

        # Now trigger 2 live balls
        sim_resp = client.post(
            "/api/matches/demo/simulate",
            json={"count": 2, "seed": 88},
            headers={"Authorization": f"Bearer {admin_auth['token']}"},
        )
        assert sim_resp.status_code == 200

        live_seqs = []
        while len(live_seqs) < 2:
            msg = ws.receive_json()
            if msg["type"] == "ball":
                live_seqs.append(msg["seq"])
        assert live_seqs == [7, 8]


def test_50_simultaneous_websocket_clients(client: TestClient, admin_auth: dict):
    # Seed 3 balls for initial replay
    client.post(
        "/api/matches/demo/simulate",
        json={"count": 3, "seed": 11},
        headers={"Authorization": f"Bearer {admin_auth['token']}"},
    )

    def _client_worker(idx: int) -> list[int]:
        seqs = []
        with client.websocket_connect("/ws?matchId=demo&since=0") as ws:
            while True:
                msg = ws.receive_json()
                if msg["type"] == "ball":
                    seqs.append(msg["seq"])
                elif msg["type"] == "sync":
                    break
        return seqs

    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=50) as pool:
        results = list(pool.map(_client_worker, range(50)))
    elapsed = time.perf_counter() - start

    assert len(results) == 50
    for r in results:
        assert r == [1, 2, 3]
    assert elapsed < 10.0  # comfortably fast for 50 concurrent replay connections


@pytest.mark.asyncio
async def test_replay_live_buffer_prevents_overtaking_and_duplicates():
    manager = ConnectionManager()
    sent_events: list[dict] = []

    class FakeWS:
        async def accept(self):
            pass

        async def send_json(self, data):
            sent_events.append(data)

    # Simulate client in REPLAYING state with max_sent_seq=2
    from app.websocket.manager import ClientConnection

    client_conn = ClientConnection(websocket=FakeWS(), match_id="demo", replaying=True, max_sent_seq=2)
    manager._rooms["demo"].add(client_conn)

    # Live event seq 3 and 4 arrive WHILE replaying
    await manager.broadcast_local("demo", {"type": "ball", "seq": 4})
    await manager.broadcast_local("demo", {"type": "ball", "seq": 3})

    # Replay sends seq 3
    await manager._safe_send_ball(client_conn, {"type": "ball", "seq": 3}, is_replay=True)

    # Drain buffered live events
    async with client_conn.send_lock:
        buffered = sorted(client_conn.pending_live, key=lambda e: e.get("seq", 0))
        client_conn.pending_live.clear()
        for ev in buffered:
            if ev["seq"] <= client_conn.max_sent_seq:
                continue
            client_conn.max_sent_seq = ev["seq"]
            await client_conn.websocket.send_json(ev)
        client_conn.replaying = False

    assert [e["seq"] for e in sent_events] == [3, 4]
