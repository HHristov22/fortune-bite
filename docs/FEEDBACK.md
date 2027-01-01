# Feedback

After signing in, select **Feedback** under **My profile**. The screen keeps separate drafts for reviews, ideas and problem reports in memory. A rating label appears only after selection. New accounts verify email at registration. Users with older, unverified accounts must verify their address in **My profile** before submitting feedback.

## Email messages

Each submission generates two messages with a shared reference number. Both have HTML and plain text versions.

- The sender receives a thank-you message with the subject “Thank you for being part of FortuneBite! 💛” in Bulgarian. The greeting is followed by confirmation of the review, improvement idea or problem report.
- The team receives a new review or idea in the same layout. Problem reports use a red heading and bold red description. The category selected under **Where did it happen?** appears below the report date. Reports require both a category and a description. Choose **Other** when no specific category applies.

## Local checks

Follow the [local setup](DEVELOPMENT.md) with Mailpit. Set `FEEDBACK_TO_EMAIL=feedback@example.test` in the local `.env`. If restoring the demo from a 0023 backup, stop the API and workers, verify the local target and run `uv run --locked alembic upgrade head` and `uv run --locked alembic current` from `apps/api`. Compare the result with [supported revisions](DEPLOYMENT.md#schema-compatibility). Restart the API and open the [app](http://localhost:5189) and [Mailpit](http://localhost:8025).

From the repository root, run `scripts/qa.sh -q tests/test_feedback.py tests/test_mail_delivery.py` for the isolated API checks and `scripts/qa.sh browser tests/feedback.spec.ts --project=chromium` for the UI. Both use temporary accounts and local mail.

## Local delivery through Gmail

Mailpit captures all mail by default, even for real addresses. Registration tells users where to find the code. Enable real delivery only with approval. Use the private root `.env` with mode `0600`. Set `APP_ENV=development`, `MAIL_BACKEND=gmail`, `LOCAL_GMAIL_ENABLED=1`, the service address in `GMAIL_USER` and a separate app password in `GMAIL_APP_PASSWORD`. To receive feedback at the same address, remove the sample `FEEDBACK_TO_EMAIL` or set it to the value of `GMAIL_USER`. Restart the API and any running local feedback worker.

[Status](http://localhost:5189/api/v1/status) reports `mail: configured` when the settings are present. Verify delivery by requesting and entering a new registration code. Earlier messages remain in Mailpit. To switch back, set `MAIL_BACKEND=mailpit` and `LOCAL_GMAIL_ENABLED=0`, remove the local password and restart. `scripts/qa.sh` always isolates tests in Mailpit.

## Submission and retention

`POST /api/v1/feedback` requires a session with a verified email. Each account can submit five new items per ten minutes. The server chooses both recipients, checks for duplicates, counts the submission against the limit and inserts both `feedback_outbox` jobs in one transaction on one connection. Retries and failed writes consume no extra quota.

HTTP 202 confirms acceptance for processing. While the receipts exist, the same account, key and content yield the same reference. Reusing the key with different content returns 409.

Only the owner's message contains the feedback text. Each completed job clears its address and content. Scheduled cleanup deletes completed receipts 48 hours after submission. There is no feedback browser or read API.

## Delivery and retries

The first attempt runs after persistence. Each delivery has its own schedule with up to five attempts and delays of 1, 4, 16 and 64 minutes after temporary failures. The worker expires jobs after 20 hours. Locally, `uv run python -m feedback` from `apps/api` handles one batch of due jobs and cleans up receipts.

The worker validates recipient-specific fields before sending. A legacy acknowledgment with an empty `{}` payload remains valid. An unexpected field, wrong type or rating outside 1–5 defers that message for up to three minutes while other jobs proceed. The attempt count and original 20-hour deadline stay unchanged. Logs contain only the recipient role and `state=invalid_projection`. The address, text and reference number remain private.

After a provider change, the worker takes only messages for the available, configured transport. Others wait for a compatible worker or restored settings without consuming attempts or blocking new deliveries. The original 20-hour expiry still applies.

Resend retries reuse the same key per message. SMTP can accept a message even if the response is lost. For ambiguous outcomes, the system stops retrying that message and records `unknown`, including interruptions during the final attempt or expiry of the retry window. Monitor server logs for `feedback_delivery` with `unknown` or `failed`. Check provider status before manual intervention.

## Production activation after separate approval

1. Check Vercel Production server settings. For Gmail, `GMAIL_USER` is the default sender and feedback recipient. Verify `GMAIL_APP_PASSWORD`. For a different recipient or Resend, set `FEEDBACK_TO_EMAIL` to a verified address. The local example is for tests only.
2. Follow the [deployment procedure](DEPLOYMENT.md#schema-compatibility). Verify the Neon target, [confirmed starting revision](DEPLOYMENT.md#production) and backup restore. Arrange a short pause in traffic and background jobs. Use only the approved target revision from the verified commit. For the specific 0023 → 0026 transition, run `uv run --locked alembic upgrade 0026` and `uv run --locked alembic current` from `apps/api` over a direct connection to the approved database. This applies 0024 for paired deliveries, 0025 for registration and 0026 for immutable deadlines. Active registration codes block reversal of 0025. Unfinished deliveries block reversal of 0024.
3. Deploy approved code through `main`. Check the version serving the domain and `/api/v1/ready`. Restore traffic and verify the [existing job](../.github/workflows/audio.yml). It calls `/api/v1/maintenance/audio-tick` every five minutes with a shared `AUDIO_TICK_SECRET` in GitHub Actions and Vercel. No extra schedule is needed. Readiness alone cannot confirm mail delivery.
