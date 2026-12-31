#!/usr/bin/env python3
"""Post-process the production site: copy, forms, reviews widget, blogs, redirects."""
from __future__ import annotations

import html as html_lib
import json
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site"
DOMAIN = "https://www.superiorroofs.com"
PHONE = "770-504-4652"

FORM_HTML = """<form class="f" name="estimate-request" method="POST" data-netlify="true" netlify-honeypot="bot-field" action="/thank-you/">
   <input type="hidden" name="form-name" value="estimate-request">
   <input type="hidden" name="subject" value="Estimate request from superiorroofs.com">
   <input type="hidden" name="page" value="">
   <p class="hp" hidden><label>Leave blank<input name="bot-field" tabindex="-1" autocomplete="off"></label></p>
   <div class="f2"><label>Full name<input name="name" placeholder="Your name" required></label><label>Phone<input name="phone" placeholder="770-504-4652" required></label></div>
   <label>Email<input type="email" name="email" placeholder="you@email.com" required></label>
   <label>Address<input name="address" placeholder="Street address, city"></label>
   <label>How can we help?<textarea name="message" placeholder="Leak, repair, new roof…"></textarea></label>
   <button class="btn btn-red" style="justify-content:center" type="submit">Request my free estimate</button>
   <p class="form-status" hidden></p>
  </form>"""

FORM_JS = """<script>(function(){
document.querySelectorAll('form[name="estimate-request"]').forEach(function(form){
  var page=form.querySelector('input[name="page"]'); if(page) page.value=location.pathname;
  form.addEventListener('submit', function(ev){
    ev.preventDefault();
    var status=form.querySelector('.form-status');
    var body=new URLSearchParams(new FormData(form)).toString();
    fetch('/', {method:'POST', headers:{'Content-Type':'application/x-www-form-urlencoded'}, body:body})
      .then(function(res){ if(!res.ok) throw new Error('submit failed');
        window.dataLayer=window.dataLayer||[];
        window.dataLayer.push({event:'duda_form_success'});
        form.reset();
        if(status){status.hidden=false; status.textContent='Thank you. We received your request and will get back to you soon.';}
      })
      .catch(function(){ if(status){status.hidden=false; status.textContent='Sorry, the form could not be sent. Please call 770-504-4652.';} });
  });
});
})();</script>"""

EAST_CITIES = {
    "monroe", "loganville", "social-circle", "good-hope", "winder",
    "bethlehem", "between", "walnut-grove", "oxford",
}
NORTH_CITIES = {
    "marietta", "brookhaven", "acworth", "kennesaw",
    "woodstock", "roswell", "alpharetta", "cumming",
}

COPY_REPLACEMENTS = [
    ("Monroe, Metro Atlanta and North Georgia", "Monroe, GA, East Atlanta & Northern Atlanta"),
    ("Monroe, Metro Atlanta &amp; North Georgia", "Monroe, GA, East Atlanta &amp; Northern Atlanta"),
    ("Monroe, Metro Atlanta & North Georgia", "Monroe, GA, East Atlanta & Northern Atlanta"),
    ("Monroe &amp; Metro Atlanta", "Monroe, GA, East Atlanta &amp; Northern Atlanta"),
    ("Monroe & Metro Atlanta", "Monroe, GA, East Atlanta & Northern Atlanta"),
    ("Monroe &amp; Atlanta, GA", "Monroe, GA"),
    ("Monroe & Atlanta, GA", "Monroe, GA"),
    ("Monroe and Metro Atlanta", "Monroe, GA, East Atlanta & Northern Atlanta"),
    ("Recent projects", "Our Work"),
    ("Recent Projects", "Our Work"),
]


