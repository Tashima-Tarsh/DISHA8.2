# DISHA 8.2 — Technology & Dependency Registry

**Document:** `docs/DEPENDENCY_REGISTRY.md`  
**System:** DISHA 8.2 Enterprise Payment Orchestration & Agentic Pay  
**Policy:** Strict version pinning, zero bloat, audit-verified dependencies.  

---

## 1. Core Frontend Stack

| Library | Version | Purpose | Upstream Link |
| :--- | :--- | :--- | :--- |
| **React** | `18.2.0` | Declarative UI framework | [https://react.dev/](https://react.dev/) |
| **ReactDOM** | `18.2.0` | DOM rendering & portals | [https://react.dev/](https://react.dev/) |
| **TypeScript** | `5.2.2` | Static type safety and contracts | [https://www.typescriptlang.org/](https://www.typescriptlang.org/) |
| **Vite** | `5.0.0` | Ultra-fast build & HMR toolchain | [https://vite.dev/](https://vite.dev/) |
| **Tailwind CSS** | `3.3.5` | Utility-first styling with custom design tokens | [https://tailwindcss.com/](https://tailwindcss.com/) |
| **React Router** | `6.20.0` | Canonical route matching & layout nesting | [https://reactrouter.com/](https://reactrouter.com/) |
| **Clerk React** | `6.19.7` | Enterprise SSO, JWT auth, and session security | [https://clerk.com/](https://clerk.com/) |
| **TanStack Query** | `5.108.4` | Server state management, auto-refetch, polling | [https://tanstack.com/query/latest](https://tanstack.com/query/latest) |
| **TanStack Table** | `8.21.3` | Headless, high-density data tables | [https://tanstack.com/table/latest](https://tanstack.com/table/latest) |

---

## 2. Visualization, Motion & Design System

| Library | Version | Purpose | Upstream Link |
| :--- | :--- | :--- | :--- |
| **Lucide Icons** | `1.83.0` | Consistent, accessible iconography | [https://lucide.dev/](https://lucide.dev/) |
| **Apache ECharts** | `6.1.0` | Institutional financial time-series charts | [https://echarts.apache.org/](https://echarts.apache.org/) |
| **Framer Motion** | `10.16.4` | Restrained UI transitions & micro-interactions | [https://motion.dev/](https://motion.dev/) |
| **GSAP** | `3.12.2` | High-performance timeline animation | [https://gsap.com/](https://gsap.com/) |
| **QRCode** | `1.5.4` | Vector SVG dynamic UPI QR code generator | [https://github.com/soldair/node-qrcode](https://github.com/soldair/node-qrcode) |
| **Three.js** | `0.160.0` | 3D visual engine (used selectively) | [https://threejs.org/](https://threejs.org/) |
| **React Three Fiber**| `8.15.0` | Declarative Three.js in React | [https://r3f.docs.pmnd.rs/](https://r3f.docs.pmnd.rs/) |
| **@react-three/drei**| `9.88.0` | Three.js shader and environment utilities | [https://github.com/pmndrs/drei](https://github.com/pmndrs/drei) |

---

## 3. Backend & Core Architecture

| Library | Version | Purpose | Upstream Link |
| :--- | :--- | :--- | :--- |
| **FastAPI** | `>=0.110.0` | Async REST API framework with OpenAPI specs | [https://fastapi.tiangolo.com/](https://fastapi.tiangolo.com/) |
| **Pydantic** | `>=2.6.0` | Request/response data validation & schemas | [https://docs.pydantic.dev/](https://docs.pydantic.dev/) |
| **SQLAlchemy** | `>=2.0.25` | SQL ORM & PostgreSQL database abstraction | [https://www.sqlalchemy.org/](https://www.sqlalchemy.org/) |
| **Alembic** | `>=1.13.1` | Database schema migrations & versioning | [https://alembic.sqlalchemy.org/](https://alembic.sqlalchemy.org/) |
| **Uvicorn** | `>=0.27.0` | Production ASGI HTTP/2 web server | [https://www.uvicorn.org/](https://www.uvicorn.org/) |
| **Cryptography** | `>=42.0.0` | AES-256-GCM token & credential encryption | [https://cryptography.io/](https://cryptography.io/) |

---

## 4. Cloud Android & Infrastructure

| Component | Architecture | Purpose | Upstream Link |
| :--- | :--- | :--- | :--- |
| **ReDroid** | `Android 15 (API 35)` | Containerized Android with Linux ashmem/binder | [https://github.com/remote-android/redroid-doc](https://github.com/remote-android/redroid-doc) |
| **ADB Bridge** | `1.0.41` | TCP bridge on `127.0.0.1:5555` inside AWS | [https://developer.android.com/tools/adb](https://developer.android.com/tools/adb) |
| **TLS IMAP Engine**| `RFC 3501 / TLS 1.3` | Authenticated payment notification ingestion | [https://www.ietf.org/rfc/rfc3501.txt](https://www.ietf.org/rfc/rfc3501.txt) |
| **Amazon ECS** | Fargate & EC2 | Production container orchestration (Sydney) | [https://aws.amazon.com/ecs/](https://aws.amazon.com/ecs/) |
| **Amazon CloudFront**| Global Edge | Edge caching & TLS termination (`EU4MI1375P7CE`) | [https://aws.amazon.com/cloudfront/](https://aws.amazon.com/cloudfront/) |
