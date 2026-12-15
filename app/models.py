"""Validated shapes of the data the API accepts."""

from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.engine.extract import check_selector


class FieldRule(BaseModel):
    """One column of output: where to find it inside an item and how to read it."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=60)
    selector: str = Field(default="", max_length=500)
    type: Literal["text", "link", "image", "attribute"] = "text"
    attribute: str = Field(default="", max_length=60)

    @field_validator("selector")
    @classmethod
    def valid_selector(cls, value):
        check_selector(value)
        return value

    @model_validator(mode="after")
    def attribute_needs_name(self):
        if self.type == "attribute" and not self.attribute:
            raise ValueError(f"Field '{self.name}': enter the attribute name")
        return self


class PageSource(BaseModel):
    """What is needed to load a page."""

    model_config = ConfigDict(str_strip_whitespace=True)

    start_url: str = Field(max_length=2000)
    mode: Literal["http", "browser"] = "http"
    obey_robots: bool = True
    use_proxy: bool = False
    scroll_times: int = Field(default=0, ge=0, le=50)

    @field_validator("start_url")
    @classmethod
    def web_address(cls, value):
        parts = urlsplit(value)
        if parts.scheme not in ("http", "https") or not parts.hostname:
            raise ValueError("Enter a full address starting with http:// or https://")
        return value


class ScraperConfig(PageSource):
    """A saved scraper."""

    name: str = Field(default="Untitled scraper", max_length=100)
    item_selector: str = Field(min_length=1, max_length=500)
    fields: list[FieldRule] = Field(min_length=1, max_length=40)
    next_selector: str = Field(default="", max_length=500)
    load_more_selector: str = Field(default="", max_length=500)
    max_pages: int = Field(default=5, ge=1, le=500)
    max_items: int = Field(default=1000, ge=1, le=100_000)
    delay: float = Field(default=1.0, ge=0, le=60)
    schedule_minutes: int = Field(default=0, ge=0, le=60 * 24 * 30)
    key_field: str = Field(default="", max_length=60)

    @field_validator("item_selector", "next_selector")
    @classmethod
    def valid_selector(cls, value):
        check_selector(value)
        return value

    @field_validator("name")
    @classmethod
    def default_name(cls, value):
        return value or "Untitled scraper"

    @model_validator(mode="after")
    def consistent(self):
        names = [field.name for field in self.fields]
        if len(names) != len(set(names)):
            raise ValueError("Each field needs a different name")
        if self.key_field and self.key_field not in names:
            raise ValueError("The key field must be one of the fields")
        if 0 < self.schedule_minutes < 15:
            raise ValueError("Scheduled runs must be at least 15 minutes apart")
        return self


class DetectRequest(PageSource):
    pass


class AIRequest(PageSource):
    wanted: str = Field(min_length=3, max_length=500)
