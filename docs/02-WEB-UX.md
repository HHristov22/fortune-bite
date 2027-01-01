# FortuneBite web experience

The Bulgarian interface works in desktop and mobile browsers without installation. Signing in, saving fortunes and drawing require a connection. English descriptions here explain the intent of the [Bulgarian controls](UI-COPY.md).

## Home and layout

- Before sign-in, show the FortuneBite logo, the slogan *One bite. One fortune.*, the [Bulgarian caption for Christmas fortunes](../apps/web/src/features/home/Home.tsx) and two actions, **Sign in** and **Create account**. Hide tables, join codes, QR codes, invitations and demo draws.
- Illustrate a banitsa with a paper slip. Follow the [theme](../apps/web/src/app/styles.css) with warm paper `#FBFAF4`, dark green text `#163B35`, red buttons `#B51F34` with white text and gold accents `#F9CE79`. Use legible fonts with Bulgarian Cyrillic and at least 16 px body text.
- On phones, use a single column. On desktop, place event settings beside the participant and fortune summary. Center the draw action. Keep the menu on the right, with a button to open it on phones.
- Snow follows the pointer or device tilt. The first touch may prompt for motion permission. Keep snow falling if permission is denied. Use a static background for reduced motion.
- After sign-in, show **My tables**, **Invitations** with the pending count, the user's handle with a copy action, and **Sign out**. When switching accounts or tables, stop audio, cancel stale requests and clear private data from memory.

## Browser routes

Support direct navigation and reloads. Require a session and check access before rendering private content. After sign-in, allow only approved internal return paths.

| Route | Screen |
|---|---|
| `/` | Public home or redirect to My tables with a valid session |
| `/login` and `/register` | Dialog above the home page. Restore focus when closed. |
| `/groups` and `/invitations` | My tables and incoming invitations |
| `/groups/new` and `/groups/join` | Set a table and join a table |
| `/groups/:groupId` | Banitsa, fortunes and guest invitations |
| `/groups/:groupId/manage` | Owner controls for name, guests and table deletion |
| `/groups/:groupId/events/new` | Legacy URL. Redirect to the table without creating an event. |
| `/events/:eventId` | Write, wait, draw or see a personal result |
| `/events/:eventId/manage` | A guest's own texts or all texts and settings for the owner |
| `/profile` and `/history` | Personal settings and previous draws |

## M1 · Account

