# Night Shift · SCM-4268

Events booking lab for SCM lectures 4–6. Assignment number **4268**. Each booking holds **1 to 3 whole seats**. The same rule applies when an administrator edits a booking.

| Event | Resource ID | Initial seats |
|---|---|---:|
| Opening set | 4268-R1 | 4,288 |
| Late show | 4268-R2 | 4,293 |
| Encore | 4268-R3 | 4,298 |

The initial capacity is N + 20, followed by offsets of 5 and 10. See [assignment-config.json](assignment-config.json).

Service A owns bookings. REST writes go through its typed gRPC client to Service B, which owns the seat counts. SOAP reads and subscription acknowledgements query B too. B stages both sides of a transfer under a lock and keeps cancelled revisions to prevent a second release. A updates its ledger and sends notifications only after a successful reply.

## Run locally

Use Bash, Git, Python 3.12 with venv and curl. Tested with Python 3.12.16, FastAPI 0.115.12, Uvicorn 0.34.2, gRPC 1.86.1, PyJWT 2.10.1, websockets 15.0.1 and pytest 8.3.5. [requirements.txt](requirements.txt) pins every Python dependency. Run from the repository root.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export JWT_SECRET=$(python -c 'import secrets; print(secrets.token_hex(32))')
python capacity.py &
B=$!
CAPACITY_ADDR=127.0.0.1:50051 python -m uvicorn booking:app --port 8000 &
A=$!
```

Wait for Uvicorn to report startup. Each command launches a separate service. B binds to loopback by default and accepts GRPC_BIND. A can start without B and returns 503 for unavailable capacity. In this same shell run

```bash
python smoke.py
python client.py soap 4268-R1
python client.py soap invalid
python client.py watch 4268-R1 &
WATCH=$!
```

Wait for the subscribed message. Continue in the same shell. The console watcher stays connected throughout the booking.

```bash
USER_TOKEN=$(python auth.py user)
ADMIN_TOKEN=$(python auth.py admin)
url=http://127.0.0.1:8000/bookings
post=$(curl -fsS -H "Authorization: Bearer $USER_TOKEN" -H 'Content-Type: application/json' \
  -d '{"resource_id":"4268-R1","seats":2}' "$url")
echo "$post"
tx=$(echo "$post" | python -c 'import json,sys; print(json.load(sys.stdin)["transaction_id"])')
curl -i -H "Authorization: Bearer $USER_TOKEN" "$url/$tx"
python client.py soap 4268-R1
curl -i -X PUT -H "Authorization: Bearer $ADMIN_TOKEN" -H 'Content-Type: application/json' \
  -d '{"resource_id":"4268-R1","seats":3}' "$url/$tx"
curl -i -X DELETE -H "Authorization: Bearer $USER_TOKEN" "$url/$tx"
curl -i -X DELETE -H "Authorization: Bearer $ADMIN_TOKEN" "$url/$tx"
kill "$WATCH" "$A" "$B"
```

Expect 4,286 seats after creation, 4,285 after the update, HTTP 403 for the ordinary user and 4,288 after admin cancellation. To reset, stop both processes and relaunch both. Use one worker and one replica each. A restart of only one service can leave in-memory state inconsistent. A lost reply after B commits also requires a coordinated reset. This lab has no durable transaction recovery.

## Contracts and security

* [OpenAPI](openapi.json) and [interactive Swagger](http://127.0.0.1:8000/docs) cover the four booking operations. POST returns 201 with a generated transaction_id, resource_id, seats and revision 1. GET and PUT return 200 with that shape. DELETE returns 204. Invalid input returns 422, missing records 404 and capacity conflicts 409.
* The WebSocket at `ws://127.0.0.1:8000/events` accepts an Authorization bearer header at handshake. Send `{"action":"subscribe","resource_id":"4268-R1"}`. A move notifies both affected resources. See [actual messages](evidence/integration.log).
* [SOAP 1.1 WSDL](availability.wsdl) is served at /availability.wsdl. [client.py](client.py) sends XML to /soap. A bad ID returns HTTP 500 with a Client fault.
* [Proto3 contract](capacity.proto) uses Read and Change. Change with revision zero creates a reservation. A positive revision adjusts it. Zero units releases it. Regenerate the included stubs with `python -m grpc_tools.protoc -I. --python_out=. --pyi_out=. --grpc_python_out=. capacity.proto`.
* The local dummy account script signs 15-minute HS256 tokens. Both transports check issuer, audience, expiry and signature. Never commit secret values, tokens, shell histories or raw Secret manifests. Use an isolated machine or private lab cluster only. HTTP, WebSocket and gRPC are unencrypted. SOAP and gRPC are internal. Never publish ports to the internet.