def rewrite_copy(html: str, page_key: str = "") -> str:
    for old, new in COPY_REPLACEMENTS:
        html = html.replace(old, new)
    if page_key in NORTH_CITIES:
        region = "Northern Atlanta"
    elif page_key in EAST_CITIES:
        region = "East Atlanta"
    else:
        region = "East & Northern Atlanta"
    html = re.sub(r"metro[ -]?atlanta|atlanta metro|greater atlanta", region, html, flags=re.I)
    html = html.replace("North Metro", "Northern Atlanta")
    html = html.replace("north Metro", "Northern Atlanta")
    html = html.replace("North metro", "Northern Atlanta")
    html = html.replace("north metro", "Northern Atlanta")
    html = re.sub(r"\bmetro area\b", "Northern Atlanta", html, flags=re.I)
    html = re.sub(r"\bMetro\b", "Northern Atlanta", html)
    html = re.sub(r"\bmetro\b", "Northern Atlanta", html)
    html = html.replace(
        "Superior Roofing Company of Georgia | Monroe, GA &amp; North Georgia",
        "Superior Roofing Company of Georgia | Monroe, GA Roofers Serving East &amp; Northern Atlanta",
    )
    html = html.replace(
        "Superior Roofing Company of Georgia | Monroe &amp; Metro Atlanta",
        "Superior Roofing Company of Georgia | Monroe, GA Roofers Serving East &amp; Northern Atlanta",
    )
    if page_key == "" or page_key == "index":
        html = re.sub(
            r"<title>.*?</title>",
            "<title>Superior Roofing Company of Georgia | Monroe, GA Roofers Serving East &amp; Northern Atlanta</title>",
            html,
            count=1,
            flags=re.S,
        )
        html = html.replace(
            'content="Superior Roofing Company of Georgia"',
            'content="Superior Roofing Company of Georgia | Monroe, GA Roofers Serving East &amp; Northern Atlanta"',
        )
    return html


def upgrade_forms(html: str) -> str:
    html = re.sub(
        r'<form class="f" onsubmit="return false">.*?</form>',
        FORM_HTML,
        html,
        flags=re.S,
    )
    if 'form[name="estimate-request"]' not in html and 'name="estimate-request"' in html:
        html = html.replace("</body>", FORM_JS + "</body>", 1)
    return html


def add_certainteed_reviews(html: str) -> str:
    if '<review-widget widget-id="widget-d2047763-67e6-41ce-8655-de3d5b5ea804">' in html:
        return html
    block = """<section id="reviews" class="alt">
 <div class="wrap">
  <div class="head"><span class="eyebrow">Google reviews</span><h2>Homeowners rate us 5.0 across 408 Google reviews.</h2><p>Rated 5.0 / 5 across 408 Google reviews, and 4.97 / 5 across 746 customer reviews on CertainTeed.</p></div>
  <div class="revwidget"><review-widget widget-id="widget-d2047763-67e6-41ce-8655-de3d5b5ea804"></review-widget></div>
 </div>
</section>
"""
    if 'id="reviews"' in html:
        html = html.replace(
            '</section>\n\n<section id="estimate">',
            '  <div class="wrap" style="margin-top:28px"><div class="revwidget"><review-widget widget-id="widget-d2047763-67e6-41ce-8655-de3d5b5ea804"></review-widget></div></div>\n</section>\n\n<section id="estimate">',
            1,
        )
    else:
        html = html.replace('<section id="estimate">', block + '<section id="estimate">', 1)
    if "review-widget-client" not in html:
        html = html.replace(
            "</body>",
            '<script src="https://cdn.apigateway.co/review-widget-client..prod/sdk.js" defer></script></body>',
            1,
        )
    return html


def add_blog_footer_link(html: str) -> str:
    if 'href="/blog/"' in html:
        return html
    return html.replace(
        '<li><a href="/reviews/">Reviews</a></li>',
        '<li><a href="/blog/">Blog</a></li><li><a href="/reviews/">Reviews</a></li>',
        1,
    )


def page_shell(title: str, description: str, canonical: str, body: str, og_image: str) -> str:
    # Reuse about page chrome.
    about = (OUT / "about" / "index.html").read_text(encoding="utf-8")
    # Replace title/meta roughly by swapping main content.
    html = about
    html = re.sub(r"<title>.*?</title>", f"<title>{html_lib.escape(title)}</title>", html, count=1, flags=re.S)
    html = re.sub(
        r'<meta name="description" content="[^"]*">',
        f'<meta name="description" content="{html_lib.escape(description)}">',
        html,
        count=1,
    )
    html = re.sub(r'<link rel="canonical" href="[^"]*">', f'<link rel="canonical" href="{canonical}">', html, count=1)
    for key, val in {
        "og:title": title,
        "og:description": description,
        "og:url": canonical,
        "og:image": og_image,
        "twitter:title": title,
        "twitter:description": description,
        "twitter:image": og_image,
    }.items():
        html = re.sub(
            rf'<meta (?:property|name)="{re.escape(key)}" content="[^"]*">',
            f'<meta {"property" if key.startswith("og:") else "name"}="{key}" content="{html_lib.escape(val)}">',
            html,
            count=1,
        )
    html = re.sub(
        r"<main id=\"top\">.*?</main>",
        lambda _m: f'<main id="top">\n{body}\n</main>',
        html,
        count=1,
        flags=re.S,
    )
    html = html.replace('aria-current="page"', "")
    return html


