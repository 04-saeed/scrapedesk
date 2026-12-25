"""Demo pages. Edit products.json (change a price) and run a scraper again to see "Changes"."""

import base64
import json
import os
import threading
from html import escape
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from graphql import build_schema, graphql_sync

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
# Public business listings with every usual contact column. The three records are made up on purpose: the first has
# every column, the others leave some out, so the page also shows what a scraper does with a value that is not there.
PLACES = [
    {"name": "Cedar Labs Consulting", "phone": "+962 7 9012 3456", "email": "contact@cedarlabs.test",
     "website": "https://cedarlabs.test", "street": "12 Rainbow St", "city": "Amman", "state": "Amman Governorate",
     "zip": "11181", "country": "Jordan", "industry": "Technology", "category": "Software",
     "description": "Software consulting for small firms.", "product": "Systems audit", "price": "250 JOD",
     "rating": "4.6 / 5", "social": ["https://social.example.test/cedarlabs", "https://social.example.test/cedarlabs-news"]},
    {"name": "Wadi Studio", "email": "studio@wadistudio.test", "street": "University St", "city": "Irbid",
     "state": "Irbid Governorate", "zip": "21110", "country": "Jordan", "industry": "Creative", "category": "Design",
     "description": "Brand and print design."},
    {"name": "Aqaba Systems", "phone": "+962 3 201 7744", "city": "Aqaba", "country": "Jordan", "category": "IT support"},
]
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
<li><a href="/demo/shop-offset">Shop paged by a start position, with no Next link</a> (Fast mode, page parameter with a step)</li>
<li><a href="/demo/shop-js">Shop built by JavaScript with a "Load more" button</a> (Browser mode)</li>
<li><a href="/demo/shop-scroll">Shop that loads more as you scroll</a> (Browser mode, infinite scroll)</li>
<li><a href="/demo/components">Open data catalogue built from web components</a> (Browser mode, open Shadow DOM, "Load more" inside a component, detail pages; add ?paging=next for a Next button)</li>
<li><a href="/demo/jobs">Job table</a></li>
<li><a href="/demo/directory">Business directory with detail pages</a> (deep scraping: phone, email, address)</li>
<li><a href="/demo/places">Business listings with every contact column, some of them missing</a> (names, phone, email, address, social links)</li>
<li><a href="/demo/data">Open data portal: files in every format to import</a> (CSV, Excel, JSON, XML, ZIP, PDF)</li>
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


@router.get("/demo/shop-offset")
def shop_offset(offset: int = 0):
    """The same shop, paged by where the page starts (?offset=6, 12 ...) and with no Next link at all."""
    offset = max(offset, 0)
    cards = "".join(card(p) for p in products()[offset:offset + PER_PAGE])
    return page("Tech shop, paged by start position", f'<div class="grid">{cards}</div><p>Starting at record {offset + 1}</p>')


@router.get("/demo/shop-js")
def shop_js():
    return page("Tech shop (JavaScript)",
                '<div class="grid" id="grid"></div><p><button id="more">Load more</button></p>'
                '<script src="/demo/shop.js"></script>')


@router.get("/demo/search")
def search_shop():
    return page("Search the shop", '<input type="search" id="query" aria-label="Product name">'
                '<select id="limit" aria-label="Results"><option value="3">Three</option>'
                '<option value="6">Six</option></select><button type="button" id="apply">Apply</button>'
                '<div class="grid" id="results">' + "".join(card(p) for p in products()) + '</div>'
                '<script src="/demo/search.js"></script>')


@router.get("/demo/search.js")
def search_script():
    return Response("""
    const query = document.querySelector('#query');
    function filterResults() {
      let remaining = Number(document.querySelector('#limit').value);
      for (const item of document.querySelectorAll('#results article')) {
        const matches = item.querySelector('h3').textContent.toLowerCase().includes(query.value.toLowerCase());
        item.classList.toggle('shown', matches && remaining-- > 0);
        item.hidden = !item.classList.contains('shown');
      }
    }
    query.onkeydown = event => { if (event.key === 'Enter') filterResults(); };
    document.querySelector('#apply').onclick = filterResults;
    filterResults();
    """, media_type="text/javascript")


