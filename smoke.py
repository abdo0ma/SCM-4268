"""Exercise a running pair with a temporary booking and restore the balance."""
import json
from xml.etree.ElementTree import fromstring
import httpx
from websockets.sync.client import connect
from auth import issue
from client import BASE, soap
from settings import LIMIT


def headers(role):
    return {"Authorization": "Bearer " + issue(role)}


def balance(base, key):
    response = soap(key, base)
    response.raise_for_status()
    return int(fromstring(response.content).findtext(".//{urn:scm:4268}remaining"))


def exercise(base=BASE):
    key = "4268-R1"
    user, admin = headers("user"), headers("admin")
    start = balance(base, key)
    with httpx.Client(base_url=base, headers=user) as api, connect(
            base.replace("http", "ws", 1) + "/events", additional_headers=user) as ws:
        def receive():
            event = json.loads(ws.recv(timeout=4))
            print("WS", event)
            return event

        ws.send("bad json")
        assert "error" in receive()
        for resource in ["missing", key]:
            ws.send(json.dumps(dict(action="subscribe", resource_id=resource)))
            ack = receive()
            if resource == key:
                assert ack == dict(event_type="subscribed", resource_id=key, remaining=start)
            else:
                assert "error" in ack
        data = dict(resource_id=key, seats=1)
        created = api.post("/bookings", json=data)
        assert created.status_code == 201
        tx = created.json()["transaction_id"]
        path = "/bookings/" + tx

        def check(action, seats):
            assert receive() == dict(event_type=action, resource_id=key,
                                     transaction_id=tx, remaining=start-seats)
            reply = soap(key, base)
            print("SOAP", reply.text)
            assert int(fromstring(reply.content).findtext(".//{urn:scm:4268}remaining")) == start-seats

        check("created", 1)
        assert api.get(path).json() == created.json()
        assert api.put(path, json=data).status_code == api.delete(path).status_code == 403
        assert api.put(path, headers=admin, json=dict(data, seats=LIMIT+1)).status_code == 422
        assert api.get(path).json() == created.json()
        assert balance(base, key) == start-1
        assert api.put(path, headers=admin, json=dict(data, seats=LIMIT)).status_code == 200
        check("updated", LIMIT)
        assert api.delete(path, headers=admin).status_code == 204
        check("cancelled", 0)
        assert api.delete(path, headers=admin).status_code == api.get(path).status_code == 404
        assert balance(base, key) == start
        fault = soap("missing", base)
        print("SOAP", fault.text)
        assert fault.status_code == 500 and fromstring(fault.content).find(".//{*}Fault") is not None
        print("REST POST 201 GET 200 PUT 200 DELETE 204 | user PUT/DELETE 403 | invalid PUT 422")


if __name__ == "__main__":
    exercise()
