"""Demo pages. Edit products.json (change a price) and run a scraper again to see "Changes"."""

import json
import os
from html import escape
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response

router = APIRouter(include_in_schema=False)
PER_PAGE = 6
JOBS = [
    ("Junior Python Developer", "Cedar Labs", "Amman", "700 JOD"),
    ("Data Analyst", "Petra Analytics", "Amman", "850 JOD"),
    ("Frontend Developer", "Wadi Studio", "Irbid", "650 JOD"),
    ("QA Engineer", "Aqaba Systems", "Aqaba", "600 JOD"),
    ("DevOps Intern", "Cedar Labs", "Amman", "350 JOD"),
    ("Network Technician", "Zarqa Net", "Zarqa", "500 JOD"),
    ("Mobile Developer", "Wadi Studio", "Remote", "900 JOD"),
    ("Support Specialist", "Petra Analytics", "Irbid", "450 JOD"),
]
# A small business directory: the listing shows only name/category, so following
# each "Details" link is the only way to collect phone, email and address.
BUSINESSES = [
    {"id": 1, "name": "Cedar Labs Consulting", "category": "Software", "city": "Amman",
     "phone": "+962 7 9012 3456", "email": "contact@cedarlabs.test", "website": "https://cedarlabs.test",
     "address": "12 Rainbow St, Amman"},
    {"id": 2, "name": "Petra Analytics", "category": "Data services", "city": "Amman",
     "phone": "+962 6 580 1234", "email": "hello@petra-analytics.test", "website": "https://petra-analytics.test",
     "address": "Al-Abdali, Amman"},
    {"id": 3, "name": "Wadi Studio", "category": "Design", "city": "Irbid",
     "phone": "+962 2 727 9981", "email": "studio@wadistudio.test", "website": "https://wadistudio.test",
     "address": "University St, Irbid"},
    {"id": 4, "name": "Aqaba Systems", "category": "IT support", "city": "Aqaba",
     "phone": "+962 3 201 7744", "email": "support@aqabasystems.test", "website": "https://aqabasystems.test",
     "address": "King Hussein St, Aqaba"},
    {"id": 5, "name": "Zarqa Net", "category": "Networking", "city": "Zarqa",
     "phone": "+962 5 382 6610", "email": "info@zarqanet.test", "website": "https://zarqanet.test",
     "address": "Industrial Area, Zarqa"},
    {"id": 6, "name": "Amman Bakes", "category": "Bakery", "city": "Amman",
     "phone": "06 464 7890", "email": "orders@ammanbakes.test", "website": "https://ammanbakes.test",
     "address": "Wasfi Al-Tal St, Amman"},
    {"id": 7, "name": "Dead Sea Wellness", "category": "Wellness", "city": "Balqa",
     "phone": "+962 7 7788 9900", "email": "spa@deadseawellness.test", "website": "https://deadseawellness.test",
     "address": "Dead Sea Highway, Balqa"},
    {"id": 8, "name": "Highland Hardware", "category": "Retail", "city": "Amman",
     "phone": "+962 6 462 1180", "email": "sales@highlandhw.test", "website": "https://highlandhw.test",
     "address": "Khalda, Amman"},
]
DIR_PER_PAGE = 4
STYLE = """<style>
body{font-family:system-ui,sans-serif;max-width:900px;margin:32px auto;padding:0 16px;color:#1d2b28}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:16px}
.product-card{border:1px solid #d5ded9;border-radius:10px;padding:14px}
.product-card img{width:100%;height:110px;border-radius:6px}
.product-card h3{margin:10px 0 4px;font-size:1rem}.price{font-weight:700}
.category,.rating{color:#5d6f69;font-size:.85rem;margin-right:8px}
table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #d5ded9;padding:8px;text-align:left}
.listings{display:flex;flex-direction:column;gap:10px}
.listing{border:1px solid #d5ded9;border-radius:8px;padding:10px 14px}
.listing h3{margin:0 0 4px}
dl.facts{display:grid;grid-template-columns:auto 1fr;gap:6px 14px}
dl.facts dt{font-weight:600;color:#5d6f69}dl.facts dd{margin:0}
</style>"""


def products() -> list[dict]:
    path = os.getenv("DEMO_PRODUCTS") or Path(__file__).with_name("products.json")
    return json.loads(Path(path).read_text(encoding="utf-8"))


def page(title: str, body: str) -> HTMLResponse:
    return HTMLResponse(
        f'<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{title}</title>{STYLE}</head>'
        f"<body><header><a href='/demo'>Demo site</a></header><main><h1>{title}</h1>{body}</main></body></html>")