def fetch(url: str, timeout: int = 30) -> str | None:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 SuperiorRoofingLaunch/1.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
                text = data.decode("utf-8", "ignore")
                if "Temporarily Offline" in text or "Internet Archive: Temporarily Offline" in text:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                return text
        except Exception:
            time.sleep(1.2 * (attempt + 1))
    return None


def slugify_path(path: str) -> str:
    path = path.strip("/")
    path = re.sub(r"\.html?$", "", path, flags=re.I)
    parts = [p for p in path.split("/") if p]
    if not parts:
        return ""
    # dated blog URLs: blog/2015/april/slug
    if parts[0] == "blog" and len(parts) >= 4 and parts[1].isdigit():
        return parts[-1].strip("-")
    if parts[0] == "blog" and len(parts) >= 2:
        return parts[-1].strip("-")
    return parts[-1].strip("-").lower()


def extract_article(raw: str) -> tuple[str, str, str] | None:
    if not raw or "Wayback Machine" == (re.search(r"<title>(.*?)</title>", raw, re.I | re.S) or type("x", (), {"group": lambda *_: ""})()).group(1):
        pass
    title_m = re.search(r"<title>(.*?)</title>", raw, re.I | re.S)
    h1_m = re.search(r"<h1[^>]*>(.*?)</h1>", raw, re.I | re.S)
    title = ""
    if h1_m:
        title = re.sub("<[^>]+>", "", h1_m.group(1))
    elif title_m:
        title = re.sub("<[^>]+>", "", title_m.group(1))
    title = html_lib.unescape(re.sub(r"\s+", " ", title)).strip()
    title = re.sub(r"\s*[-|].*Superior Roofing.*$", "", title).strip() or title
    desc_m = re.search(r'<meta name="description" content="([^"]*)"', raw, re.I)
    description = html_lib.unescape(desc_m.group(1)).strip() if desc_m else title
    paras = []
    for p in re.findall(r"<p[^>]*>(.*?)</p>", raw, re.I | re.S):
        text = html_lib.unescape(re.sub("<[^>]+>", "", p))
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) < 50:
            continue
        if re.search(r"powered by wordpress|designed by elegant|cookie|privacy policy", text, re.I):
            continue
        paras.append(text)
    if len(paras) < 2 or not title:
        return None
    # standing rules
    body_text = " ".join(paras)
    if re.search(r"\$\s*\d", body_text):
        paras = [re.sub(r"\$\s*\d[\d,]*(?:\.\d+)?", "a free estimate", p) for p in paras]
    cleaned = []
    for p in paras:
        p = re.sub(r"metro[ -]?atlanta|atlanta metro|greater atlanta", "East & Northern Atlanta", p, flags=re.I)
        if re.search(r"\b(Statham|Bogart|Watkinsville|Athens|Jefferson|Cartersville)\b", p, re.I):
            continue
        if re.search(r"metal roof coating", p, re.I):
            continue
        cleaned.append(p)
    if len(cleaned) < 2:
        return None
    img = ""
    img_m = re.search(r'<meta property="og:image" content="([^"]+)"', raw, re.I)
    if img_m:
        img = img_m.group(1)
        img = re.sub(r"https://web.archive.org/web/\d+(?:im_|if_)?/", "", img)
    body = "".join(f"<p>{html_lib.escape(p)}</p>" for p in cleaned[:18])
    if img.startswith("http"):
        body = f'<p><img src="{html_lib.escape(img)}" alt="{html_lib.escape(title)}" loading="lazy"></p>' + body
    return title, description, body


def article_candidates() -> list[tuple[str, str, str]]:
    """Return (original_url, timestamp, slug)."""
    cdx_path = Path("/tmp/wb-cdx-ts.json")
    if not cdx_path.exists():
        return []
    data = json.loads(cdx_path.read_text())
    skip_ext = (".jpg", ".jpeg", ".png", ".gif", ".css", ".js", ".xml", ".txt", ".pdf", ".svg", ".ico", ".woff", ".php")
    skip_prefix = ("/core/", "/shared/", "/designs/", "/wp-", "/.well-known/", "/feed", "/comments", "/xmlrpc", "/cdn-cgi")
    out = []
    seen = set()
    for orig, ts, status in data[1:]:
        path = urlparse(orig).path or "/"
        low = path.lower()
        if low.endswith(skip_ext) or low.startswith(skip_prefix):
            continue
        if any(x in low for x in ["/tag/", "/category/", "/author/", "/page/", "/wp-content", "/wp-includes"]):
            continue
        slug = slugify_path(path)
        if not slug or slug in {"blog", "feed", "index"}:
            continue
        # keep article-like paths
        articleish = (
            "/blog/" in low
            or low.endswith(".html")
            or bool(re.search(r"(roof|shingle|gutter|skylight|chimney|leak|repair|replace)", slug))
        )
        if not articleish:
            continue
        if slug in seen:
            continue
        seen.add(slug)
        out.append((orig, ts, slug))
    return out


