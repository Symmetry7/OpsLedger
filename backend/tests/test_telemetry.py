import json

import pytest

from app.config import Settings
from app.observability.posthog import Telemetry


class Client:
    def __init__(self, variant="low_cost", fail=False):
        self.events, self.variant, self.fail = [], variant, fail

    def capture(self, event, **kwargs):
        if self.fail:
            raise RuntimeError("test-secret-must-not-be-logged")
        self.events.append({"event": event, **kwargs})

    def get_feature_flag(self, *_args, **_kwargs):
        if self.fail:
            raise RuntimeError("test-secret-must-not-be-logged")
        return self.variant

    def shutdown(self):
        if self.fail:
            raise RuntimeError("test-secret-must-not-be-logged")


def test_disabled_posthog_has_no_client_or_network_requirement():
    telemetry = Telemetry(Settings(_env_file=None))
    telemetry.event("conversation", "$ai_generation", model="gemini-test")
    assert telemetry.client is None and telemetry.status == "disabled"
    assert telemetry.model_variant("conversation") == "low_cost"
    telemetry.close()


def test_posthog_receives_only_correlated_allowlisted_metadata():
    client = Client()
    telemetry = Telemetry(Settings(_env_file=None), client)
    telemetry.event(
        "conversation",
        "$ai_generation",
        run_id="run",
        model="gemini-test",
        provider="Google Gemini",
        duration_ms=250,
        input_tokens=12,
        output_tokens=3,
        total_tokens=15,
        api_key="secret",
        prompt="private@example.com",
        reasoning="private",
    )
    event = client.events[0]
    assert event["distinct_id"] == "conversation"
    properties = event["properties"]
    assert properties["$ai_trace_id"] == "run"
    assert properties["$ai_latency"] == 0.25
    assert properties["$ai_input_tokens"] == 12
    assert "secret" not in json.dumps(event) and "private" not in json.dumps(event)


def test_posthog_outage_never_raises_or_exposes_raw_errors(capsys):
    telemetry = Telemetry(
        Settings(_env_file=None, posthog_experiment_key="model-test"), Client(fail=True)
    )
    telemetry.event("conversation", "$ai_generation", model="gemini-test")
    assert telemetry.model_variant("conversation") == "low_cost"
    assert not telemetry.assign_evaluation("conversation", "high_capability")
    telemetry.close()
    assert telemetry.failures == 4
    assert "test-secret" not in capsys.readouterr().out


@pytest.mark.parametrize("variant", ["low_cost", "high_capability"])
def test_experiment_uses_actual_server_variant(variant):
    telemetry = Telemetry(
        Settings(_env_file=None, posthog_experiment_key="model-test"), Client(variant)
    )
    assert telemetry.model_variant("conversation") == variant
    telemetry.event("conversation", "$ai_trace", variant=variant)
    assert telemetry.client.events[0]["properties"]["$feature/model-test"] == variant


def test_failed_assignment_never_fabricates_experiment_exposure():
    telemetry = Telemetry(
        Settings(_env_file=None, posthog_experiment_key="model-test"), Client("wrong")
    )
    assert not telemetry.assign_evaluation("conversation", "high_capability")
    telemetry.event("conversation", "opsledger_eval_case", variant="high_capability", passed=True)
    assert "$feature/model-test" not in telemetry.client.events[0]["properties"]


def test_paired_evaluation_assignment_must_match_actual_flag_response():
    telemetry = Telemetry(
        Settings(_env_file=None, posthog_experiment_key="model-test"), Client("high_capability")
    )
    assert telemetry.assign_evaluation("conversation", "high_capability")


@pytest.mark.parametrize(
    "host",
    ["http://example.com", "https://key:secret@example.com", "https://example.com/?key=secret"],
)
def test_telemetry_host_rejects_unencrypted_or_credential_bearing_urls(host):
    with pytest.raises(ValueError):
        Settings(_env_file=None, posthog_host=host)


@pytest.mark.parametrize("rate", ["-1", "NaN", "Infinity"])
def test_cost_estimates_reject_invalid_rates(rate):
    with pytest.raises(ValueError):
        Settings(_env_file=None, llm_token_prices={"gemini-test": (rate, "1")})
