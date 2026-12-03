"""OpenTelemetry spans and Prometheus metrics. Labels never carry tokens, subjects or ticket text."""

import os

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from prometheus_client import Counter, Histogram

tracer = trace.get_tracer("p22-secure-ticket-mcp", "1.0.0")
gate_decisions = Counter(
    "p22_gate_decisions", "Gate decisions by stage, outcome and taxonomy code", ["stage", "decision", "code"]
)
tool_calls = Counter("p22_tool_calls", "Tool calls by tool and outcome", ["tool", "outcome"])
downstream_retries = Counter("p22_downstream_retries", "Bounded retries of downstream reads", ["operation"])
tool_latency = Histogram(
    "p22_tool_duration_seconds",
    "Tool execution latency including retries",
    ["tool"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2, 5),
)


def configure_tracing() -> TracerProvider:
    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT")
    provider = TracerProvider(resource=Resource.create({"service.name": "p22-secure-ticket-mcp"}))
    trace.set_tracer_provider(provider)
    if not endpoint:
        return provider
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint.rstrip('/')}/v1/traces")))
    return provider
