"""Send one sanitized optional telemetry event, synchronously, with the official SDK.

A returned event UUID in sync/send mode acknowledges delivery acceptance, not indexing
in the PostHog UI. Missing credentials never cause an application or evaluation failure.
"""

import json
from uuid import uuid4

from app.config import Settings


def main():
    settings = Settings()
    if not settings.posthog_project_api_key:
        print(
            json.dumps(
                {
                    "delivery_verified": False,
                    "reason": "posthog_project_key_missing",
                    "event_sent": False,
                }
            )
        )
        return 1
    from posthog import Posthog

    errors = []
    client = Posthog(
        settings.posthog_project_api_key.get_secret_value(),
        host=settings.posthog_host,
        sync_mode=True,
        send=True,
        max_retries=0,
        timeout=5,
        privacy_mode=True,
        disable_geoip=True,
        enable_exception_autocapture=False,
        enable_full_ai_capture=False,
        on_error=lambda *_: errors.append("delivery_failed"),
    )
    identifier = "smoke-" + uuid4().hex
    try:
        event_id = client.capture(
            "opsledger_telemetry_smoke",
            distinct_id=identifier,
            properties={"$process_person_profile": False, "source": "explicit_delivery_check"},
        )
        print(
            json.dumps(
                {
                    "delivery_verified": bool(event_id) and not errors,
                    "accepted_event_id": event_id,
                    "ingestion_ui_verified": False,
                    "errors": len(errors),
                }
            )
        )
        return 0 if event_id and not errors else 1
    except Exception:
        print(json.dumps({"delivery_verified": False, "reason": "delivery_failed"}))
        return 1
    finally:
        client.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
