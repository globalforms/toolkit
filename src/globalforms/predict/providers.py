"""Resolve a deployment before sending any document or credential."""
from dataclasses import dataclass
from pathlib import Path
import os
import sys
from typing import Literal

import httpx
from pydantic import AnyHttpUrl, BaseModel, ConfigDict, PositiveInt

GATEWAY = "https://ai-gateway.vercel.sh/v1"
PORTS = {"omlx": 8000, "ollama": 11434, "vllm": 8000, "sglang": 30000}


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base_url: AnyHttpUrl
    api_key_env: str | None = None
    read_timeout_seconds: PositiveInt = 600
    protocol: Literal["chat", "responses"] = "chat"
    input: Literal["pdf", "image"] = "image"
    coordinates: Literal["normalized", "pixels", "points", "box_2d", "bbox_2d"] = "normalized"
    output: Literal["schema", "prompt"] = "prompt"

    def model_post_init(self, context):
        if self.input == "pdf" and self.coordinates in ("pixels", "normalized"):
            raise ValueError("PDF input requires points, box_2d or bbox_2d")
        if self.base_url and (self.base_url.username or self.base_url.password
                              or self.base_url.query or self.base_url.fragment):
            raise ValueError("Specify a base URL without credentials, query or fragment")


@dataclass(frozen=True)
class Deployment:
    provider: str
    model: str
    settings: Settings
    pricing: dict

    def headers(self):
        env = self.settings.api_key_env
        if not env:
            return {}
        key = os.getenv(env)
        if not key:
            raise ValueError(f"Set {env} for {self.provider}")
        return {"Authorization": f"Bearer {key}"}


def load_config(path):
    if path is None:
        path = Path.home() / ".config/globalforms/config.toml"
        if not path.exists():
            return {}
    if sys.version_info >= (3, 11):
        import tomllib
    else:
        import tomli as tomllib
    with Path(path).open("rb") as stream:
        return tomllib.load(stream)


def resolve(model, config=None):
    data = load_config(config)
    alias = data.get("models", {}).get(model, {}).copy()
    if alias:
        provider, name = alias.pop("provider"), alias.pop("model")
    elif ":" in model:
        provider, name = model.split(":", 1)
    else:
        provider, name = "gateway", model
    if not name or (provider == "gateway" and "/" not in name):
        raise ValueError("Use creator/model for Gateway or provider:model for a deployment")
    profile = alias.pop("profile", None)
    profiles = {"qwen4-vl": {"input": "image", "coordinates": "normalized", "output": "prompt"}}
    if profile and profile not in profiles:
        raise ValueError(f"Unknown profile {profile}")
    options = {**data.get("providers", {}).get(provider, {}), **profiles.get(profile, {}), **alias}
    if name.lower().startswith(("google/gemini-", "gemini-")):
        options.setdefault("coordinates", "box_2d")
    if provider == "gateway":
        if {"base_url", "api_key_env", "protocol"} & options.keys():
            raise ValueError("Use a separate provider name for custom endpoints")
        response = httpx.get(GATEWAY + "/models", timeout=15)
        response.raise_for_status()
        item = next((m for m in response.json()["data"] if m["id"] == name), None)
        if item is None:
            raise ValueError(f"Unknown Gateway model {name}")
        modalities = item.get("modalities", {})
        inputs = modalities.get("input", [])
        kind = options.pop("input", "pdf" if "pdf" in inputs else "image")
        if kind not in inputs or "text" not in modalities.get("output", []):
            raise ValueError(f"{name} must support {kind} input and text output")
        options.setdefault("output", "schema" if "structured-output" in item.get("tags", []) else "prompt")
        if kind == "pdf":
            options.setdefault("coordinates", "points")
        settings = Settings(base_url=GATEWAY, api_key_env="AI_GATEWAY_API_KEY",
                            protocol="responses", input=kind, **options)
        return Deployment(provider, name, settings, item.get("pricing") or {})
    if provider in PORTS:
        options.setdefault("base_url", f"http://127.0.0.1:{PORTS[provider]}/v1")
    if not options.get("base_url"):
        raise ValueError(f"Configure providers.{provider}.base_url")
    if options.get("input") == "pdf":
        options.setdefault("coordinates", "points")
    settings = Settings(**options)
    if settings.input == "pdf" and settings.protocol != "responses":
        raise ValueError("PDF input requires protocol = 'responses'")
    return Deployment(provider, name, settings, {})
