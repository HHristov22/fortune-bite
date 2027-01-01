# FortuneBite product guide

**One bite. One fortune.** FortuneBite brings the Bulgarian tradition of sharing a banitsa, a pastry with a written fortune in each slice, to the browser. People can gather around the same virtual table even if they celebrate at different times.

An account can belong to many tables. Each new table represents one occasion (an event in the API) and starts with one empty banitsa of the same name. The host chooses the final day, audio settings and approval mode, then invites guests and adds fortunes. Start a new table for the next occasion.

## Accounts

The public home page offers **Sign in** and **Create account**. Registration requires first, middle and last names, gender, email, a password of at least eight characters and one of 20 avatars. Enter the six-digit email code within ten minutes. Only verification creates the account and its first session. Subsequent sign-ins use an email or username (with or without `@`) and password. Sessions expire after 168 hours of inactivity.

The [username generator](../apps/api/domain/username.py) accepts Bulgarian and Latin letters, including compound names. It takes the first two letters of the first name, skipping separators and repeating a single letter if necessary, plus the first letter of the surname. Each contributes one Latin character, so a letter transliterated as `sh` contributes `s`. Hristo Kirilov Hristov gives `hrh`. Four random digits, unrelated to dates of birth, complete a handle such as `@hrh2212`. Existing names stay valid. Handles are fixed for the pilot.

Table members see first and last names, avatar and @username. Middle names and emails remain private. Users can change their avatar in their profile.

**Password recovery** uses the account email and a code. A successful reset verifies the address and revokes existing sessions. Only legacy accounts without email see a recovery key. If someone registered another person's email without verifying it, the mailbox owner can use a separate code to release the address without gaining access to that account.

## Membership and invitations

Roles belong to individual tables. The Bulgarian interface uses gender-specific labels for the owner (host) and guests.

| Action | Who can do it |
|---|---|
| Create a table and become its owner, or join with a valid code | Any signed-in user |
| Invite by exact @username or generate a table code | Any active member |
| Accept or decline a direct invitation | The named recipient |
| List and revoke active codes, change settings, remove guests or close the banitsa | Current owner |
| Set the contribution mode, decide on proposals, remove undrawn fortunes or permanently delete the table | Current owner |
| Write or choose fortunes | Active members, subject to the event's approval mode |
| Draw while a ready slice remains | Any active member of an active table with an open event |

New invitations and codes last 24 hours. One code admits any number of guests immediately. It never creates an account. Sending invitations and generating codes share a limit of 15 attempts per person per 60 seconds. The open app announces new invitations and requests a brief vibration where supported.

Removal ends access. Old codes do not automatically reinstate the guest. Leaving invalidates the member's invitations and codes. Returning requires a fresh invitation or code. When the owner leaves or closes their account, a random active guest takes over. A sole owner at an active table must invite a guest or delete the table first. Deletion is irreversible for everyone. Recipients retain the text and attribution of past draws in **My fortunes** without audio.

## Contributions

- **With my approval** lets guests propose their own texts or catalog entries. The owner sees who proposed each fortune and reviews proposals individually. Approval preserves the guest's credit.
- **Open contributions** lets every active member add fortunes directly.

Members can write a fortune or select one or more active entries from the catalog. The initial catalog has ten fortunes. Each banitsa holds up to **200 accepted fortunes**. While it is open, the owner sees all texts and contributors. Guests see their own contributions and proposals. Each member sees only their own draw results.

Authors with direct contribution rights can edit their own undrawn custom fortunes. Catalog selections cannot be edited in the banitsa. Only the owner can remove an accepted, undrawn fortune. Guests can withdraw their own pending proposals.

## Event lifecycle

| State | Behavior |
|---|---|
| `draft` | A saved draft or an event returned to setup |
| `collecting` | Initial state for a new table. Members can add texts, submit proposals and select catalog entries. The owner can review proposals. |
| `preparing` | Legacy recording preparation |
| `ready` | Ready to publish under the legacy workflow |
| `scheduled` | Compatibility with earlier versions |
| `open` | Members can add fortunes and draw ready, unclaimed slices. |
| `closed` | Drawing stops. Personal texts remain available. |

The first accepted fortune opens the banitsa automatically. Removing the last fortune returns it to `collecting`. A text-only slice is ready immediately. With audio enabled, each slice becomes available when its recording is ready. Members can draw repeatedly, including late arrivals. Leaving ends shared access and never puts claimed slices back.

Show **New fortune** beneath the banitsa only when a slice is ready. Center the result and save it in **My fortunes**. Personal texts remain until account closure. Users cannot delete individual history entries. Replay uses no additional slice and requires active access while the banitsa is open.

The final day defaults to seven calendar days from today. **A saved date cannot be changed or cleared.** The event locks at midnight after the selected day in `Europe/Sofia`. The owner can close it earlier without altering the deadline. After closure, active members can read all texts from a served banitsa with contributor names and no audio. Personal recordings are queued for deletion. Recipients appear in draw order only at the scheduled midnight, even after early closure.

## Midnight email

When a served banitsa closes on schedule, each active member with a verified address gets a separate email, even members who never drew. Recipients must have belonged to the table at midnight and still belong when the message goes out. Delivery can take a few minutes. Early closure, table deletion and an unserved banitsa suppress the email.

Everyone receives the same list in draw order. Above each fortune are its sequence number and the recipient's first and last names. The signature at bottom right credits the contributor, including catalog selections. Departed members appear as former guests. Omit hidden draws and closed accounts. Say so if nobody drew.

Exclude middle names, other recipients' addresses, recordings and undrawn fortunes. Explain the recap before drawing. The website also shows the remaining fortunes after the drawn ones.

## Example

Maria chooses approval mode, writes two fortunes and adds two from the catalog. Hristo joins by code and invites Yana. All three draw once. One slice remains. Yana can draw it while her own proposal is still awaiting review.
