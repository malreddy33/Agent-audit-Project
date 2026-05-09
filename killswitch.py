"""
agentaudit.killswitch
---------------------
Redis-backed kill switch. Halt or resume any agent by ID.
Falls back to an in-memory dict if Redis is unavailable.
"""

from __future__ import annotations

import logging

logger = logging.getLogger("agentaudit.killswitch")

_KEY_PREFIX = "agentaudit:halted:"


class KillSwitch:
    def __init__(self, redis_url: str = "redis://localhost:6379"):
        self._redis = None
        self._local: set[str] = set()  # fallback
        try:
            import redis
            self._redis = redis.from_url(redis_url, socket_timeout=2)
            self._redis.ping()
            logger.info("KillSwitch: connected to Redis")
        except Exception as exc:
            logger.warning(f"KillSwitch: Redis unavailable ({exc}), using in-memory fallback")

    def halt(self, agent_id: str) -> None:
        """Immediately block all actions for this agent."""
        if self._redis:
            self._redis.set(f"{_KEY_PREFIX}{agent_id}", "1")
        else:
            self._local.add(agent_id)
        logger.warning(f"KillSwitch: HALTED agent {agent_id!r}")

    def resume(self, agent_id: str) -> None:
        """Re-enable a previously halted agent."""
        if self._redis:
            self._redis.delete(f"{_KEY_PREFIX}{agent_id}")
        else:
            self._local.discard(agent_id)
        logger.info(f"KillSwitch: RESUMED agent {agent_id!r}")

    def is_halted(self, agent_id: str) -> bool:
        if self._redis:
            return self._redis.exists(f"{_KEY_PREFIX}{agent_id}") == 1
        return agent_id in self._local
