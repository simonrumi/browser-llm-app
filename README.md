# browser-llm-app

A small, working example of the standard shape for a **browser-based, LLM-backed web app**:

```
frontend → API server → async job queue → worker → (object storage) → download URL
```

The browser only collects input and hands back a link; all the slow LLM work happens
server-side in a background worker, so no HTTP request is ever held open waiting for the
model. See [ARCHITECTURE.md](./ARCHITECTURE.md) for why the pattern looks like this.

This repo is a **hello-world worker** that exercises that pattern end to end with a trivial
task (ask Claude to reply "hello I'm here"). Swap the task for a real pipeline and the
plumbing is unchanged.

## What's here

```
hello_worker/
  config.py      # builds the Anthropic client; endpoint/model/key all from env vars
  tasks.py       # the job function the worker runs (calls Claude)
  worker.py      # Level 0: call the task directly, no queue
  enqueue.py     # Level 1: put a job on the Redis/RQ queue from the command line
  api.py         # Level 2: FastAPI front door — POST /generate, GET /jobs/{id}
  requirements.txt
```

The pieces build up in levels:

- **Level 0** — the worker function calls Claude directly (`worker.py`).
- **Level 1** — a real queue: Redis + [RQ](https://python-rq.org/), with a separate worker
  process (`enqueue.py`).
- **Level 2** — a FastAPI HTTP front door over that queue (`api.py`), so a browser or
  Postman can drive it: `POST /generate` returns a `job_id` immediately, then you poll
  `GET /jobs/{id}` until it's `finished`.

## Configuration

Everything environment-specific comes from environment variables, so the same code runs
unchanged against the public Anthropic API (the defaults) or any Anthropic-compatible
gateway:

| Variable | Default | Purpose |
|---|---|---|
| `ANTHROPIC_API_KEY` | — | Your Anthropic API key. **Required.** |
| `ANTHROPIC_BASE_URL` | `https://api.anthropic.com` | API endpoint. Point at a gateway if you use one. |
| `WORKER_MODEL` | `claude-sonnet-5` | The model to call. |

Never ship the key to the browser — it stays server-side, in the API and worker only.

## Quick start

```bash
pip install -r hello_worker/requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...          # your key

# Level 0 — no queue, just call Claude:
python -m hello_worker.worker                # prints "hello I'm here"
```

For the queued path you need Redis running (e.g. `docker run -p 6379:6379 redis`) and three
things going at once:

```bash
# 1. a worker, waiting for jobs (from the repo root):
rq worker                                    # on Windows: rq worker -w rq.worker.SimpleWorker

# 2. the API server:
uvicorn hello_worker.api:app --reload        # serves on http://localhost:8000

# 3. drive it over HTTP:
#    POST http://localhost:8000/generate      -> {"job_id": "..."}
#    GET  http://localhost:8000/jobs/<id>     -> poll until {"status": "finished", "result": ...}
```

Interactive API docs are auto-generated at `http://localhost:8000/docs`.

> **Windows note:** RQ's default worker uses `os.fork`, which Windows lacks — use
> `rq worker -w rq.worker.SimpleWorker`.
