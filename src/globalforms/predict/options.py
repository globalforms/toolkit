"""Closed prediction options. Provider and model names are user-defined."""
from enum import StrEnum


class Protocol(StrEnum):
    CHAT = "chat"
    RESPONSES = "responses"
    GOOGLE = "google"
    ANTHROPIC = "anthropic"


class InputMode(StrEnum):
    PDF = "pdf"
    IMAGE = "image"


class Coordinates(StrEnum):
    NORMALIZED = "normalized"
    PIXELS = "pixels"
    POINTS = "points"
    BOX_2D = "box_2d"
    BBOX_2D = "bbox_2d"


class OutputMode(StrEnum):
    PROMPT = "prompt"
    SCHEMA = "schema"


class Strategy(StrEnum):
    ONE_SHOT = "one-shot"
    PER_PAGE = "per-page"
    MULTI_STEP = "multi-step"


class Profile(StrEnum):
    QWEN4_VL = "qwen4-vl"
