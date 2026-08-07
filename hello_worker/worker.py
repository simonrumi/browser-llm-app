"""Level 0 worker: the crux, with zero infrastructure.

``do_job`` is a plain function that asks Claude to reply and returns the text. This is the
same function a queue worker will later call for each job (Level 1) — but here we just call
it directly to prove the Claude round-trip works.

Run it:

    python hello_worker/worker.py
"""

from __future__ import annotations

from hello_worker import config


def do_job(prompt: str = "Reply with exactly: hello I'm here") -> str:
    """Send ``prompt`` to Claude and return the reply text."""
    client = config.get_client()
    message = client.messages.create(
        model=config.MODEL,
        max_tokens=100,
        messages=[{"role": "user", "content": prompt}],
    )
    # A simple text response is a single text block; join defensively in case of more.
    return "".join(
        block.text for block in message.content if block.type == "text"
    ).strip()


if __name__ == "__main__":
    print(do_job())
