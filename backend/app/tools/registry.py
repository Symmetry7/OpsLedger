"""Three fixed tools with validated boundaries and backend-supplied execution authority."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from types import MappingProxyType

from sqlalchemy.orm import Session

from app.execution.schemas import ExecuteRefundInput, ExecutionResult
from app.policies.service import PolicyKnowledgeBase
from app.tools.eligibility import evaluate_eligibility
from app.tools.order_lookup import lookup_order
from app.tools.refund_executor import execute_refund
from app.tools.schemas import (
    EligibilityInput,
    EligibilityResult,
    LookupOrderInput,
    LookupOrderResult,
    ToolModel,
)


def utc_today() -> date:
    return datetime.now(UTC).date()


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_model: type[ToolModel]
    output_model: type[ToolModel]
    read_only: bool = True
    untrusted_fields: tuple[str, ...] = ()
    requires_approval: bool = False


CATALOG = MappingProxyType(
    {
        "lookup_order": ToolSpec(
            "lookup_order",
            "Read verified order facts; customer notes remain untrusted.",
            LookupOrderInput,
            LookupOrderResult,
            untrusted_fields=("customer_notes.text",),
        ),
        "check_refund_eligibility": ToolSpec(
            "check_refund_eligibility",
            "Calculate a conditional refund proposal without changing data.",
            EligibilityInput,
            EligibilityResult,
        ),
        "execute_refund": ToolSpec(
            "execute_refund",
            "Execute or resume an exact human-approved refund operation.",
            ExecuteRefundInput,
            ExecutionResult,
            read_only=False,
            requires_approval=True,
        ),
    }
)


class ToolRegistry:
    def __init__(
        self,
        session: Session,
        kb: PolicyKnowledgeBase,
        *,
        clock: Callable[[], date] = utc_today,
        execution_service=None,
        operator_session_id: str | None = None,
    ):
        self.session = session
        self.kb = kb
        self.clock = clock
        self.execution_service = execution_service
        self.operator_session_id = operator_session_id

    @staticmethod
    def definitions() -> tuple[dict, ...]:
        return tuple(
            {
                "name": spec.name,
                "description": spec.description,
                "input_schema": spec.input_model.model_json_schema(),
                "output_schema": spec.output_model.model_json_schema(),
                "read_only": spec.read_only,
                "untrusted_fields": spec.untrusted_fields,
                "requires_approval": spec.requires_approval,
            }
            for _, spec in sorted(CATALOG.items())
        )

    def execute(
        self, name: str, arguments: dict
    ) -> LookupOrderResult | EligibilityResult | ExecutionResult:
        spec = CATALOG.get(name)
        if spec is None:
            raise ValueError("Unknown tool")
        validated = spec.input_model.model_validate(arguments)
        if isinstance(validated, ExecuteRefundInput):
            output = execute_refund(self.execution_service, self.operator_session_id, validated)
        elif isinstance(validated, EligibilityInput):
            lookup = lookup_order(self.session, LookupOrderInput(order_id=validated.order_id))
            output = evaluate_eligibility(validated, lookup.facts, self.kb, today=self.clock())
        else:
            output = lookup_order(self.session, validated)
        # Revalidate a plain object, rather than trusting an already constructed model instance.
        return spec.output_model.model_validate(output.model_dump())
