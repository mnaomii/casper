"""HTTP client from the CorpAI portal to the BVL backend (card C2.2, contract §12.1)."""

from __future__ import annotations

import httpx


class BackendClient:
    def __init__(self, base_url: str, token: str, timeout: float = 2.0) -> None:
        self.base_url = base_url.rstrip("/")
        self._token = token
        self.timeout = timeout
        # Building a TLS context loads the CA bundle: ~0.3 s on Windows, and every new AsyncClient did it,
        # twice per login. Build it once; a client per call stays safe across event loops.
        self._ssl = httpx.create_ssl_context()

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._token}"}

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=self.timeout, verify=self._ssl)

    async def post_event(self, event: dict) -> None:
        """POST /api/events. Raises on any failure."""
        async with self._client() as client:
            r = await client.post(f"{self.base_url}/api/events", json=event, headers=self._headers())
            r.raise_for_status()

    async def auth_check(self, req: dict) -> dict:
        """POST /api/auth/check. Returns the JSON dict; raises on any failure (caller fails closed)."""
        async with self._client() as client:
            r = await client.post(f"{self.base_url}/api/auth/check", json=req, headers=self._headers())
            if r.status_code != 200:
                raise RuntimeError(f"auth check HTTP {r.status_code}")
            data = r.json()
        if not isinstance(data, dict):
            raise ValueError("auth check returned non-object JSON")
        return data
