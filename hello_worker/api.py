"""Level 2: the HTTP front door (FastAPI).

Levels 0 and 1 could only be driven from a terminal. A browser can't run ``enqueue.py`` —
it speaks HTTP. So this level puts a web server in front of the *same* queue from Level 1:

    client ──POST /generate──► FastAPI ──enqueue──► Redis ──► rq worker ──► Claude
                                  │
                                  └── returns {"job_id": ...} immediately (does NOT wait)
    client ──GET /jobs/{id}──► FastAPI ──► reads status/result back off Redis

The crucial design point is that ``POST /generate`` does **not** wait for Claude. The work
takes seconds (minutes, for a real pipeline), and holding an HTTP connection open that long
invites proxy/load-balancer timeouts. Instead the endpoint enqueues the job and returns a
``job_id`` instantly; the client then polls ``GET /jobs/{id}`` until the result is ready.
That is exactly the enqueue/poll split we did by hand in two terminals at Level 1 — now
exposed over HTTP so Postman (and later a browser) can do it.

Run it (Redis + `rq worker` must already be up, as in Level 1):

    uvicorn hello_worker.api:app --reload      # serves on http://localhost:8000

Then hit it with Postman:
    POST http://localhost:8000/generate        -> {"job_id": "..."}
    GET  http://localhost:8000/jobs/<job_id>   -> poll until {"status": "finished", ...}

Interactive docs are auto-generated at http://localhost:8000/docs.
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from redis import Redis
from rq import Queue
from rq.exceptions import NoSuchJobError
from rq.job import Job

from hello_worker.tasks import run

# Same connection Level 1 used: Podman maps the container's 6379 to localhost:6379.
# Created once at import time and shared by every request (redis-py connections are safe to reuse).
_redis_conn = Redis(host="localhost", port=6379)
_queue = Queue(connection=_redis_conn)

app = FastAPI(title="hello-world worker", description="Level 2: HTTP front door over the RQ queue.")


class GenerateRequest(BaseModel):
    """Optional JSON body for POST /generate.

    ``prompt`` is optional: omit it (or send an empty body) to use the task's built-in
    "hello I'm here" default. Sending one lets a caller override what Claude is asked —
    the seed of the "paste your text" flow a real browser app would use.
    """

    prompt: str | None = None


# NOTE: these are plain `def`, not `async def`, on purpose. The redis/RQ calls below are
# blocking I/O; FastAPI runs sync endpoints in a threadpool, so one slow call won't stall the
# whole event loop. An `async def` here would block every other request during that I/O.


@app.post("/generate")
def generate(request: GenerateRequest | None = None) -> dict:
    """Enqueue a job and return its id immediately (the work happens later, in the worker)."""
    # enqueue() returns a Job handle right away; the actual run() executes in the rq worker.
    if request and request.prompt:
        job = _queue.enqueue(run, request.prompt)
    else:
        job = _queue.enqueue(run)  # let run() use its default prompt
    return {"job_id": job.id}


@app.get("/jobs/{job_id}")
def get_job(job_id: str) -> dict:
    """Look up a job by id and report its status (plus the result once it's finished)."""
    try:
        # Fetch pulls the job's current state out of Redis by id.
        job = Job.fetch(job_id, connection=_redis_conn)
    except NoSuchJobError:
        raise HTTPException(status_code=404, detail=f"no job with id {job_id!r}")

    # refresh=True re-reads the live status from Redis rather than a stale cached value.
    status = job.get_status(refresh=True)
    # RQ's status is a str-Enum; hand JSON the plain string value for a clean response.
    status_str = status.value if hasattr(status, "value") else str(status)

    response: dict = {"job_id": job_id, "status": status_str}
    if status == "finished":
        response["result"] = job.return_value()
    elif status == "failed":
        # Surface why it broke instead of a bare "failed" — matches enqueue.py's error handling.
        response["error"] = job.latest_result().exc_string
    return response
