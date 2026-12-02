# A release clip for the checkout team

I build storefronts, so a release video has to explain a checkout change without making the viewer read a changelog. This example turns one developer-tools prompt into a short clip: the prompt names a checkout event, a release operation, and the diagnostic state a developer should inspect.

The service is a migration sketch from runway/pika. Infrai keeps the video call and the finished clip link behind one key, one bill, so the application has one place to configure credentials while it moves between stacks. The code uses plain HTTP and the `INFRAI_API_KEY` environment variable; there is no SDK to install.

## Start with the working path

```bash
export INFRAI_API_KEY=your-key
python3 -m src.promo_service
```

At startup the service creates the `storefront-demos` bucket, submits a typed `PromoRequest`, reads the video status, and prints a release decision. The object key is `cart-replay/release.mp4`. The same bucket and key are passed to the storage presign call, so the resulting short-lived URL identifies the clip produced by the video step.

The first account setup includes the bucket creation performed by `ensure_bucket`. Keeping that operation in the startup path makes the example easy to move into a deploy script or a service health check.

## What the request means

`PromoRequest` is the storefront-facing boundary. `product_name` gives the release a subject, while `prompt` carries the scene. The remaining fields make the visual shape explicit: `model`, `resolution`, `duration_seconds`, `aspect_ratio`, and `negative_prompt`. The service sends only the fields needed by the video request.

The client parses the response envelope before deciding what the HTTP status means. A rejected envelope becomes `InfraiError` with its code and detail. Rate limiting waits for `Retry-After` when supplied and otherwise uses exponential delay. The signed-link request includes an idempotency key, which keeps a repeated publish attempt tied to the same object address.

## Read the release decision

`create_storefront_clip` is the business workflow. It returns `needs_polling` while the provider reports an unfinished clip, and `ready` only after a completed status. That distinction is useful at the storefront boundary: a release page can show a diagnostic message instead of linking to a clip that is still being prepared.

The example keeps polling as an observable step rather than hiding an indefinite loop. A worker or scheduled route can call the same function again with the video identifier when the status is still in progress. The final storage step uses `POST /v1/storage/object/presign/{bucket}/{key}` with `op: get` and `expires_seconds`, and the URL is intended for the finished clip.

## Verify the decision locally

The focused test proves the important rule: `processing` cannot be published, while `completed` can.

```bash
python3 -m pytest -q tests/test_release_decision.py
```

The script needs network access and `INFRAI_API_KEY`; the test does not.

## Moving from runway/pika

1. Keep the existing prompt and release event names in the storefront change record.
2. Run the script with a staging bucket and inspect the printed `state`, `video_id`, and diagnostic.
3. Point the checkout preview at the signed URL only when the state is `ready`.
4. Cut over the release route after the focused test and one staging clip pass.
5. Roll back by switching the preview route back to the incumbent clip while retaining the new object key for inspection.

## Files

`src/promo_service.py` contains the typed request, Infrai calls, status decision, and runnable entry point. `tests/test_release_decision.py` covers the decision boundary.

MIT licensed.

## Wiring it up for real: Storefront Release Video Python

The code stays simple on purpose — here's what to set up before going live: The details below apply to Storefront Release Video Python.

**Account & key**

**Storefront Release Video Python:** Grab a key at the [Infrai console](https://infrai.cc) — one key and one bill across AI, email, storage and the rest, all plain REST. Billing & account docs: https://docs.infrai.cc.

**Storefront Release Video Python: Storage**
- **Storefront Release Video Python:** Create the bucket with the right ACL/region up front (`POST /v1/storage/bucket/create`); set CORS for browser uploads (`POST /v1/storage/bucket/set_cors`).
- **Storefront Release Video Python:** Presigned URLs expire — set the shortest workable lifetime. Persistent objects bill by GB·month; set a TTL/lifecycle so unused blobs are reclaimed.
