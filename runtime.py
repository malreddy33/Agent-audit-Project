"""
agentaudit.runtime
------------------
Core AuditRuntime: wraps agent sessions, instruments tool calls,
and ships OpenTelemetry spans to the configured collector.
"""

from __future__ import annotations

import time
import uuid
import logging
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Callable, Generator

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource

from agentaudit.baseline import BaselineEngine
from agentaudit.alerting import AlertRouter
from agentaudit.killswitch import KillSwitch

logger = logging.getLogger("agentaudit")


@dataclass
class ActionRecord:
    """Immutable record of a single agent action."""
    session_id: str
    agent_id: str
    action_type: str          # "api_call" | "file_read" | "file_write" | "web_request" | "tool_use"
    resource: str             # URL, file path, tool name, etc.
    timestamp: float = field(default_factory=time.time)
    duration_ms: float = 0.0
    metadata: dict = field(default_factory=dict)
    anomaly_score: float = 0.0


class AuditRuntime:
    """
    Drop-in observability wrapper for AI agent runtimes.

    Usage
    -----
    runtime = AuditRuntime(
        agent_id="researcher-01",
        otel_endpoint="http://localhost:4317",
        alert_webhook="https://hooks.slack.com/...",
    )

    with runtime.session() as session:
        result = your_agent.run("Do something")
    """

    def __init__(
        self,
        agent_id: str,
        otel_endpoint: str = "http://localhost:4317",
        alert_webhook: str | None = None,
        redis_url: str = "redis://localhost:6379",
        baseline_window: int = 500,
        anomaly_threshold: float = 0.75,
    ):
        self.agent_id = agent_id
        self.anomaly_threshold = anomaly_threshold

        # --- OpenTelemetry setup ---
        resource = Resource(attributes={"service.name": "agentaudit", "agent.id": agent_id})
        provider = TracerProvider(resource=resource)
        exporter = OTLPSpanExporter(endpoint=otel_endpoint, insecure=True)
        provider.add_span_processor(BatchSpanProcessor(exporter))
        trace.set_tracer_provider(provider)
        self._tracer = trace.get_tracer("agentaudit")

        # --- Sub-systems ---
        self._baseline = BaselineEngine(window=baseline_window)
        self._alerter = AlertRouter(webhook_url=alert_webhook)
        self._killswitch = KillSwitch(redis_url=redis_url)

        logger.info(f"AgentAudit initialized for agent_id={agent_id!r}")

    # ------------------------------------------------------------------
    # Session context manager
    # ------------------------------------------------------------------

    @contextmanager
    def session(self) -> Generator["AuditSession", None, None]:
        """Open a monitored session. All actions inside are logged."""
        session_id = str(uuid.uuid4())
        session = AuditSession(session_id=session_id, runtime=self)
        logger.info(f"Session started: {session_id}")
        try:
            yield session
        finally:
            logger.info(f"Session ended: {session_id}")

    # ------------------------------------------------------------------
    # Core action logging (called by wrappers and AuditSession)
    # ------------------------------------------------------------------

    def log_action(
        self,
        session_id: str,
        action_type: str,
        resource: str,
        duration_ms: float = 0.0,
        metadata: dict | None = None,
    ) -> ActionRecord:
        """Log a single agent action, score it, and alert if anomalous."""

        # Block if the kill switch is active
        if self._killswitch.is_halted(self.agent_id):
            raise AgentHaltedError(
                f"Agent {self.agent_id!r} is halted by the kill switch."
            )

        record = ActionRecord(
            session_id=session_id,
            agent_id=self.agent_id,
            action_type=action_type,
            resource=resource,
            duration_ms=duration_ms,
            metadata=metadata or {},
        )

        # Score against baseline
        record.anomaly_score = self._baseline.score(record)
        self._baseline.update(record)

        # Emit OTel span
        self._emit_span(record)

        # Alert if above threshold
        if record.anomaly_score >= self.anomaly_threshold:
            logger.warning(
                f"Anomaly detected: score={record.anomaly_score:.2f} "
                f"action={action_type} resource={resource!r}"
            )
            self._alerter.send(record)

        return record

    # ------------------------------------------------------------------
    # OTel span emission
    # ------------------------------------------------------------------

    def _emit_span(self, record: ActionRecord) -> None:
        with self._tracer.start_as_current_span(
            name=f"agent.{record.action_type}",
            attributes={
                "agent.id": record.agent_id,
                "session.id": record.session_id,
                "action.type": record.action_type,
                "action.resource": record.resource,
                "action.duration_ms": record.duration_ms,
                "anomaly.score": record.anomaly_score,
                **{f"meta.{k}": str(v) for k, v in record.metadata.items()},
            },
        ):
            pass  # Span closes immediately; duration is recorded in metadata


# ------------------------------------------------------------------
# AuditSession — convenience wrapper passed to user code
# ------------------------------------------------------------------

class AuditSession:
    """
    Thin helper returned by AuditRuntime.session().
    Use this to manually log actions or to wrap callables.
    """

    def __init__(self, session_id: str, runtime: AuditRuntime):
        self.session_id = session_id
        self._runtime = runtime

    def log(
        self,
        action_type: str,
        resource: str,
        duration_ms: float = 0.0,
        **metadata,
    ) -> ActionRecord:
        return self._runtime.log_action(
            session_id=self.session_id,
            action_type=action_type,
            resource=resource,
            duration_ms=duration_ms,
            metadata=metadata,
        )

    def monitored(self, action_type: str, resource: str) -> Callable:
        """Decorator / wrapper factory for monitored callables."""
        def decorator(fn: Callable) -> Callable:
            def wrapper(*args, **kwargs):
                start = time.perf_counter()
                result = fn(*args, **kwargs)
                elapsed = (time.perf_counter() - start) * 1000
                self.log(action_type=action_type, resource=resource, duration_ms=elapsed)
                return result
            return wrapper
        return decorator


# ------------------------------------------------------------------
# Custom exceptions
# ------------------------------------------------------------------

class AgentHaltedError(RuntimeError):
    """Raised when an action is blocked by the kill switch."""
