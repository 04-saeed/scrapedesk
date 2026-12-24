"""Validated shapes of the data the API accepts."""

import re
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from app import netguard, profiles
from app.engine import apirequest, details
from app.engine.api_extract import check_json_path
from app.engine.extract import check_selector, increment_page
from app.engine.workflow import Step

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


class BrowserOptions(BaseModel):
    visible: bool = False
    block_images: bool = True
    block_media: bool = True
    block_fonts: bool = True
    timeout_seconds: int = Field(default=0, ge=0, le=300)
    concurrency: int = Field(default=2, ge=1, le=2)


class PageSource(BaseModel):
    """What is needed to load a page."""

    model_config = ConfigDict(str_strip_whitespace=True)

    start_url: str = Field(max_length=2000)
    # "auto" (Smart Mode) is only meaningful while finding data - resolved to a
    # concrete engine before anything is saved, see ScraperConfig.mode below.
    mode: Literal["http", "browser", "auto", "api"] = "auto"
    obey_robots: bool = True
    use_proxy: bool = False
    restrict_redirects_to_origin: bool = False
    browser: BrowserOptions = Field(default_factory=BrowserOptions)
    workflow: list[Step] = Field(default_factory=list, max_length=20)
    workflow_authorized: bool = False
    profile_id: str | None = Field(default=None, pattern=profiles.ID)

    @model_validator(mode="after")
    def authorized_steps(self):
        if self.profile_id and (self.mode != "browser" or self.use_proxy or not self.obey_robots):
            raise ValueError("Sessions require Browser mode, robots.txt and a direct connection")
        if self.workflow and (self.mode != "browser" or not self.workflow_authorized):
            raise ValueError("Use Browser mode and confirm permission for the read-only workflow")
        return self
    scroll_times: int = Field(default=0, ge=0, le=50)
    # API mode: a REST/JSON source needs these to even make the request.
    # response = the body of the reply; json_ld = the JSON-LD block of a page; embedded = JSON inside a <script> tag
    api_source: Literal["response", "json_ld", "embedded"] = "response"
    api_embedded_selector: str = Field(default="", max_length=300)  # which <script> holds the JSON (embedded only)
    api_headers: dict[str, str] = Field(default_factory=dict)
    api_params: dict[str, str] = Field(default_factory=dict)
    # How the request is sent. A body needs POST, and POST needs the person's confirmation (apirequest.py).
    api_method: Literal["GET", "POST"] = "GET"
    api_usd_per_1000: float | None = Field(default=None, ge=0, le=1_000_000, allow_inf_nan=False)
    api_post_authorized: bool = False
    api_body_type: Literal["none", "json", "form", "graphql"] = "none"
    api_body: str = Field(default="", max_length=apirequest.MAX_BODY_CHARS)  # JSON text, form text or the GraphQL query
    api_variables: str = Field(default="", max_length=apirequest.MAX_VARIABLES_CHARS)  # GraphQL variables (a JSON object)
    api_operation: str = Field(default="", max_length=100)  # GraphQL: which query to run when there are several
    # Which authentication helper filled in the headers or parameters (the secret itself lives in api_headers /
    # api_params, encrypted). Only used to show the form the way it was filled in.
    api_auth_type: Literal["none", "bearer", "api_key_header", "api_key_query", "basic", "custom"] = "none"
    api_auth_name: str = Field(default="", max_length=100)  # the header or parameter an API key goes in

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

    @field_validator("api_embedded_selector")
    @classmethod
    def valid_script_selector(cls, value, info: ValidationInfo):
        if not (info.context and info.context.get("stored")):
            check_selector(value)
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

    @model_validator(mode="after")
    def request_rules(self, info: ValidationInfo):
        """API requests: the method, body and authentication have to fit together (what was typed now - saved
        settings always load and are checked again when they run)."""
        if self.mode != "api" or (info.context and info.context.get("stored")):
            return self
        try:
            apirequest.check_request(self.api_method, self.api_body_type, self.api_body, self.api_variables,
                                     self.api_operation, self.api_post_authorized)
        except apirequest.RequestProblem as problem:
            raise ValueError(str(problem)) from None
        wanted = {"bearer": ("api_headers", "Authorization", "Enter the bearer token."),
                  "basic": ("api_headers", "Authorization", "Enter the user name and password."),
                  "api_key_header": ("api_headers", self.api_auth_name, "Enter the name of the header and the key."),
                  "api_key_query": ("api_params", self.api_auth_name, "Enter the name of the parameter and the key.")}
        if self.api_auth_type in wanted:
            group, name, message = wanted[self.api_auth_type]
            entries = {key.lower() for key in getattr(self, group)}
            if not name or name.lower() not in entries:
                raise ValueError(message)
        return self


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
    next_button_selector: str = Field(default="", max_length=500)
    html_page_param: str = Field(default="", max_length=60, pattern=r"^[A-Za-z0-9_.~-]*$")
    load_more_selector: str = Field(default="", max_length=500)
    max_pages: int = Field(default=5, ge=1, le=500)
    max_items: int = Field(default=1000, ge=1, le=100_000)
    max_runtime_seconds: int = Field(default=0, ge=0, le=604800)
    delay: float = Field(default=1.0, ge=0, le=60)
    schedule_minutes: int = Field(default=0, ge=0, le=60 * 24 * 30)
    schedule_once: str | None = Field(default=None, max_length=40)

    @field_validator("schedule_once")
    @classmethod
    def normalize_schedule(cls, value):
        if value is None:
            return None
        try:
            moment = datetime.fromisoformat(value)
            if moment.tzinfo is not None:
                return moment.astimezone(timezone.utc).isoformat(timespec="seconds")
        except (ValueError, OverflowError):
            pass
        raise ValueError("Choose a date and time including a UTC offset")
    key_field: str = Field(default="", max_length=60)
    # Deep scraping: follow each item's own link to a detail page and merge its fields in.
    detail_link_selector: str = Field(default="", max_length=500)
    detail_fields: list[FieldRule] = Field(default_factory=list, max_length=40)
    detail_depth: int = Field(default=0, ge=0, le=3)
    detail_next_selector: str = Field(default="", max_length=500)
    detail_origins: str = Field(default="", max_length=1000)
    max_detail_pages: int = Field(default=0, ge=0, le=100000)
    # API/JSON mode - required instead of item_selector/fields when mode == "api".
    api_item_path: str = Field(default="", max_length=300)
    api_fields: list[JsonFieldRule] = Field(default_factory=list, max_length=40)
    api_pagination: Literal["none", "page_param", "offset_param", "cursor_path", "link_header"] = "none"
    api_page_param: str = Field(default="page", max_length=60)
    # Where the page number, offset or cursor goes: in the address (default) or in the request body
    api_page_in: Literal["query", "body"] = "query"
    api_page_size: int = Field(default=20, ge=1, le=1000)
    api_cursor_path: str = Field(default="", max_length=300)
    # Optional: a JSON path that says whether there is a next page (has_more, pageInfo.hasNextPage). Paging stops
    # as soon as it is false, instead of asking for one more page that comes back empty.
    api_continue_path: str = Field(default="", max_length=300)

    @field_validator("item_selector", "next_selector", "detail_link_selector", "detail_next_selector", "next_button_selector")
    @classmethod
    def valid_selector(cls, value):
        check_selector(value)
        return value

    @field_validator("api_item_path", "api_cursor_path", "api_continue_path")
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
            if self.api_page_in == "body" and (self.api_method != "POST" or self.api_body_type == "none"):
                raise ValueError("To send the page number in the body, choose POST and give the request a body")
            if self.api_page_in == "body" and self.api_pagination in ("none", "link_header"):
                raise ValueError("Only page-number, offset and cursor pagination can put their value in the body")
            if self.detail_depth:
                raise ValueError("Deep scraping (detail pages) isn't available in API mode yet")
        else:
            if self.mode == "browser" and self.next_button_selector:
                if self.next_selector or self.load_more_selector or self.html_page_param or self.scroll_times:
                    raise ValueError("Use the JavaScript Next button on its own, without other pagination options")
                if self.next_button_selector.startswith(("/", "./", "(")) or "::" in self.next_button_selector:
                    raise ValueError("Use a CSS selector for the JavaScript Next button")
            if self.html_page_param:
                if self.next_selector or (self.mode == "browser" and self.load_more_selector):
                    raise ValueError("Use either a page parameter or a Next / Load more selector")
                increment_page(self.start_url, self.html_page_param)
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
        if self.schedule_once and self.schedule_minutes:
            raise ValueError("Choose either one time or a recurring interval")
        if self.detail_depth and not self.detail_link_selector:
            raise ValueError("Set a detail-page link selector, or turn crawl depth back to 0")
        if self.detail_depth > 1 and not self.detail_next_selector:
            raise ValueError("Choose the link to follow from each detail page")
        details.external_origins(self.detail_origins)
        if self.profile_id and self.detail_origins:
            raise ValueError("Signed-in runs cannot visit external detail sites")
        if self.detail_fields and not self.detail_link_selector:
            raise ValueError("Detail-page fields need a detail-page link selector")
        return self


class DetectRequest(PageSource):
    wanted: str = Field(default="", max_length=500)


class PickerRequest(PageSource):
    item_selector: str = Field(default="", max_length=500)

    @field_validator("item_selector")
    @classmethod
    def item_element(cls, value):
        check_selector(value)
        return value


class AIRequest(PageSource):
    wanted: str = Field(min_length=3, max_length=500)
