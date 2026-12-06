# Evidence observers

Agentic Pay separates payer interaction from receiving-side observations. An observation is evaluated against its source, authorization and transaction context.

| Source | Role | Boundary |
| --- | --- | --- |
| Checkout/browser | Collection activation and supporting interaction signals | Cannot establish receiving-side credit |
| Email observer | Authorized credit notification ingestion | Validate origin, account, amount, reference and timing before matching |
| Android receiver | Enrolled device observations and health | Device notification alone does not establish settlement |
| Cloud Android candidate | Receiver integration design | Runtime availability requires independent verification |

```mermaid
flowchart LR
    B[Browser signal] --> D[Collection context]
    E[Authorized email] --> V[Ingestion validation]
    A[Enrolled Android] --> O[Observer integration]
    V --> D
    O --> R[Evidence assessment]
    D --> R
    R --> S[Recorded outcome]
```

The email-backed DAACE path is implemented in the Agentic backend. Android enrollment, connectivity and observation delivery must be verified independently of APK compilation. The diagram is a logical view, not a claim that all observer channels currently certify DAACE collections.

Never publish mailbox contents, receiving account details, device credentials or customer payment records. See [Agentic Pay and DAACE](Agentic-Pay.md).

## Gmail and Google Workspace connectors

Enable the Gmail API in the Google Cloud project and register a Web application client in Google Auth Platform. Set the app audience to External and declare `https://www.googleapis.com/auth/gmail.readonly` under Data Access. Register the exact redirect URI below.

```text
https://merchant.disha8-2.thenitishkr.in/api/v1/connectors/email/callback
```

Store `client_id` and `client_secret` as a JSON object in the regional AWS Secrets Manager secret `/disha8-2/production/runtime/email-observer-gmail-oauth`. Grant the Agentic ECS task role `secretsmanager:GetSecretValue` for that secret and `kms:Decrypt` if it uses a customer-managed KMS key. Set the GitHub variable `PROD_EMAIL_OBSERVER_GMAIL_SECRET_ARN` to its full ARN. The production release passes that reference as `EMAIL_OBSERVER_GMAIL_SECRET_ARN`. Gmail and Google Workspace can share this client, and Workspace can use separate `EMAIL_OBSERVER_GOOGLE_WORKSPACE_*` settings when needed.

From an authenticated merchant session, call `POST /api/v1/connectors/discover` for a Gmail address and check that `provider_credentials_configured` is `true` and `requirement` is `null`. Complete the account-bound OAuth flow and verify a successful poll before testing a real signed bank alert. Google requires restricted-scope verification for broad external use of `gmail.readonly`.
