<p align="center">
  <img src="docs/assets/hero.svg" width="920" alt="DISHA 8.2 — Agentic Pay, Zero Toll. Your business. Your money. Your direction.">
</p>

<h1 align="center">DISHA 8.2</h1>
<p align="center"><strong>Collect through UPI. Keep control of your money.</strong></p>
<p align="center">
  <a href="https://disha8-2.thenitishkr.in/">Website</a> ·
  <a href="https://disha8-2.thenitishkr.in/agenticcheckouttest">Checkout</a> ·
  <a href="https://merchant.disha8-2.thenitishkr.in/">Merchant portal</a> ·
  <a href="docs/wiki/Home.md">Documentation</a>
</p>
<p align="center">
  <a href="https://github.com/Tashima-Tarsh/DISHA8.2/actions"><img src="https://github.com/Tashima-Tarsh/DISHA8.2/actions/workflows/production-ci.yml/badge.svg" alt="Production CI"></a>
  <img src="https://img.shields.io/badge/platform-AWS-28634e?style=flat-square" alt="AWS">
  <img src="https://img.shields.io/badge/payments-UPI-28634e?style=flat-square" alt="UPI">
  <img src="https://img.shields.io/badge/license-Proprietary-444444?style=flat-square" alt="Proprietary">
</p>

---

A business should not have to surrender custody of its money to get a useful checkout and transaction record.

DISHA is built around that idea. The customer pays through UPI, the receiving bank account gets the money, and Agentic Pay manages the collection, evidence and merchant-facing outcome.

**Zero Toll** is our software licensing philosophy, not a promise that third-party payment charges never apply.

## How DISHA works

<p align="center"><img src="docs/assets/journey.svg" width="920" alt="Five stages: open checkout, pay with UPI, observe credit, match evidence, sign and report."></p>

The current DAACE checkout release uses a QR-based collection experience and a server-enforced 60-second observation window. When eligible evidence is matched and signing succeeds, the collection record can include a certificate reference and RRN. Customers can download a PDF receipt.

## Architecture

<p align="center"><img src="docs/assets/architecture.svg" width="920" alt="The external UPI money movement is separate from DISHA's React checkout, Agentic API, DAACE engine, evidence records, signing and merchant notifications."></p>

The architecture has two separate responsibilities: banks execute transfers; DISHA manages evidence and collection outcomes. The application uses React, FastAPI, PostgreSQL and AWS, with a separate n8n workflow integration.

[Explore the detailed architecture →](docs/wiki/Platform-Architecture.md) · [Payment sequence →](docs/wiki/Payment-Journey.md)

## Meet DAACE

**DISHA Adaptive Agent Collection Engine** is the collection lifecycle at the heart of Agentic Pay.

| Stage | Responsibility |
| --- | --- |
| Reserve | Bind a collection to an eligible receiving account |
| Observe | Accept authorized credit evidence within the collection window |
| Match | Correlate account, amount, timing, ownership and unused reference |
| Certify | Sign the matched evidence record using managed signing |
| Report | Publish the available receipt and merchant notification |

Missing evidence does not become a successful payment. A DISHA certificate attests to the recorded evidence, not independent bank settlement. Email observation is implemented; Android receiver availability and live signing readiness require separate runtime validation.

[Read the DAACE lifecycle →](docs/wiki/Agentic-Pay.md)

## Explore the product

| | |
| --- | --- |
| **Customer checkout** | [Open checkout](https://disha8-2.thenitishkr.in/agenticcheckouttest) |
| **Merchant operations** | [Merchant workspace](https://merchant.disha8-2.thenitishkr.in/) |
| **Evidence and observer design** | [Observer guide](docs/wiki/Android-and-Email-Observers.md) |
| **Engineering and release discipline** | [Production and CI](docs/wiki/Production-and-CI.md) |
| **Trust and privacy** | [Security principles](docs/wiki/Security-and-Privacy.md) |
| **Full documentation** | [Knowledge center](docs/wiki/Home.md) |

---

<p align="center">
  <strong>DISHANITISH</strong><br>
  <em>Your business. Your money. Your direction.</em><br><br>
  DishaNitish Technologies Pvt Ltd. · Proprietary commercial software.<br>
  Public documentation excludes private operational configuration and customer records.
</p>
