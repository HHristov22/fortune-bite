# FortuneBite changelog

These notes describe each release at the time it was built. See the [product guide](docs/01-PRODUCT.md) for current behavior and the [work log](PROGRESS.md) for detailed checks and deployment history.

## 1–2 January 2027 · Documentation

The [README](README.md) now introduces the Bulgarian tradition of sharing a banitsa and explains how to draw fortunes online. The overview, [local setup](docs/DEVELOPMENT.md), technical guides and historical notes are all in English. The app remains in Bulgarian.

## 29–31 December 2026 · Revisions 0024–0030

- **0029–0030** linked catalog entries to recordings for Lora and Yavor and credited the person who added each fortune. The updated catalog has ten fortunes and 20 recordings. [Production deployment](docs/DEPLOYMENT.md#production) completed on 31 December.
- **0028** added individual deliveries of the shared midnight recap. Recipients appear in draw order after the selected day ends.
- **0026–0027** protected the saved deadline and introduced live table notifications.
- **0024–0025** added feedback delivery and mandatory email verification before account creation.

## Local revision 0023

### New fortunes

The catalog at this stage contained 20 new fortunes with recordings for Lora and Yavor. Previous texts were removed from selection, preserving references from existing tables. The recording preparation command accepted up to 20 texts and a repeatable `--voice` option.

### Invitation sender and table actions

- Notifications and received invitations showed the sender's first and last names. When several invitations arrived, the notification named the latest sender. The username placeholder became `@......`.
- Under the table name and role, owners always saw **Invite guests** and **Settings**. Guests saw **Invite guests**. Generating a code there also produced a QR invitation.
- Settings stopped loading and displaying active codes. Existing invitations retained their expiry times.

### Counts, permissions and names

- Slice counts included every member before the first fortune was added and remained visible after the last slice was taken.
- Only the owner could remove an accepted, undrawn fortune. Guests could withdraw their own pending proposals.
- Table details allowed renaming only. The table type was chosen at creation. Both slice counts and the guest list showed each person's role at that table.

### Drawing and catalog proposals

- Only **New fortune** appeared beneath the banitsa, and only when a slice was ready. The centered result stayed in **My fortunes** without an action to delete individual entries.
- Guests could propose catalog entries. At this revision, approval preserved the catalog link, FortuneBite attribution and selected voice recording. Revision 0030 later changed the attribution.

## Local revision 0022

### Automatic opening and catalog selection

- The first accepted fortune opened the banitsa. Voiced slices became available individually once their recordings were ready. Only undrawn slices could be changed or removed.
- The catalog then held ten texts. A searchable dialog supported multiple selections. The request included the version and exact IDs. Catalog recordings were reused per voice. Custom texts had separate recordings.
- Only owners could change settings. Fortunes credited an author by first and last names or displayed FortuneBite. Manual serving and returning to draft left the interface.
- Resetting a password required a one-time email code and a new password. The mailbox owner could reset even if the address had never been verified.
- The importer removed unused older texts and hid referenced ones from selection. The schema stayed at 0022.

### Empty banitsa at creation

Creating a table also created an empty banitsa of the same name. Users then added custom texts or random catalog entries one at a time. Automatic speech preparation stayed in place. `POST /groups` began rejecting `fortunes` and the catalog preselection route was removed. No schema change was needed.

### Automatic reading

Authors entered one text for additions, proposals and edits. The worker prepared a separate reading for GlasLab in memory. The slip and history kept the original. The public contract dropped `spoken_text`. Old recordings remained accessible under the same conditions without a migration.

### Earlier creation flow and permanent deletion

An earlier local build allowed custom and catalog fortunes before saving the table. Its request accepted an optional list and it had a separate preselection route. The subsequent build moved all contributions after creation.

Only the owner could permanently delete a table. Recipients kept their personal texts and private recordings entered the deletion queue. Archiving and restoring tables were retired. Owners could also delete tables archived in older versions.

### One table per occasion

- Table creation included the banitsa. Invitations and contributions were immediately available. Drawing began after serving.
- `POST /groups` returned `event_id`. Separate event creation was removed. Renaming a table updated its unfinished primary banitsa.
- Migration 0022 preserved additional historical events as `legacy_extra`. The transition required stopping the old API and background jobs. See the [deployment plan](docs/DEPLOYMENT.md).

## Revisions 0020–0021 · Ownership and maintenance

- A random active guest took over when the owner left or closed their account. Users could release an unverified email entered on someone else's profile by mistake.
- The archive loaded ten banitsas at a time. Owners could review and remove expired drafts. Invitations used a combined notification.
- Audio preparation ran in batches. Failed deletions were deferred. Interrupted file checks resumed from a saved position. Added isolated tests and [benchmarks](docs/BENCHMARKS.md).

## 27 December 2026 · Tables and counts at 0019

- Both creation and join cards stayed visible. The close button remained at top right. Account deletion had its own red button.
- Counts referred to one event at the current table. After a member left, their history hid later table name changes.
- Closing a voiced banitsa early warned about recording deletion. See the [project review](docs/PROJECT-REVIEW.md).

## 27 December 2026 · Revisions 0016–0019

Prepared locally for approval.

- Added email and gender at registration, table-specific role labels and recovery through verified email.
- Introduced 24-hour invitations, shared codes without guest limits and inbox notifications on an open page.
- Offered open contributions or approval. Active membership was sufficient to draw.
- Used UUID links and a personal URL for each draw. Personal fortunes survived event cleanup.
- Playback stopped at closure. Unconfirmed deletions were retried. Shared voice samples remained.
- The tab title became FortuneBite and the favicon used the supplied banitsa illustration.

## 26 December 2026 · Data simplification in 0014 and 0015

Deployed with [57c2786](https://github.com/HHristov22/fortune-bite/commit/57c278665e01174019ce70522947f590d7180366).

- A compatibility revision preceded a separate migration removing six columns. All tables and personal fortunes remained.
- Session renewal updated a single row. The audit log covered access and removals. Email codes were used only for password resets at this point.
- Added a warning and a read-only size report for unserved banitsas.

### Username or email sign-in without a migration

A verified email became an alternative sign-in identifier for existing accounts. Password recovery prefilled the address. Snow followed device tilt without a separate button, and the empty chair illustration used the banitsa frame. Automatic deployments from GitHub were limited to `main`. Daily maintenance began checking for partial failure.

## 26 December 2026 · Revision 0013 and related changes

- Registration used three names, an avatar and a password. Sign-in used the handle and password. A one-time recovery key was optional.
- The original roles were host and companion. Everyone at a table could invite by username or code. Added the empty chair illustration.
- A single banitsa form used a Bulgarian local end date. At this stage everyone could read and listen in a shared archive after closure without recipient details.
- A new signed-in home page offered readers by name and a past celebrations section. Confirmed departure preserved personal history. Vercel Web Analytics filtered production routes.
- Registration, sign-in and password emails included the first name, selected avatar, inline images and a plain-text alternative. Gmail over SMTP with TLS was enabled in production for the pilot alongside support for Resend and Mailpit.

## 26 December 2026 · Revision 0012

Any active member could draw. Hosts controlled contributions. Removing the separate draw eligibility list preserved prior allocations and personal copies. Added checks for archived groups, closed author accounts and custom text without audio, plus a read-only data check.

## 26 December 2026 · M7–M10

- Per-event writing rights, QR invitations and actual slice availability
- Password recovery, sign-out across devices, archiving, ownership transfer and independent personal history
- Dynamic GlasLab voices and audio preparation status
- Vercel Services, Neon, private storage, automatic maintenance and a temporary test database

## 0.1.0 · Local pilot

| Milestone | Scope |
|---|---|
| M1 | Registration, email codes, sessions and PostgreSQL migration |
| M2 | Groups, roles, codes and invitations |
| M3 | Events, three modes, attribution and a catalog of 210 fortunes |
| M4 | Transactional drawing, animation and personal history |
| M5 | Six voices, retries and private MP3 playback |
| M6 | Integration and browser checks, CI, deployment and recovery guides |

### 24 December 2026 · Sign-in, navigation and roles

- Sign-in accepted email or username and a password hashed with Argon2id. Sessions expired after 168 hours of inactivity. The fixed 30-day cutoff was removed.
- Added right-hand navigation and new group, profile and management views.
- Migration 0003 preserved old allocations and allowed additional draws with separate IDs and personal MP3s. At this stage only hosts added fortunes, even after publication. New recordings were processed separately.
- The banitsa displayed the remaining portion. The group list showed each active participant's draw count.

### 24 December 2026 · Christmas characters and artwork

Sign-in and registration opened in dialogs. Added interactive snow, 20 avatars and profile-based avatar changes. Migration 0004 required `avatar_id`. Group lists showed first and last names. After a confirmed draw, a ribbon-tied paper scroll opened with its own playback button when a recording was available.

The character picker, profile, menu and participant lists used the 20 provided PNG avatars in archive order. Numeric profile IDs stayed the same.

### 25 December 2026 · Full model and named voices

The full bgmtts3 model became the default. Migration 0005 activated Mila, Boris and Alex. Label changes kept the same speakers.

### 26 December 2026 · GlasLab and registration names

GlasLab FastAPI became the sole speech provider with six new voices, prepared MP3 samples and protected fortune recordings. Migration 0006 preserved history and scheduled new synthesis. See [audio setup](docs/AUDIO.md).

All three names remained required. New usernames used two letters from the first name, one from the surname and four random digits. Existing profiles kept their handles.
