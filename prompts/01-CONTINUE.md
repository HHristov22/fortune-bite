# Original continuation prompts

> These pilot prompts include superseded rules, notably fixed fortune counts, a separate publishing step, one draw per member and six selectable voices. Use the [current instructions](../AGENTS.md) and [product rules](../docs/01-PRODUCT.md) for active development.

Use one block after completing the previous milestone. When switching conversations, reopen the same folder with the latest changes.

## M2 · Groups and invitations

```text
Read AGENTS.md, PROGRESS.md, docs/01 through docs/05 and docs/08-PLAN.md. Implement M2 for FortuneBite. After sign-in, support group creation, code display and immediate entry with a valid code. Any active member can invite a friend by exact @username. Build an inbox with accept and decline actions. Support a name, type, fortune count, mode and voice per group. Test three accounts, including a repeated invitation, an invitation intended for someone else and revoked access. Update PROGRESS.md. Do not publish.
```

## M3 · Custom and built-in fortunes

```text
Review AGENTS.md and PROGRESS.md. Implement M3 from docs/08-PLAN.md using docs/01 through docs/05. Add events, participants, manual, builtin and mixed modes, a target N, an editor for each member's own fortunes and an administrator view with authors. Import reference/builtin.bg.json idempotently into PostgreSQL. Keep the catalog off the client. Check two competing requests for the last slot and prevent author substitution. Demonstrate publishing in text_only mode and blocking publication when required audio is missing. Update PROGRESS.md and provide demo steps.
```

## M4 · One draw per participant

```text
Read AGENTS.md, PROGRESS.md, docs/04-DATA.md, docs/05-API.md and docs/08-PLAN.md. Implement M4 with Python and real PostgreSQL. Show the fortune signed “From @username” or “From FortuneBite.” Use concurrent requests to demonstrate one allocation for a participant and 100 distinct results for 100 participants. Check a second browser, a lost response, a closed event and denial of access to another person's fortune. Update PROGRESS.md.
```

## M5 · Voices

```text
Follow AGENTS.md, PROGRESS.md, docs/06-VOICE.md and M5 in docs/08-PLAN.md. Use GlasLab FastAPI and six voices. Create a separate Python worker for pre-recording, private storage and protected playback. Keep the model out of the Vercel draw function. Test preparation, a text change, a stale attempt, replay and a GlasLab outage. Report synthetic signal checks and real synthesis results separately. Update PROGRESS.md.
```

## M6 · Private pilot

```text
Read AGENTS.md, PROGRESS.md, docs/07-VERCEL-NEON.md and M6 in docs/08-PLAN.md. Test the complete build with local profiles, including safety, accessibility, load and recovery checks. Prepare Vercel Services, Neon, a real mail provider and a separate audio service. Verify vercel.json and environment boundaries without an external deployment or paid operation. Fix defects. List the checks performed, remaining configuration and launch commands to use after approval. Update PROGRESS.md.
```
