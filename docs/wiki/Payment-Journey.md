# Payment journey

The customer pays the receiving account through UPI. DISHA manages the collection record and observes supporting evidence without taking custody of funds.

```mermaid
sequenceDiagram
    actor M as Merchant
    actor C as Customer
    participant W as Checkout
    participant D as DAACE
    participant B as UPI and banks
    participant E as Email observer
    participant K as Signing service
    M->>D: Create collection
    C->>W: Open checkout
    W->>D: Activate observation
    W-->>C: QR and payment instructions
    C->>B: Authorize UPI transfer
    B-->>E: Receiving-side alert, when available
    E->>D: Validated credit observation
    alt Eligible matching evidence
        D->>K: Sign evidence certificate
        alt Signing succeeds
            K-->>D: Signature
            D-->>W: Certified collection status
            D-->>M: Merchant notification when configured
        else Signing fails
            D-->>W: Certification unavailable
        end
    else Missing or unmatched evidence
        D-->>W: Unconfirmed or expired status
    end
    W-->>C: Status and receipt when available
```

## Customer experience

The checkout displays the amount, UPI QR and payment instructions. DAACE uses a server-enforced 60-second observation window in the current release. The customer may pay using an existing UPI app. The browser polls the backend for the resulting status; it does not certify the payment itself.

## Reconciliation and receipt

Matching considers the receiving account, exact amount, eligible timing, collection ownership and unused RRN. The certificate records the matched evidence and its signature. The receipt presents available transaction fields, including RRN and certificate status, and supports PDF download.

| Scenario | Expected handling |
| --- | --- |
| Matching authorized credit and successful signing | Certified evidence record; eligible merchant notification |
| No eligible credit during the window | Timeout without confirmation |
| Duplicate or conflicting evidence | No second match; investigate as appropriate |
| Signing unavailable | Do not claim certification |
| Callback delivery failure | Delivery remains distinct from the evidence outcome; retry according to delivery policy |

A timeout does not reverse a bank transfer. Late credits may require reconciliation. A collection certificate is not a bank-issued settlement confirmation.