def migrate_blogs() -> list[dict]:
    candidates = article_candidates()
    migrated = []
    cache_dir = Path("/tmp/wb-articles")
    cache_dir.mkdir(parents=True, exist_ok=True)

    def work(item):
        orig, ts, slug = item
        cache = cache_dir / f"{slug}.html"
        raw = cache.read_text(encoding="utf-8", errors="ignore") if cache.exists() else None
        if not raw:
            url = f"https://web.archive.org/web/{ts}id_/{orig}"
            raw = fetch(url)
            if not raw:
                raw = fetch(f"https://web.archive.org/web/{ts}/{orig}")
            if raw:
                cache.write_text(raw, encoding="utf-8")
        extracted = extract_article(raw or "")
        return slug, orig, extracted

    results = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futs = [pool.submit(work, item) for item in candidates]
        for fut in as_completed(futs):
            results.append(fut.result())

    cards = []
    for slug, orig, extracted in sorted(results, key=lambda r: r[0]):
        if not extracted:
            continue
        title, description, body = extracted
        canonical = f"{DOMAIN}/blog/{slug}/"
        article_body = f"""
<nav class="crumb" aria-label="Breadcrumb"><div class="wrap"><a href="/">Home</a><span aria-hidden="true">/</span><a href="/blog/">Blog</a><span aria-hidden="true">/</span><span aria-current="page">{html_lib.escape(title)}</span></div></nav>
<section>
 <div class="wrap" style="max-width:820px">
  <span class="eyebrow">From the Superior Roofing blog</span>
  <h1>{html_lib.escape(title)}</h1>
  <div class="txt">{body}</div>
  <p style="margin-top:28px"><a class="btn btn-red" href="/contact/">Request a free estimate</a> <a class="btn btn-dark" href="tel:+17705044652">Call {PHONE}</a></p>
 </div>
</section>
"""
        dest = OUT / "blog" / slug / "index.html"
        dest.parent.mkdir(parents=True, exist_ok=True)
        og_name = f"blog-{slug}"
        generate_blog_og(title, OUT / "assets" / "og" / f"{og_name}.jpg")
        page = page_shell(title + " | Superior Roofing", description, canonical, article_body, f"{DOMAIN}/assets/og/{og_name}.jpg")
        dest.write_text(page, encoding="utf-8")
        migrated.append({"slug": slug, "title": title, "source": orig, "url": f"/blog/{slug}/"})
        cards.append(f'<li><a href="/blog/{slug}/">{html_lib.escape(title)}</a></li>')

    listing = "<section><div class=\"wrap\"><span class=\"eyebrow\">Roofing advice</span><h1>Superior Roofing blog</h1><p>Practical roofing articles for homeowners in Monroe, GA and North Georgia.</p><ul>" + "\n".join(cards) + "</ul></div></section>"
    blog_index = OUT / "blog" / "index.html"
    blog_index.parent.mkdir(parents=True, exist_ok=True)
    blog_index.write_text(
        page_shell(
            "Roofing Blog | Superior Roofing Company of Georgia",
            "Roofing articles from Superior Roofing Company of Georgia in Monroe, GA.",
            f"{DOMAIN}/blog/",
            listing,
            f"{DOMAIN}/assets/og/blog.jpg",
        ),
        encoding="utf-8",
    )
    (ROOT / "scripts" / "migrated-posts.json").write_text(json.dumps(migrated, indent=2) + "\n", encoding="utf-8")
    return migrated