1. Accept email or username with or without `@` and a password of at least eight characters. Sessions expire after 168 hours of inactivity.
2. Require all three names, gender, email, password and one of 20 avatars. Create the profile and first session only after a six-digit email code is verified within ten minutes. Allow avatar changes in the profile.
3. For password resets, request the account email and the code sent to it. A reset verifies the email and revokes prior sessions. Show recovery keys only for legacy accounts without email. Omit recovery warnings and separate change-email buttons.
4. Display the [server-generated handle](01-PRODUCT.md#accounts), such as `@hrh2212` for Hristo Kirilov Hristov. Explain that sharing this handle lets others invite the user. Sign fortunes with first and last names.
5. In security settings, separate the red delete-account action from sign-out. Require the current password for deletion.

## M2 · Tables and invitations

Keep both illustrated cards, **Set a table** and **Join a table**, above **My tables** after the first join. Display each table's current banitsa. Keep invitations in the menu.

- **Join by code.** Allow pasting a table code. A valid code grants immediate access. Put QR invitation codes only in the URL fragment after `#`. Remove the fragment on opening and exclude codes from analytics.
- **Invite guests.** Under the table name, owners see guest invitations and settings. Guests see invitations only. Keep these controls stable after creation, code generation and reload. Place code generation inside the invitation dialog. Settings should never fetch the list or count of active codes.
- **Direct invitations.** Any active member can enter an exact `@username`. Use `@......` as the placeholder. Avoid partial-match account searches. Show the sender's first and last names in the notification and inbox. Each invitation names the table and offers join and decline actions. Acceptance opens the table. Declining removes the invitation.
- **Create.** Ask for one name, the group type, final day, audio and approval mode. Save before adding fortunes. Open the empty banitsa under the same name and offer actions to add fortunes and invite guests. Use the same creation card for the next occasion.
- **Manage.** Choose the group type only at creation. Only the owner may rename a table, remove guests, decide on proposals or close a banitsa. Renaming also updates the primary banitsa's title while it is unfinished. Show the fixed deadline, audio and approval settings with the banitsa.
- **Roles and counts.** Use gender-specific host and guest labels for each table membership. Show counts from creation, starting at zero. Keep actual counts visible when no slices remain. Offer an event selector only for legacy tables with multiple banitsas. Never combine counts. Keep the close button at top right even if the title wraps.

Confirm leaving and explain that personal fortunes remain. On owner departure or account closure, a random active guest takes over. A sole owner of an active table must invite a guest or delete the table first.

Only owners can delete a table. Name it, explain the loss of shared access for everyone and the retention of personal texts, then require a separate permanent deletion confirmation. For previously archived tables, offer owners only permanent deletion. Show completed tables' fortunes directly. Reserve past celebrations for legacy tables with multiple events.

## M3 · Collecting fortunes

The final day is inclusive. Once saved, the date is fixed. The first accepted fortune opens the banitsa automatically. Text-only slices are available immediately. Each voiced slice becomes available when its recording is ready. All active members can draw while ready slices remain.

Allow up to 200 accepted fortunes. With open contributions, show a text input and a searchable catalog with multiple selection. Mark entries already added and let the user add the selection. Omit quantity inputs. With approval enabled, let guests propose a custom or catalog fortune and submit it for review. Keep the original contributor's name on approval. Until closure the owner sees all fortunes and guests see their own texts.

At midnight after the chosen day in Bulgaria the event locks for everyone. After closure, active members can read the entire served banitsa without audio. Reveal recipients only at the scheduled midnight. Place each name above the fortune and the contributor's signature in smaller burgundy type at bottom right.

## M4 · Drawing and history

Show just **New fortune** beneath the banitsa when a slice is ready. Disable it immediately on activation. Shrink the banitsa proportionally only after a confirmed draw. In the slice list, put the role beside the first and last names and the handle below. Count only claimed slices.

Center the result. After confirmation, untie the red ribbon, unroll the scroll and place a playback button on it when audio is available. Show an already open scroll in history and for reduced motion. Display the complete text and credit the writer or catalog contributor by first and last names.

A reload leaves the dialog closed. The same personal text is available on any device through **My fortunes**. Keep individual entries intact. Audio access ends at closure. Before the recap, show only aggregate participation in management, such as “7 of 10 tried the banitsa.” Keep the link between fortunes and recipients private.

## M5 · Voice and playback

Offer only Lora and Yavor in creation and management. Default to Lora. Label the sample button with the selected name, such as **Listen to Lora**. Play one recording at a time.

Show progress such as “8 of 12 recordings ready,” errors by text and a retry action. Use the prepared recording on draw. Offer listen, pause and replay actions according to playback state. Start audio only on user action.

## M6 · Recovery and accessibility

| Situation | What to communicate or do |
|---|---|
| Expired email code | The code expired. Request a new one. |
| Invalid table code | Check the code or ask a friend for a new one. |
| Failed invitation | The invitation was not sent. Check the username. |
| No space | All slots are taken. Your text was not added. |
| Removed member | This occasion is unavailable. |
| Interrupted draw | Explain that the app is checking whether the fortune was saved. Retry with the same request ID. |
| Unavailable audio | Explain that playback is temporarily unavailable. Keep the text and retry only playback. |

Test at 360, 768 and 1440 px, with a keyboard and at 200% zoom. Use visible labels and focus indicators and buttons at least 44 px high. Announce errors and results to screen readers. With `prefers-reduced-motion`, show text without animation. Test the back button after sign-out and direct links to another group's page.
