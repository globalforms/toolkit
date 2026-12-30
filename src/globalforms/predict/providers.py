"""Resolve a deployment before sending any document or credential."""
from dataclasses import dataclass
from pathlib import Path
import os
import tomllib

from genai_prices import calc_price
from genai_prices.types import Usage
from pydantic import AnyHttpUrl, BaseModel, ConfigDict, PositiveInt

from .options import Coordinates, InputMode, OutputMode, Profile, Protocol

# Bind hosted credentials to their own endpoints. Custom servers opt in to a key.
HOSTED = {
    "google": ("https://generativelanguage.googleapis.com", "GOOGLE_API_KEY", Protocol.GOOGLE),
    "anthropic": ("https://api.anthropic.com", "ANTHROPIC_API_KEY", Protocol.ANTHROPIC),
    "openai": ("https://api.openai.com/v1", "OPENAI_API_KEY", Protocol.RESPONSES),
    "vercel": ("https://ai-gateway.vercel.sh/v1", "AI_GATEWAY_API_KEY", Protocol.CHAT),
}
PORTS = {"omlx": 8000, "ollama": 11434, "vllm": 8000, "sglang": 30000}
PROFILES = {
    Profile.QWEN4_VL: dict(input=InputMode.IMAGE, coordinates=Coordinates.NORMALIZED, output=OutputMode.PROMPT),
}


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base_url: AnyHttpUrl
    api_key_env: str | None = None
    read_timeout_seconds: PositiveInt = 600
    protocol: Protocol = Protocol.CHAT
    input: InputMode = InputMode.IMAGE
    coordinates: Coordinates = Coordinates.NORMALIZED
    output: OutputMode = OutputMode.PROMPT

    def model_post_init(self, context):
        if self.input == InputMode.PDF and self.coordinates in (Coordinates.PIXELS, Coordinates.NORMALIZED):
            raise ValueError("PDF input requires points, box_2d or bbox_2d")
        if self.base_url and (self.base_url.username or self.base_url.password
                              or self.base_url.query or self.base_url.fragment):
            raise ValueError("Specify a base URL without credentials, query or fragment")


@dataclass(frozen=True)
class Deployment:
    provider: str
    model: str
    settings: Settings

    def api_key(self):
        env = self.settings.api_key_env
        if not env:
            return None
        key = os.getenv(env)
        if not key:
            raise ValueError(f"Set {env} for {self.provider}")
        return key

    def price(self, usage):
        # Never charge local deployments at a similarly named hosted model's rate.
        if self.provider not in HOSTED or self.provider == "vercel":
            return None
        try:
            return calc_price(usage, self.model, provider_id=self.provider)
        except LookupError:
            return None

    @property
    def pricing(self):
        price = self.price(Usage(input_tokens=1, output_tokens=1))
        if price is None:
            return {}
        return {"input": str(price.input_price), "output": str(price.output_price)}


def load_config(path):
    if path is None:
        path = Path.home() / ".config/globalforms/config.toml"
        if not path.exists():
            return {}

    with Path(path).open("rb") as stream:
        return tomllib.load(stream)


def resolve(model, config=None):
    data = load_config(config)
    alias = data.get("models", {}).get(model, {}).copy()
    if alias:
        provider, name = alias.pop("provider"), alias.pop("model")
    elif ":" in model:
        provider, name = model.split(":", 1)
    elif "/" in model:
        provider, name = "vercel", model
    else:
        raise ValueError("Use provider:model or a configured alias")
    if provider == "gateway":
        provider = "vercel"
    if not name or (provider == "vercel" and "/" not in name):
        raise ValueError("Use vercel:creator/model or provider:model")
    profile = Profile(alias.pop("profile")) if "profile" in alias else None
    providers = data.get("providers", {})
    defaults = providers.get("gateway", {}) if provider == "vercel" else {}
    options = {**defaults, **providers.get(provider, {}), **PROFILES.get(profile, {}), **alias}
    _apply_defaults(provider, name, options)
    return Deployment(provider, name, Settings(**options))


def _apply_defaults(provider, name, options):
    """Apply model defaults after merging explicit provider, profile and alias options."""
    if name.lower().startswith(("google/gemini-", "gemini-")):
        options.setdefault("coordinates", Coordinates.BOX_2D)
    if provider in HOSTED:
        if {"base_url", "api_key_env", "protocol"} & options.keys():
            raise ValueError("Use a separate provider name for custom endpoints")
        url, env, protocol = HOSTED[provider]
        options.update(base_url=url, api_key_env=env, protocol=protocol)
        claude = provider == "anthropic" or (provider == "vercel" and name.startswith("anthropic/claude"))
        options.setdefault("input", InputMode.IMAGE if claude else InputMode.PDF)
        # FormSpec uses dynamic keys, incompatible with strict closed-object schemas.
        if provider == "google":
            options.setdefault("output", OutputMode.SCHEMA)
        if claude and options["input"] == InputMode.IMAGE:
            options.setdefault("coordinates", Coordinates.PIXELS)
    else:
        if provider in PORTS:
            options.setdefault("base_url", f"http://127.0.0.1:{PORTS[provider]}/v1")
        if not options.get("base_url"):
            raise ValueError(f"Configure providers.{provider}.base_url")
        if options.get("protocol", Protocol.CHAT) not in (Protocol.CHAT, Protocol.RESPONSES):
            raise ValueError("Custom endpoints support chat or responses")
    if options.get("input") == InputMode.PDF:
        options.setdefault("coordinates", Coordinates.POINTS)
