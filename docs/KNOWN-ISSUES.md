# Known issues and outstanding checks

## Database and operations

- Compare the [API schema requirements](../apps/api/presentation/routers/operations.py) with the [last confirmed Production revision](DEPLOYMENT.md#production). Stop the old API and background jobs before migrating. Migration 0015 has no automatic downgrade. Review the [transition and rollback limits](DEPLOYMENT.md).
- Expired, unpublished banitsas remain locked until deleted. Owners can still delete legacy drafts through the API.
- The [work log](../PROGRESS.md) covers local audio schedule checks. A late cron run or storage outage delays physical deletion. The API cuts off access as soon as the event ends.
- Draws check MP3 readiness in the database. A read detects a missing object and requests recovery. Frequent worker polling may keep Neon awake. Monitor actual usage and consider polling less often outside peak hours.
- The retention periods in `housekeeping.py` are pilot defaults. Confirm retention, account deletion and backup access before handling real data. Monitor the latest result in `maintenance_runs`. Long jobs may need another batch.

## Delivery and deployment

- Vercel Services and Neon Production are live. Gmail is active. SMTP login worked from the deployment environment, and the owner confirmed code delivery and successful Production registration. If switching back to Resend, the test sender can only reach the account owner. See the [data risk review](DATA-REVIEW.md).
- GitHub tracks `main`. The first automatic deployment succeeded. The first GitHub Actions check passed with a warning about Node 20 action versions. Preview, password reset delivery and a full recovery from a cloud backup still need confirmation.
- The installed Vercel CLI 54.9.1 lacks Services support. Use the tested version 69.8.0. Avoid running Vite and `vercel dev` concurrently in the same directory.
- Password reset codes also go to unverified addresses. If someone enters an incorrect address, its owner can reset the password. Messages sent to unverified addresses omit the account name and avatar.
- The personalized template passed checks in Mailpit and browsers. Its layout still needs confirmation in Gmail and other live mail clients.

## Client and test coverage

- Notifications require an open page. Vibration depends on the browser, settings and prior interaction. Test on a physical phone and verify SSE through Vercel.
- Native Firefox could not create a test profile in this macOS environment. Linux Firefox passed the scenarios in Docker. Physical phones, VoiceOver and TalkBack remain untested. Listeners have yet to assess pronunciation.
- TestClient uses `httpx2` in tests. The application still uses `httpx` for external requests.
