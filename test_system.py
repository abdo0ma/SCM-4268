import os
import secrets
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import grpc
import httpx
import jwt
import pytest
from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect

os.environ.setdefault("JWT_SECRET", secrets.token_hex(32))
import capacity_pb2 as pb
import capacity_pb2_grpc as rpc
from auth import issue, KEY
from capacity import serve
from settings import CONFIG, LIMIT
from smoke import exercise, headers, balance


@pytest.fixture
def pair(request):
    server, port = serve("127.0.0.1:0", getattr(request, "param", None))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        http = sock.getsockname()[1]
    base = f"http://127.0.0.1:{http}"
    address = f"127.0.0.1:{port}"
    process = subprocess.Popen([sys.executable, "-m", "uvicorn", "booking:app",
                                "--port", str(http), "--log-level", "error"],
                               env=dict(os.environ, CAPACITY_ADDR=address))
    try:
        with httpx.Client(base_url=base, headers=headers("admin"), timeout=6) as api:
            for _ in range(150):
                try:
                    if api.get("/openapi.json").status_code == 200:
                        break
                except httpx.ConnectError:
                    time.sleep(.05)
            else:
                pytest.fail("Service A did not start")
            yield base, api, server, address
    finally:
        process.terminate()
        process.wait(timeout=10)
        server.stop(0).wait()


def test_crud_live_socket_soap_and_roles(pair):
    base = pair[0]
    for key, seats in CONFIG["resources"].items():
        assert balance(base, key) == seats
    exercise(base)


def test_jwt_rest_and_handshake(pair):
    base, api, *_ = pair
    token = issue("user")
    claims = jwt.decode(token, options={"verify_signature": False})
    cases = {"missing": None, "malformed": "bad", "signature": jwt.encode(claims, secrets.token_hex(32))}
    for field, value in [("exp", 1), ("iss", "wrong"), ("aud", "wrong")]:
        cases[field] = jwt.encode({**claims, field: value}, KEY)
    for label, value in cases.items():
        auth = {"Authorization": "Bearer " + value} if value else {}
        assert httpx.get(base + "/bookings/x", headers=auth).status_code == 401
        with pytest.raises(InvalidStatus) as err:
            connect(base.replace("http", "ws") + "/events", additional_headers=auth)
        assert err.value.response.status_code == 403
        print(label, "REST 401 WS 403")
    assert api.get("/bookings/x").status_code == 404


@pytest.mark.parametrize("pair", [{"A": 3, "B": 1}], indirect=True)
def test_boundaries_failed_moves_and_outage(pair):
    base, api, server, _ = pair
    def data(n, key="A"):
        return dict(resource_id=key, seats=n)
    for n in [0, -1, LIMIT+1, True, "1", 1.5]:
        assert api.post("/bookings", json=data(n)).status_code == 422
    assert api.post("/bookings", json=data(1, "X")).status_code == 404
    original = api.post("/bookings", json=data(2)).json()
    path = "/bookings/" + original["transaction_id"]
    assert api.post("/bookings", json=data(2)).status_code == 409
    assert api.put(path, json=data(2, "B")).status_code == 409
    assert api.get(path).json() == original
    assert (balance(base, "A"), balance(base, "B")) == (1, 1)
    moved = api.put(path, json=data(1, "B")).json()
    assert (balance(base, "A"), balance(base, "B")) == (3, 0)
    server.stop(0).wait()
    assert api.post("/bookings", json=data(1)).status_code == 503
    assert api.put(path, json=data(1)).status_code == 503
    assert api.delete(path).status_code == 503
    assert api.get(path).json() == moved
    print("Insufficient seats 409, failed transfer unchanged, offline writes 503, ledger retained")


def test_grpc_concurrent_last_seat_and_duplicate_release():
    server, port = serve("127.0.0.1:0", {"A": 1})
    try:
        with grpc.insecure_channel(f"127.0.0.1:{port}") as channel:
            stub = rpc.CapacityStub(channel)
            def reserve(i):
                try:
                    stub.Change(pb.ChangeRequest(transaction_id=str(i), resource_id="A", units=1), timeout=3)
                    return str(i)
                except grpc.RpcError as exc:
                    assert exc.code() == grpc.StatusCode.RESOURCE_EXHAUSTED
            with ThreadPoolExecutor(8) as workers:
                winners = list(filter(None, workers.map(reserve, range(16))))
            assert len(winners) == 1
            release = pb.ChangeRequest(transaction_id=winners[0], resource_id="A", expected_revision=1)
            stub.Change(release, timeout=3)
            for bad, code in [(release, grpc.StatusCode.FAILED_PRECONDITION),
                              (pb.ChangeRequest(resource_id="A", units=1), grpc.StatusCode.INVALID_ARGUMENT)]:
                with pytest.raises(grpc.RpcError) as err:
                    stub.Change(bad, timeout=3)
                assert err.value.code() == code
            assert stub.Read(pb.Resource(resource_id="A"), timeout=3).remaining == 1
    finally:
        server.stop(0).wait()
