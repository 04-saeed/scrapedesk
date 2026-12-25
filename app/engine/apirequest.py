"""The request an API-mode scraper sends: method, body, GraphQL, and how a "next page" changes it.

Pure functions (no network, no database), so every rule here is easy to test. The spider
(api_spider.py) uses them to build requests; the settings model (models.py) uses them to refuse a
bad request when it is typed in, not when the run fails.

Safety rules that live here:

* A body is only allowed with POST, and a POST needs the person's explicit confirmation
  (`api_post_authorized`) that they may send it and that it only asks for data.
* GraphQL is read-only. Only `query` operations are sent; a document that contains a `mutation` or a
  `subscription` is refused whole, even if the operation to run is a query.
"""

from __future__ import annotations

import json
import re
from urllib.parse import parse_qsl, urlencode

from graphql import GraphQLSyntaxError, parse
from graphql.language import OperationDefinitionNode, OperationType

from app import redact

MAX_BODY_CHARS = 50_000
MAX_VARIABLES_CHARS = 20_000


class RequestProblem(ValueError):
    """The request is not allowed or cannot be built; the message is for the person."""


# ---------------------------------------------------------------- GraphQL

def check_graphql(query: str, variables: str = "", operation: str = "") -> None:
    """Raise RequestProblem unless `query` is a read-only GraphQL document that can be sent as it is."""
    if not query.strip():
        raise RequestProblem("Enter the GraphQL query.")
    try:
        document = parse(query)
    except GraphQLSyntaxError as problem:
        where = f" (line {problem.locations[0].line}, column {problem.locations[0].column})" if problem.locations else ""
        raise RequestProblem(f"The GraphQL query has a syntax error{where}: "
                             f"{problem.message.removeprefix('Syntax Error: ')}") from None
    operations = [item for item in document.definitions if isinstance(item, OperationDefinitionNode)]
    if not operations:
        raise RequestProblem("The GraphQL text has no query in it (it only defines fragments).")
    for item in operations:
        if item.operation != OperationType.QUERY:
            raise RequestProblem(
                f"Only read-only GraphQL queries are allowed. This text contains a {item.operation.value}, which can "
                "change data on the server, so ScrapeDesk will not send it.")
    names = [item.name.value for item in operations if item.name]
    if len(operations) > 1 and not operation:
        raise RequestProblem("This GraphQL text holds several queries. Enter the name of the one to run"
                             + (f" ({', '.join(names)})." if names else "."))
    if operation and operation not in names:
        raise RequestProblem(f"There is no query named '{operation}' in this GraphQL text"
                             + (f" (found: {', '.join(names)})." if names else "."))
    if variables.strip():
        try:
            parsed = json.loads(variables)
        except ValueError:
            raise RequestProblem("The GraphQL variables must be a JSON object, for example {\"first\": 10}.") from None
        if not isinstance(parsed, dict):
            raise RequestProblem("The GraphQL variables must be a JSON object, for example {\"first\": 10}.")


# ---------------------------------------------------------------- validating what was typed

def check_request(method: str, body_type: str, body: str, variables: str, operation: str, authorized: bool) -> None:
    """Raise RequestProblem if the method, body and consent do not fit together."""
    if len(body) > MAX_BODY_CHARS or len(variables) > MAX_VARIABLES_CHARS:
        raise RequestProblem(f"The request body is too long (at most {MAX_BODY_CHARS:,} characters).")
    if method == "GET":
        if body_type != "none" or body.strip():
            raise RequestProblem("A GET request can't have a body. Choose POST to send one, or remove the body.")
        return
    if not authorized:
        raise RequestProblem("Tick the box to confirm that you are allowed to send this POST request and that it only "
                             "asks the server for data (a search or a query), never changes it.")
    if body_type == "none":
        if body.strip():
            raise RequestProblem("Choose what kind of body to send (JSON, form or GraphQL).")
        return
    if body_type == "graphql":
        check_graphql(body, variables, operation)
        return
    if not body.strip():
        raise RequestProblem("Enter the request body, or choose 'No body'.")
    if body_type == "json":
        try:
            json.loads(body)
        except ValueError as problem:
            raise RequestProblem(f"The request body is not valid JSON ({problem}).") from None
    elif body_type == "form":
        pieces = _form_text(body).split("&")
        if any("=" not in piece or piece.startswith("=") for piece in pieces):
            raise RequestProblem("A form body looks like name=value&other=value (one pair per line also works).")


# ---------------------------------------------------------------- building the request

