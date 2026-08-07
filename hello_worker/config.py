"""Shared configuration for the hello-world worker.

Everything environment-specific comes from environment variables, so the same code runs
unchanged against the public Anthropic API (the defaults) or any Anthropic-compatible
gateway (set the variables below).

- ``ANTHROPIC_API_KEY`` — the API key. **Required.**
- ``ANTHROPIC_BASE_URL`` — the API endpoint. Default is the public Anthropic API. Point it
  at a gateway if you use one.
- ``WORKER_MODEL`` — the model to call. Default ``claude-sonnet-5``.
"""

from __future__ import annotations

import os

from anthropic import Anthropic

# --- Endpoint + model, from the environment (public defaults) ------------------------

BASE_URL = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com")
MODEL = os.environ.get("WORKER_MODEL", "claude-sonnet-5")


def get_api_key() -> str:
    """Return the Anthropic API key from the ``ANTHROPIC_API_KEY`` environment variable."""
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError(
            "No API key found: set the ANTHROPIC_API_KEY environment variable."
        )
    return key.strip()


def get_client() -> Anthropic:
    """Build an Anthropic client for the configured endpoint, authed via ``get_api_key``."""
    return Anthropic(api_key=get_api_key(), base_url=BASE_URL)
