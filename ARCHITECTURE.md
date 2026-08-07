# Making a Claude-backed Tool Work in a Browser

An architecture explainer for turning a command-line LLM tool — one that calls Claude to do
some work and produces a file — into something a user drives from a browser: open a URL,
paste text or upload a document, and get a finished artifact back as a download link.

The running example throughout is a **document generator** (say, a tool that turns a plan
into a slide deck), but the shape applies to almost any LLM-backed app.

---

## Why the CLI can't run in the browser

The tempting mental model — "run the CLI in the browser" — is the one thing that can't
happen. Three hard constraints:

1. **The browser can't run a CLI, a general-purpose runtime, or a real filesystem.** It runs
   JS/WASM in a sandbox. Server-side document libraries and file I/O don't exist there.
2. **The API key must never reach the browser.** Anything shipped to the browser is readable
   by the user. The API key stays server-side.
3. **The LLM work is inherently server-side.** The calls to Claude, plus any rendering of the
   output file, run on a machine you control.

So the browser's only job is: collect input, and hand back a download link. Everything else
moves to a server. **"Putting it in a browser" really means "wrapping the tool in a web
service."**

---

## The general shape of an LLM-backed web app

Five pieces — the same pattern for almost any LLM app:

```
┌─────────┐   1. upload/submit    ┌──────────────┐
│ Browser │ ────────────────────► │  API server  │
│ (form + │ ◄──────────────────── │ (FastAPI /   │
│ polling)│   2. job id           │  Express)    │
└─────────┘                       └──────┬───────┘
     │                                   │ 3. enqueue job
     │ 5. GET download URL               ▼
     │                            ┌──────────────┐
     │                            │  Worker      │ ← does the slow LLM +
     │                            │ (job queue)  │   rendering work
     │                            └──────┬───────┘
     │                                   │ 4. write artifact
     ▼                                   ▼
┌──────────────────────────────────────────────┐
│  Object storage (S3 / GCS / …): output files   │
└────────────────────────────────────────────────┘
```

1. **Frontend** — a page with a text box + file upload and a "generate" button. Plain
   HTML/JS is enough; React if you want.
2. **API server** — receives the request, validates it, holds the API key, kicks off the
   work. Never blocks waiting for Claude.
3. **Async job queue + worker** — the critical piece. A real pipeline (one or more Claude
   calls + rendering) takes tens of seconds to minutes. You can't hold an HTTP request open
   that long (proxies/load balancers time out). So the API returns a **job id immediately**,
   and a background worker does the real work.
4. **Object storage** — uploaded docs go in; generated files come out. The "download at
   another URL" is just a link (often a time-limited signed URL) to the object in storage.
5. **Cross-cutting** — server-side secret management (the API key), auth (who can use it),
   and rate limiting.

### The async job flow, concretely

```
POST /generate        (body: pasted text, or multipart file upload)
  → server stores input, enqueues job, returns { "job_id": "abc123" }

GET  /jobs/abc123      (browser polls every few seconds)
  → { "status": "running" }        ... then eventually ...
  → { "status": "done",
      "download_url": "https://storage/.../out-abc123.file?signature=..." }

GET  <download_url>    → the file streams down
```

This repo implements exactly the `POST /generate` → `GET /jobs/{id}` split with FastAPI + RQ
+ Redis, using a trivial task. A real worker would run a multi-step pipeline (e.g. **extract**
with Claude → **layout** with Claude → **build** the file), upload the result to storage, and
mark the job done. If your pipeline has a human review gate, surface the intermediate result
to the user as an editable field between steps, then resume.

---

## "A tool built from the Claude CLI" — two different things

There are **two very different things** people mean by "a tool built from the Claude CLI,"
with completely different hosting stories:

**(a) A tool that just *calls the Claude API.*** Most document-generation tools are this: the
steps are plain `anthropic` SDK calls (`client.messages.create(...)`). There is no CLI, no
agentic harness, no filesystem agent involved. **Hosting this is trivial** — it's just code
that calls an HTTPS API. Drop that same code into the worker above and you're done. You do
**not** need the Claude CLI or the Agent SDK on the server.

**(b) A tool that uses the actual *agentic harness*** — i.e. Claude Code / the Claude Agent
SDK, where Claude autonomously reads/writes files, runs shell commands, and edits code in a
loop. *That's* the "CLI-based tool." To put that in a browser, you run the harness server-side
in a container.

The four ways to build an agent, mapped to hosting:

| Approach | Who runs the loop | Who hosts | When |
|---|---|---|---|
| **Direct API calls** (`messages.create`) | You (no loop — discrete calls) | You | A fixed pipeline of known steps. **Usually all you need.** |
| **Tool Runner** (`client.beta.messages.tool_runner`) | SDK loops over *your* tools | You | You have tools but a fixed task |
| **Claude Agent SDK** (`claude-agent-sdk`) | Full Claude Code harness + built-in file/shell tools | You (containerize it) | Claude drives the whole thing agentically |
| **Managed Agents** | Anthropic runs the loop **and** hosts a per-session sandbox | Anthropic | You want zero infra + a hosted workspace |

For a fixed-pipeline document tool, **(a) direct API calls in a background worker** is the
correct and simplest answer. The agentic options are what you reach for when the task is
open-ended ("explore this repo and fix the bug") rather than a fixed sequence of steps.

---

## A concrete stack you could reach for

- **Frontend**: one HTML page + `fetch()`, or a small React app. Upload + poll + download.
- **API server**: **FastAPI** (Python — keeps you in one language with the `anthropic` SDK and
  most document libraries). Endpoints: `POST /generate`, `GET /jobs/{id}`.
- **Job queue + worker**: **RQ + Redis** (what this repo uses), **Celery + Redis**, or a
  cloud-native queue. The worker imports your existing pipeline modules unchanged.
- **Object storage**: S3 / GCS / any S3-compatible store — with signed URLs for download.
- **Packaging**: **containerize it.** If your output depends on specific fonts or template
  files, bake them into the image rather than depending on the host. This is the server-side
  cure for "it works on my laptop."
- **Secrets**: API key from an env var / secrets manager, injected into the API server +
  worker, **never** the frontend.
- **Deployment**: either **always-on** (a container on a VM / a container platform) or
  **serverless** (watch cold-start and max-duration limits given multi-minute jobs).

---

## One thing to keep in mind: model access

If you call Claude through a gateway or a key with a restricted model allowlist, the worker's
`anthropic` client must call a model the key is actually allowed to use, or you'll get a 403.
Set the model via the `WORKER_MODEL` env var (see the README) so this is one config change,
not a code edit.

---

## Net

"Make it work in a browser" = wrap the pipeline in a web service (frontend → API → async
worker → object storage → download URL); the browser only collects input and shows a link.
For a fixed-pipeline tool, no CLI or agent harness is needed at all — it's plain `anthropic`
API calls in a background worker, containerized with whatever assets the output needs.
