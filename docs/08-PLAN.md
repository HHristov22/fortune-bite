# Pilot milestones and acceptance criteria

Start with the [work log](../PROGRESS.md). These milestones can be tracked as individual GitHub issues. Keep the application, migrations and tests working at every stage. External deployment requires a separate explicit request. For current behavior, follow the [product guide](01-PRODUCT.md) and [deployment rules](DEPLOYMENT.md). The [original prompts](../prompts/) describe earlier requirements.

## M1 · Foundation and accounts

- [ ] Set up both apps, Vercel Services configuration, local proxy, OpenAPI client and commands for a clean start, migrations, tests and builds. Check an empty PostgreSQL database and reapply Alembic head.
- [ ] Create `users`, `otp_challenges`, `sessions`, `voices` and rate-limit structures. Check the process and database separately with `/api/v1/health` and `/api/v1/ready`. With the database down, expect 200 and 503 respectively.
- [ ] Register with three names, gender, email, password and avatar. Verify the registration code, generated handle and subsequent password sign-in without a code. Mailpit should receive password reset codes even for unverified addresses.
- [ ] Cover missing names, Cyrillic and Latin input, leading zeros, handle collisions, concurrent registrations with one email, wrong, reused and expired OTPs, attempts to interchange reset and email-release codes, CSRF, revoked sessions and protected routes.

## M2 · Private tables

- [ ] Create a table, one owner membership, a code and an empty banitsa of the same name in one request. Allow an account to join several tables.
- [ ] Use three separate browser contexts. Maria creates the table. Hristo joins immediately by code, then invites Yana by handle as an ordinary member. Only Yana can accept or decline.
- [ ] Test expired and revoked codes, self-invitation, partial usernames, the wrong recipient, duplicate acceptance and simultaneous code entry and invitation acceptance. Expect one membership with no additional privileges.
- [ ] Only the owner can delete a table. Confirm shared access ends, personal texts remain and private recordings enter the deletion queue.

## M3 · Contributions and catalog

- [ ] After creation, add a custom text and select one or several catalog entries without a quantity input.
- [ ] Run the importer twice in a clean database. The current seed has exactly ten distinct active texts. The earlier pilot used 20. Renaming a table changes only its unfinished primary banitsa's title.
- [ ] Cover both contribution modes with two custom and two catalog texts. During collection guests see their own contributions. The owner can remove another person's undrawn text but cannot rewrite it in their name. Clients cannot supply authorship.
- [ ] With two independent PostgreSQL connections and one slot left, expect one write and one capacity error. Repeat with a catalog selection competing against a custom entry. Never exceed 200 accepted fortunes. Cover duplicates with different whitespace and case.
- [ ] The first accepted text opens the banitsa. If audio is required, only slices with ready recordings can be drawn. Membership can exceed the number of slices.

## M4 · Draws and history

- [ ] Submit 100 concurrent requests with the same `request_id` for one account in separate PostgreSQL sessions. Expect one row, one 201 and identical allocations on replay. Separately test 100 accounts against 100 texts, expecting 100 distinct recipients and fortunes. Record actual concurrency and unexpected errors.
- [ ] Verify custom and catalog credit. Losing a response after commit, using a second browser, signing out and signing back in must preserve the allocation. Test a new draw with a fresh request ID and a draw at another event.
- [ ] Check joining after opening, leaving, rejoining and personal history after cleanup. Keep others' personal results private until the scheduled recap.

## M5 · Bulgarian voices

- [ ] Cover the six historical samples, the two current voice choices, voice changes and recording validity after edits. Separate contract tests using synthetic signals from real synthesis checks.
- [ ] Test two workers, a crash and retry, stale versions, private MP3 access, an unavailable file and replay.
- [ ] After preparation, stop GlasLab. The ready event should still serve results and play existing recordings.

## M6 · Pre-pilot checks

- [ ] Run the [pilot scenario](../reference/pilot.json) in three isolated sessions. Use server-generated handles or a deterministic generator only in an isolated test. Check 360, 768 and 1440 px, keyboard navigation, Chromium, Firefox and WebKit. Record physical devices separately.
- [ ] Inspect static assets, cache, error messages and logs for personal data. Measure p95 draw latency, queue depth and database wake-up behavior.
- [ ] Verify routing, environment isolation, Neon migrations and restores for the approved release workflow. The initial plan included Preview checks. Automatic deployments now run only from `main`. Without approved remote access, finish local work and list the outstanding cloud checks.

## Automation

From M1, extend GitHub Actions to check types, formatting, builds, migrations and client regeneration. Add Mailpit tests at M2, concurrent requests at M3 and worker tests with a substitute at M5. Never upload real mail, keys, tokens or audio as test artifacts.
