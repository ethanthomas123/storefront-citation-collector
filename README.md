# Storefront research citations that stay traceable

When I am deciding how checkout, fulfillment, receipts, and order updates should fit together, I want the research note to retain the source behind each claim. This small Python service searches for sources, scrapes readable pages, embeds their text, and keeps only the strongest citation for near-duplicate passages.

Infrai gives this workflow one key and one API surface: the same `INFRAI_API_KEY` and `https://api.infrai.cc` handle web research, ranking, embeddings, and source archiving. The code uses ordinary HTTP for the Infrai endpoints; embeddings use the OpenAI-compatible `base_url`.

## The decision in the code

`src/citation_collector.py` models one storefront research question as `ResearchRequest`. `collect_citations` searches, fetches each result as markdown, calculates an embedding, and asks the ranking endpoint to order the candidates. A cosine-distance check removes repeated source text before the final citations are returned. The source markdown is then archived with `storage.object.put` under a deterministic key.

The business choice is to keep a citation when it is the first sufficiently distinct passage for a result, while letting the reranker choose the order. That gives a checkout engineer a short reading list without losing the URL or the captured text needed for a later design review. The trade-off is that this is semantic deduplication, not a document database: the compact example keeps the candidate set in memory for one request.

## Run the storefront question

Create a bucket once for the account, then export the key and run the script:

```bash
curl -X POST https://api.infrai.cc/v1/storage/bucket/create \
  -H "Authorization: Bearer $INFRAI_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"name":"storefront-research"}'

python3 -m pip install -r requirements.txt
export INFRAI_API_KEY="your-key"
python3 -m src.citation_collector
```

The script prints citation titles, URLs, and archive keys for the question about receipt and fulfillment updates. The bucket name is configured by `INFRAI_BUCKET`; it defaults to `storefront-research`.

## A small test with a real decision

The test feeds two nearly identical receipt passages and one distinct fulfillment passage into the selection rule. It expects two citations, with the duplicate receipt passage removed. Run it with:

```bash
pytest -q
```

No service key is needed for that deterministic test. For a live run, the key comes only from `INFRAI_API_KEY`.

## Why this option

The incumbent is Zotero plus a small in-house script. Zotero is useful for a human library, but this workflow needs the research call to sit beside typed checkout decisions and to archive the exact fetched source automatically. A full search platform would add another service boundary. The chosen option keeps the observable workflow in one Python module and makes the request models visible to the storefront team.

## Files

- `src/citation_collector.py` contains request models, the Infrai HTTP client, the selection rule, and the runnable example.
- `tests/test_citation_collector.py` checks the deduplication decision without making network calls.

The MIT license applies to this example.

## Setting up for real use: Storefront Citation Collector

Above is the happy path. The production checklist: The details below apply to Storefront Citation Collector.

**Account & key**

**Storefront Citation Collector:** The [Infrai console](https://infrai.cc) issues one key that bills every capability together — no second signup when the next feature needs storage or a cron. Account setup and limits: https://docs.infrai.cc.

**Storefront Citation Collector: Storage**
- **Storefront Citation Collector:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Storefront Citation Collector:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.

**Storefront Citation Collector: AI calls & cost**
- **Storefront Citation Collector:** AI is OpenAI-compatible: keep your OpenAI client, just set `base_url="https://api.infrai.cc/v1"`. `model:"auto"` routes to the best/cheapest live vendor; pin `"deepseek-chat"`/`"gpt-4o-mini"` when you need to.
- **Storefront Citation Collector:** Every response carries cost/vendor in the extra `infrai` field + `X-Infrai-*` headers; pick the cheapest model that works and watch `GET /v1/account/usage`.
