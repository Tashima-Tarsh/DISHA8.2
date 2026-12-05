# Email Authorization

Consent-based email authorization for DISHA 8.2 merchants. DISHA uses
official OAuth2 flows for Gmail and Google Workspace to observe bank
credit alerts. The mailbox owner must complete provider sign-in and
consent — DISHA never bypasses mailbox-owner consent.

## Supported Email Providers

| Provider | OAuth Scopes | Status |
|----------|-------------|--------|
| Gmail | `https://www.googleapis.com/auth/gmail.readonly` | Supported |
| Google Workspace | `https://www.googleapis.com/auth/gmail.readonly` | Supported |
| Outlook/Microsoft 365 | Requires separate OAuth configuration | Not yet configured |

Outlook and Microsoft 365 support requires `MERCHANT_GOOGLE_OAUTH_CLIENT_ID`,
`MERCHANT_GOOGLE_OAUTH_CLIENT_SECRET`, and `MERCHANT_GOOGLE_BANK_SENDERS`
environment variables to be configured on the server.

## Authorization Journey

### Step 1: Associate bank notification email

The merchant's application submits the associated email for a receiving
account:

```http
PUT /api/upi-accounts/{account_id}/email
Authorization: Bearer dm_live_...

{
  "email": "merchant@example.com"
}
```

Response:

```json
{
  "associated_email": "merchant@example.com"
}
```

### Step 2: DISHA identifies the supported provider

DISHA validates that the email domain is a supported provider (Gmail or
Google Workspace) and that OAuth credentials are configured.

### Step 3: DISHA returns authorization URL

The merchant's application requests the authorization URL:

```http
POST /api/upi-accounts/{account_id}/email/google
Authorization: Bearer dm_live_...
```

Response:

```json
{
  "authorization_url": "https://accounts.google.com/o/oauth2/v2/auth?client_id=...&redirect_uri=https://merchant.disha8-2.thenitishkr.in/api/merchant/email-observer/google/callback&response_type=code&scope=https://www.googleapis.com/auth/gmail.readonly&state=...&code_challenge=...&code_challenge_method=S256&access_type=offline&prompt=consent+select_account&login_hint=merchant@example.com"
}
```

### Step 4: Mailbox owner opens authorization page

The mailbox owner opens the authorization URL in their browser. This is
the official Google OAuth2 consent page — DISHA does not intercept or
modify the provider's authentication flow.

### Step 5: Mailbox owner completes provider sign-in and consent

The mailbox owner signs in to their Google account and grants consent
for DISHA to read their Gmail metadata (readonly scope). The `prompt=consent`
and `select_account` parameters ensure the owner actively consents.

### Step 6: Provider redirects to DISHA callback

Google redirects to:

```
https://merchant.disha8-2.thenitishkr.in/api/merchant/email-observer/google/callback?state=...&code=...
```

### Step 7: DISHA validates callback state and mailbox identity

DISHA:
1. Validates the OAuth state parameter against the stored state
2. Exchanges the authorization code for access and refresh tokens
3. Verifies the mailbox identity matches the associated email
4. Stores the encrypted refresh token server-side

### Step 8: DISHA initializes observer configuration

DISHA configures the merchant mailbox for read-only IMAP/OAuth monitoring
and sets the next poll timestamp.

### Step 9: DISHA returns authorization status

The merchant's application is redirected to the merchant portal with
the authorization status:

```
https://disha8-2.thenitishkr.in/merchant-portal?mailbox=connected
```

Or on failure:

```
https://disha8-2.thenitishkr.in/merchant-portal?mailbox=authorization-failed
```

### Step 10: Merchant's application displays the result

The merchant's application reads the mailbox status via:

```http
POST /api/upi-accounts/{account_id}/email/check
Authorization: Bearer dm_live_...
```

Response:

```json
{
  "connected": true,
  "last_checked_at": 1796474554,
  "bank_alert": "AUTHENTICATED_BANK_ALERT"
}
```

## Central OAuth Configuration

| Setting | Environment Variable | Description |
|---------|---------------------|-------------|
| Client ID | `MERCHANT_GOOGLE_OAUTH_CLIENT_ID` | Google OAuth client ID |
| Client Secret | `MERCHANT_GOOGLE_OAUTH_CLIENT_SECRET` | Google OAuth client secret |
| Bank Senders | `MERCHANT_GOOGLE_BANK_SENDERS` | Comma-separated bank alert sender emails |
| Callback URL | `https://merchant.disha8-2.thenitishkr.in/api/merchant/email-observer/google/callback` | Fixed redirect URI |

## Redirect URLs

The OAuth redirect URI is fixed:

```
https://merchant.disha8-2.thenitishkr.in/api/merchant/email-observer/google/callback
```

This must be registered in the Google Cloud Console as an authorized
redirect URI for the OAuth client ID.

## Permission Scopes

| Scope | Purpose |
|-------|---------|
| `https://www.googleapis.com/auth/gmail.readonly` | Read-only access to Gmail metadata and message headers |

DISHA only requests read-only access. It cannot send emails, modify
labels, or access mailbox contents beyond bank alert headers.

## Provider Approval Requirements

Gmail OAuth2 requires:
1. Google Cloud Console project with OAuth2 credentials
2. Authorized redirect URI registered
3. App verification for production use (if accessing sensitive scopes)
4. The `gmail.readonly` scope is non-sensitive and does not require
   app verification for read-only metadata access

## Clerk Login vs Mailbox Consent

Clerk authentication establishes the merchant's identity with DISHA.
Mailbox consent is a separate OAuth2 flow with Google. A Clerk session
does not imply mailbox consent, and revoking a Clerk session does not
revoke mailbox consent.

## Mailbox Consent Revocation

```http
DELETE /api/upi-accounts/{account_id}/email
Authorization: Bearer dm_live_...
```

Response: `HTTP 204 No Content`

Revocation clears the refresh token, connected timestamp, and all
observer state. The merchant must re-authorize to restore email
observation.

## Do Not Collect Sensitive Data

DISHA does not collect:
- Bank passwords
- Banking PINs
- Mailbox passwords
- OTPs
- Email contents (only headers and metadata for bank alerts)
- Account balances

Only the following are observed from bank alert emails:
- Exact credited amount (INR, paise)
- 12-digit Bank UTR/RRN
- Timestamp and bank source
- Sender verification (DKIM, SPF, DMARC)
