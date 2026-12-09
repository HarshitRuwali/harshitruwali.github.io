#!/usr/bin/env python3
"""Fail when the site's SEO and answer-engine signals drift from the canonical domain.

Run from the repository root:  python3 tests/seo_check.py
Exits non-zero and lists every problem found.
"""
import json
import pathlib
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parent.parent
HANDLE = "sp00fexpl01t"
errors = []


def fail(msg):
    errors.append(msg)


def read(rel):
    p = ROOT / rel
    if not p.is_file():
        fail(f"{rel}: missing")
        return ""
    return p.read_text(encoding="utf-8")


def attr(html, pattern):
    m = re.search(pattern, html, re.I)
    return m.group(1) if m else None


def url_to_file(url, host):
    """Map https://host/path/ to the repo file that GitHub Pages serves for it."""
    m = re.match(rf"https://{re.escape(host)}(/[^?#]*)?$", url)
    if not m:
        return None
    path = (m.group(1) or "/").lstrip("/")
    if path == "" or path.endswith("/"):
        path += "index.html"
    return path


# 1. Canonical host comes from CNAME, the file GitHub Pages reads.
cname = read("CNAME").strip()
if not re.fullmatch(r"[a-z0-9.-]+\.[a-z]+", cname):
    fail(f"CNAME: expected one hostname, got {cname!r}")
base = f"https://{cname}/"

# 2. Every HTML page: no Tailwind CDN; indexable pages carry a canonical on the CNAME host.
html_files = sorted(p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*.html")
                    if "design/" not in p.relative_to(ROOT).as_posix())
noindex = set()
for rel in html_files:
    html = read(rel)
    if "cdn.tailwindcss.com" in html:
        fail(f"{rel}: still loads the Tailwind CDN script")
    robots = attr(html, r'<meta name="robots" content="([^"]+)"')
    if robots and "noindex" in robots:
        noindex.add(rel)
        continue
    canon = attr(html, r'<link rel="canonical" href="([^"]+)"')
    if not canon:
        fail(f"{rel}: no <link rel=canonical>")
    elif not canon.startswith(base):
        fail(f"{rel}: canonical {canon} is not on {base}")

# 3. Home page: handle in title and description, og:url matches canonical, Person JSON-LD.
home = read("index.html")
title = attr(home, r"<title>([^<]+)</title>") or ""
if HANDLE not in title:
    fail(f"index.html: <title> does not contain {HANDLE}: {title!r}")
desc = attr(home, r'<meta name="description" content="([^"]+)"') or ""
if HANDLE not in desc:
    fail("index.html: meta description does not contain the handle")
if attr(home, r'<link rel="canonical" href="([^"]+)"') != base:
    fail(f"index.html: canonical must be exactly {base}")
if attr(home, r'<meta property="og:url" content="([^"]+)"') != base:
    fail(f"index.html: og:url must be exactly {base}")
og_image = attr(home, r'<meta property="og:image" content="([^"]+)"')
if not og_image or not url_to_file(og_image, cname) or not (ROOT / url_to_file(og_image, cname)).is_file():
    fail(f"index.html: og:image {og_image!r} does not resolve to a file in the repo")

person = None
for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', home, re.S):
    try:
        data = json.loads(block)
    except json.JSONDecodeError as e:
        fail(f"index.html: JSON-LD does not parse: {e}")
        continue
    for node in data.get("@graph", [data]):
        if node.get("@type") == "Person":
            person = node
if not person:
    fail("index.html: no Person in JSON-LD")
else:
    alt = person.get("alternateName")
    alts = alt if isinstance(alt, list) else [alt]
    if HANDLE not in alts:
        fail(f"JSON-LD Person: alternateName must include {HANDLE}")
    if person.get("url") != base:
        fail(f"JSON-LD Person: url must be {base}")
    same = person.get("sameAs") or []
    if not same or any(not s.startswith("https://") for s in same):
        fail("JSON-LD Person: sameAs must be a non-empty list of https URLs")

# 4. robots.txt points at the sitemap on the canonical host.
robots_txt = read("robots.txt")
if f"Sitemap: {base}sitemap.xml" not in robots_txt:
    fail(f"robots.txt: missing 'Sitemap: {base}sitemap.xml'")
if re.search(r"^Disallow:\s*/\s*$", robots_txt, re.M):
    fail("robots.txt: disallows the whole site")

# 5. sitemap.xml: every URL is on the canonical host, exists, and is indexable.
try:
    tree = ET.fromstring(read("sitemap.xml") or "<x/>")
    locs = [e.text.strip() for e in tree.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
except ET.ParseError as e:
    fail(f"sitemap.xml: does not parse: {e}")
    locs = []
if base not in locs:
    fail(f"sitemap.xml: does not list {base}")
for loc in locs:
    f = url_to_file(loc, cname)
    if not f:
        fail(f"sitemap.xml: {loc} is not on {cname}")
    elif not (ROOT / f).is_file():
        fail(f"sitemap.xml: {loc} has no file {f}")
    elif f in noindex:
        fail(f"sitemap.xml: {loc} is marked noindex")

# 6. llms.txt: titled, and every link on the canonical host resolves to a file.
llms = read("llms.txt")
if llms and not llms.startswith("# "):
    fail("llms.txt: must start with an H1 ('# ')")
for url in re.findall(r"\((https://[^)\s]+)\)", llms):
    f = url_to_file(urllib.parse.unquote(url), cname)
    if f and not (ROOT / f).is_file():
        fail(f"llms.txt: {url} has no file {f}")

if errors:
    print(f"SEO check failed ({len(errors)} problem(s)):")
    for e in errors:
        print(f"  - {e}")
    sys.exit(1)
print(f"SEO check passed: canonical host {cname}, {len(html_files)} HTML pages, {len(locs)} sitemap URL(s).")
