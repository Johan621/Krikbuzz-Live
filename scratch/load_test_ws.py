import asyncio
import json
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

_tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_tmp_db_path = _tmp.name
_tmp.close()

os.environ["DATABASE_URL"] = f"sqlite:///{_tmp_db_path}"
os.environ["SIMULATOR_ENABLED"] = "false"
os.environ["REDIS_URL"] = ""
os.environ["GEMINI_API_KEY"] = ""

from app.core.database import SessionLocal, engine, init_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.simulator.engine import ensure_demo_match  # noqa: E402
from app.websocket.manager import ClientConnection  # noqa: E402


def _cleanup_temp_db(db_path: str) -> None:
    """Dispose SQLAlchemy connections and remove temporary SQLite DB and sidecars."""
    try:
        engine.dispose()
    except Exception:
        pass
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(f"{db_path}{suffix}")
        try:
            if candidate.exists():
                candidate.unlink()
        except OSError:
            pass


def _percentile(sorted_values: list[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    idx = max(0, min(len(sorted_values) - 1, int(len(sorted_values) * pct) - 1))
    return sorted_values[idx]


async def run_load_test() -> None:
    app = create_app()
    init_db()
    db = SessionLocal()
    try:
        demo_match = ensure_demo_match(db)
        start_seq = int(demo_match.last_seq or 0)
    finally:
        db.close()

    async with app.router.lifespan_context(app):
        ws_manager = app.state.ws_manager
        simulator = app.state.simulator

        num_clients = 50
        num_balls = 20
        client_events: dict[int, list[int]] = {i: [] for i in range(num_clients)}
        latencies_ms: list[float] = []
        send_times: dict[int, float] = {}

        class TimedFakeWS:
            def __init__(self, cid: int):
                self.cid = cid

            async def accept(self) -> None:
                pass

            async def send_json(self, data: dict) -> None:
                if data.get("type") == "ball":
                    seq = int(data["seq"])
                    client_events[self.cid].append(seq)
                    t0 = send_times.get(seq)
                    if t0 is not None:
                        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        for i in range(num_clients):
            conn = ClientConnection(
                websocket=TimedFakeWS(i),
                match_id="demo",
                replaying=False,
                max_sent_seq=start_seq,
            )
            ws_manager._rooms["demo"].add(conn)

        # Broadcast 20 continuous balls and measure fan-out latency
        expected: list[int] = []
        for i in range(num_balls):
            target_seq = start_seq + i + 1
            send_times[target_seq] = time.perf_counter()
            event = await simulator.step("demo", seed=500 + i)
            actual_seq = int(event["seq"])
            if actual_seq != target_seq:
                send_times[actual_seq] = send_times.pop(target_seq)
            expected.append(actual_seq)

        # Verify zero missing and zero duplicate events across all 50 clients
        expected_set = set(expected)
        missing = 0
        duplicates = 0
        for seqs in client_events.values():
            if len(seqs) != len(set(seqs)):
                duplicates += len(seqs) - len(set(seqs))
            missing += len(expected_set - set(seqs))

        if latencies_ms:
            latencies_ms.sort()
            avg_ms = statistics.mean(latencies_ms)
            p95_ms = _percentile(latencies_ms, 0.95)
            p99_ms = _percentile(latencies_ms, 0.99)
        else:
            avg_ms = 0.0
            p95_ms = 0.0
            p99_ms = 0.0

        print(
            json.dumps(
                {
                    "clients": num_clients,
                    "balls_broadcast": num_balls,
                    "start_seq": start_seq,
                    "expected_range": [expected[0], expected[-1]] if expected else [],
                    "total_deliveries": len(latencies_ms),
                    "missing_events": missing,
                    "duplicate_events": duplicates,
                    "avg_latency_ms": round(avg_ms, 2),
                    "p95_latency_ms": round(p95_ms, 2),
                    "p99_latency_ms": round(p99_ms, 2),
                },
                indent=2,
            )
        )


if __name__ == "__main__":
    try:
        asyncio.run(run_load_test())
    finally:
        _cleanup_temp_db(_tmp_db_path)