def card(product: dict) -> str:
    identifier = int(product["id"])
    return (
        f'<article class="product-card"><img src="/demo/img/{identifier}.svg" alt="">'
        f'<h3><a href="/demo/product/{identifier}">{escape(product["name"])}</a></h3>'
        f'<p class="price">{escape(product["price"])}</p>'
        f'<span class="category">{escape(product["category"])}</span>'
        f'<span class="rating">{escape(product["rating"])}</span></article>')


@router.get("/demo")
def index():
    return page("Practice pages", """<ul>
<li><a href="/demo/shop">Shop with 3 pages</a> (Fast mode)</li>
<li><a href="/demo/shop-js">Shop built by JavaScript with a "Load more" button</a> (Browser mode)</li>
<li><a href="/demo/shop-scroll">Shop that loads more as you scroll</a> (Browser mode, infinite scroll)</li>
<li><a href="/demo/jobs">Job table</a></li>
<li><a href="/demo/directory">Business directory with detail pages</a> (deep scraping: phone, email, address)</li>
<li><a href="/demo/private">A page robots.txt disallows</a></li>
<li><a href="/demo/blocked">A page that refuses scrapers</a></li></ul>""")


@router.get("/demo/shop")
def shop(page_number: int = 1):
    items = products()
    pages = max(1, -(-len(items) // PER_PAGE))
    page_number = min(max(page_number, 1), pages)
    cards = "".join(card(p) for p in items[(page_number - 1) * PER_PAGE:page_number * PER_PAGE])
    next_link = (f'<a rel="next" href="/demo/shop?page_number={page_number + 1}">Next</a>'
                 if page_number < pages else "")
    return page("Tech shop", f'<div class="grid">{cards}</div><p>Page {page_number} of {pages} {next_link}</p>')


@router.get("/demo/shop-js")
def shop_js():
    return page("Tech shop (JavaScript)",
                '<div class="grid" id="grid"></div><p><button id="more">Load more</button></p>'
                '<script src="/demo/shop.js"></script>')


@router.get("/demo/shop.js")
def shop_script():
    script = """
(async () => {
  const items = await (await fetch('/demo/api/products')).json();
  const grid = document.getElementById('grid'), button = document.getElementById('more');
  let shown = 0;
  const add = (parent, tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    parent.appendChild(node);
    return node;
  };
  const showMore = () => {
    for (const p of items.slice(shown, shown + 6)) {
      const card = add(grid, 'article', 'product-card');
      add(card, 'img').src = `/demo/img/${p.id}.svg`;
      const link = add(add(card, 'h3'), 'a', '', p.name);
      link.href = `/demo/product/${p.id}`;
      add(card, 'p', 'price', p.price);
      add(card, 'span', 'category', p.category);
      add(card, 'span', 'rating', p.rating);
    }
    shown += 6;
    button.hidden = shown >= items.length;
  };
  button.addEventListener('click', showMore);
  setTimeout(showMore, 400);
})();
"""
    return Response(script, media_type="text/javascript")


@router.get("/demo/shop-scroll")
def shop_scroll():
    return page("Tech shop (infinite scroll)",
                '<div class="grid" id="grid"></div><p id="end" hidden>End of results.</p>'
                '<script src="/demo/shop-scroll.js"></script>')


@router.get("/demo/shop-scroll.js")
def shop_scroll_script():
    script = """
(async () => {
  const items = await (await fetch('/demo/api/products')).json();
  const grid = document.getElementById('grid'), end = document.getElementById('end');
  let shown = 0;
  const add = (parent, tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    parent.appendChild(node);
    return node;
  };
  const showMore = () => {
    if (shown >= items.length) return;
    for (const p of items.slice(shown, shown + 6)) {
      const card = add(grid, 'article', 'product-card');
      add(card, 'img').src = `/demo/img/${p.id}.svg`;
      const link = add(add(card, 'h3'), 'a', '', p.name);
      link.href = `/demo/product/${p.id}`;
      add(card, 'p', 'price', p.price);
      add(card, 'span', 'category', p.category);
      add(card, 'span', 'rating', p.rating);
    }
    shown += 6;
    end.hidden = shown < items.length;
  };
  const checkScroll = () => {
    if (window.innerHeight + window.scrollY >= document.body.offsetHeight - 80) showMore();
  };
  window.addEventListener('scroll', checkScroll);
  showMore();
  setTimeout(checkScroll, 300);
})();
"""
    return Response(script, media_type="text/javascript")


@router.get("/demo/api/products")
def product_api():
    return JSONResponse(products())


@router.get("/demo/product/{identifier}")
def product(identifier: int):
    match = next((p for p in products() if p["id"] == identifier), None)
    if not match:
        return PlainTextResponse("Not found", status_code=404)
    return page(escape(match["name"]), card(match))


@router.get("/demo/img/{identifier}.svg")
def image(identifier: int):
    hue = identifier * 47 % 360
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="300" height="110">'
           f'<rect width="300" height="110" fill="hsl({hue},45%,82%)"/>'
           f'<circle cx="150" cy="55" r="30" fill="hsl({hue},45%,45%)"/></svg>')
    return Response(svg, media_type="image/svg+xml")


@router.get("/demo/jobs")
def jobs():
    rows = "".join("<tr>" + "".join(f"<td>{escape(v)}</td>" for v in job) + "</tr>" for job in JOBS)
    return page("Job openings", "<table class='jobs'><thead><tr><th>Title</th><th>Company</th>"
                                f"<th>City</th><th>Salary</th></tr></thead><tbody>{rows}</tbody></table>")


def business_card(business: dict) -> str:
    return (f'<article class="listing"><h3><a href="/demo/directory/{business["id"]}">{escape(business["name"])}</a></h3>'
            f'<span class="category">{escape(business["category"])}</span> &middot; '
            f'<span class="city">{escape(business["city"])}</span></article>')


@router.get("/demo/directory")
def directory(page_number: int = 1):
    pages = max(1, -(-len(BUSINESSES) // DIR_PER_PAGE))
    page_number = min(max(page_number, 1), pages)
    items = BUSINESSES[(page_number - 1) * DIR_PER_PAGE:page_number * DIR_PER_PAGE]
    cards = "".join(business_card(b) for b in items)
    next_link = (f'<a rel="next" href="/demo/directory?page_number={page_number + 1}">Next</a>'
                 if page_number < pages else "")
    return page("Business directory", f'<div class="listings">{cards}</div>'
                f'<p>Page {page_number} of {pages} {next_link}</p>')


@router.get("/demo/directory/{identifier}")
def business_detail(identifier: int):
    match = next((b for b in BUSINESSES if b["id"] == identifier), None)
    if not match:
        return PlainTextResponse("Not found", status_code=404)
    body = (f'<p class="category">{escape(match["category"])} &middot; {escape(match["city"])}</p>'
            f'<dl class="facts"><dt>Phone</dt><dd><a href="tel:{escape(match["phone"])}">{escape(match["phone"])}</a></dd>'
            f'<dt>Email</dt><dd><a href="mailto:{escape(match["email"])}">{escape(match["email"])}</a></dd>'
            f'<dt>Address</dt><dd>{escape(match["address"])}</dd>'
            f'<dt>Website</dt><dd><a href="{escape(match["website"])}">{escape(match["website"])}</a></dd></dl>')
    json_ld = json.dumps({
        "@context": "https://schema.org", "@type": "LocalBusiness", "name": match["name"],
        "telephone": match["phone"], "email": match["email"], "address": match["address"],
    })
    body += f'<script type="application/ld+json">{json_ld}</script>'
    return page(escape(match["name"]), body)


# ---- A small JSON API, for testing REST/JSON extraction. The listing demo data
# above, served as JSON instead of HTML, with query-param pagination and a
# required API key - so "authorized API authentication" has something real to
# configure against. The key is only for this practice endpoint; it is not a secret.
API_KEY = "demo-secret-key"


def _check_api_key(request) -> bool:
    return request.headers.get("x-demo-key") == API_KEY or request.query_params.get("api_key") == API_KEY


@router.get("/demo/api/businesses")
def businesses_api(request: Request, page_number: int = 1, page_size: int = 3):
    if not _check_api_key(request):
        return JSONResponse({"error": "Unauthorized. Send X-Demo-Key or ?api_key="}, status_code=401)
    start = (page_number - 1) * page_size
    results = BUSINESSES[start:start + page_size]
    return JSONResponse({"page": page_number, "page_size": page_size, "total": len(BUSINESSES), "results": results})


@router.get("/demo/api/businesses-cursor")
def businesses_api_cursor(request: Request, cursor: int = 0, page_size: int = 3):
    if not _check_api_key(request):
        return JSONResponse({"error": "Unauthorized. Send X-Demo-Key or ?api_key="}, status_code=401)
    results = BUSINESSES[cursor:cursor + page_size]
    next_cursor = cursor + page_size if cursor + page_size < len(BUSINESSES) else None
    return JSONResponse({"results": results, "next_cursor": next_cursor})


@router.get("/demo/private")
def private():
    return page("Private", "<p>robots.txt asks scrapers not to load this page.</p>")


@router.get("/demo/blocked")
def blocked():
    return HTMLResponse("<title>Just a moment...</title><p>Verify you are human.</p>", status_code=403)


@router.get("/robots.txt")
def robots():
    return PlainTextResponse("User-agent: *\nDisallow: /demo/private\n")
