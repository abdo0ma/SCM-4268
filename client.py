"""Console probes. No credentials are printed."""
import argparse
import os
from xml.sax.saxutils import escape
import httpx
from websockets.sync.client import connect

BASE = os.getenv("BASE_URL", "http://127.0.0.1:8000")


def soap(key, base=BASE):
    envelope = f'''<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" xmlns:e="urn:scm:4268">
    <s:Body><e:Availability><e:resource_id>{escape(key)}</e:resource_id></e:Availability></s:Body></s:Envelope>'''
    return httpx.post(base + "/soap", content=envelope, headers={
        "Content-Type": "text/xml", "SOAPAction": '"urn:scm:4268/Availability"'})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["soap", "watch"])
    parser.add_argument("event", nargs="?", default="4268-R1")
    args = parser.parse_args()
    if args.mode == "soap":
        print(soap(args.event).text)
    else:
        import json
        from auth import issue
        with connect(BASE.replace("http", "ws", 1) + "/events",
                     additional_headers={"Authorization": "Bearer " + issue("user")}) as ws:
            ws.send(json.dumps({"action": "subscribe", "resource_id": args.event}))
            for event in ws:
                print(event, flush=True)
