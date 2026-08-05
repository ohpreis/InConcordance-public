from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class LlmConnectionIn(BaseModel):
    provider: str = Field(default="self_hosted")
    name: str = Field(default="Research LLM")
    base_url: str = Field(default="http://localhost:11434")
    model: str = Field(default="llama3.1:8b")
    api_key: str | None = None
    context_window: int | None = Field(default=None, ge=2048, le=262144)


class TestConnectionIn(LlmConnectionIn):
    connection_id: str | None = None


class ProjectIn(BaseModel):
    title: str
    description: str = ""
    folder: str | None = None


class LibraryIn(BaseModel):
    title: str | None = None
    prompt: str
    source: str = Field(default="loc_chronicling_america")
    max_results: int = Field(default=25, ge=1, le=250)
    live_fetch: bool = True
    search_plan: dict[str, Any] | None = None

    @field_validator("prompt")
    @classmethod
    def prompt_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Research prompt is required.")
        return cleaned


class LibraryRerunIn(BaseModel):
    title: str | None = None
    prompt: str | None = None
    max_results: int | None = Field(default=None, ge=1, le=250)
    live_fetch: bool | None = None

    @field_validator("prompt")
    @classmethod
    def prompt_not_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Research prompt is required.")
        return cleaned


class AskIn(BaseModel):
    question: str


class ExploreLibraryPromptIn(BaseModel):
    question: str
    exploration: str


class ResetResearchIn(BaseModel):
    confirm: str


class QuoteUpdateIn(BaseModel):
    verification_status: Literal["suggested", "verified", "rejected", "edited"] | None = None
    quote: str | None = None
    speaker: str | None = None

    @field_validator("quote")
    @classmethod
    def quote_not_blank(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 10:
            raise ValueError("Quote must be at least 10 characters.")
        return cleaned


class QuotePinIn(BaseModel):
    quote_id: str
    note: str = ""
    tags: list[str] = Field(default_factory=list)


class QuotePinUpdateIn(BaseModel):
    note: str | None = None
    tags: list[str] | None = None


class LibraryExportIn(BaseModel):
    verified_only: bool = True
    pins_only: bool = False


class SavedAnswerCreateIn(BaseModel):
    question: str
    answer_text: str
    copy_text: str
    sources: list[dict] = Field(default_factory=list)
    mode: str = "llm"
    citation_notice: str | None = None
    note: str = ""
    tags: list[str] = Field(default_factory=list)

    @field_validator("question", "answer_text", "copy_text")
    @classmethod
    def required_text_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field is required.")
        return cleaned


class SavedAnswerUpdateIn(BaseModel):
    note: str | None = None
    tags: list[str] | None = None
