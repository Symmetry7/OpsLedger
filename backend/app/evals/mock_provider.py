"""Explicit scripted ADK test provider. Never selected by the application or as fallback."""

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import PrivateAttr


class ScriptedModel(BaseLlm):
    _steps: list = PrivateAttr()
    _inputs: list = PrivateAttr()

    def __init__(self, steps, inputs=None):
        super().__init__(model="offline-scripted-test-provider")
        self._steps, self._inputs = list(steps), inputs if inputs is not None else []

    async def generate_content_async(self, llm_request, stream=False):
        self._inputs.append(
            [c.model_dump(mode="json", exclude_none=True) for c in llm_request.contents]
        )
        step = self._steps.pop(0) if self._steps else None
        if step:
            name, arguments = step
            part = types.Part(
                function_call=types.FunctionCall(
                    id=f"mock-call-{len(self._inputs)}",
                    name=name,
                    args=arguments,
                )
            )
        else:
            part = types.Part(
                text="DONE. Unsupported model claim: refund 999999 [POL-FAKE@1.0#BAD-01]."
            )
        # No fabricated provider token/cost data. This is a deterministic integration test.
        yield LlmResponse(content=types.Content(role="model", parts=[part]))
