"""A small storefront release-video service."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"Infrai request rejected: {code}")
        self.code = code
        self.detail = detail
        self.status = status


class InfraiClient:
    # The key is supplied by the checkout environment, never stored in source.
    base_url = "https://api.infrai.cc"

    def __init__(self, api_key: str | None = None, opener: Any = urllib.request.urlopen):
        self.api_key = api_key or os.environ["INFRAI_API_KEY"]
        self.opener = opener

    def _request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Authorization": f"Bearer {self.api_key}", "Accept": "application/json"}
        if payload is not None:
            headers["Content-Type"] = "application/json"
        delay = 1.0
        for attempt in range(4):
            request = urllib.request.Request(self.base_url + path, data=payload, headers=headers, method=method)
            try:
                response = self.opener(request)
                raw = response.read()
                status = response.status
                retry_after = response.headers.get("Retry-After")
            except urllib.error.HTTPError as exc:
                raw = exc.read()
                status = exc.code
                retry_after = exc.headers.get("Retry-After")
            try:
                envelope = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise RuntimeError("Infrai returned an unreadable response") from exc
            if not envelope.get("ok"):
                error = envelope.get("error") or {"code": "REQUEST_REJECTED"}
                raise InfraiError(str(error.get("code", "REQUEST_REJECTED")), error, status)
            if status == 429 and attempt < 3:
                time.sleep(float(retry_after) if retry_after else delay)
                delay *= 2
                continue
            return envelope
        raise RuntimeError("request retry budget exhausted")

    def ensure_bucket(self, name: str) -> dict[str, Any]:
        return self._request("POST", "/v1/storage/bucket/create", {"name": name})

    def generate_video(self, request: "PromoRequest") -> dict[str, Any]:
        return self._request("POST", "/v1/video/generate", {
            "prompt": request.prompt,
            "model": request.model,
            "resolution": request.resolution,
            "duration_seconds": request.duration_seconds,
            "aspect_ratio": request.aspect_ratio,
            "negative_prompt": request.negative_prompt,
        })

    def video_status(self, video_id: str) -> dict[str, Any]:
        return self._request("GET", f"/v1/video/status/{video_id}")

    def presign_clip(self, bucket: str, key: str) -> dict[str, Any]:
        return self._request("POST", f"/v1/storage/object/presign/{bucket}/{key}", {
            "op": "get",
            "expires_seconds": 900,
            "response_disposition": "inline",
            "idempotency_key": f"download:{bucket}:{key}",
        })


@dataclass(frozen=True)
class PromoRequest:
    product_name: str
    prompt: str
    model: str = "auto"
    resolution: str = "1080p"
    duration_seconds: int = 8
    aspect_ratio: str = "16:9"
    negative_prompt: str = "watermark, unreadable text"


@dataclass(frozen=True)
class ReleaseDecision:
    state: str
    video_id: str
    download_url: str | None
    diagnostic: str


def publishable_status(status: dict[str, Any]) -> bool:
    """A clip is publishable only after the provider reports completion."""
    value = status.get("data", {}).get("state")
    return value in {"completed", "succeeded", "ready"}


def create_storefront_clip(client: InfraiClient, request: PromoRequest, bucket: str, key: str) -> ReleaseDecision:
    client.ensure_bucket(bucket)
    generated = client.generate_video(request)
    data = generated["data"]
    video_id = str(data["job_id"])
    status = client.video_status(video_id)
    if not publishable_status(status):
        current = str(status.get("data", {}).get("state", "unknown"))
        return ReleaseDecision("needs_polling", video_id, None, f"clip status is {current}")
    signed = client.presign_clip(bucket, key)
    url = signed["data"].get("url")
    return ReleaseDecision("ready", video_id, url, "clip completed and has a short-lived storefront link")


def main() -> None:
    request = PromoRequest(
        product_name="Cart Replay",
        prompt="A crisp developer-tools promo: show a storefront checkout event, a release operation, and a diagnostic panel for Cart Replay.",
    )
    result = create_storefront_clip(InfraiClient(), request, "storefront-demos", "cart-replay/release.mp4")
    print(json.dumps(result.__dict__, indent=2))


if __name__ == "__main__":
    main()
