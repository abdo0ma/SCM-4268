"""Service A. One process owns the booking ledger and live subscriptions."""
import asyncio
import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

import grpc
import jwt
from defusedxml.ElementTree import fromstring
from defusedxml.common import DefusedXmlException
from xml.etree.ElementTree import ParseError
from fastapi import Depends, FastAPI, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from fastapi.security import HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

import capacity_pb2 as pb
import capacity_pb2_grpc as rpc
from auth import verify
from settings import LIMIT


@asynccontextmanager
async def lifespan(app):
    async with grpc.aio.insecure_channel(os.getenv("CAPACITY_ADDR", "127.0.0.1:50051")) as channel:
        app.state.desk = rpc.CapacityStub(channel)
        yield


app = FastAPI(title="Night Shift | Events 4268", version="1.0", lifespan=lifespan)
ledger = {}
listeners = {}
lock = asyncio.Lock()
bearer = HTTPBearer(auto_error=False)


class Seats(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    resource_id: str = Field(min_length=1, max_length=64, examples=["4268-R1"])
    seats: int = Field(ge=1, le=LIMIT, examples=[2])


class Booking(Seats):
    transaction_id: str = Field(examples=["e24078bafa7b40feaa14cb7d9b8cc92b"])
    revision: int = Field(examples=[1])


def user(credentials=Depends(bearer)):
    try:
        if credentials:
            return verify(credentials.credentials)
    except jwt.InvalidTokenError:
        pass
    raise HTTPException(401, "Bearer token required", headers={"WWW-Authenticate": "Bearer"})


def admin(claims=Depends(user)):
    if claims["role"] != "admin":
        raise HTTPException(403, "Administrator required")


async def call(method, message):
    try:
        return await method(message, timeout=2)
    except grpc.aio.AioRpcError as exc:
        status = {grpc.StatusCode.NOT_FOUND: 404, grpc.StatusCode.INVALID_ARGUMENT: 422,
                  grpc.StatusCode.FAILED_PRECONDITION: 409,
                  grpc.StatusCode.RESOURCE_EXHAUSTED: 409}.get(exc.code(), 503)
        raise HTTPException(status, exc.details() if status != 503 else "Capacity offline") from exc


async def available(key):
    return await call(app.state.desk.Read, pb.Resource(resource_id=key))


def lookup(tx):
    if tx not in ledger:
        raise HTTPException(404, "Unknown booking")
    return ledger[tx]


async def change(tx, data, action):
    async with lock:
        old = None if action == "created" else lookup(tx)
        key = data.resource_id if data else old.resource_id
        receipt = await call(app.state.desk.Change, pb.ChangeRequest(
            transaction_id=tx, resource_id=key, units=data.seats if data else 0,
            expected_revision=old.revision if old else 0))
        if data:
            ledger[tx] = Booking(**data.model_dump(), transaction_id=tx, revision=receipt.revision)
        else:
            del ledger[tx]
        for balance in receipt.affected:
            event = dict(transaction_id=tx, resource_id=balance.resource_id,
                         event_type=action, remaining=balance.remaining)
            for socket, keys in list(listeners.items()):
                if balance.resource_id in keys:
                    try:
                        await asyncio.wait_for(socket.send_json(event), timeout=1)
                    except (TimeoutError, RuntimeError, WebSocketDisconnect, OSError):
                        listeners.pop(socket, None)
        return ledger.get(tx)


@app.post("/bookings", status_code=201, dependencies=[Depends(user)])
async def create(data: Seats) -> Booking:
    return await change(uuid4().hex, data, "created")


@app.get("/bookings/{tx}", dependencies=[Depends(user)])
async def read(tx: str) -> Booking:
    return lookup(tx)


@app.put("/bookings/{tx}", dependencies=[Depends(admin)])
async def update(tx: str, data: Seats) -> Booking:
    return await change(tx, data, "updated")


@app.delete("/bookings/{tx}", status_code=204, dependencies=[Depends(admin)])
async def cancel(tx: str):
    await change(tx, None, "cancelled")
    return Response(status_code=204)


@app.websocket("/events")
async def stream(ws: WebSocket):
    try:
        scheme, _, token = ws.headers.get("authorization", "").partition(" ")
        verify(token if scheme.lower() == "bearer" else "")
    except jwt.InvalidTokenError:
        await ws.close(code=1008)
        return
    await ws.accept()
    listeners[ws] = set()
    try:
        while True:
            try:
                msg = json.loads(await ws.receive_text())
                if not isinstance(msg, dict) or msg.get("action") != "subscribe" or not isinstance(msg.get("resource_id"), str):
                    raise ValueError
                key = msg["resource_id"]
                async with lock:
                    state = await available(key)
                    await ws.send_json(dict(event_type="subscribed", resource_id=key, remaining=state.remaining))
                    listeners[ws].add(key)
            except (ValueError, HTTPException) as exc:
                await ws.send_json({"error": getattr(exc, "detail", "Expected subscribe and resource_id")})
    except WebSocketDisconnect:
        pass
    finally:
        listeners.pop(ws, None)


SOAP = "http://schemas.xmlsoap.org/soap/envelope/"
NS = "urn:scm:4268"


@app.get("/availability.wsdl", include_in_schema=False)
def contract():
    return Response(Path(__file__).with_name("availability.wsdl").read_bytes(), media_type="text/xml")


@app.post("/soap", include_in_schema=False)
async def soap(request: Request):
    status = 200
    try:
        root = fromstring(await request.body(), forbid_dtd=True)
        if root.tag != f"{{{SOAP}}}Envelope":
            raise ValueError
        key = root.findtext("s:Body/e:Availability/e:resource_id", namespaces={"s": SOAP, "e": NS})
        if not key:
            raise ValueError
        result = await available(key)
        body = f"<e:AvailabilityResponse><e:remaining>{result.remaining}</e:remaining></e:AvailabilityResponse>"
    except (HTTPException, ParseError, ValueError, DefusedXmlException) as exc:
        status = 500
        server = getattr(exc, "status_code", 0) == 503
        code, reason = ("Server", "Capacity offline") if server else ("Client", "Invalid resource or request")
        body = f"<s:Fault><faultcode>s:{code}</faultcode><faultstring>{reason}</faultstring></s:Fault>"
    return Response(f'<s:Envelope xmlns:s="{SOAP}" xmlns:e="{NS}"><s:Body>{body}</s:Body></s:Envelope>',
                    status_code=status, media_type="text/xml")
