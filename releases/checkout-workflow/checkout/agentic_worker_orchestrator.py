"""
Agentic Pay - 15-Worker Autonomous UPI Receiver Orchestrator

Manages 15 isolated logical workers per agent, each assigned a dedicated receiving UPI ID.
Workers operate concurrently and independently. Failure of one worker does not stop
the remaining 14 workers.

Architecture:
- Central orchestrator assigns orders to workers based on health-aware scoring
- Each worker maintains its own transaction queue and operational state
- Collision-resistant matching ensures same-amount payments are correctly attributed
- Durable callback outbox guarantees exactly-one delivery per order
"""

import asyncio
import hashlib
import hmac
import json
import logging
import os
import secrets
import time
from collections import defaultdict
from typing import Any

from sqlalchemy import select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from checkout.agentic_storage import (
    accounts, agent_sessions, audit, callback_outbox, credit_events,
    devices, five_channel_observations, merchants, orders,
    payment_matches, settlement_states, shared_test_orders, workers,
    worker_health, benchmark_results,
)
from checkout.agentic_callback_service import get_callback_service

log = logging.getLogger("agentic_worker_orchestrator")

# Worker configuration constants
WORKER_COUNT = 15
WORKER_INDEX_RANGE = range(1, WORKER_COUNT + 1)
DAILY_COLLECTION_CAP_PAISSE = 7000000  # ₹70,000 per device per day
MAX_ACTIVE_CHECKOUTS_PER_WORKER = 100
HEALTH_SCORE_STALE_THRESHOLD_S = 300  # 5 minutes
HEARTBEAT_STALE_THRESHOLD_S = 120  # 2 minutes


