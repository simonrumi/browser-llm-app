# Public version — diagram drawing guide

A box-by-box guide for drawing the **public (non-laptop) architecture** in draw.io, as a
companion to the existing laptop diagram (`browser-llm-app-public.drawio`).

**Chosen stack:** Oracle Cloud "Always Free" VM running **k3s** (lightweight Kubernetes),
with **Cloudflare** (Pages + R2 + DNS/proxy) at the edge, the image **built on a personal
laptop** with Docker and pushed to a registry, and **Claude** as the external API.
Rough cost: **~$0–5/month** plus Claude tokens.

## Colour code (same as the laptop diagram)

- **Blue** (`#dae8fc` fill, `#6c8ebf` stroke) = major component (host, engine, external service)
- **Orange** (`#ffe6cc` fill, `#d79b00` stroke) = port / network endpoint
- **Plain white** = sub-part (file, function, endpoint)
- **Numbered circle** = step in the request/response sequence
- **Dashed grey arrow** = a return path

**Suggested layout, left → right:** Browser · Cloudflare · Oracle VM (k3s) · Claude.
Put the build path along the bottom (like the Podman CLI strip on the laptop diagram).

---

## Zone 1 — User's browser (blue)

The real end user. On the laptop this was "Postman/Browser" poking `localhost`; now it's a
real browser over the internet.

- One blue box: **User's browser**.

## Zone 2 — Cloudflare (blue outer zone — "your existing account")

New versus the laptop. Three jobs → three white sub-boxes:

- **Cloudflare Pages** — hosts and serves the frontend HTML/JS (the page the browser loads).
- **DNS + Proxy (TLS)** — your public domain and HTTPS; the proxy that sits in front of your
  server and hands the user a secure connection.
- **R2 bucket** — object storage for finished files. S3-compatible; hands out time-limited
  "signed URLs" so the browser can download a file directly.

## Zone 3 — Oracle Cloud "Always Free" VM (blue outer zone = the host)

The analogue of the "Windows host". One Linux VM. Inside it, one blue sub-zone:

### k3s (blue sub-zone = the cluster / orchestrator)

**k3s** = lightweight Kubernetes; the "please keep these containers running" engine, the way
Podman Engine was on the laptop. Inside k3s:

- **Ingress** (orange, the front door) — routes incoming HTTP to the right service by
  hostname; k3s ships one built in (Traefik). Label `:443/:80 in`. Ingress = the cluster's
  public entrance.
- **API — Deployment → Pod: `api` container** (blue). Same `api.py`: FastAPI served by
  uvicorn. White sub-boxes: `/generate` (enqueues job, returns `job_id`) and `/jobs/{id}`
  (reads status/result from Redis). **Add a white note: "auth + rate limiting"** — new,
  because it is now public.
  - **Pod** = one running container. **Deployment** = the object that keeps that Pod alive
    and restarts it if it dies.
- **Worker — Deployment → Pod: `worker` container** (blue). Same `tasks.py`/`worker.py`: RQ
  SimpleWorker. Pops jobs, calls Claude, then **uploads the result to R2**.
- **Redis — Deployment → Pod: `redis` container** (blue). The queue. Internal only — not
  exposed to the internet.
- **Service** boxes (orange — the k8s "port" analogue): `api` Service `:8000` and `redis`
  Service `:6379`. A **Service** = a stable internal name+port for reaching a Pod (Pods come
  and go; the Service name stays). This is what the orange `localhost:port` boxes were, but
  cluster-internal.
- **Secret: `ANTHROPIC_API_KEY` (+ R2 keys)** (white). A **Secret** = k8s object holding
  sensitive values, injected into the api and worker Pods as env vars. **Never** reaches the
  browser.

## Zone 4 — Claude API (blue, external)

Unchanged from the laptop. One blue box: **Claude**.

## Build path (along the bottom — analogue of the Podman CLI strip)

- **Personal laptop** (blue) — outside IBM governance, so Docker is fine here. Label
  `docker build`.