def _form_text(body: str) -> str:
    """A form body as one line of name=value pairs: pairs may be joined with & or written one per line."""
    return "&".join(piece.strip() for piece in re.split(r"[&\r\n]+", body) if piece.strip())


def build_body(body_type: str, body: str, variables: str = "", operation: str = "") -> tuple[bytes | None, str]:
    """(the bytes to send, the Content-Type to send them with)."""
    if body_type == "json":
        return json.dumps(json.loads(body), ensure_ascii=False).encode("utf-8"), "application/json"
    if body_type == "form":
        return urlencode(parse_qsl(_form_text(body), keep_blank_values=True)).encode("ascii"), "application/x-www-form-urlencoded"
    if body_type == "graphql":
        document: dict = {"query": body, "variables": json.loads(variables) if variables.strip() else {}}
        if operation:
            document["operationName"] = operation
        return json.dumps(document, ensure_ascii=False).encode("utf-8"), "application/json"
    return None, ""


def set_path(data: dict, dotted: str, value) -> None:
    """data["a"]["b"] = value for "a.b", creating the dictionaries on the way."""
    parts = [part for part in dotted.split(".") if part]
    if not parts:
        raise RequestProblem("The page parameter needs a name.")
    node = data
    for part in parts[:-1]:
        nested = node.get(part)
        if not isinstance(nested, dict):
            nested = node[part] = {}
        node = nested
    node[parts[-1]] = value


def body_with(body_type: str, body: str, variables: str, operation: str, name: str, value) -> tuple[str, str]:
    """The body (and GraphQL variables) with the page parameter `name` set to `value` - what "next page"
    means for an API that takes its page number, offset or cursor in the body instead of the address.
    Returns (body, variables) as text, ready to store back in the settings or to build the next body."""
    if body_type == "json":
        data = json.loads(body)
        if not isinstance(data, dict):
            raise RequestProblem("To put the page number in the body, the JSON body must be an object.")
        set_path(data, name, value)
        return json.dumps(data, ensure_ascii=False), variables
    if body_type == "graphql":
        data = json.loads(variables) if variables.strip() else {}
        set_path(data, name, value)
        return body, json.dumps(data, ensure_ascii=False)
    if body_type == "form":
        pairs = [(key, entry) for key, entry in parse_qsl(_form_text(body), keep_blank_values=True) if key != name]
        pairs.append((name, str(value)))
        return urlencode(pairs), variables
    raise RequestProblem("This request has no body to put the page number in.")


# ---------------------------------------------------------------- Link header pagination (RFC 8288)

_LINK = re.compile(r'<([^>]*)>((?:\s*;\s*[^;,]+)*)')


def parse_link_header(values: list[str]) -> dict[str, str]:
    """{"next": "https://...", "prev": "..."} from one or more Link header values."""
    found: dict[str, str] = {}
    for value in values:
        for url, parameters in _LINK.findall(value):
            for rel in re.findall(r'rel\s*=\s*"?([^";,]+)"?', parameters, flags=re.IGNORECASE):
                for name in rel.lower().split():
                    found.setdefault(name, url.strip())
    return found


# ---------------------------------------------------------------- what the person is told

def human_size(count: int) -> str:
    if count < 1024:
        return f"{count} B"
    if count < 1024 * 1024:
        return f"{count / 1024:.1f} KB"
    return f"{count / 1024 / 1024:.1f} MB"


def credentials_message(status: int, auth_type: str = "none", www_authenticate: str = "") -> str:
    """What a 401 or 403 from an API means and what to check, depending on how the login was set up."""
    how = {
        "bearer": "the bearer token",
        "basic": "the user name and password",
        "api_key_header": "the API key (sent in a header)",
        "api_key_query": "the API key (sent in the address)",
        "custom": "the custom headers",
    }.get(auth_type, "")
    if status == 401:
        text = ("The API did not accept the credentials (HTTP 401, not authorized). "
                + (f"Check {how}: it may be wrong, expired or revoked. " if how else
                   "This API needs a login: choose an authentication method under 'Authentication' and enter your "
                   "key or token. "))
    else:
        text = ("The API understood the request but refused it (HTTP 403, forbidden). The key or token may lack "
                "the permission or scope this data needs, the API may not allow this kind of request, or access may "
                "be limited to certain accounts or addresses. ")
    if www_authenticate:
        text += f"The server says: {redact.redact(www_authenticate)[:150]}. "
    return (text + "ScrapeDesk does not try other ways in. If this is a data source you are allowed to use, check "
            "the API's documentation for how to get access.")
