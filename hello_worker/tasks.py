"""Level 1 task module: the function the queue worker runs for each job.

RQ enqueues a *reference* to a function (its import path, e.g. ``hello_worker.tasks.run``)
plus its arguments; the separate worker process imports and calls it. So the task has to
live in an importable module that the worker can reach — that's all this file is.

The actual work is unchanged from Level 0: we just reuse ``do_job``. Wrapping it here (rather
than enqueuing ``worker.do_job`` directly) gives the queue a stable "task" name to point at,
independent of where the underlying implementation lives.
"""

from __future__ import annotations

from hello_worker.worker import do_job


def run(prompt: str = "Reply with exactly: hello I'm here") -> str:
    """Queue task: run the Level 0 job and return its result to the queue."""
    return do_job(prompt)
