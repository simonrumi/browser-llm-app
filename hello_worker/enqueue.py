"""Level 1 driver: put a job on the queue, then wait for the worker to finish it.

This script does NOT do the Claude work itself. It hands a job to Redis and blocks until a
separate ``rq worker`` process (see the module docstring in ``tasks.py``) picks it up, runs
it, and writes the result back to Redis. That hand-off across processes is the whole point of
Level 1 — proving the queue mechanics, not the Claude call (Level 0 already proved that).

Run the worker in one terminal, then this in another:

    # terminal 1 (Windows needs SimpleWorker — the default worker forks, which Windows lacks):
    rq worker -w rq.worker.SimpleWorker
    # terminal 2:
    python -m hello_worker.enqueue
"""

from __future__ import annotations

import time

from redis import Redis
from rq import Queue

from hello_worker.tasks import run

# Poll settings: how often to check, and how long before we give up waiting on the worker.
_POLL_SECONDS = 0.5
_TIMEOUT_SECONDS = 60


def main() -> None:
    # Connect to the Redis started via Podman (podman run -p 6379:6379 ... maps it to localhost).
    redis_conn = Redis(host="localhost", port=6379)
    queue = Queue(connection=redis_conn)

    # Enqueue a *reference* to tasks.run (+ args). Returns immediately with a Job handle;
    # the actual call happens later in the worker process.
    job = queue.enqueue(run)
    print(f"enqueued job {job.id} (status: {job.get_status()})")

    # Poll until the worker finishes (or fails, or we time out).
    deadline = time.monotonic() + _TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        status = job.get_status(refresh=True)
        if status == "finished":
            print(f"result: {job.return_value()!r}")
            return
        if status == "failed":
            print(f"job failed:\n{job.latest_result().exc_string}")
            return
        time.sleep(_POLL_SECONDS)

    print(f"timed out after {_TIMEOUT_SECONDS}s waiting for the worker — is `rq worker` running?")


if __name__ == "__main__":
    main()
