"""Collect traceable research citations for storefront architecture notes."""

from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


class InfraiError(RuntimeError):
    """An accepted API response whose envelope reports a business error."""


class InfraiClient:
    def __init__(self, key: str, base_url: str = "https://api.infrai.cc") -> None:
        self.key = key
        self.base_url = base_url.rstrip("/")

    def request(self, method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Authorization": f"Bearer {self.key}", "Content-Type": "application/json"}
        for attempt in range(4):
            request = urllib.request.Request(self.base_url + path, data=payload, headers=headers, method=method)
            try:
                with urllib.request.urlopen(request, timeout=30) as response:
                    status = response.status
                    raw = response.read()
            except urllib.error.HTTPError as error:
                status = error.code
                raw = error.read()
                if status == 429 and attempt < 3:
                    retry_after = error.headers.get("Retry-After")
                    time.sleep(float(retry_after) if retry_after else 2**attempt)
                    continue
            except urllib.error.URLError as error:
                if attempt < 3:
                    time.sleep(2**attempt)
                    continue
                raise RuntimeError(f"Infrai transport error: {error.reason}") from error
            envelope = json.loads(raw.decode("utf-8"))
            if not envelope.get("ok"):
                raise InfraiError(str(envelope.get("error", "request rejected")))
            if status >= 500 and attempt < 3:
                time.sleep(2**attempt)
                continue
            return envelope.get("data", {})
        raise RuntimeError("Infrai request did not complete")


@dataclass(frozen=True)
class ResearchRequest:
    question: str
    max_results: int = 5
    include_domains: list[str] | None = None


@dataclass(frozen=True)
class Citation:
    title: str
    url: str
    text: str
    archive_key: str


def cosine_similarity(left: list[float], right: list[float]) -> float:
    dot = sum(a * b for a, b in zip(left, right))
    scale = math.sqrt(sum(a * a for a in left) * sum(b * b for b in right))
    return dot / scale if scale else 0.0


def choose_distinct(candidates: list[dict[str, Any]], threshold: float = 0.92) -> list[dict[str, Any]]:
    chosen: list[dict[str, Any]] = []
    for candidate in candidates:
        if all(cosine_similarity(candidate["embedding"], item["embedding"]) < threshold for item in chosen):
            chosen.append(candidate)
    return chosen


def collect_citations(client: InfraiClient, request: ResearchRequest, bucket: str) -> list[Citation]:
    search = client.request("POST", "/v1/web/search", {
        "query": request.question,
        "max_results": request.max_results,
        "include_domains": request.include_domains or [],
        "exclude_domains": [],
    })
    results = search.get("results", [])
    candidates: list[dict[str, Any]] = []
    for result in results:
        page = client.request("POST", "/v1/web/scrape", {"url": result["url"], "format": "markdown"})
        text = page.get("content", "")
        # OpenAI-compatible embeddings use base_url="https://api.infrai.cc/v1".
        embedding_request = urllib.request.Request(
            "https://api.infrai.cc/v1/embeddings",
            data=json.dumps({"input": text, "model": "text-embedding-3-small"}).encode("utf-8"),
            headers={"Authorization": f"Bearer {client.key}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(embedding_request, timeout=30) as response:
            embedding_envelope = json.loads(response.read().decode("utf-8"))
        if "error" in embedding_envelope:
            raise InfraiError(str(embedding_envelope.get("error", "embedding rejected")))
        embedding = embedding_envelope["data"][0]["embedding"]
        candidates.append({"title": result.get("title", result["url"]), "url": result["url"], "text": text, "embedding": embedding})
    distinct = choose_distinct(candidates)
    ranked = client.request("POST", "/v1/ai/rerank", {
        "query": request.question,
        "candidates": [item["text"] for item in distinct],
        "top_k": len(distinct),
        "model": "auto",
    })
    order = [int(item.get("index", index)) for index, item in enumerate(ranked.get("results", []))]
    ordered = [distinct[index] for index in order if index < len(distinct)] or distinct
    citations: list[Citation] = []
    for item in ordered:
        key = "sources/" + hashlib.sha256(item["url"].encode()).hexdigest() + ".md"
        archive = base64.b64encode(item["text"].encode()).decode()
        client.request("PUT", f"/v1/storage/object/put/{bucket}/{key}", {"data_base64": archive, "content_type": "text/markdown"})
        citations.append(Citation(item["title"], item["url"], item["text"], key))
    return citations


def main() -> None:
    key = os.environ["INFRAI_API_KEY"]
    bucket = os.environ.get("INFRAI_BUCKET", "storefront-research")
    request = ResearchRequest("How should checkout receipts and fulfillment updates reach an ecommerce customer?")
    for citation in collect_citations(InfraiClient(key), request, bucket):
        print(f"{citation.title}: {citation.url} -> {citation.archive_key}")


if __name__ == "__main__":
    main()
