#!/usr/bin/env python3
"""Build the Netlify production site from the GitHub Pages mockups.

Mockup files at the repo root are left unchanged. Output goes to site/.
"""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from urllib.parse import urljoin, urlparse, urlunparse
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site"
DOMAIN = "https://www.superiorroofs.com"
PHONE_DISPLAY = "770-504-4652"
PHONE_TEL = "+17705044652"

CITIES = [
    "monroe",
    "loganville",
    "social-circle",
    "good-hope",
    "winder",
    "bethlehem",
    "between",
    "walnut-grove",
    "oxford",
    "marietta",
    "brookhaven",
    "acworth",
    "kennesaw",
    "woodstock",
    "roswell",
    "alpharetta",
    "cumming",
]

PAGE_DIRS = [
    "about",
    "certainteed",
    "chimney-cap-replacements",
    "commercial-tpo-roofing",
    "contact",
    "flat-roof-installation",
    "gutter-installation",
    "gutter-repairs",
    "gutter-services",
    "north-georgia",
    "reviews",
    "roof-cleaning-services",
    "roof-leak-repairs",
    "roof-maintenance",
    "roof-repair",
    "roof-replacement",
    "service-areas",
    "shingle-repair-and-replacement",
    "shingle-roofing",
    "skylights",
]

SKIP_ASSET_DIRS = {"img"}  # mockup chooser thumbnails

ATTR_RE = re.compile(
    r"""(?P<attr>\b(?:href|src|data-base|data-leak|action|poster)\s*=\s*)(?P<q>['"])(?P<val>.*?)(?P=q)""",
    re.I | re.S,
)
CSS_URL_RE = re.compile(r"""url\((['"]?)([^'")]+)\1\)""", re.I)
JS_REL_RE = re.compile(
    r"""(?P<q>['"])(?P<val>(?:\.\./)+(?:[^'"]+)|(?:\./)[^'"]+)(?P=q)"""
)


def production_path_for_source(rel: str) -> str:
    """Map a mockup repo-relative path to a production URL path."""
    rel = rel.replace("\\", "/").lstrip("/")
    if rel in ("", ".", "index.html", "option-a", "option-a/", "option-a/index.html"):
        return "/"
    if rel.startswith("option-a/"):
        rest = rel[len("option-a/") :]
        if rest in ("", "index.html"):
            return "/"
        return "/" + rest
    if rel.startswith("service-areas/"):
        rest = rel[len("service-areas/") :]
        city = rest.split("/")[0]
        if city in CITIES:
            tail = rest[len(city) :].lstrip("/")
            if tail in ("", "index.html"):
                return f"/{city}/"
            return f"/{city}/{tail}"
        if rest in ("", "index.html"):
            return "/service-areas/"
        return "/service-areas/" + rest
    if rel.endswith("/index.html"):
        return "/" + rel[: -len("index.html")]
    if rel.endswith(".html"):
        return "/" + rel
    if not rel.endswith("/") and "." not in Path(rel).name:
        return "/" + rel + "/"
    return "/" + rel


def rewrite_url(value: str, source_page: Path) -> str:
    raw = value.strip()
    if not raw or raw.startswith(("#", "mailto:", "tel:", "sms:", "javascript:", "data:")):
        return value
    parsed = urlparse(raw)
    if parsed.scheme in ("http", "https"):
        host = parsed.netloc.lower()
        if host.endswith("github.io") or "superior-roofing-mockups" in parsed.path:
            mapped = production_path_for_source(parsed.path.split("superior-roofing-mockups/")[-1])
            return DOMAIN + mapped
        return value
    if raw.startswith("//"):
        return value

    # Drop cache-busting query strings on internal URLs.
    path = parsed.path
    fragment = parsed.fragment
    query = parsed.query
    if query:
        kept = [p for p in query.split("&") if p and not p.startswith("v=")]
        query = "&".join(kept)

    if path.startswith("/"):
        resolved = path.lstrip("/")
    else:
        base = source_page.parent.relative_to(ROOT).as_posix()
        joined = urljoin(("" if base == "." else base + "/") , path)
        resolved = joined

    # Directory index handling
    if resolved.endswith("/"):
        resolved_key = resolved
    else:
        resolved_key = resolved

    prod = production_path_for_source(resolved_key)
    if fragment:
        prod += "#" + fragment
    if query:
        prod += ("&" if "?" in prod else "?") + query
    return prod


