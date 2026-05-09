# AgentAudit 🛡️

> Real-time behavioral monitoring and anomaly detection for AI agents.

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://python.org)
[![OpenTelemetry](https://img.shields.io/badge/otel-enabled-blueviolet)](https://opentelemetry.io)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## Overview

AI agents are powerful — but they're also new attack surfaces. As autonomous systems start making decisions, calling APIs, browsing the web, and talking to each other, the security landscape gets dramatically more complex.

**AgentAudit** is a lightweight observability and security framework for AI agents. Drop it into any LangChain, AutoGen, or CrewAI project and immediately get:

- ✅ Full action logging (API calls, file access, web browsing, tool use)
- ✅ Behavioral baseline learning per agent
- ✅ Real-time anomaly detection with configurable thresholds
- ✅ Grafana dashboards out of the box
- ✅ Kill switch — halt a rogue agent mid-execution

---

## The Problem

When an AI agent goes rogue — whether from prompt injection, adversarial input, or a plain bug — you have **no visibility** into what it did, when, or why.

| Without AgentAudit | With AgentAudit |
|--------------------|-----------------|
| Agent silently exfiltrates data | Alert fires within seconds |
| No record of tool calls made | Full immutable audit log |
| Can't tell normal vs abnormal behavior | Behavioral baseline flags deviations |
| Agent runs until crash or human notice | Kill switch halts agent instantly |

---

## Architecture

```
Agent actions (API calls, file ops, web requests)
        │
        ▼
AgentAudit SDK wrapper  ←── attaches trace ID, agent identity, timestamp
        │
        ▼
OpenTelemetry Collector ←── structured spans + logs
        │
   ┌────┴────┐
   ▼         ▼
Elasticsearch   Baseline Engine
(raw storage)   (sliding window stats)
        │
        ▼
  Anomaly Scorer
        │
   ┌────┴────┐
   ▼         ▼
Grafana    Alert Router → Slack / PagerDuty / webhook
Dashboard
        │
        ▼
  Kill Switch (Redis-backed agent throttle)
```

---

## Quick Start

```bash
pip install agentaudit
```

```python
from agentaudit import AuditRuntime

# Wrap your agent runtime
runtime = AuditRuntime(
    agent_id="researcher-agent-01",
    otel_endpoint="http://localhost:4317",
    alert_webhook="https://hooks.slack.com/your-webhook",
)

# Use as a context manager — all actions inside are monitored
with runtime.session() as session:
    result = your_agent.run("Summarize this document")
```

That's it. Every tool call, HTTP request, and file operation your agent makes is now logged, baselined, and watched.

---

## Features

### 1. SDK Wrapper (Zero-friction instrumentation)

Patches LangChain, AutoGen, and CrewAI tool executors at import time. No changes needed to your existing agent code.

```python
# Supports explicit wrapping too
from agentaudit.wrappers import wrap_langchain_agent
agent = wrap_langchain_agent(your_langchain_agent, agent_id="my-agent")
```

### 2. Behavioral Baseline Engine

Learns what "normal" looks like for each agent over a configurable window:

- Actions per minute
- API domains accessed
- File paths read/written
- Token usage patterns

Deviations are scored 0–1. Scores above the threshold trigger alerts.

```python
runtime = AuditRuntime(
    agent_id="my-agent",
    baseline_window=500,      # actions to learn from
    anomaly_threshold=0.75,   # 0=strict, 1=lenient
)
```

### 3. Grafana Dashboard

Pre-built dashboard JSON ships with the package. Import it in one click:

- Agent action heatmap (by type, by time)
- Per-agent anomaly score timeline
- Red flag panel — active alerts
- Kill switch status per agent

### 4. Kill Switch

Redis-backed flag that the anomaly engine (or a human operator) can flip to block further agent execution:

```python
from agentaudit import KillSwitch

ks = KillSwitch(redis_url="redis://localhost:6379")
ks.halt("researcher-agent-01")   # immediately blocks that agent
ks.resume("researcher-agent-01") # re-enables it
```

---

## Threat Model

AgentAudit is designed to detect and respond to:

| Threat | Detection method |
|--------|-----------------|
| Prompt injection | Sudden change in action type distribution |
| Data exfiltration | Unexpected external API calls or large file reads |
| Identity spoofing | Agent ID mismatch in trace headers |
| Privilege escalation | File paths outside baseline scope |
| Runaway loops | Action rate spike above rolling average |
| Adversarial tool use | Tool call sequences that deviate from baseline |

---

## Stack

| Layer | Technology |
|-------|-----------|
| SDK | Python 3.10+, monkey-patching |
| Telemetry | OpenTelemetry (OTLP) |
| Storage | Elasticsearch 8.x |
| Baseline engine | Python (numpy, scipy) |
| Dashboards | Grafana 10.x |
| Alerts | Webhook / Slack / PagerDuty |
| Kill switch | Redis 7.x |

---

## Roadmap

- [ ] Node.js SDK
- [ ] Multi-agent session correlation (track agent-to-agent calls)
- [ ] LLM-powered anomaly explanation ("This agent behaved unusually because...")
- [ ] SIEM integration (Splunk, Datadog)
- [ ] Agent identity PKI (signed tokens for inter-agent trust)

---

## Built for Microsoft Build AI — Security in the Agentic Future

AgentAudit addresses the hackathon theme directly: as AI agents become autonomous decision-makers, we need infrastructure-grade security tooling built for them from the ground up — not bolted onto legacy SIEM systems.

---

## License

MIT © 2026