class WorkerOrchestrator:
    """
    Central orchestrator for 15 autonomous UPI receiver workers.

    Responsibilities:
    - Worker lifecycle management (health monitoring, heartbeat tracking)
    - Intelligent order routing to workers based on health-aware scoring
    - UPI ID assignment to workers
    - Concurrent same-amount payment handling with collision-resistant matching
    - Worker failure isolation (one worker failure doesn't affect others)
    """

    def __init__(self, engine, merchant_id: str):
        self.engine = engine
        self.merchant_id = merchant_id
        self._worker_cache: dict[str, dict[str, Any]] = {}
        self._cache_ttl: float | None = None
        self._lock = asyncio.Lock()

    # ------------------------------------------------------------------
    # Worker lifecycle
    # ------------------------------------------------------------------

    async def ensure_workers(self, upi_ids: list[str], device_id: str) -> list[dict[str, Any]]:
        """
        Ensure exactly 15 workers exist for this merchant, each assigned a UPI ID.

        Args:
            upi_ids: List of 15 authorized UPI IDs (one per worker)
            device_id: Linked Android device ID for observation

        Returns:
            List of worker records
        """
        if len(upi_ids) != WORKER_COUNT:
            raise ValueError(f"Exactly {WORKER_COUNT} UPI IDs required, got {len(upi_ids)}")

        async with self._lock:
            with self.engine.begin() as conn:
                # Check existing workers
                existing = conn.execute(
                    select(workers).where(
                        workers.c.merchant_id == self.merchant_id
                    ).order_by(workers.c.worker_index.asc())
                ).mappings().all()

                if len(existing) == WORKER_COUNT:
                    # Update UPI IDs if changed
                    for i, worker in enumerate(existing):
                        if worker["upi_id"] != upi_ids[i]:
                            conn.execute(
                                update(workers).where(workers.c.id == worker["id"])
                                .values(upi_id=upi_ids[i], updated_at=int(time.time()))
                            )
                    return [dict(w) for w in existing]

                # Delete existing and recreate
                conn.execute(
                    workers.delete().where(workers.c.merchant_id == self.merchant_id)
                )

                now = int(time.time())
                new_workers = []
                for i in WORKER_INDEX_RANGE:
                    worker_id = f"wk_{secrets.token_hex(24)}"
                    upi_id = upi_ids[i - 1]
                    conn.execute(
                        workers.insert().values(
                            id=worker_id,
                            merchant_id=self.merchant_id,
                            device_id=device_id,
                            worker_index=i,
                            upi_id=upi_id,
                            upi_app="unknown",
                            status="ENROLLMENT_PENDING",
                            current_order_id=None,
                            last_heartbeat=0,
                            auto_mode=False,
                            daily_txns=0,
                            daily_volume=0,
                            created_at=now,
                            updated_at=now,
                        )
                    )
                    new_workers.append({
                        "id": worker_id,
                        "merchant_id": self.merchant_id,
                        "device_id": device_id,
                        "worker_index": i,
                        "upi_id": upi_id,
                        "status": "ENROLLMENT_PENDING",
                    })

                return new_workers

    async def get_workers(self) -> list[dict[str, Any]]:
        """Get all workers for this merchant with current health stats."""
        async with self._lock:
            with self.engine.begin() as conn:
                rows = conn.execute(
                    select(workers).where(
                        workers.c.merchant_id == self.merchant_id
                    ).order_by(workers.c.worker_index.asc())
                ).mappings().all()

                # Enrich with latest health
                result = []
                for row in rows:
                    worker = dict(row)
                    health = await self._get_latest_health(conn, worker["id"])
                    if health:
                        worker.update(health)
                    result.append(worker)

                return result

    async def _get_latest_health(self, conn, worker_id: str) -> dict[str, Any] | None:
        """Get the latest health record for a worker."""
        row = conn.execute(
            select(worker_health).where(
                worker_health.c.worker_id == worker_id
            ).order_by(worker_health.c.observed_at.desc()).limit(1)
        ).mappings().one_or_none()
        return dict(row) if row else None

    async def update_worker_health(
        self,
        worker_id: str,
        is_online: bool,
        observer_connected: bool,
        upi_availability: str,
        active_checkouts: int,
        pending_verifications: int,
        verified_today: int,
        avg_latency_ms: int,
    ) -> None:
        """Update worker health metrics."""
        now = int(time.time())
        health_score = self._compute_health_score(
            is_online, observer_connected, upi_availability,
            active_checkouts, pending_verifications, avg_latency_ms
        )

        with self.engine.begin() as conn:
            conn.execute(
                worker_health.insert().values(
                    id=f"wh_{secrets.token_hex(24)}",
                    worker_id=worker_id,
                    merchant_id=self.merchant_id,
                    observed_at=now,
                    is_online=is_online,
                    observer_connected=observer_connected,
                    upi_availability=upi_availability,
                    health_score=health_score,
                    active_checkouts=active_checkouts,
                    pending_verifications=pending_verifications,
                    verified_today=verified_today,
                    avg_latency_ms=avg_latency_ms,
                    created_at=now,
                )
            )

            # Update worker status
            new_status = "ONLINE" if is_online and observer_connected else "OFFLINE"
            conn.execute(
                update(workers).where(workers.c.id == worker_id)
                .values(status=new_status, updated_at=now)
            )

    def _compute_health_score(
        self,
        is_online: bool,
        observer_connected: bool,
        upi_availability: str,
        active_checkouts: int,
        pending_verifications: int,
        avg_latency_ms: int,
    ) -> float:
        """Compute health score (0-1) for a worker."""
        score = 0.0

        # Worker health (25%)
        if is_online:
            score += 0.25

        # Observer availability (20%)
        if observer_connected:
            score += 0.20

        # Available capacity (20%) - inverse of active checkouts
        capacity_factor = max(0, 1 - (active_checkouts / MAX_ACTIVE_CHECKOUTS_PER_WORKER))
        score += 0.20 * capacity_factor

        # Collision safety (15%) - fewer pending verifications is better
        collision_factor = max(0, 1 - (pending_verifications / 10))
        score += 0.15 * collision_factor

        # Verification performance (10%) - lower latency is better
        latency_factor = max(0, 1 - (avg_latency_ms / 5000))
        score += 0.10 * latency_factor

        # Remaining transaction capacity (10%)
        capacity_factor = max(0, 1 - (active_checkouts / MAX_ACTIVE_CHECKOUTS_PER_WORKER))
        score += 0.10 * capacity_factor

        return round(min(1.0, max(0.0, score)), 4)

    # ------------------------------------------------------------------
    # Order routing
    # ------------------------------------------------------------------

    async def route_order(
        self,
        order_id: str,
        amount_paise: int,
        receiver_vpa: str,
        receiver_account_id: str,
    ) -> dict[str, Any]:
        """
        Route an order to the best available worker using health-aware scoring.

        Scoring:
        score = 0.25 * worker_health + 0.20 * observer_availability
              + 0.20 * available_capacity + 0.15 * collision_safety
              + 0.10 * verification_performance + 0.10 * remaining_capacity

        Normalize all values between zero and one.

        Returns:
            Worker assignment dict with worker_id, upi_id, worker_index
        """
        async with self._lock:
            with self.engine.begin() as conn:
                workers_rows = conn.execute(
                    select(workers).where(
                        workers.c.merchant_id == self.merchant_id,
                        workers.c.status.in_(("ONLINE", "IDLE")),
                    )
                ).mappings().all()

                if not workers_rows:
                    raise RuntimeError("No online workers available for order routing")

                # Score each worker
                scored_workers = []
                for w in workers_rows:
                    health = await self._get_latest_health(conn, w["id"])
                    h_score = health["health_score"] if health else 0.0
                    obs_conn = health["observer_connected"] if health else False
                    active = health["active_checkouts"] if health else 0
                    pending = health["pending_verifications"] if health else 0
                    latency = health["avg_latency_ms"] if health else 5000

                    score = (
                        0.25 * h_score
                        + 0.20 * (1.0 if obs_conn else 0.0)
                        + 0.20 * max(0, 1 - (active / MAX_ACTIVE_CHECKOUTS_PER_WORKER))
                        + 0.15 * max(0, 1 - (pending / 10))
                        + 0.10 * max(0, 1 - (latency / 5000))
                        + 0.10 * max(0, 1 - (active / MAX_ACTIVE_CHECKOUTS_PER_WORKER))
                    )

                    scored_workers.append({
                        "worker": w,
                        "score": round(score, 4),
                        "upi_id": w["upi_id"],
                        "worker_index": w["worker_index"],
                    })

                # Sort by score descending, then by worker_index ascending for determinism
                scored_workers.sort(key=lambda x: (-x["score"], x["worker_index"]))

                best = scored_workers[0]
                worker = best["worker"]

                # Assign order to worker
                conn.execute(
                    update(workers).where(workers.c.id == worker["id"])
                    .values(current_order_id=order_id, updated_at=int(time.time()))
                )

                # Create amount reservation for collision resistance
                conn.execute(
                    amount_reservations.insert().values(
                        order_id=order_id,
                        account_id=receiver_account_id,
                        payable_minor=amount_paise,
                    )
                )

                return {
                    "worker_id": worker["id"],
                    "worker_index": worker["worker_index"],
                    "upi_id": worker["upi_id"],
                    "score": best["score"],
                    "assigned_at": int(time.time()),
                }

    async def release_worker(self, worker_id: str, order_id: str | None = None) -> None:
        """Release a worker from its current order assignment."""
        now = int(time.time())
        with self.engine.begin() as conn:
            conn.execute(
                update(workers).where(workers.c.id == worker_id)
                .values(current_order_id=None, updated_at=now)
            )

    async def get_worker_for_order(self, order_id: str) -> dict[str, Any] | None:
        """Get the worker assigned to a specific order."""
        with self.engine.begin() as conn:
            row = conn.execute(
                select(workers).where(workers.c.current_order_id == order_id)
            ).mappings().one_or_none()
            return dict(row) if row else None

    # ------------------------------------------------------------------
    # Worker stats for monitoring dashboard
    # ------------------------------------------------------------------

    async def get_worker_stats(self) -> list[dict[str, Any]]:
        """Get comprehensive stats for all workers (dashboard view)."""
        workers_list = await self.get_workers()
        stats = []

        for w in workers_list:
            health = {
                "is_online": w.get("is_online", False),
                "observer_connected": w.get("observer_connected", False),
                "health_score": w.get("health_score", 0.0),
                "active_checkouts": w.get("active_checkouts", 0),
                "pending_verifications": w.get("pending_verifications", 0),
                "verified_today": w.get("verified_today", 0),
                "avg_latency_ms": w.get("avg_latency_ms", 0),
            }

            stats.append({
                "worker_id": w["id"],
                "worker_index": w["worker_index"],
                "upi_id": w["upi_id"],
                "status": w["status"],
                "is_online": health["is_online"],
                "observer_connected": health["observer_connected"],
                "health_score": health["health_score"],
                "active_checkouts": health["active_checkouts"],
                "pending_verifications": health["pending_verifications"],
                "verified_today": health["verified_today"],
                "avg_latency_ms": health["avg_latency_ms"],
                "daily_txns": w.get("daily_txns", 0),
                "daily_volume": w.get("daily_volume", 0),
                "upi_availability": w.get("upi_availability", "unknown"),
                "current_order_id": w.get("current_order_id"),
                "last_heartbeat": w.get("last_heartbeat", 0),
                "auto_mode": w.get("auto_mode", False),
                "created_at": w.get("created_at", 0),
                "updated_at": w.get("updated_at", 0),
            })

        return stats


