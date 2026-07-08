from __future__ import annotations

import logging
import json
import os
import sys
import time

import boto3
from botocore.config import Config
from botocore.exceptions import ReadTimeoutError, EndpointConnectionError

from app.schemas import PlanRequest, PlanResult


logger = logging.getLogger(__name__)


def _emit_agentcore_log(event: str, **fields: object) -> None:
    # Use stderr + flush to ensure the messages always appear in uvicorn logs
    # even if logging configuration filters module loggers.
    fields_str = " ".join(f"{k}={v!r}" for k, v in sorted(fields.items()))
    print(f"agentcore_runtime {event} {fields_str}", file=sys.stderr, flush=True)


def use_deployed_agentcore() -> bool:
    return os.getenv("USE_DEPLOYED_AGENTCORE", "false").lower() in {"1", "true", "yes"}


def deployed_agentcore_runtime_arn() -> str | None:
    value = os.getenv("AGENTCORE_RUNTIME_ARN", "").strip()
    return value or None


def invoke_deployed_agentcore(request: PlanRequest, runtime_session_id: str) -> PlanResult:
    runtime_arn = deployed_agentcore_runtime_arn()
    if not runtime_arn:
        raise RuntimeError("USE_DEPLOYED_AGENTCORE is enabled but AGENTCORE_RUNTIME_ARN is not configured.")

    aws_region = os.getenv("AWS_REGION", "us-east-1")
    connect_timeout_s = float(os.getenv("AGENTCORE_CONNECT_TIMEOUT_SECONDS", "10").strip() or "10")
    read_timeout_s = float(os.getenv("AGENTCORE_READ_TIMEOUT_SECONDS", "90").strip() or "90")

    # Keep requests bounded so the UI never appears "stuck".
    client = boto3.client(
        "bedrock-agentcore",
        region_name=aws_region,
        config=Config(connect_timeout=connect_timeout_s, read_timeout=read_timeout_s, retries={"max_attempts": 0}),
    )

    start = time.perf_counter()
    _emit_agentcore_log(
        "invoke_start",
        session=runtime_session_id,
        days=request.days,
        meal_types=getattr(request, "meal_types", ["dinner"]),
        budget_gbp=round(float(request.budget_gbp), 2),
        planner_only=bool(getattr(request, "planner_only", False)),
    )

    try:
        response = client.invoke_agent_runtime(
            agentRuntimeArn=runtime_arn,
            runtimeSessionId=runtime_session_id,
            contentType="application/json",
            accept="application/json",
            payload=request.model_dump_json().encode(),
        )
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        _emit_agentcore_log("invoke_success", session=runtime_session_id, elapsed_ms=elapsed_ms)

        payload = response["response"]
        raw_body = payload.read() if hasattr(payload, "read") else payload
        body = json.loads(raw_body.decode() if isinstance(raw_body, bytes) else str(raw_body))
        return PlanResult.model_validate(body)
    except ReadTimeoutError as exc:
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        _emit_agentcore_log(
            "invoke_timeout",
            session=runtime_session_id,
            read_timeout_s=read_timeout_s,
            elapsed_ms=elapsed_ms,
        )
        raise RuntimeError(
            f"AgentCore invocation timed out after {read_timeout_s:.0f}s (elapsed_ms={elapsed_ms})."
        ) from exc
    except EndpointConnectionError as exc:
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        _emit_agentcore_log(
            "invoke_endpoint_connection_failed",
            session=runtime_session_id,
            elapsed_ms=elapsed_ms,
        )
        raise RuntimeError(f"AgentCore endpoint connection failed (elapsed_ms={elapsed_ms}).") from exc
    except Exception as exc:
        elapsed_ms = int((time.perf_counter() - start) * 1000)
        _emit_agentcore_log(
            "invoke_failed",
            session=runtime_session_id,
            elapsed_ms=elapsed_ms,
            error_type=type(exc).__name__,
            error_message=str(exc),
        )
        raise RuntimeError(f"AgentCore invocation failed (elapsed_ms={elapsed_ms}): {exc}") from exc