SCRIPT_SPLIT_RE = re.compile(r"(<script\b[^>]*>.*?</script>)", re.I | re.S)


def rewrite_markup(html: str, source_page: Path) -> str:
    def repl(m: re.Match) -> str:
        new_val = rewrite_url(m.group("val"), source_page)
        return f"{m.group('attr')}{m.group('q')}{new_val}{m.group('q')}"

    html = ATTR_RE.sub(repl, html)

    def css_repl(m: re.Match) -> str:
        return f"url({m.group(1)}{rewrite_url(m.group(2), source_page)}{m.group(1)})"

    return CSS_URL_RE.sub(css_repl, html)


def rewrite_scripts(html: str, source_page: Path) -> str:
    def js_repl(m: re.Match) -> str:
        val = m.group("val")
        if val.startswith(("http", "//", "tel:", "sms:")):
            return m.group(0)
        return f"{m.group('q')}{rewrite_url(val, source_page)}{m.group('q')}"

    parts = SCRIPT_SPLIT_RE.split(html)
    out = []
    for part in parts:
        if part.lower().startswith("<script"):
            out.append(JS_REL_RE.sub(js_repl, part))
        else:
            out.append(part)
    return "".join(out)


def rewrite_attrs(html: str, source_page: Path) -> str:
    parts = SCRIPT_SPLIT_RE.split(html)
    rebuilt = []
    for part in parts:
        if part.lower().startswith("<script"):
            rebuilt.append(part)
        else:
            rebuilt.append(rewrite_markup(part, source_page))
    html = "".join(rebuilt)
    return rewrite_scripts(html, source_page)


def strip_mockup(html: str) -> str:
    html = re.sub(r'<meta name="robots" content="noindex"\s*/?>', "", html, flags=re.I)
    html = re.sub(r'<div class="mock">.*?</div>', "", html, flags=re.I | re.S)
    html = re.sub(
        r'<span>Design mockup[^<]*</span>',
        "<span>315 Nunnally Ridge Ct, Monroe, GA 30655</span>",
        html,
    )
    html = html.replace("Demo of the chat widget. Final behavior to be confirmed.", "Chat with Harper, our AI assistant, 24/7.")
    html = re.sub(r"\?v=[^\"'\s>]+", "", html)
    html = html.replace("prepared by AmplifyEdge", "")
    html = html.replace("AmplifyEdge", "")
    return html


def drop_recent_projects(html: str) -> str:
    html = re.sub(
        r'<a\b[^>]*href="[^"]*recent-projects/?[^"]*"[^>]*>.*?</a>',
        "",
        html,
        flags=re.I | re.S,
    )
    html = re.sub(r"<li>\s*</li>", "", html)
    html = re.sub(
        r'<p style="margin-top:26px">\s*</p>',
        "",
        html,
    )
    return html


def remap_city_urls(html: str) -> str:
    for city in CITIES:
        html = html.replace(f"{DOMAIN}/service-areas/{city}/", f"{DOMAIN}/{city}/")
        html = html.replace(f"/service-areas/{city}/", f"/{city}/")
        html = html.replace(f"/service-areas/{city}", f"/{city}")
    return html


def enforce_phone(html: str) -> str:
    banned = [
        "(770) 415-8882",
        "770-415-8882",
        "7704158882",
        "770.415.8882",
        "+17704158882",
        "+1-770-415-8882",
        "770 415 8882",
    ]
    for b in banned:
        if b in html:
            html = html.replace(b, PHONE_DISPLAY)
    html = html.replace("tel:+17704158882", f"tel:{PHONE_TEL}")
    html = html.replace("sms:+17704158882", f"sms:{PHONE_TEL}")
    # Keep the confirmed live number consistent.
    html = html.replace("tel:7705044652", f"tel:{PHONE_TEL}")
    html = html.replace('telephone": "770-504-4652"', f'telephone": "{PHONE_DISPLAY}"')
    return html


GTM_ID = "GTM-W6F63ZLT"
CLARITY_ID = "t01ljkro4e"
GSC_TOKENS = [
    "e_IOc1qlnPgXQbqZTskCjrg95nTSxj1HC1_Ojmuh0zU",
    "W0Sek1uFr1F0Xo1LV5OQ3r642-nyMRUAm_iyZZfhglc",
]
BING_TOKEN = "D9C6E6173BDB4366148BE6E6C84AA0D3"

