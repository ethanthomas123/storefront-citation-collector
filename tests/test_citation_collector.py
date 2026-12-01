from src.citation_collector import choose_distinct


def test_standard_openai_embedding_response(monkeypatch):
    import io
    import json
    from src.citation_collector import InfraiClient, ResearchRequest, collect_citations

    responses = iter([
        {"results": [{"url": "https://example.com", "title": "Receipt"}]},
        {"content": "Receipt details"},
        {"results": [{"index": 0}]},
        {},
    ])
    monkeypatch.setattr(InfraiClient, "request", lambda *args: next(responses))
    monkeypatch.setattr(
        "urllib.request.urlopen",
        lambda *args, **kwargs: io.BytesIO(json.dumps({
            "object": "list",
            "data": [{"object": "embedding", "index": 0, "embedding": [1.0, 0.0]}],
            "model": "text-embedding-3-small",
            "usage": {"prompt_tokens": 2, "total_tokens": 2},
        }).encode()),
    )

    citations = collect_citations(InfraiClient("test"), ResearchRequest("receipts"), "test")

    assert len(citations) == 1
    assert citations[0].text == "Receipt details"


def test_receipt_duplicate_is_removed_but_fulfillment_source_remains():
    candidates = [
        {"text": "Receipt email is sent after payment.", "embedding": [1.0, 0.0]},
        {"text": "The payment receipt email is sent after checkout.", "embedding": [0.99, 0.01]},
        {"text": "Fulfillment updates follow the shipment status.", "embedding": [0.0, 1.0]},
    ]

    selected = choose_distinct(candidates)

    assert [item["text"] for item in selected] == [
        "Receipt email is sent after payment.",
        "Fulfillment updates follow the shipment status.",
    ]
