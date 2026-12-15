"""Demo pages. Edit products.json (change a price) and run a scraper again to see "Changes"."""

import json
import os
from html import escape
from pathlib import Path

from fastapi import APIRouter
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
STYLE = """<style>
body{font-family:system-ui,sans-serif;max-width:900px;margin:32px auto;padding:0 16px;color:#1d2b28}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:16px}
.product-card{border:1px solid #d5ded9;border-radius:10px;padding:14px}
.product-card img{width:100%;height:110px;border-radius:6px}
.product-card h3{margin:10px 0 4px;font-size:1rem}.price{font-weight:700}
.category,.rating{color:#5d6f69;font-size:.85rem;margin-right:8px}
table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #d5ded9;padding:8px;text-align:left}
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
<li><a href="/demo/jobs">Job table</a></li>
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


@router.get("/demo/private")
def private():
    return page("Private", "<p>robots.txt asks scrapers not to load this page.</p>")


@router.get("/demo/blocked")
def blocked():
    return HTMLResponse("<title>Just a moment...</title><p>Verify you are human.</p>", status_code=403)


@router.get("/robots.txt")
def robots():
    return PlainTextResponse("User-agent: *\nDisallow: /demo/private\n")
