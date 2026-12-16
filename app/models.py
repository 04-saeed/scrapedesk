"""Validated shapes of the data the API accepts."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from app import netguard
from app.engine.api_extract import check_json_path
from app.engine.extract import check_selector

# What a header name may look like (RFC 9110 "token"), and the headers ScrapeDesk or the network layer
# must control: letting a typed-in value replace them could smuggle requests or change where they go.
HEADER_NAME = re.compile(r"[!#$%&'*+\-.^_`|~0-9A-Za-z]+")
FORBIDDEN_HEADERS = {"host", "content-length", "transfer-encoding", "connection", "upgrade", "te", "trailer",
                     "expect", "keep-alive", "proxy-authorization", "proxy-connection"}
CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0a-\x1f\x7f]")  # tab is allowed in a header value


class JsonFieldRule(BaseModel):
    """One column of output from a JSON API response: a JMESPath expression,
    resolved against each item. An empty path means the whole item."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=60)
    path: str = Field(default="", max_length=300)

    @field_validator("path")
    @classmethod
    def valid_path(cls, value):
        check_json_path(value)
        return value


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
    mode: Literal["http", "browser", "auto", "api"] = "auto"
    obey_robots: bool = True
    use_proxy: bool = False
    scroll_times: int = Field(default=0, ge=0, le=50)
    # API mode: a REST/JSON source needs these to even make the request.
    api_source: Literal["response", "json_ld"] = "response"
    api_headers: dict[str, str] = Field(default_factory=dict)
    api_params: dict[str, str] = Field(default_factory=dict)

    @field_validator("start_url")
    @classmethod
    def web_address(cls, value, info: ValidationInfo):
        """The same rules the engine applies when it loads a page (app/netguard.py), so a bad
        address is refused when it is typed, not when the run fails. Names are not looked up
        here - the engine does that, and pins the connection, when it actually connects.

        Settings that are already saved are read with context={"stored": True} and are not
        checked here: they must always load, even if the rules got stricter since. The engine
        applies the same rules at run time and explains a refusal."""
        if info.context and info.context.get("stored"):
            return value
        try:
            netguard.check_url(value)
        except netguard.BlockedDestination as problem:
            if problem.code == "scheme":
                raise ValueError("Enter a full address starting with http:// or https://") from None
            raise ValueError(problem.message) from None
        return value

    @field_validator("api_headers", "api_params")
    @classmethod
    def small_and_short(cls, value, info: ValidationInfo):
        if len(value) > 20:
            raise ValueError("At most 20 entries")
        for key, entry in value.items():
            if len(key) > 100 or len(entry) > 1000:
                raise ValueError(f"'{key}': name or value is too long")
        if info.context and info.context.get("stored"):
            return value  # saved settings must always load; the rules below are for what is typed in now
        for key, entry in value.items():
            if not key.strip():
                raise ValueError("Every entry needs a name")
            if CONTROL_CHARACTERS.search(entry):
                raise ValueError(f"'{key}': the value can't contain line breaks or control characters")
            if info.field_name == "api_headers":
                if not HEADER_NAME.fullmatch(key):
                    raise ValueError(f"'{key}' isn't a valid header name. Use letters, digits and - only.")
                if key.lower() in FORBIDDEN_HEADERS:
                    raise ValueError(f"The '{key}' header can't be set here: ScrapeDesk manages it itself.")
        return value


class ScraperConfig(PageSource):
    """A saved scraper. Unlike PageSource, mode is always concrete: Smart Mode

    resolves "auto" to a real engine before a scraper is ever saved, so every run
    is repeatable and the dashboard always shows which engine is actually used.
    """

    mode: Literal["http", "browser", "api"] = "http"
    name: str = Field(default="Untitled scraper", max_length=100)
    # Required for http/browser mode, not for api mode - see consistent() below.
    item_selector: str = Field(default="", max_length=500)
    fields: list[FieldRule] = Field(default_factory=list, max_length=40)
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
    # API/JSON mode - required instead of item_selector/fields when mode == "api".
    api_item_path: str = Field(default="", max_length=300)
    api_fields: list[JsonFieldRule] = Field(default_factory=list, max_length=40)
    api_pagination: Literal["none", "page_param", "offset_param", "cursor_path"] = "none"
    api_page_param: str = Field(default="page", max_length=60)
    api_page_size: int = Field(default=20, ge=1, le=1000)
    api_cursor_path: str = Field(default="", max_length=300)

    @field_validator("item_selector", "next_selector", "detail_link_selector")
    @classmethod
    def valid_selector(cls, value):
        check_selector(value)
        return value

    @field_validator("api_item_path", "api_cursor_path")
    @classmethod
    def valid_path(cls, value):
        check_json_path(value)
        return value

    @field_validator("name")
    @classmethod
    def default_name(cls, value):
        return value or "Untitled scraper"

    @model_validator(mode="after")
    def consistent(self):
        if self.mode == "api":
            if not self.api_fields:
                raise ValueError("Add at least one field to read from the JSON")
            if self.api_pagination == "cursor_path" and not self.api_cursor_path:
                raise ValueError("Cursor-based pagination needs a JSON path to the next cursor")
            if self.detail_depth:
                raise ValueError("Deep scraping (detail pages) isn't available in API mode yet")
        else:
            if not self.item_selector:
                raise ValueError("Enter an item selector")
            if not self.fields:
                raise ValueError("Add at least one column")
        names = [field.name for field in self.fields] or [field.name for field in self.api_fields]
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
