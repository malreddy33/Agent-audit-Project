"""
agentaudit.wrappers
-------------------
Framework-specific instrumentation wrappers.
Currently supports: LangChain, plain callable tools.
"""

from __future__ import annotations

import time
import functools
from typing import Any

from agentaudit.runtime import AuditRuntime


def wrap_langchain_agent(agent, agent_id: str, runtime: AuditRuntime | None = None, **runtime_kwargs):
    """
    Wrap a LangChain AgentExecutor so every tool call is audited.

    Usage
    -----
    from agentaudit.wrappers import wrap_langchain_agent

    agent = wrap_langchain_agent(your_agent_executor, agent_id="researcher-01")
    result = agent.invoke({"input": "..."})
    """
    if runtime is None:
        runtime = AuditRuntime(agent_id=agent_id, **runtime_kwargs)

    original_call_tool = agent._call_tool if hasattr(agent, "_call_tool") else None

    class _AuditedAgent:
        def __init__(self, inner, _runtime):
            self._inner = inner
            self._runtime = _runtime
            self._session_id = None

        def invoke(self, inputs: dict, **kwargs) -> Any:
            import uuid
            self._session_id = str(uuid.uuid4())
            return self._inner.invoke(inputs, **kwargs)

        def _call_tool(self, tool_name: str, tool_input: Any) -> Any:
            start = time.perf_counter()
            result = self._inner._call_tool(tool_name, tool_input)
            elapsed = (time.perf_counter() - start) * 1000
            self._runtime.log_action(
                session_id=self._session_id or "unknown",
                action_type="tool_use",
                resource=tool_name,
                duration_ms=elapsed,
                metadata={"input_preview": str(tool_input)[:200]},
            )
            return result

        def __getattr__(self, name):
            return getattr(self._inner, name)

    return _AuditedAgent(agent, runtime)


def audited_tool(action_type: str, resource: str, runtime: AuditRuntime, session_id: str):
    """
    Decorator for any plain Python callable you want to audit.

    Usage
    -----
    @audited_tool("api_call", "https://api.example.com/data", runtime, session_id)
    def fetch_data(query):
        return requests.get("https://api.example.com/data", params={"q": query}).json()
    """
    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            start = time.perf_counter()
            result = fn(*args, **kwargs)
            elapsed = (time.perf_counter() - start) * 1000
            runtime.log_action(
                session_id=session_id,
                action_type=action_type,
                resource=resource,
                duration_ms=elapsed,
            )
            return result
        return wrapper
    return decorator