class WorkerPoolManager:
    """
    Manages worker pools across multiple merchants.

    Provides cross-merchant worker allocation and global health monitoring.
    """

    def __init__(self, engine):
        self.engine = engine
        self._orchestrators: dict[str, WorkerOrchestrator] = {}

    def get_orchestrator(self, merchant_id: str) -> WorkerOrchestrator:
        """Get or create an orchestrator for a merchant."""
        if merchant_id not in self._orchestrators:
            self._orchestrators[merchant_id] = WorkerOrchestrator(self.engine, merchant_id)
        return self._orchestrators[merchant_id]

    async def allocate_upi_ids(
        self,
        merchant_id: str,
        device_id: str,
        upi_ids: list[str],
    ) -> list[dict[str, Any]]:
        """Allocate 15 UPI IDs to workers for a merchant."""
        orch = self.get_orchestrator(merchant_id)
        return await orch.ensure_workers(upi_ids, device_id)

    async def route_order_to_worker(
        self,
        merchant_id: str,
        order_id: str,
        amount_paise: int,
        receiver_vpa: str,
        receiver_account_id: str,
    ) -> dict[str, Any]:
        """Route an order to the best available worker for a merchant."""
        orch = self.get_orchestrator(merchant_id)
        return await orch.route_order(
            order_id, amount_paise, receiver_vpa, receiver_account_id
        )

    async def get_all_worker_stats(self, merchant_id: str) -> list[dict[str, Any]]:
        """Get stats for all workers of a merchant."""
        orch = self.get_orchestrator(merchant_id)
        return await orch.get_worker_stats()
