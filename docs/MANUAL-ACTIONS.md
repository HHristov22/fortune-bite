# Owner actions

The [fortune-bite project](https://vercel.com/hristo-hristovs-projects/fortune-bite) and Production database already exist. Keep keys, codes and connection strings out of chat.

## GitHub

The API confirmed that [project settings](https://vercel.com/hristo-hristovs-projects/fortune-bite/settings/git) point to [HHristov22/fortune-bite](https://github.com/HHristov22/fortune-bite) on `main`. The first Git deployment succeeded at [3a37d76](https://github.com/HHristov22/fortune-bite/commit/3a37d760bb02a79753553db4c0888a8029a2ebc1). The owner previously authorized further project pushes without force. **Changes to `main` trigger automatic Production deployments.** Confirm current approval before publishing. Review the entire outgoing history, including deleted files, and check for changes by others before pushing.

## Email codes

In the local app, open **Sign in → Forgot password?**. Enter the account email and select **Send code**. Enter the six-digit code and a new password, then choose **Save and sign in**. Unverified addresses also receive reset codes. A successful reset verifies the address. Releasing an address requires a separate code. Enter codes only in the app.

## Optional switch back to Resend

The old test sender can reach only the Resend account owner. See the [test domain restriction](https://resend.com/docs/knowledge-base/403-error-resend-dev-domain).

For other recipients, open [Domains](https://resend.com/domains) and select **Add Domain**. Enter a domain or mail subdomain you own. Copy the exact SPF and DKIM records to your DNS provider, start verification in Resend and wait for **Verified**. See [domain verification](https://resend.com/docs/dashboard/domains/introduction).

In Production [Environment Variables](https://vercel.com/hristo-hristovs-projects/fortune-bite/settings/environment-variables), set `MAIL_FROM` to an address on the verified domain. Check the existing key's scope and select `MAIL_BACKEND=resend`. Deploy the updated variables through the approved `main` release. Check [status](https://fortune-bite.vercel.app/api/v1/status), then test registration with a second approved address once authorized. Only a delivered and accepted code proves delivery.

## Gmail without a custom domain

Registration of the public subdomain `fortunebite.qzz.io` remains unconfirmed. [DigitalPlat](https://domain.digitalplat.org/acceptable-use-policy/) prohibits automated registrations. Resend verification remains a separate step even after registration.

1. Use a dedicated [Gmail account](https://accounts.google.com/signup) for FortuneBite. Enable [two-step verification](https://myaccount.google.com/signinoptions/two-step-verification). Create a FortuneBite password under [App passwords](https://myaccount.google.com/apppasswords). [Google may restrict this feature](https://support.google.com/mail/answer/185833?hl=en).
2. Store the address in `GMAIL_USER` and the 16-character app password in `GMAIL_APP_PASSWORD` as Sensitive variables scoped to [Production](https://vercel.com/hristo-hristovs-projects/fortune-bite/settings/environment-variables). Never use the main password. Keep these values out of chat, screenshots, logs and Git.
3. After verifying login over TLS, select `MAIL_BACKEND=gmail` for the next approved `main` release. The app connects to `smtp.gmail.com` on port 465 with certificate verification. Keep old Resend settings for a manual switch if needed. There is no automatic failover.
4. Check `/api/v1/ready` and `/api/v1/status`. The `configured` state confirms that settings exist. Confirm delivery with a received and accepted address verification code. On failure, check Google restrictions and the app password. To switch back, select `MAIL_BACKEND=resend` for the next approved `main` release.
5. When changing senders, revoke unused Google app passwords and remove obsolete Vercel values. Restrict mailbox access and monitor sent mail for copies of codes and addresses.
