"""One Pydantic AI direct request, with no tool loop, fallback or SDK retries."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
from time import perf_counter

import httpx2
from pydantic_ai.direct import model_request
from pydantic_ai.exceptions import AgentRunError, ModelHTTPError, UserError
from pydantic_ai.messages import BinaryContent, ModelRequest, SystemPromptPart, UserPromptPart
from pydantic_ai.models import ModelRequestParameters
from pydantic_ai.output import OutputObjectDefinition

from .documents import Attachment, Request
from .options import Protocol
from .providers import Deployment


def build_model(deployment: Deployment, client: httpx2.AsyncClient):
    name = deployment.model
    url = str(deployment.settings.base_url).rstrip("/")
    key = deployment.api_key()
    if deployment.provider == "google":
        from google.genai.types import HttpRetryOptions
        from pydantic_ai.models.google import GoogleModel
        from pydantic_ai.providers.google import GoogleProvider

        provider = GoogleProvider(api_key=key, base_url=url, http_client=client,
                                  retry_options=HttpRetryOptions(attempts=1))
        # Gemini accepts our JSON Schema as-is. Preserve refs and dynamic field IDs.
        return GoogleModel(name, provider=provider, profile={"json_schema_transformer": None})

    if deployment.provider == "anthropic":
        from anthropic import AsyncAnthropic
        from pydantic_ai.models.anthropic import AnthropicModel
        from pydantic_ai.providers.anthropic import AnthropicProvider

        sdk = AsyncAnthropic(api_key=key, base_url=url, max_retries=0, http_client=client)
        return AnthropicModel(name, provider=AnthropicProvider(anthropic_client=sdk))

    from openai import AsyncOpenAI
    from pydantic_ai.models.openai import OpenAIChatModel, OpenAIResponsesModel
    from pydantic_ai.providers.openai import OpenAIProvider
    from pydantic_ai.providers.vercel import VercelProvider

    # A missing SDK key would pick up OPENAI_API_KEY even for local endpoints.
    sdk = AsyncOpenAI(api_key=key or "local", base_url=url, max_retries=0, http_client=client)
    provider_cls = VercelProvider if deployment.provider == "vercel" else OpenAIProvider
    provider = provider_cls(openai_client=sdk)
    if deployment.settings.protocol == Protocol.RESPONSES:
        return OpenAIResponsesModel(name, provider=provider, settings={"openai_store": False})
    return OpenAIChatModel(name, provider=provider)


async def send(deployment, request, metrics):
    async def restrict_auth(req):
        if not deployment.settings.api_key_env:
            req.headers.pop("authorization", None)
        if deployment.provider != "openai":
            req.headers.pop("openai-organization", None)
            req.headers.pop("openai-project", None)

    timeout = httpx2.Timeout(600, read=deployment.settings.read_timeout_seconds)
    async with httpx2.AsyncClient(timeout=timeout, trust_env=False,
                                 event_hooks={"request": [restrict_auth]}) as client:
        model = build_model(deployment, client)
        content = [
            BinaryContent(data=part.data, media_type=part.media_type) if isinstance(part, Attachment) else part
            for part in request.content
        ]
        message = ModelRequest(parts=[SystemPromptPart(request.prompt), UserPromptPart(content)])
        params = None
        if request.schema is not None:
            output = OutputObjectDefinition(json_schema=request.schema)
            params = ModelRequestParameters(output_mode="native", output_object=output)
        start = perf_counter()
        try:
            return await model_request(model, [message], model_request_parameters=params, instrument=False)
        finally:
            metrics["request_seconds"] = perf_counter() - start


def dispatch(deployment: Deployment, request: Request, metrics: dict):
    try:
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            result = asyncio.run(send(deployment, request, metrics))
        else:
            # Synchronous callers in notebooks already have a running event loop.
            with ThreadPoolExecutor(max_workers=1) as pool:
                result = pool.submit(asyncio.run, send(deployment, request, metrics)).result()
    except ModelHTTPError as exc:
        raise ValueError(f"{deployment.provider} returned HTTP {exc.status_code}") from exc
    except (AgentRunError, UserError, httpx2.HTTPError) as exc:
        raise ValueError(f"{deployment.provider} request failed ({type(exc).__name__})") from exc
    usage = result.usage
    price = deployment.price(usage) if usage.input_tokens and usage.output_tokens else None
    metrics.update(response_id=result.provider_response_id, input_tokens=usage.input_tokens,
                   output_tokens=usage.output_tokens, finish_reason=result.finish_reason,
                   estimated_usd=str(price.total_price) if price else None)
    if result.finish_reason != "stop":
        raise ValueError(f"Incomplete generation ({result.finish_reason})")
    if not result.text:
        raise ValueError("No JSON output returned")
    return json.loads(result.text)
