# SCM-4268 | Event booking

Each booking is for **1 to 3 seats**. For example, booking 2 seats at `4268-R1` leaves 4,286 available. Cancelling the booking brings it back to 4,288.

| Event ID | Starting seats |
| --- | ---: |
| 4268-R1 | 4,288 |
| 4268-R2 | 4,293 |
| 4268-R3 | 4,298 |

The booking service handles REST requests and sends live updates over WebSocket. It uses gRPC to ask the capacity service how many seats are left and to reserve or release them. You can also check availability through SOAP.

## Run locally

Use Python 3.12 and Bash. From the project folder, run these commands in one terminal.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
export JWT_SECRET=$(python -c 'import secrets; print(secrets.token_hex(32))')
python capacity.py &
capacity_pid=$!
python -m uvicorn booking:app &
booking_pid=$!
```

Once both services are running, try `python smoke.py`. It creates, updates and cancels a booking while checking the seat count.

## Try a booking

1. Run `python auth.py user` and copy the token.
2. Open [Swagger](http://127.0.0.1:8000/docs), click **Authorize** and paste the token.
3. Open **POST /bookings**, click **Try it out** and submit this example.

```json
{"resource_id": "4268-R1", "seats": 2}
```

Check the remaining seats with `python client.py soap 4268-R1`. To edit or cancel a booking, sign in with a token from `python auth.py admin`.

To stop both services, run `kill "$booking_pid" "$capacity_pid"`. Restart both to reset the data. Keep the services local and the signing key out of Git.

## Tests and deployment

| Task | Command |
| --- | --- |
| Run all four tests | `python -m pytest -v` |
| Start Docker after stopping the local services | `docker compose up -d --build` |
| Test the running containers | `python smoke.py` |
| Stop Docker Compose | `docker compose down` |
| Test the latest commit with Docker and Kubernetes | `bash pipeline.sh` |

Docker Compose uses the same `JWT_SECRET` you set above. The full pipeline needs Git, curl, Docker Compose v2, kind and kubectl. It resets the `scm-4268` lab deployment and repeats the tests after replacing the booking pod.

[API test results](evidence/integration.log) · [Deployment log](evidence/pipeline.log) · [Jenkins project](https://github.com/abdo0ma/SCM-4268-Jenkins)

## Dependencies and sources

Built with AI assistance. The [Python packages and versions](requirements.txt) include FastAPI, gRPC and PyJWT. The gRPC tools generated the client and server code from [capacity.proto](capacity.proto). Both containers use the official Python 3.12 slim image.