## Tests and individual demonstration

```bash
source .venv/bin/activate
set -o pipefail
python -m pytest -vs | tee evidence/integration.log
```

The suite launches isolated localhost servers. A small two-event fixture exercises insufficient capacity without changing the assigned seed. It also shuts B down and checks the retained booking. A separate test races 16 requests for one seat. For a live change, edit the requested setting in assignment-config.json and run `python -m pytest -vs -k crud` to exercise the configured maximum and maximum plus one. Restore the assigned limit of 3 before submission.

## Docker and Kubernetes

Use Docker with Compose v2, kind, kubectl, Git, Bash, curl and Python 3.12. Run only on an isolated lab machine. For Compose alone, stop local services, export JWT_SECRET as above, then run

```bash
export TAG=v1
docker compose up -d --build
python smoke.py
docker compose down
```

The full local CI/CD command is `./pipeline.sh`. It uses committed HEAD, ignores uncommitted changes and writes [the pipeline log](evidence/pipeline.log). It tests in a fresh environment, builds scm-4268-booking and scm-4268-capacity with a v1-commit tag, probes Compose on loopback port 18068, loads both images into the dedicated kind cluster scm-4268 and applies the [manifests](k8s). It generates the booking-auth Secret at runtime, restarts both deployments, verifies CRUD through a port-forward, replaces the booking pod, compares UIDs and repeats the probe. A rerun resets lab data and rotates the signing key. The cluster remains available after success.

For a manual cluster demo after the pipeline succeeds, use a private terminal. This loads the cluster key into memory without printing it.

```bash
k() { kubectl --context kind-scm-4268 -n scm-4268 "$@"; }
k get pods,services
export JWT_SECRET=$(k get secret booking-auth -o jsonpath='{.data.JWT_SECRET}' | base64 -d)
k port-forward service/booking 8000:8000 &
PF=$!
# Wait for the forwarding message.
python smoke.py
kill "$PF"
unset JWT_SECRET
```

For direct internal gRPC inspection use `k port-forward service/capacity 50051:50051`. To remove only this dedicated cluster use `kind delete cluster --name scm-4268`.

## Evidence and handoff

The local [API and security log](evidence/integration.log) contains real responses. Check the final line of the pipeline log before claiming deployment success. On a Docker-enabled machine run the pipeline through completion, review the log for sensitive data, then commit the refreshed evidence.

```bash
git add evidence/pipeline.log
git commit -m "Record Compose, cluster and pod replacement results"
gh repo create SCM-4268 --public --source=. --remote=origin --push
```

The last command requires an authenticated GitHub CLI and creates a public repository. The instructor's later public instruction supersedes the handout's private setting. Public source reveals the assignment number, from which the ID suffix can be inferred. Submit only your GitHub **profile URL** by 17 December 2026. Review the implementation and be ready to make the requested live change yourself.

Original implementation prepared with AI assistance for this assignment. No existing project was cloned. The three capacity_pb2 files are compiler output from the included contract. External libraries are listed in requirements.txt. The image base is the official Python 3.12 slim image.

## Jenkins and hosted verification

Use a Jenkins Pipeline job named SCM-4268 with Pipeline script from SCM, the GitHub repository as the Git source, branch */main and script path Jenkinsfile. Use a dedicated Linux agent with the prerequisites above and access to its own Docker engine. Build Now runs the same pipeline and archives the log. The build URL in the console requires a Jenkins server reachable by the reviewer. A localhost URL works only on the host. Keep the Jenkins server authenticated and the lab services internal.

The GitHub workflow runs the same checks on a fresh Ubuntu runner on pushes to main or manual dispatch. Its deployment-log artifact is separate from Jenkins history. Review the run status before submitting evidence.