SHARE_TITLES = {
    "/": "Superior Roofing Company of Georgia",
    "/about/": "About Superior Roofing",
    "/certainteed/": "CertainTeed Roofing",
    "/chimney-cap-replacements/": "Chimney Cap Replacements",
    "/commercial-tpo-roofing/": "Commercial TPO Roofing",
    "/contact/": "Contact Superior Roofing",
    "/flat-roof-installation/": "Flat Roof Installation",
    "/gutter-installation/": "Gutter Installation",
    "/gutter-repairs/": "Gutter Repairs",
    "/gutter-services/": "Gutter Services",
    "/north-georgia/": "North Metro & Northern GA Roofing",
    "/reviews/": "Superior Roofing Reviews",
    "/roof-cleaning-services/": "Roof Cleaning Services",
    "/roof-leak-repairs/": "Roof Leak Repairs in Monroe, GA",
    "/roof-maintenance/": "Roof Maintenance in Monroe, GA",
    "/roof-repair/": "Roof Repair in Monroe, GA",
    "/roof-replacement/": "Roof Replacement in Monroe, GA",
    "/service-areas/": "Roofing Service Areas",
    "/shingle-repair-and-replacement/": "Shingle Repair and Replacement",
    "/shingle-roofing/": "Shingle Roofing",
    "/skylights/": "Skylight Installation and Repair",
}
for _city in CITIES:
    SHARE_TITLES[f"/{_city}/"] = _city.replace("-", " ").title() + ", GA Roofing"