def generate_blog_og(title: str, dest: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont, ImageEnhance

    photo = OUT / "assets" / "stone-house.jpg"
    canvas = Image.new("RGB", (1200, 630), "#2d2e32")
    if photo.exists():
        hero = Image.open(photo).convert("RGB")
        src_w, src_h = hero.size
        scale = max(1200 / src_w, 630 / src_h)
        hero = hero.resize((max(1, int(src_w * scale)), max(1, int(src_h * scale))), Image.Resampling.LANCZOS)
        left = (hero.width - 1200) // 2
        top = (hero.height - 630) // 2
        hero = hero.crop((left, top, left + 1200, top + 630))
        hero = ImageEnhance.Brightness(hero).enhance(0.72)
        canvas.paste(hero, (0, 0))
    overlay = Image.new("RGBA", (1200, 630), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for x in range(780):
        alpha = int(210 * (1 - x / 780))
        draw.line([(x, 0), (x, 630)], fill=(29, 29, 32, alpha))
    draw.rectangle((0, 0, 1200, 10), fill=(193, 29, 66, 255))
    draw.rectangle((0, 620, 1200, 630), fill=(193, 29, 66, 255))
    canvas = Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")
    draw = ImageDraw.Draw(canvas)
    logo_path = OUT / "assets" / "logo.png"
    if logo_path.exists():
        logo = Image.open(logo_path).convert("RGBA")
        logo.thumbnail((280, 92), Image.Resampling.LANCZOS)
        canvas.paste(logo, (56, 48), logo)
    try:
        title_font = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf", 48)
        sub_font = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", 26)
    except OSError:
        title_font = ImageFont.load_default()
        sub_font = title_font
    words = title.split()
    lines, current = [], ""
    for word in words:
        trial = (current + " " + word).strip()
        if draw.textlength(trial, font=title_font) <= 700:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    y = 230
    for line in lines[:4]:
        draw.text((56, y), line, font=title_font, fill="#ffffff")
        y += 58
    draw.text((56, 540), "Superior Roofing Company of Georgia  ·  770-504-4652", font=sub_font, fill="#f1ebe1")
    dest.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(dest, "JPEG", quality=82, optimize=True)


def write_thank_you() -> None:
    body = """<section><div class="wrap"><h1>Thank you</h1><p>We received your estimate request. Call 770-504-4652 if you need us sooner.</p><p><a class="btn btn-red" href="/">Back to the homepage</a></p></div></section>"""
    dest = OUT / "thank-you" / "index.html"
    dest.parent.mkdir(parents=True, exist_ok=True)
    html = page_shell(
        "Thank you | Superior Roofing Company of Georgia",
        "Thank you for contacting Superior Roofing Company of Georgia.",
        f"{DOMAIN}/thank-you/",
        body,
        f"{DOMAIN}/assets/og/thank-you.jpg",
    )
    html = html.replace("</head>", '<meta name="robots" content="noindex">\n</head>', 1)
    dest.write_text(html, encoding="utf-8")


def production_urls() -> list[str]:
    urls = []
    for path in sorted(OUT.rglob("index.html")):
        rel = path.relative_to(OUT).as_posix()
        if rel == "index.html":
            urls.append("/")
        else:
            urls.append("/" + rel[: -len("index.html")])
    return urls


def rewrite_sitemap() -> None:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for path in production_urls():
        if path == "/thank-you/":
            continue
        lines.append("  <url>")
        lines.append(f"    <loc>{DOMAIN}{path}</loc>")
        lines.append("  </url>")
    lines.append("</urlset>")
    (OUT / "sitemap.xml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def closest_dest(path: str, migrated_slugs: set[str]) -> str:
    slug = slugify_path(path)
    if slug in migrated_slugs:
        return f"/blog/{slug}/"
    low = path.lower()
    rules = [
        (("gutter",), "/gutter-services/"),
        (("skylight",), "/skylights/"),
        (("chimney",), "/chimney-cap-replacements/"),
        (("tpo", "flat"), "/flat-roof-installation/"),
        (("leak",), "/roof-leak-repairs/"),
        (("shingle",), "/shingle-roofing/"),
        (("replac", "new-roof"), "/roof-replacement/"),
        (("repair",), "/roof-repair/"),
        (("mainten", "inspect"), "/roof-maintenance/"),
        (("contact", "estimate"), "/contact/"),
        (("review", "testimonial"), "/reviews/"),
        (("about",), "/about/"),
        (("blog",), "/blog/"),
    ]
    for keys, dest in rules:
        if any(k in low for k in keys):
            return dest
    return "/"


def assert_path_redirects(path: Path) -> None:
    """Reject apex/www host redirects. Netlify primary-domain handles those."""
    problems = []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        raw = line.strip()
        if not raw or raw.startswith("#"):
            continue
        parts = raw.split()
        src = parts[0]
        dest = parts[1] if len(parts) > 1 else ""
        if src.startswith(("http://", "https://")) or dest.startswith(("http://", "https://")) or not src.startswith("/"):
            problems.append(f"{path}:{i}: host-level redirect is not allowed: {raw}")
    toml = ROOT / "netlify.toml"
    if toml.exists():
        for line in toml.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            if re.search(r'(from|to)\s*=\s*"https?://', stripped):
                problems.append("netlify.toml must not contain apex/www host redirects")
    if problems:
        raise SystemExit("\n".join(problems))


def rewrite_redirects(migrated: list[dict]) -> None:
    existing = (OUT / "_redirects").read_text(encoding="utf-8").splitlines()
    # Drop old blog catch-alls that sent posts to service pages or home; rebuilt below.
    kept = []
    for line in existing:
        if not line.strip() or line.startswith("#"):
            kept.append(line)
            continue
        src = line.split()[0]
        if src.startswith("/blog"):
            continue
        kept.append(line)

    migrated_slugs = {m["slug"] for m in migrated}
    rules = []

    def add(src: str, dest: str):
        if not src.startswith("/"):
            src = "/" + src
        rules.append((src, dest))
        if not src.endswith("/") and not src.endswith("*"):
            rules.append((src + "/", dest))

    add("/blog", "/blog/")
    for item in migrated:
        add(f"/blog/{item['slug']}", item["url"])
        add(f"/{item['slug']}", item["url"])
        add(f"/{item['slug']}.html", item["url"])

    # CDX paths
    cdx = Path("/tmp/wb-cdx-ts.json")
    if cdx.exists():
        data = json.loads(cdx.read_text())
        seen = set()
        for orig, ts, status in data[1:]:
            path = urlparse(orig).path or "/"
            if path in seen or path == "/":
                continue
            seen.add(path)
            low = path.lower()
            if any(low.endswith(ext) for ext in (".jpg", ".png", ".gif", ".css", ".js", ".xml", ".txt", ".pdf", ".svg", ".ico")):
                continue
            if low.startswith(("/core/", "/shared/", "/designs/", "/wp-", "/.well-known/")):
                continue
            dest = closest_dest(path, migrated_slugs)
            # Don't redirect a live production path onto itself.
            live = path if path.endswith("/") else path + "/"
            if live in production_urls() or path in production_urls():
                continue
            add(path, dest)

    # Current Duda sitemap leftovers
    sm = Path("/tmp/duda-sitemap.xml")
    if sm.exists():
        for loc in re.findall(r"<loc>\s*([^<]+)\s*</loc>", sm.read_text(errors="ignore")):
            path = urlparse(loc.strip()).path or "/"
            if path in ("/", ""):
                continue
            live = path if path.endswith("/") else path + "/"
            if live in production_urls():
                continue
            add(path, closest_dest(path, migrated_slugs))

    seen_rules = set()
    lines = kept + ["", "# Wayback and Duda article URLs"]
    for src, dest in rules:
        key = (src, dest)
        if key in seen_rules:
            continue
        seen_rules.add(key)
        lines.append(f"{src}  {dest}  301")
    (OUT / "_redirects").write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert_path_redirects(OUT / "_redirects")


def ensure_blog_og() -> None:
    src = OUT / "assets" / "og" / "home.jpg"
    dest = OUT / "assets" / "og" / "blog.jpg"
    if src.exists() and not dest.exists():
        dest.write_bytes(src.read_bytes())


def postprocess_html() -> None:
    for path in OUT.rglob("*.html"):
        html = path.read_text(encoding="utf-8")
        page_key = path.parent.name if path.name == "index.html" else path.stem
        if path.parent == OUT:
            page_key = "index"
        html = rewrite_copy(html, page_key)
        html = upgrade_forms(html)
        html = add_blog_footer_link(html)
        if path.parent.name == "certainteed":
            html = add_certainteed_reviews(html)
        path.write_text(html, encoding="utf-8")


def main() -> None:
    postprocess_html()
    ensure_blog_og()
    write_thank_you()
    migrated = migrate_blogs()
    # blog pages also need copy/form/footer pass
    postprocess_html()
    rewrite_sitemap()
    rewrite_redirects(migrated)
    assert_path_redirects(OUT / "_redirects")
    print(json.dumps({"migrated": len(migrated), "pages": len(production_urls())}, indent=2))


if __name__ == "__main__":
    main()
