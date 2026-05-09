"""
agentaudit.baseline
-------------------
Sliding-window behavioral baseline for a single agent.
Scores incoming actions against learned normal behavior (0 = normal, 1 = very anomalous).
"""

from __future__ import annotations

import math
from collections import deque, defaultdict
from dataclasses import dataclass


@dataclass
class _Stats:
    mean: float = 0.0
    variance: float = 0.0
    count: int = 0

    def update(self, value: float) -> None:
        """Online mean/variance update (Welford's algorithm)."""
        self.count += 1
        delta = value - self.mean
        self.mean += delta / self.count
        delta2 = value - self.mean
        self.variance += delta * delta2

    @property
    def std(self) -> float:
        if self.count < 2:
            return 1.0
        return math.sqrt(self.variance / (self.count - 1))


class BaselineEngine:
    """
    Learns the normal action distribution for one agent and scores deviations.

    Tracked signals
    ---------------
    - action_type distribution (frequency of each type)
    - resource novelty (has this resource been seen before?)
    - action rate (actions per 60s rolling window)
    """

    def __init__(self, window: int = 500):
        self._window = window
        self._history: deque = deque(maxlen=window)

        # Type frequency counts
        self._type_counts: dict[str, int] = defaultdict(int)
        self._total_actions: int = 0

        # Known resources (set of seen resource strings)
        self._known_resources: set[str] = set()

        # Rate tracking (timestamps of last 60 seconds)
        self._recent_timestamps: deque[float] = deque()

        # Stats for rate anomaly
        self._rate_stats = _Stats()

    def update(self, record) -> None:
        """Incorporate a new ActionRecord into the baseline."""
        import time

        self._history.append(record)
        self._type_counts[record.action_type] += 1
        self._total_actions += 1
        self._known_resources.add(record.resource)

        # Rate: count actions in the last 60s
        now = time.time()
        self._recent_timestamps.append(now)
        cutoff = now - 60.0
        while self._recent_timestamps and self._recent_timestamps[0] < cutoff:
            self._recent_timestamps.popleft()

        self._rate_stats.update(len(self._recent_timestamps))

    def score(self, record) -> float:
        """
        Return an anomaly score in [0, 1].
        0 = completely normal, 1 = highly anomalous.
        """
        if self._total_actions < 20:
            # Not enough history — treat everything as normal
            return 0.0

        scores = []

        # 1. Type novelty: is this action type rare?
        type_freq = self._type_counts.get(record.action_type, 0) / self._total_actions
        type_score = max(0.0, 1.0 - (type_freq * 10))  # penalise if <10% frequency
        scores.append(type_score)

        # 2. Resource novelty: have we seen this resource before?
        resource_score = 0.0 if record.resource in self._known_resources else 0.6
        scores.append(resource_score)

        # 3. Rate anomaly: is the agent acting unusually fast?
        import time
        now = time.time()
        recent_count = sum(1 for t in self._recent_timestamps if t > now - 60.0)
        if self._rate_stats.std > 0:
            z = (recent_count - self._rate_stats.mean) / self._rate_stats.std
            rate_score = min(1.0, max(0.0, z / 3.0))  # z > 3 → score approaches 1
        else:
            rate_score = 0.0
        scores.append(rate_score)

        # Weighted combination
        weights = [0.3, 0.4, 0.3]
        return sum(s * w for s, w in zip(scores, weights))
