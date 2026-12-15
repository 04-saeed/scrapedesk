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
    type: Literal["text", "link", "image", "attribute", "email", "phone"] = "text"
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
    # "auto" (Smart Mode) is only meaningful while finding data - resolved to a
    # concrete engine before anything is saved, see ScraperConfig.mode below.
    mode: Literal["http", "browser", "auto"] = "auto"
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
    """A saved scraper. Unlike PageSource, mode is always concrete: Smart Mode

    resolves "auto" to a real engine before a scraper is ever saved, so every run
    is repeatable and the dashboard always shows which engine is actually used.
    """

    mode: Literal["http", "browser"] = "http"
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
    # Deep scraping: follow each item's own link to a detail page and merge its fields in.
    detail_link_selector: str = Field(default="", max_length=500)
    detail_fields: list[FieldRule] = Field(default_factory=list, max_length=40)
    detail_depth: int = Field(default=0, ge=0, le=1)  # 0 = off, 1 = follow one hop to the detail page

    @field_validator("item_selector", "next_selector", "detail_link_selector")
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
        detail_names = [field.name for field in self.detail_fields]
        if len(names) != len(set(names)):
            raise ValueError("Each field needs a different name")
        if len(detail_names) != len(set(detail_names)):
            raise ValueError("Each detail-page field needs a different name")
        reserved = {"source_url", "scraped_at"}
        if reserved & set(names) or reserved & set(detail_names):
            raise ValueError("'source_url' and 'scraped_at' are added automatically and can't be used as a field name")
        if self.key_field and self.key_field not in names:
            raise ValueError("The key field must be one of the fields")
        if 0 < self.schedule_minutes < 15:
            raise ValueError("Scheduled runs must be at least 15 minutes apart")
        if self.detail_depth and not self.detail_link_selector:
            raise ValueError("Set a detail-page link selector, or turn crawl depth back to 0")
        if self.detail_fields and not self.detail_link_selector:
            raise ValueError("Detail-page fields need a detail-page link selector")
        return self


class DetectRequest(PageSource):
    pass


class AIRequest(PageSource):
    wanted: str = Field(min_length=3, max_length=500)