def html_escape(value: str) -> str:
    return (
        value.replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def page_url_for_file(path: Path) -> str:
    rel = path.relative_to(OUT).as_posix()
    if rel == "index.html":
        return "/"
    if rel.endswith("/index.html"):
        return "/" + rel[: -len("index.html")]
    return "/" + rel


def og_slug(url_path: str) -> str:
    if url_path == "/":
        return "home"
    return url_path.strip("/").replace("/", "-")


def cover_crop(im, width: int, height: int):
    from PIL import Image

    src_w, src_h = im.size
    scale = max(width / src_w, height / src_h)
    new_size = (max(1, int(src_w * scale)), max(1, int(src_h * scale)))
    im = im.resize(new_size, Image.Resampling.LANCZOS)
    left = (im.width - width) // 2
    top = (im.height - height) // 2
    return im.crop((left, top, left + width, top + height))


def generate_og_image(photo: Path, title: str, dest: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont, ImageEnhance

    canvas = Image.new("RGB", (1200, 630), "#2d2e32")
    if photo.exists():
        hero = Image.open(photo).convert("RGB")
        hero = cover_crop(hero, 1200, 630)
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
        title_font = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf", 58)
        sub_font = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", 26)
    except OSError:
        title_font = ImageFont.load_default()
        sub_font = title_font
    # Wrap title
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
    y = 250
    for line in lines[:3]:
        draw.text((56, y), line, font=title_font, fill="#ffffff")
        y += 70
    draw.text((56, 540), "Superior Roofing Company of Georgia  ·  770-504-4652", font=sub_font, fill="#f1ebe1")
    dest.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(dest, "JPEG", quality=86, optimize=True)


def photo_for_page(html: str, url_path: str) -> Path:
    city = url_path.strip("/")
    if city in CITIES:
        city_photo = OUT / "assets" / "cities" / f"{city}.jpg"
        if city_photo.exists():
            return city_photo
    m = re.search(r'<img class="bg" src="(/assets/[^"]+)"', html)
    if m:
        return OUT / m.group(1).lstrip("/")
    return OUT / "assets" / "stone-house.jpg"


def tracking_head() -> str:
    gsc = "\n".join(
        f'<meta name="google-site-verification" content="{token}">' for token in GSC_TOKENS
    )
    return f"""<!-- tracking:start -->
{gsc}
<meta name="msvalidate.01" content="{BING_TOKEN}">
<script>(function(w,d,s,l,i){{w[l]=w[l]||[];w[l].push({{'gtm.start':
new Date().getTime(),event:'gtm.js'}});var f=d.getElementsByTagName(s)[0],
j=d.createElement(s),dl=l!='dataLayer'?'&l='+l:'';j.async=true;j.src=
'https://www.googletagmanager.com/gtm.js?id='+i+dl;f.parentNode.insertBefore(j,f);
}})(window,document,'script','dataLayer','{GTM_ID}');</script>
<script data-settings-id="on3Ow6ELasEgtN" id="usercentrics-cmp" src="https://web.cmp.usercentrics.eu/ui/loader.js" async></script>
<script src="https://privacy-proxy.usercentrics.eu/latest/uc-block.bundle.js"></script>
<script>(function(c,l,a,r,i,t,y){{
c[a]=c[a]||function(){{(c[a].q=c[a].q||[]).push(arguments)}};
t=l.createElement(r);t.async=1;t.src="https://www.clarity.ms/tag/"+i+"?ref=bwt";
y=l.getElementsByTagName(r)[0];y.parentNode.insertBefore(t,y);
}})(window, document, "clarity", "script", "{CLARITY_ID}");</script>
<!-- tracking:end -->
"""


def tracking_body(url_path: str = "/") -> str:
    roar_home = ""
    if url_path == "/":
        roar_home = '<script async src="https://roar.weamplifyai.com/embed/v7/175431810296847/3/9876543213315183"></script>\n'
    return (
        f'<!-- Google Tag Manager (noscript) -->\n'
        f'<noscript><iframe src="https://www.googletagmanager.com/ns.html?id={GTM_ID}" '
        f'height="0" width="0" style="display:none;visibility:hidden"></iframe></noscript>\n'
        f'<!-- End Google Tag Manager (noscript) -->\n'
        f'{roar_home}'
    )


def tracking_footer(url_path: str = "/") -> str:
    return """<script data-cfasync="false" src="https://cdn.seoplatform.io/injector.js?websiteId=26087"></script>
<script async src="https://roar.weamplifyai.com/embed/v7/175431810296847/15/98765432111515183"></script>
<script>!function(){var b=function(){window.__AudioEyeSiteHash="3e9050ce5d82c8328b03f17c2ad50666";window.__AudioEyeInstallSource="duda";var a=document.createElement("script");a.src="https://wsmcdn.audioeye.com/aem.js";a.type="text/javascript";a.setAttribute("async","");document.getElementsByTagName("body")[0].appendChild(a)};"complete"!==document.readyState?window.addEventListener("load",b):b();}();</script>
"""


def upsert_social_tags(html: str, url_path: str, title: str, description: str, image_url: str) -> str:
    tags = {
        "og:type": ('property', "website"),
        "og:site_name": ('property', "Superior Roofing Company of Georgia"),
        "og:title": ('property', title),
        "og:description": ('property', description),
        "og:url": ('property', DOMAIN + url_path),
        "og:image": ('property', image_url),
        "twitter:card": ('name', "summary_large_image"),
        "twitter:title": ('name', title),
        "twitter:description": ('name', description),
        "twitter:image": ('name', image_url),
    }
    for key, (attr, value) in tags.items():
        pattern = rf'<meta (?:property|name)="{re.escape(key)}" content="[^"]*">'
        replacement = f'<meta {attr}="{key}" content="{html_escape(value)}">'
        if re.search(pattern, html):
            html = re.sub(pattern, replacement, html, count=1)
        else:
            html = html.replace("</head>", replacement + "\n</head>", 1)
    if 'rel="canonical"' not in html:
        html = html.replace(
            "</head>",
            f'<link rel="canonical" href="{DOMAIN + url_path}">\n</head>',
            1,
        )
    return html


def apply_launch_head(html: str, url_path: str) -> str:
    title = SHARE_TITLES.get(url_path)
    if not title:
        m = re.search(r"<title>(.*?)</title>", html, re.I | re.S)
        title = re.sub(r"\s+", " ", m.group(1)).strip() if m else "Superior Roofing Company of Georgia"
        title = title.replace("&amp;", "&")
    desc_m = re.search(r'<meta name="description" content="([^"]*)"', html)
    description = desc_m.group(1) if desc_m else title
    description = description.replace("&amp;", "&")
    slug = og_slug(url_path)
    image_url = f"{DOMAIN}/assets/og/{slug}.jpg"
    html = upsert_social_tags(html, url_path, title, description, image_url)
    if "<!-- tracking:start -->" not in html:
        html = html.replace("<head>", "<head>\n" + tracking_head(), 1)
        html = re.sub(r"<body([^>]*)>", r"<body\1>\n" + tracking_body(url_path), html, count=1)
        if "audioeye.com/aem.js" not in html:
            html = html.replace("</body>", tracking_footer(url_path) + "</body>", 1)
    photo = photo_for_page(html, url_path)
    generate_og_image(photo, title, OUT / "assets" / "og" / f"{slug}.jpg")
    return html


def transform_html(html: str, source_page: Path) -> str:
    html = strip_mockup(html)
    html = rewrite_attrs(html, source_page)
    html = remap_city_urls(html)
    html = html.replace('data-base="/service-areas/"', 'data-base="/"')
    html = drop_recent_projects(html)
    html = enforce_phone(html)
    # Service Areas hub JS builds city links relative to /service-areas/.
    html = html.replace(
        """href="'+id+'/" """,
        """href="/'+id+'/" """,
    )
    html = html.replace(
        '''href="'+id+'/">View ''',
        '''href="/'+id+'/">View ''',
    )
    return html


def copy_assets() -> None:
    src = ROOT / "assets"
    dest = OUT / "assets"
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest, ignore=shutil.ignore_patterns("img"))


def write_page(source: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    html = source.read_text(encoding="utf-8")
    html = transform_html(html, source)
    html = apply_launch_head(html, page_url_for_file(dest))
    dest.write_text(html, encoding="utf-8")


def production_pages() -> list[tuple[str, Path]]:
    pages = [("/", OUT / "index.html")]
    for d in PAGE_DIRS:
        pages.append((f"/{d}/", OUT / d / "index.html"))
    for city in CITIES:
        pages.append((f"/{city}/", OUT / city / "index.html"))
    return pages


def write_sitemap() -> None:
    urls = [DOMAIN + path for path, _ in production_pages()]
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for url in urls:
        lines.append("  <url>")
        lines.append(f"    <loc>{escape(url)}</loc>")
        lines.append("  </url>")
    lines.append("</urlset>")
    (OUT / "sitemap.xml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_robots() -> None:
    (OUT / "robots.txt").write_text(
        "User-agent: *\nAllow: /\n\nSitemap: https://www.superiorroofs.com/sitemap.xml\n",
        encoding="utf-8",
    )


def blog_target(slug: str) -> str:
    s = slug.lower()
    rules = [
        (("gutter",), "/gutter-services/"),
        (("skylight",), "/skylights/"),
        (("chimney",), "/chimney-cap-replacements/"),
        (("tpo", "flat-roof", "flat roof", "commercial"), "/flat-roof-installation/"),
        (("leak",), "/roof-leak-repairs/"),
        (("shingle",), "/shingle-roofing/"),
        (("replace", "replacement", "new-roof", "reroof"), "/roof-replacement/"),
        (("repair",), "/roof-repair/"),
        (("mainten", "inspect", "clean", "moss", "winter", "spring", "storm", "hurricane"), "/roof-maintenance/"),
        (("estimate", "cost", "price", "budget"), "/contact/"),
        (("metal",), "/"),
    ]
    for keys, dest in rules:
        if any(k in s for k in keys):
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


def write_redirects() -> None:
    rules: list[tuple[str, str]] = []

    def add(src: str, dest: str) -> None:
        rules.append((src, dest))
        if src.endswith("/") and src != "/":
            rules.append((src[:-1], dest))
        elif not src.endswith("*") and src != "/":
            rules.append((src + "/", dest))

    # Mockup leftovers
    add("/option-a", "/")
    add("/option-a/*", "/")
    add("/option-b", "/")
    add("/option-b/*", "/")
    add("/option-c", "/")
    add("/option-c/*", "/")
    add("/recent-projects", "/")
    add("/recent-projects/*", "/")

    # Nested mockup city URLs -> production city URLs
    for city in CITIES:
        add(f"/service-areas/{city}", f"/{city}/")
        add(f"/service-areas/{city}/*", f"/{city}/")

    # Live Duda URLs
    mapping = {
        "/about-us": "/about/",
        "/areas-we-serve": "/service-areas/",
        "/shingle-roof/repair-replacement": "/shingle-repair-and-replacement/",
        "/roofing-services": "/roof-replacement/",
        "/privacy-policy": "/",
        "/terms-and-conditions": "/",
        "/terms-and-condition": "/",
        "/site-map": "/",
        "/site-search": "/",
        "/blog": "/",
        "/sandy-springs": "/service-areas/",
        "/covington": "/service-areas/",
        "/buckhead": "/brookhaven/",
        "/atlanta": "/service-areas/",
        "/dunwoody": "/service-areas/",
        "/lilburn": "/service-areas/",
        "/duluth": "/service-areas/",
        "/reviews": "/reviews/",
        "/contact": "/contact/",
        "/roof-repair": "/roof-repair/",
        "/roof-replacement": "/roof-replacement/",
        "/roof-leak-repairs": "/roof-leak-repairs/",
        "/shingle-roofing": "/shingle-roofing/",
        "/flat-roof-installation": "/flat-roof-installation/",
        "/commercial-tpo-roofing": "/commercial-tpo-roofing/",
        "/gutter-services": "/gutter-services/",
        "/gutter-installation": "/gutter-installation/",
        "/gutter-repairs": "/gutter-repairs/",
        "/roof-maintenance": "/roof-maintenance/",
        "/roof-cleaning-services": "/roof-cleaning-services/",
        "/chimney-cap-replacements": "/chimney-cap-replacements/",
        "/skylights": "/skylights/",
        "/alpharetta": "/alpharetta/",
        "/acworth": "/acworth/",
    }
    for src, dest in mapping.items():
        # Skip identity redirects that Netlify pretty URLs already handle,
        # except when the old URL had no trailing slash and we want a 301
        # onto the canonical trailing-slash path. Netlify pretty URLs already
        # add trailing slashes, so identity 301s can loop. Only emit when
        # the destination path differs.
        src_norm = src.rstrip("/") + "/"
        dest_norm = dest if dest.endswith("/") or dest == "/" else dest + "/"
        if src_norm != dest_norm:
            add(src, dest)

    sitemap_file = Path("/tmp/duda-sitemap.xml")
    if sitemap_file.exists():
        text = sitemap_file.read_text(encoding="utf-8", errors="ignore")
        locs = re.findall(r"<loc>\s*([^<]+)\s*</loc>", text)
        known_prefixes = (
            "/blog/",
        )
        for loc in locs:
            path = urlparse(loc.strip()).path or "/"
            if path in ("/", ""):
                continue
            slug = path.strip("/")
            if slug.startswith("blog/"):
                add("/" + slug, blog_target(slug))
                continue
            # Unmapped article-style URLs from the old Duda sitemap
            first = slug.split("/")[0]
            known_live = {
                "areas-we-serve",
                "reviews",
                "shingle-roof",
                "skylights",
                "roofing-services",
                "gutter-installation",
                "contact",
                "privacy-policy",
                "site-map",
                "blog",
                "roof-replacement",
                "site-search",
                "sandy-springs",
                "recent-projects",
                "covington",
                "roof-leak-repairs",
                "gutter-repairs",
                "buckhead",
                "atlanta",
                "shingle-roofing",
                "dunwoody",
                "roof-repair",
                "flat-roof-installation",
                "commercial-tpo-roofing",
                "gutter-services",
                "roof-maintenance",
                "alpharetta",
                "chimney-cap-replacements",
                "lilburn",
                "duluth",
                "roof-cleaning-services",
                "acworth",
                "about-us",
                "terms-and-conditions",
            }
            if first not in known_live and "/" not in slug:
                add("/" + slug, blog_target(slug))

    add("/blog/*", "/")
    add("/shingle-roof/*", "/shingle-repair-and-replacement/")

    # Deduplicate while preserving order
    seen = set()
    lines = [
        "# 301s from the current Duda site, mockup URLs, and dropped pages.",
        "# Path-level redirects only. Do not add host rules such as",
        "# https://superiorroofs.com/* -> https://www.superiorroofs.com/:splat.",
        "# Netlify's primary-domain setting handles apex and www.",
        "",
    ]
    for src, dest in rules:
        key = (src, dest)
        if key in seen:
            continue
        seen.add(key)
        lines.append(f"{src}  {dest}  301")
    (OUT / "_redirects").write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert_path_redirects(OUT / "_redirects")


def write_headers() -> None:
    # Host-specific _headers matching is not supported on Netlify.
    # Preview noindex is applied by netlify/edge-functions/preview-noindex.js
    # only when the request host ends with .netlify.app.
    (OUT / "_headers").write_text(
        "# Preview indexing is handled by the Edge Function preview-noindex,\n"
        "# which sets X-Robots-Tag: noindex only on *.netlify.app hosts.\n"
        "# Do not add a site-wide X-Robots-Tag here; that would also noindex\n"
        "# https://www.superiorroofs.com after DNS cutover.\n"
        "/*\n"
        "  X-Content-Type-Options: nosniff\n"
        "  Referrer-Policy: strict-origin-when-cross-origin\n",
        encoding="utf-8",
    )


def write_404() -> None:
    (OUT / "404.html").write_text(
        f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Page not found | Superior Roofing Company of Georgia</title>
<link rel="canonical" href="{DOMAIN}/404.html">
<meta name="robots" content="noindex">
<style>
body{{margin:0;font-family:Georgia,serif;background:#faf7f2;color:#2d2e32}}
main{{max-width:720px;margin:12vh auto;padding:0 24px}}
a{{color:#C11D42;font-weight:700}}
</style>
</head>
<body>
<main>
<h1>Page not found</h1>
<p>That page is not on this site. Call <a href="tel:{PHONE_TEL}">{PHONE_DISPLAY}</a> or go back to the <a href="/">homepage</a>.</p>
</main>
</body></html>
""",
        encoding="utf-8",
    )


def write_root_config() -> None:
    (ROOT / "netlify.toml").write_text(
        '''"$schema" = "https://open-api.netlify.com/netlify.schema.json"

[build]
  publish = "site"
  # Static production site. No build command: GitHub Pages mockups stay at the repo root.
  # Do not add apex/www host redirects here. Netlify's primary-domain setting
  # handles superiorroofs.com <-> www.superiorroofs.com. A forced host rule
  # causes a redirect loop. Path redirects live in site/_redirects.

[[edge_functions]]
  function = "preview-noindex"
  path = "/*"
''',
        encoding="utf-8",
    )
    edge_dir = ROOT / "netlify" / "edge-functions"
    edge_dir.mkdir(parents=True, exist_ok=True)
    (edge_dir / "preview-noindex.js").write_text(
        """// Keep Netlify preview hosts out of search until DNS points at this site.
// Custom domains such as www.superiorroofs.com are left indexable.
export default async (request, context) => {
  const response = await context.next();
  const host = new URL(request.url).hostname.toLowerCase();
  if (host === "netlify.app" || host.endsWith(".netlify.app")) {
    const headers = new Headers(response.headers);
    headers.set("X-Robots-Tag", "noindex, nofollow");
    return new Response(response.body, {
      status: response.status,
      statusText: response.statusText,
      headers,
    });
  }
  return response;
};

export const config = { path: "/*" };
""",
        encoding="utf-8",
    )
    gitignore = ROOT / ".gitignore"
    existing = gitignore.read_text(encoding="utf-8") if gitignore.exists() else ""
    if ".netlify" not in existing:
        gitignore.write_text((existing + ("\n" if existing and not existing.endswith("\n") else "") + ".netlify\n"), encoding="utf-8")


def apply_404_launch_tags() -> None:
    path = OUT / "404.html"
    html = path.read_text(encoding="utf-8")
    html = apply_launch_head(html, "/404.html")
    path.write_text(html, encoding="utf-8")


def write_og_manifest() -> None:
    rows = []
    for path in sorted(OUT.rglob("*.html")):
        text = path.read_text(encoding="utf-8")
        url_path = page_url_for_file(path)
        def grab(key):
            m = re.search(rf'<meta (?:property|name)="{re.escape(key)}" content="([^"]*)"', text)
            return m.group(1) if m else ""
        rows.append({
            "path": url_path,
            "og:title": grab("og:title"),
            "og:description": grab("og:description"),
            "og:url": grab("og:url"),
            "og:image": grab("og:image"),
            "og:type": grab("og:type"),
            "og:site_name": grab("og:site_name"),
            "twitter:card": grab("twitter:card"),
            "twitter:title": grab("twitter:title"),
            "twitter:description": grab("twitter:description"),
            "twitter:image": grab("twitter:image"),
        })
    (ROOT / "scripts" / "og-manifest.json").write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")


def verify() -> None:
    problems = []
    html_files = list(OUT.rglob("*.html"))
    if not html_files:
        raise SystemExit("No HTML written")
    banned_towns = ["Statham", "Bogart", "Watkinsville", "Athens", "Jefferson", "Cartersville"]
    banned_phone = ["415-8882", "4158882", "(770) 415"]
    for path in html_files:
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(OUT).as_posix()
        if path.name != "404.html":
            if 'content="noindex"' in text:
                problems.append(f"{rel}: leftover noindex")
        if GTM_ID not in text or "googletagmanager.com/ns.html?id=" + GTM_ID not in text:
            problems.append(f"{rel}: missing GTM")
        if CLARITY_ID not in text:
            problems.append(f"{rel}: missing Clarity")
        if "G-TRSKXEJDZ0" in text or "G-V1Y5JCCS4G" in text or "502373294" in text:
            problems.append(f"{rel}: standalone GA4 tag would double-count")
        for key in ("og:title", "og:description", "og:url", "og:image", "og:type", "og:site_name", "twitter:card", "twitter:title", "twitter:description", "twitter:image"):
            if f'"{key}"' not in text:
                problems.append(f"{rel}: missing {key}")
        og_image = re.search(r'<meta property="og:image" content="([^"]+)"', text)
        if og_image:
            img = og_image.group(1)
            if not img.startswith(DOMAIN + "/assets/og/"):
                problems.append(f"{rel}: og:image is not a production OG asset")
            local = OUT / img.replace(DOMAIN + "/", "")
            if not local.exists():
                problems.append(f"{rel}: missing OG file {local.name}")
            if "github.io" in text:
                problems.append(f"{rel}: github.io link")
            if "option-a" in text or "option-b" in text or "option-c" in text:
                problems.append(f"{rel}: mockup option link")
            if "recent-projects" in text:
                problems.append(f"{rel}: recent-projects leftover")
            if "Design mockup" in text or "not a live page" in text:
                problems.append(f"{rel}: mockup artifact")
            if "AmplifyEdge" in text:
                problems.append(f"{rel}: AmplifyEdge leftover")
            if PHONE_DISPLAY not in text and "404" not in rel:
                problems.append(f"{rel}: missing phone display")
        for town in banned_towns:
            if re.search(rf"\b{town}\b", text, re.I):
                problems.append(f"{rel}: banned town {town}")
        for p in banned_phone:
            if p in text:
                problems.append(f"{rel}: banned phone {p}")
        if re.search(r"metal roof coating", text, re.I):
            problems.append(f"{rel}: metal roof coatings")
        if re.search(r"\$[0-9]", text):
            problems.append(f"{rel}: pricing dollar amount")
        if re.search(r"metro[ -]?atlanta|atlanta metro|greater atlanta", text, re.I):
            problems.append(f"{rel}: banned Metro Atlanta phrasing")
    # Internal link check
    for path in html_files:
        text = path.read_text(encoding="utf-8")
        markup = SCRIPT_SPLIT_RE.sub("", text)
        for href in re.findall(r'''(?:href|src)=["']([^"']+)["']''', markup):
            if href.startswith(("http://", "https://", "tel:", "sms:", "mailto:", "#", "data:")):
                continue
            if href.startswith("//"):
                continue
            target = href.split("#")[0].split("?")[0]
            if not target:
                continue
            if not target.startswith("/"):
                problems.append(f"{path.relative_to(OUT)}: non-root internal URL {href}")
                continue
            fs = OUT / target.lstrip("/")
            if target.endswith("/"):
                fs = fs / "index.html"
            if not fs.exists():
                problems.append(f"{path.relative_to(OUT)}: broken {href}")
    sitemap = (OUT / "sitemap.xml").read_text(encoding="utf-8")
    if "recent-projects" in sitemap:
        problems.append("sitemap includes recent-projects")
    if problems:
        print("VERIFY FAIL")
        for p in problems:
            print(" -", p)
        raise SystemExit(1)
    print(f"VERIFY OK: {len(html_files)} HTML files")


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    copy_assets()
    write_page(ROOT / "option-a" / "index.html", OUT / "index.html")
    for d in PAGE_DIRS:
        write_page(ROOT / d / "index.html", OUT / d / "index.html")
    for city in CITIES:
        write_page(ROOT / "service-areas" / city / "index.html", OUT / city / "index.html")
    write_sitemap()
    write_robots()
    write_redirects()
    write_headers()
    write_404()
    apply_404_launch_tags()
    write_root_config()
    write_og_manifest()
    verify()
    pages = production_pages()
    print(json.dumps({"pages": [p for p, _ in pages], "count": len(pages)}, indent=2))


if __name__ == "__main__":
    main()
