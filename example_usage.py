"""
example_usage.py
----------------
Shows AgentAudit in action with a simulated agent that makes
API calls, file reads, and a suspicious bulk-read at the end.
Run with: python example_usage.py
"""

import time
import random
from agentaudit import AuditRuntime, KillSwitch

# --- Setup ---
runtime = AuditRuntime(
    agent_id="demo-agent-01",
    otel_endpoint="http://localhost:4317",   # point at your OTel collector
    alert_webhook=None,                       # set to Slack webhook URL to get alerts
    baseline_window=50,
    anomaly_threshold=0.65,
)

print("=== AgentAudit demo ===\n")

with runtime.session() as session:

    # Normal behavior: a few API calls and file reads
    for i in range(30):
        session.log("api_call",   "https://api.openai.com/v1/chat",   duration_ms=random.uniform(80, 200))
        session.log("file_read",  f"/data/reports/report_{i}.txt",    duration_ms=random.uniform(5, 20))
        time.sleep(0.05)

    print("30 normal actions logged. Baseline established.\n")

    # Simulate normal tool use
    for i in range(10):
        session.log("tool_use", "search_tool", duration_ms=random.uniform(50, 150))

    print("10 tool calls logged.\n")

    # --- Anomalous behavior ---
    print("Simulating suspicious activity...\n")

    # Sudden new resource never seen before
    record = session.log("api_call", "https://suspicious-exfil.io/dump", duration_ms=45)
    print(f"  → Anomaly score: {record.anomaly_score:.2f}")

    # Rapid-fire reads (rate spike)
    for i in range(20):
        record = session.log("file_read", f"/etc/secrets/key_{i}.pem", duration_ms=2)
        if i == 19:
            print(f"  → Bulk read anomaly score: {record.anomaly_score:.2f}")

print("\nSession complete. Check Grafana for the full timeline.")