@router.get("/demo/shop-next")
def shop_next():
    return page("Tech shop (Next button)",
                '<div class="grid" id="grid"></div><p><button id="more" data-replace>Next page</button></p>'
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
    if (button.hasAttribute('data-replace')) grid.replaceChildren();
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
    if (button.hasAttribute('data-replace')) button.disabled = shown >= items.length;
    else button.hidden = shown >= items.length;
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


# A catalogue of made-up open datasets, drawn by web components that keep their content in open Shadow DOM trees (three
# levels deep: catalogue -> card -> panel). Nothing here is real data; it exists so that component support can be tried,
# and tested, without a third-party website.
TOPICS = ["Library branches", "Bus stops", "Park facilities", "Public art", "Recycling sites", "Road closures",
          "School zones", "Bike lanes", "Water quality", "Street lights", "Playgrounds", "Farmers markets",
          "Community centres", "Charging stations", "Trail heads", "Fire stations", "Polling places", "Tree inventory"]
PUBLISHERS = ["City Library", "Transit Office", "Parks Department", "Arts Council", "Waste Services", "Public Works"]


def catalogue() -> list[dict]:
    return [{"id": number, "title": f"{topic} (practice data)",
             "snippet": f"Made-up records about {topic.lower()}, for practising web-component scraping.",
             "publisher": PUBLISHERS[number % len(PUBLISHERS)], "updated": f"2026-{1 + number % 9:02d}-{10 + number:02d}",
             "records": str(120 + number * 37), "licence": "Practice data, free to use",
             "description": f"Every row describes one invented entry in the {topic.lower()} list."}
            for number, topic in enumerate(TOPICS, start=1)]


@router.get("/demo/components")
def components_page():
    return page("Open data catalogue (web components)",
                '<data-catalogue></data-catalogue><footer-note></footer-note>'
                '<script src="/demo/components.js"></script>')


@router.get("/demo/components/dataset/{identifier}")
def component_dataset(identifier: int):
    match = next((d for d in catalogue() if d["id"] == identifier), None)
    if not match:
        return PlainTextResponse("Not found", status_code=404)
    return page("Dataset " + str(identifier), '<dataset-detail></dataset-detail>'
                '<script src="/demo/components-detail.js"></script>')


COMPONENT_HELPERS = """
const items = %s;
const esc = text => String(text).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
"""


@router.get("/demo/components.js")
def components_script():
    script = COMPONENT_HELPERS % json.dumps(catalogue()) + """
// ?delay=1500 draws the catalogue that many milliseconds late, like a page that loads its data after it opens.
// ?paging=next replaces the cards by the next six, with a "Next page" button, instead of adding them below.
const query = new URLSearchParams(location.search);
const delay = Math.min(Math.max(Number(query.get('delay')) || 0, 0), 3000);
const replace = query.get('paging') === 'next';
const card = item => {
  const host = document.createElement('dataset-card');           // level 2: one open shadow root per card
  const outer = host.attachShadow({mode: 'open'});
  const panel = document.createElement('panel-card');             // level 3: a component with slots, like a UI-library card
  outer.appendChild(panel);
  panel.attachShadow({mode: 'open'}).innerHTML =
    '<article><header><slot name="title"></slot></header><div><slot></slot></div></article>';
  panel.innerHTML = `<h3 slot="title" class="title"><a href="/demo/components/dataset/${item.id}">${esc(item.title)}</a></h3>` +
    `<div class="snippet">${esc(item.snippet)}</div>` +
    `<dl><dt>Updated</dt><dd class="updated">${esc(item.updated)}</dd><dt>Records</dt><dd class="records">${esc(item.records)}</dd></dl>`;
  return host;
};
setTimeout(() => {
  const root = document.querySelector('data-catalogue').attachShadow({mode: 'open'});   // level 1
  root.innerHTML = '<p class="count" role="status"></p><div class="results"></div><button type="button" class="more"></button>';
  const results = root.querySelector('.results'), count = root.querySelector('.count'), more = root.querySelector('.more');
  more.textContent = replace ? 'Next page' : 'Load more';
  let shown = 0;
  const show = () => {
    if (replace) results.replaceChildren();
    for (const item of items.slice(shown, shown + 6)) results.appendChild(card(item));
    shown = Math.min(shown + 6, items.length);
    count.textContent = `${shown} of ${items.length} datasets`;
    if (replace) more.disabled = shown >= items.length;
    else more.hidden = shown >= items.length;
  };
  more.addEventListener('click', show);
  show();
  // A closed shadow root cannot be read by any page script but its own, and ScrapeDesk does not try.
  document.querySelector('footer-note').attachShadow({mode: 'closed'}).innerHTML = '<p>Closed component text</p>';
}, delay + 300);
"""
    return Response(script, media_type="text/javascript")


@router.get("/demo/components-detail.js")
def components_detail_script():
    script = COMPONENT_HELPERS % json.dumps(catalogue()) + """
const item = items.find(entry => entry.id === Number(location.pathname.split('/').pop()));
const root = document.querySelector('dataset-detail').attachShadow({mode: 'open'});
root.innerHTML = `<h2 class="name">${esc(item.title)}</h2><p class="description">${esc(item.description)}</p><fact-list></fact-list>`;
root.querySelector('fact-list').attachShadow({mode: 'open'}).innerHTML =
  `<dl><dt>Publisher</dt><dd class="publisher">${esc(item.publisher)}</dd>` +
  `<dt>Updated</dt><dd class="updated">${esc(item.updated)}</dd><dt>Licence</dt><dd class="licence">${esc(item.licence)}</dd></dl>`;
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
    body += f'<a class="location" href="/demo/directory/{identifier}/location">Location</a>'
    body += f'<script type="application/ld+json">{json_ld}</script>'
    return page(escape(match["name"]), body)


@router.get("/demo/directory/{identifier}/location")
def business_location(identifier: int):
    match = next((b for b in BUSINESSES if b["id"] == identifier), None)
    if not match:
        return PlainTextResponse("Not found", status_code=404)
    return page("Location", f'<p class="city">{escape(match["city"])}</p>')


def place_card(place: dict) -> str:
    """Only what the record has is written on the page, so a missing value is simply not there."""
    def span(css: str, key: str) -> str:
        return f'<span class="{css}">{escape(place[key])}</span> ' if place.get(key) else ""

    contact = ""
    if place.get("phone"):
        contact += f'<a class="phone" href="tel:{escape(place["phone"])}">{escape(place["phone"])}</a> '
    if place.get("email"):
        contact += f'<a class="email" href="mailto:{escape(place["email"])}">{escape(place["email"])}</a> '
    if place.get("website"):
        contact += f'<a class="website" href="{escape(place["website"])}">Website</a> '
    social = "".join(f'<li><a href="{escape(link)}">{escape(link.rsplit("/", 1)[-1])}</a></li>' for link in place.get("social", []))
    offer = span("product", "product") + span("price", "price") + span("rating", "rating")
    return (f'<article class="place"><h3 class="name">{escape(place["name"])}</h3>'
            f'<p>{span("industry", "industry")}{span("category", "category")}</p>'
            + (f'<p class="description">{escape(place["description"])}</p>' if place.get("description") else "")
            + f'<address>{span("street", "street")}{span("city", "city")}{span("state", "state")}'
              f'{span("zip", "zip")}{span("country", "country")}</address>'
            + (f'<p>{contact}</p>' if contact else "") + (f'<p>{offer}</p>' if offer else "")
            + (f'<ul class="social">{social}</ul>' if social else "") + "</article>")


@router.get("/demo/places")
def places():
    return page("Business listings", '<div class="listings">' + "".join(place_card(p) for p in PLACES) + "</div>")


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
    return PlainTextResponse("User-agent: *\nDisallow: /demo/private\nDisallow: /demo/data/private/\n")


# ---- More practice endpoints for the API milestone. Everything here only READS the demo data above; the keys
# and tokens are for this practice site only and are not secrets.
BEARER_TOKEN = "demo-bearer-token"
BASIC_USER, BASIC_PASSWORD = "demo", "demo-password"


def _bearer_ok(request: Request) -> bool:
    return request.headers.get("authorization") == f"Bearer {BEARER_TOKEN}"


def _basic_ok(request: Request) -> bool:
    expected = base64.b64encode(f"{BASIC_USER}:{BASIC_PASSWORD}".encode()).decode()
    return request.headers.get("authorization") == f"Basic {expected}"


@router.post("/demo/api/search")
async def search_api(request: Request):
    """A search the way many APIs take it: a JSON body with the query and the page number, and a bearer token."""
    if not _bearer_ok(request):
        return JSONResponse({"error": "Unauthorized. Send Authorization: Bearer <token>."}, status_code=401,
                            headers={"WWW-Authenticate": 'Bearer realm="demo"'})
    try:
        body = json.loads((await request.body()) or b"{}")
    except ValueError:
        return JSONResponse({"error": "The body must be JSON."}, status_code=400)
    query = str(body.get("query", "")).lower()
    page_number, page_size = int(body.get("page", 1)), int(body.get("page_size", 3))
    matches = [item for item in BUSINESSES if not query or query in " ".join(
        str(value) for value in (item["name"], item["category"], item["city"])).lower()]
    start = (page_number - 1) * page_size
    return JSONResponse({"query": query, "page": page_number, "total": len(matches),
                         "has_more": start + page_size < len(matches),
                         "hits": [{"id": item["id"], "name": item["name"], "category": item["category"],
                                   "city": item["city"]} for item in matches[start:start + page_size]]})


@router.get("/demo/api/basic")
def basic_api(request: Request):
    if not _basic_ok(request):
        return JSONResponse({"error": "Unauthorized."}, status_code=401,
                            headers={"WWW-Authenticate": 'Basic realm="demo"'})
    return JSONResponse({"results": BUSINESSES[:4]})


@router.get("/demo/api/echo")
def echo_api(request: Request):
    """Answers with the login it was given, the way some debugging endpoints do - to check that a person's own
    login is never shown back to them on screen."""
    return JSONResponse({"you_sent": {"authorization": request.headers.get("authorization", ""),
                                      "x-demo-key": request.headers.get("x-demo-key", "")},
                         "items": [{"id": 1, "note": f"hello {request.headers.get('authorization', '')}"},
                                   {"id": 2, "note": "second"}]})


@router.get("/demo/api/linked")
def linked_api(request: Request, page_number: int = 1, page_size: int = 3):
    """Pagination through the Link header (RFC 8288), the way GitHub's API does it."""
    start = (page_number - 1) * page_size
    results = BUSINESSES[start:start + page_size]
    headers = {}
    if start + page_size < len(BUSINESSES):
        headers["Link"] = f'<{request.url.include_query_params(page_number=page_number + 1)}>; rel="next"'
    return JSONResponse({"results": results}, headers=headers)


@router.get("/demo/api/nested")
def nested_api():
    """Awkward JSON on purpose: names with dashes, objects inside objects, lists inside lists."""
    companies = [{"id": item["id"], "business-name": item["name"], "contact": {"phone": item["phone"],
                  "email": item["email"]}, "location": {"city": item["city"], "address": item["address"]},
                  "tags": [item["category"], item["city"]]} for item in BUSINESSES]
    return JSONResponse({"data": {"company-list": companies}, "meta": {"total": len(companies), "source": "demo"}})


@router.get("/demo/embedded")
def embedded_page():
    """A page that hands its data to the page's script, the way many web shops and directories do."""
    data = {"props": {"pageProps": {"businesses": [{"id": item["id"], "name": item["name"], "city": item["city"]}
                                                   for item in BUSINESSES[:5]]}}}
    state = {"theme": "light", "cart": [1, 2, 3]}
    return page("Embedded data",
                f'<p>The list is in the page\'s data, not in its HTML.</p>'
                f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>'
                f'<script>window.__STATE__ = {json.dumps(state)};</script>')


# "Too many requests": the first call for a given `who` is refused with a Retry-After, the next one is answered.
_HITS: dict[str, int] = {}
_HITS_LOCK = threading.Lock()


@router.get("/demo/api/limited")
def limited_api(who: str = "anyone", wait: int = 1, times: int = 1):
    with _HITS_LOCK:
        _HITS[who] = _HITS.get(who, 0) + 1
        count = _HITS[who]
    if count <= times:
        return JSONResponse({"error": "Too many requests"}, status_code=429, headers={"Retry-After": str(wait)})
    return JSONResponse({"results": BUSINESSES[:2], "calls": count})


@router.get("/demo/api/limited-hits")
def limited_hits(who: str = "anyone"):
    with _HITS_LOCK:
        return {"calls": _HITS.get(who, 0)}


GRAPHQL_SCHEMA = build_schema("""
type Business { id: Int!  name: String!  category: String!  city: String!  phone: String!  email: String! }
type PageInfo { hasNextPage: Boolean!  endCursor: String }
type BusinessEdge { cursor: String!  node: Business! }
type BusinessConnection { totalCount: Int!  edges: [BusinessEdge!]!  pageInfo: PageInfo! }
type Query { businesses(first: Int = 3, after: String, city: String): BusinessConnection! }
type Mutation { clearBusinesses: Boolean }
""")
_MUTATIONS = {"count": 0}


class _GraphQLRoot:
    def businesses(self, info, first=3, after=None, city=None):
        items = [item for item in BUSINESSES if not city or item["city"].lower() == city.lower()]
        start = int(base64.b64decode(after).decode().removeprefix("cursor:")) + 1 if after else 0
        chosen = items[start:start + first]
        edges = [{"cursor": base64.b64encode(f"cursor:{start + index}".encode()).decode(), "node": item}
                 for index, item in enumerate(chosen)]
        return {"totalCount": len(items), "edges": edges,
                "pageInfo": {"hasNextPage": start + first < len(items),
                             "endCursor": edges[-1]["cursor"] if edges else None}}

    def clearBusinesses(self, info):  # noqa: N802 - GraphQL names are camelCase
        _MUTATIONS["count"] += 1  # a practice site never changes anything: it only counts that it was asked to
        return False


@router.post("/demo/graphql")
async def graphql_endpoint(request: Request):
    if request.headers.get("x-demo-key") != API_KEY:
        return JSONResponse({"errors": [{"message": "Unauthorized. Send X-Demo-Key."}]}, status_code=401)
    try:
        body = json.loads((await request.body()) or b"{}")
        result = graphql_sync(GRAPHQL_SCHEMA, body["query"], root_value=_GraphQLRoot(),
                              variable_values=body.get("variables") or None, operation_name=body.get("operationName"))
    except (ValueError, KeyError, TypeError):
        return JSONResponse({"errors": [{"message": "Send a JSON body with a query."}]}, status_code=400)
    return JSONResponse(result.formatted)


@router.get("/demo/graphql/mutations")
def graphql_mutations():
    """How many times anything asked this practice endpoint to change data (it never does)."""
    return {"count": _MUTATIONS["count"]}
