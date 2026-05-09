"""
agentaudit.alerting
-------------------
Routes anomaly alerts to Slack, PagerDuty, or any generic webhook.
"""

from __future__ import annotations

import json
import logging
import urllib.request
from dataclasses import asdict

logger = logging.getLogger("agentaudit.alerting")


class AlertRouter:
    def __init__(self, webhook_url: str | None = None):
        self._webhook_url = webhook_url

    def send(self, record) -> None:
        """Fire an alert for an anomalous ActionRecord."""
        payload = {
            "text": (
                f"🚨 *AgentAudit alert*\n"
                f"Agent: `{record.agent_id}`\n"
                f"Action: `{record.action_type}` → `{record.resource}`\n"
                f"Anomaly score: `{record.anomaly_score:.2f}`\n"
                f"Session: `{record.session_id}`"
            )
        }
        if self._webhook_url:
            self._post(self._webhook_url, payload)
        else:
            logger.warning(f"[ALERT] {payload['text']}")

    def _post(self, url: str, payload: dict) -> None:
        data = json.dumps(payload).encode()
        req = urllib.request.Request(
            url, data=data, headers={"Content-Type": "application/json"}, method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                logger.info(f"Alert sent: HTTP {resp.status}")
        except Exception as exc:
            logger.error(f"Alert delivery failed: {exc}")