- **Container registry** (blue) — GHCR or Docker Hub. Label `docker push`.
- Arrow: k3s **pulls the image** from the registry to run the Pods.

---

## Connections + numbered runtime flow

Solid arrows = requests; dashed grey = returns.

1. Browser requests the app URL → **Cloudflare DNS/proxy** → **Pages** serves the frontend.
   *(dashed return: HTML/JS down to the browser)*
2. Browser sends **POST /generate** → Cloudflare proxy → **Ingress** → **api Service :8000**
   → **api Pod**.
3. api Pod enqueues the job on **redis Service :6379** and returns **`job_id`** immediately.
   *(dashed return: job_id to browser)*
4. **worker Pod** pops the job from the Redis queue.
5. worker Pod calls **Claude** (key from the **Secret**). *(dashed return: Claude's response)*
6. worker Pod builds the file and **uploads it to R2**; writes status + a **signed download
   URL** back into Redis.
7. Browser polls **GET /jobs/{id}** → Ingress → api Pod → reads status/result from Redis.
8. When finished, api returns the **signed R2 URL**. *(dashed return to browser)*
9. Browser **downloads the file directly from R2** via that signed URL.

Build-time (letter these so they don't mix with the runtime numbers):
**A** `docker build` on laptop → **B** `docker push` to registry → **C** k3s pulls image and
starts Pods.

---

## Three things to make visually obvious (the "going public" lessons)

- **The file round-trip through R2** (steps 6 + 9) — the browser gets bytes straight from
  Cloudflare, not through your VM. The main new data path versus the laptop.
- **The Secret** feeding api + worker but never the browser — the "key stays server-side"
  rule, drawn.
- **Ingress + auth/rate-limiting** as the guarded front door — the difference between
  `localhost` and the open internet.

---

## Laptop → public mapping (quick reference)

| Laptop version | Public version |
|---|---|
| Postman/Browser poking `localhost` | Real browser loading UI from **Cloudflare Pages** |
| Windows host / WSL2 | **Oracle "Always Free" Linux VM** |
| Podman CLI + Podman Engine | **Docker** (build) + **k3s** (run) |
| Container "redis" | Redis Pod (unchanged) |
| Terminal A — API Server (uvicorn) | `api` Pod behind Ingress + Service |
| Terminal B — Worker (rq worker) | `worker` Pod (unchanged) |
| `localhost:8000` | Public domain via Cloudflare → Ingress → api Service `:8000` |
| `localhost:6379` | Internal `redis` Service `:6379` (not public) |
| (result returned inline) | Worker writes file to **R2**; browser downloads via **signed URL** |
| (no secrets object) | k8s **Secret** holds the API key + R2 keys |
| Claude | Claude (unchanged) |

---

## Remaining updates — pick up tomorrow

As of the last review, the cloud diagram's runtime architecture is accurate. All earlier
issues are fixed (Image→Redis corrected + Official Redis Image added; /jobs poll-loop moved
to the browser; Cloudflare relabelled; outer box renamed "Cloud setup"; Browser→DNS+Proxy
(TLS)→Ingress path wired; Redis changed to a StatefulSet; R2 kept but marked
"[Possible future use only]" and left out of the flow).

Still to do:

1. **Draw the build path.** The two image boxes ("Custom Image", "Official Redis Image")
   currently float with no origin. Add: **personal laptop → `docker build` → push to a
   registry (GHCR or Docker Hub) → k3s pulls both images**. Note that only the *custom*
   image is built by us; the Redis image is pulled straight from Docker Hub.
2. **Add numbered sequence circles** to the cloud diagram (the laptop one has 1–13; the cloud
   one has none), so both diagrams read the same way. Do this after the boxes are final.

Cosmetic nits:

- Move the **Ingress box (`:443/:80`)** inside the k3s container — it sits just outside the
  left edge. The ingress controller runs *in* the cluster.
- Fix typo in the worker's `do_job` box: "respsone" → "response".
