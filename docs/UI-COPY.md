# Interface wording

FortuneBite uses Bulgarian throughout the app. The English equivalents below explain what each control means. Follow the linked components for the exact Bulgarian strings, including grammatical gender and dynamic names.

## Tables and invitations

Greet members with “Come to the table!” Keep both illustrated cards above **My tables** even after the first join. Name the occasion once, using the table name. Each new occasion gets a new table.

| Context | English equivalent | Bulgarian source |
|---|---|---|
| Create a table with a banitsa | Set a table | [Table actions](../apps/web/src/features/groups/TableActions.tsx) |
| Enter a code or accept an invitation | Join the table | [Join](../apps/web/src/features/invitations/Join.tsx) and [inbox](../apps/web/src/features/invitations/Inbox.tsx) |
| Open an existing table | Go to the table | [Table summary](../apps/web/src/features/groups/GroupSummary.tsx) |
| Invite by username | Invite guests | [Inviter](../apps/web/src/features/invitations/Inviter.tsx) |
| Join by code | Table code | [Join](../apps/web/src/features/invitations/Join.tsx) |
| Issue and share a code | Generate code · The invitation is valid for 24 hours. | [Invitation code](../apps/web/src/features/invitations/InvitationCode.tsx) |
| Member list | At the table | [Members](../apps/web/src/features/groups/Members.tsx) |
| Slice counts | Who ate how many slices? | [Counts](../apps/web/src/features/events/GroupCounts.tsx) |
| Rename | Save name | [Table settings](../apps/web/src/features/groups/SettingsForm.tsx) |
| Confirm departure | Leave the table | [Leave](../apps/web/src/features/groups/LeaveTable.tsx) |
| Delete as owner | Delete the table → Delete forever | [Delete](../apps/web/src/features/groups/DeleteTable.tsx) |

Use [gender-specific host and guest labels](../apps/api/data/repositories/group_access.py) based on the profile and membership at this table. Any active member can invite guests or generate a code. Only the owner can change settings, remove guests, decide on proposals, close the banitsa or delete the table. If the owner leaves or closes their account, a random active guest takes over. A sole owner of an active table must invite a guest or delete the table first.

Explain consequences before confirming departure or deletion. Signing out preserves membership.

## Writing and serving fortunes

Open the empty banitsa after creation. **Add fortunes** offers a text field and a catalog action. Show the number already added without asking for a quantity. Set contribution rights separately for each banitsa.

| Context | English equivalent | Bulgarian source |
|---|---|---|
| Choose a format | How shall we serve the fortunes? · Text and voice · Text only | [Table fields](../apps/web/src/features/events/TableFields.tsx) |
| Choose and preview a voice | Who will read the fortunes? · Listen to Lora | [Voice picker](../apps/web/src/features/audio/VoicePicker.tsx) |
| Write or propose a custom text | Add a fortune · Suggest a fortune | [Editor](../apps/web/src/features/fortunes/FortuneEditor.tsx) |
| Select one or more entries | Add from catalog → Choose from catalog → Add selected | [Editor](../apps/web/src/features/fortunes/FortuneEditor.tsx) and [catalog](../apps/web/src/features/fortunes/FortuneCatalog.tsx) |
| Submit catalog entries for review | Suggest from catalog → Submit for approval | [Editor](../apps/web/src/features/fortunes/FortuneEditor.tsx) and [catalog](../apps/web/src/features/fortunes/FortuneCatalog.tsx) |
| Review contributions | All fortunes · My texts | [Contributions](../apps/web/src/features/fortunes/Writings.tsx) |
| First and subsequent draws | New fortune | [Draw](../apps/web/src/features/draws/Draw.tsx) |
| Centered result dialog | Your fortune | [Draw](../apps/web/src/features/draws/Draw.tsx) |
| Contributor signature | From Hristo Hristov | [Attribution](../apps/web/src/shared/authorLabel.ts) |
| Closed table | Fortunes from the banitsa | [Past event](../apps/web/src/features/events/PastEvent.tsx) |
| Midnight recap | Who got what? | [Past event](../apps/web/src/features/events/PastEvent.tsx) |
| Older tables with several events | Past celebrations | [Event list](../apps/web/src/features/events/EventList.tsx) |
| Personal history | My fortunes | [History](../apps/web/src/features/history/History.tsx) |

Use the selected reader's name in the preview button. Explain which text the external service receives for synthesis. Keep provider names in technical documentation.

## Dates and confirmations

Use [**When will we clear the table?**](../apps/web/src/features/events/TableFields.tsx) for the date field. Explain that the final day is inclusive and the date cannot change once saved. A legacy draft without a date allows one selection. For a [dated draft](../apps/web/src/features/events/EventSettings.tsx), offer **Continue with this date**. Show saved dates in management. If a new version appears during an [approval-mode edit](../apps/web/src/features/events/Writers.tsx), display the current selection and require **Got it** before enabling **Save choice**.

The first accepted fortune opens the banitsa. Text-only slices are ready immediately. Voiced slices require a ready recording. Early closure keeps the saved date. At closure, active members can read the served banitsa's fortunes and contributor names without audio. Personal recordings are removed automatically. Reveal recipients in draw order only at midnight after the selected day in Bulgaria.
