"""Optional, metadata-only PostHog sink. Failure never changes application decisions."""

from urllib.parse import urlparse
from uuid import uuid4


class Telemetry:
    def __init__(self, settings, client=None):
        self.settings, self.client = settings, client
        self.failures = 0
        self.verified_assignments = set()
        self.status = "disabled"
        if client is not None:
            self.status = "injected_test_client"
        elif settings.posthog_enabled and settings.posthog_project_api_key:
            parsed = urlparse(settings.posthog_host)
            if parsed.scheme != "https" or parsed.username or parsed.password:
                self.status = "invalid_server_host"
                return
            try:
                from posthog import Posthog

                self.client = Posthog(
                    settings.posthog_project_api_key.get_secret_value(),
                    host=settings.posthog_host,
                    privacy_mode=True,
                    disable_geoip=True,
                    enable_exception_autocapture=False,
                    enable_full_ai_capture=False,
                    max_queue_size=100,
                    max_retries=0,
                    timeout=1,
                    feature_flags_request_timeout_seconds=1,
                    feature_flags_request_max_retries=0,
                    enable_local_evaluation=False,
                    on_error=lambda *_: self._failed(),
                )
                self.status = "configured_delivery_unverified"
            except Exception:
                self._failed()
                self.status = "unavailable"
        elif settings.posthog_enabled:
            self.status = "project_key_missing"

    def _failed(self):
        self.failures += 1

    def event(self, conversation_id, event, **metadata):
        if self.client is None:
            return
        # Only explicit IDs, enums, booleans and numeric metrics. No text, tool args,
        # prompts, outputs, notes, headers, tokens, keys or exception bodies are accepted.
        allowed = {
            "run_id",
            "model",
            "provider",
            "source",
            "tool",
            "status",
            "duration_ms",
            "input_tokens",
            "output_tokens",
            "total_tokens",
            "thinking_tokens",
            "cached_input_tokens",
            "provider_reported_cost_usd",
            "estimated_cost_usd",
            "passed",
            "category",
            "case_id",
            "variant",
            "llm_calls",
            "reason_code",
            "operation_id",
            "lookup_attempts",
            "payment_attempts",
            "artificial_backoff_ms",
            "retrieval_mode",
            "citation_ids",
            "scores",
            "resolved",
            "cost_per_resolved_ticket_usd",
            "estimated_cost_per_resolved_ticket_usd",
        }
        props = {k: v for k, v in metadata.items() if k in allowed and v is not None}
        props.update({"$ai_session_id": conversation_id, "$process_person_profile": False})
        if "run_id" in props:
            props["$ai_trace_id"] = props["run_id"]
            if event in {"$ai_generation", "$ai_span"}:
                props["$ai_span_id"] = uuid4().hex
                props["$ai_parent_id"] = props["run_id"]
        for key in ("model", "provider", "input_tokens", "output_tokens", "total_tokens"):
            if key in props:
                props["$ai_" + key] = props[key]
        if "duration_ms" in props:
            props["$ai_latency"] = props["duration_ms"] / 1000
        if "provider_reported_cost_usd" in props:
            props["$ai_total_cost_usd"] = props["provider_reported_cost_usd"]
            props["$ai_cost_passthrough"] = True
        if (
            self.settings.posthog_experiment_key
            and "variant" in props
            and conversation_id in self.verified_assignments
        ):
            props["$feature/" + self.settings.posthog_experiment_key] = props["variant"]
        try:
            self.client.capture(event, distinct_id=conversation_id, properties=props)
        except Exception:
            self._failed()

    def model_variant(self, conversation_id):
        flag = self.settings.posthog_experiment_key
        if self.client is not None and flag:
            try:
                value = self.client.get_feature_flag(flag, conversation_id)
                if value in {"low_cost", "high_capability"}:
                    self.verified_assignments.add(conversation_id)
                    return value
            except Exception:
                self._failed()
        return "low_cost"

    def assign_evaluation(self, conversation_id, variant):
        """Confirm controlled eval exposure via a real server flag response, never a fake event."""
        if self.client is None or not self.settings.posthog_experiment_key:
            return False
        try:
            actual = self.client.get_feature_flag(
                self.settings.posthog_experiment_key,
                conversation_id,
                person_properties={"opsledger_eval_variant": variant},
            )
            if actual == variant:
                self.verified_assignments.add(conversation_id)
                return True
        except Exception:
            self._failed()
        return False

    def close(self):
        if self.client is not None:
            try:
                self.client.shutdown()
            except Exception:
                self._failed()
