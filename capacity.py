"""Service B. Serialize the check and commit of each seat transfer."""
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

import grpc
import capacity_pb2 as pb
import capacity_pb2_grpc as rpc
from settings import CONFIG, LIMIT


class TicketDesk(rpc.CapacityServicer):
    def __init__(self, resources=None):
        self.free = dict(resources or CONFIG["resources"])
        self.entries = {}
        self.lock = Lock()

    def balance(self, key):
        return pb.Balance(resource_id=key, remaining=self.free[key])

    def Read(self, request, context):
        with self.lock:
            if request.resource_id not in self.free:
                context.abort(grpc.StatusCode.NOT_FOUND, "Unknown event")
            return self.balance(request.resource_id)

    def Change(self, request, context):
        key, count = request.resource_id, request.units
        tx = request.transaction_id
        with self.lock:
            if key not in self.free:
                context.abort(grpc.StatusCode.NOT_FOUND, "Unknown event")
            if not tx.strip() or not 0 <= count <= LIMIT:
                context.abort(grpc.StatusCode.INVALID_ARGUMENT, "Invalid booking")
            old, held, revision = self.entries.get(tx, (key, 0, 0))
            if (request.expected_revision != revision or (revision and not held)
                    or (not count and (not held or old != key))):
                context.abort(grpc.StatusCode.FAILED_PRECONDITION, "Stale or closed booking")

            # Stage both sides of a move before changing either event.
            proposed = {old: self.free[old] + held}
            proposed[key] = proposed.get(key, self.free[key]) - count
            if proposed[key] < 0:
                context.abort(grpc.StatusCode.RESOURCE_EXHAUSTED, "Insufficient seats")
            self.free.update(proposed)
            self.entries[tx] = (key, count, revision + 1)
            return pb.Receipt(revision=revision + 1,
                              affected=[self.balance(k) for k in proposed])


def serve(address, resources=None):
    server = grpc.server(ThreadPoolExecutor(max_workers=8))
    rpc.add_CapacityServicer_to_server(TicketDesk(resources), server)
    port = server.add_insecure_port(address)
    server.start()
    return server, port


if __name__ == "__main__":
    service, _ = serve(os.getenv("GRPC_BIND", "127.0.0.1:50051"))
    service.wait_for_termination()
