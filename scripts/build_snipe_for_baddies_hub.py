#!/usr/bin/env python3
"""Deterministic, stdlib-only generator for the Snipe for Baddies GAME_HUB on dressmakergame.com."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import re
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
TEXT_EXTS = {".css", ".js", ".json", ".html", ".svg", ".txt", ".xml"}

GA4_INLINE = """    window.dataLayer = window.dataLayer || [];
    function gtag(){dataLayer.push(arguments);}
    gtag('js', new Date());
    gtag('config', 'G-RVY53PS7NP');"""


def file_ver(rel_path: str) -> str:
    p = ROOT / rel_path.lstrip("/")
    if not p.exists():
        raise FileNotFoundError(f"Required static asset missing: {rel_path}")
    raw = p.read_bytes()
    if p.suffix.lower() in TEXT_EXTS:
        raw = raw.replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()[:8]


def img_dims(rel_path: str) -> tuple[int, int]:
    """Pure-stdlib PNG/WebP pixel dimension reader (zero third-party CI deps)."""
    p = ROOT / rel_path.lstrip("/")
    if not p.exists():
        raise FileNotFoundError(f"Required image asset missing: {rel_path}")
    data = p.read_bytes()
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        return struct.unpack(">II", data[16:24])
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) >= 30:
        chunk = data[12:16]
        if chunk == b"VP8X" and len(data) >= 30:
            w = 1 + int.from_bytes(data[24:27], "little")
            h = 1 + int.from_bytes(data[27:30], "little")
            return (w, h)
        if chunk == b"VP8 " and len(data) >= 30:
            w = struct.unpack("<H", data[26:28])[0] & 0x3FFF
            h = struct.unpack("<H", data[28:30])[0] & 0x3FFF
            return (w, h)
        if chunk == b"VP8L" and len(data) >= 25:
            bits = struct.unpack("<I", data[21:25])[0]
            w = (bits & 0x3FFF) + 1
            h = ((bits >> 14) & 0x3FFF) + 1
            return (w, h)
    raise ValueError(f"Unsupported image format: {rel_path}")


def parse_iso_end(value: str) -> dt.datetime:
    cleaned = value.replace("Z", "+00:00")
    if len(cleaned) == 10:
        cleaned += "T23:59:59+00:00"
    parsed = dt.datetime.fromisoformat(cleaned)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed


def parse_iso_start(value: str) -> dt.datetime:
    cleaned = value.replace("Z", "+00:00")
    if len(cleaned) == 10:
        cleaned += "T00:00:00+00:00"
    parsed = dt.datetime.fromisoformat(cleaned)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed


def is_active_as_of(entry: dict, ref_dt: dt.datetime) -> bool:
    added = entry.get("added")
    if added and parse_iso_start(added) > ref_dt:
        return False
    exp = entry.get("expires_at")
    if exp:
        return ref_dt < parse_iso_end(exp)
    return entry.get("status") == "active"


def is_review_overdue(codes_cfg: dict, ref_dt: dt.datetime) -> bool:
    rb = codes_cfg.get("review_by")
    if not rb:
        return False
    return ref_dt > parse_iso_end(rb)


def split_codes(codes_cfg: dict, ref_dt: dt.datetime) -> tuple[list[dict], list[dict]]:
    active, expired = [], []
    for item in codes_cfg["codes"]:
        if is_active_as_of(item, ref_dt):
            active.append(item)
        else:
            added = item.get("added")
            if not added or parse_iso_start(added) <= ref_dt:
                expired.append(item)
    return active, expired


def json_ld_script(obj: dict) -> str:
    body = json.dumps(obj, ensure_ascii=False, indent=2).replace("<", "\\u003c")
    return f'  <script type="application/ld+json">\n{body}\n  </script>'


def render_faq_section(faqs: list[dict], heading: str = "Frequently Asked Questions") -> tuple[str, str]:
    items_html = []
    ld_entities = []
    for item in faqs:
        q = item["q"]
        a = item["a"]
        items_html.append(
            "      <details>\n"
            f"        <summary>{html.escape(q)}</summary>\n"
            f"        <p>{html.escape(a)}</p>\n"
            "      </details>"
        )
        ld_entities.append(
            {
                "@type": "Question",
                "name": q,
                "acceptedAnswer": {"@type": "Answer", "text": a},
            }
        )
    sec = (
        '  <section id="faq" class="sfb-section">\n'
        f"    <h2>{html.escape(heading)}</h2>\n"
        '    <div class="sfb-faq-list">\n'
        + "\n".join(items_html)
        + "\n    </div>\n"
        "  </section>"
    )
    ld = json_ld_script(
        {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": ld_entities,
        }
    )
    return sec, ld


def render_breadcrumbs(site_origin: str, page_url: str, items: list[tuple[str, str | None]]) -> tuple[str, str]:
    parts = []
    ld_list = []
    for idx, (label, href) in enumerate(items, 1):
        cls = ' class="sfb-crumb-mid"' if 1 < idx < len(items) else ""
        if href:
            parts.append(f'<a{cls} href="{html.escape(href)}">{html.escape(label)}</a>')
            full = site_origin + href if href.startswith("/") else href
        else:
            parts.append(f'<span aria-current="page">{html.escape(label)}</span>')
            full = site_origin + page_url
        if idx < len(items):
            sep_cls = ' class="sfb-crumb-mid"' if idx > 1 else ""
            parts.append(f'<span{sep_cls} aria-hidden="true">&rsaquo;</span>')
        ld_item = {"@type": "ListItem", "position": idx, "name": label}
        if href:
            ld_item["item"] = full
        ld_list.append(ld_item)
    nav_html = '  <nav class="sfb-crumb" aria-label="Breadcrumb">' + " ".join(parts) + "</nav>"
    ld = json_ld_script(
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": ld_list,
        }
    )
    return nav_html, ld


def render_header(pages_cfg: dict, current_slug: str) -> str:
    wide_links = []
    mob_links = []
    for item in pages_cfg["nav"]:
        cur = ' aria-current="page"' if item["slug"] == current_slug else ""
        link = f'<a href="{html.escape(item["href"])}"{cur}>{html.escape(item["label"])}</a>'
        wide_links.append(link)
        mob_links.append(link)
    badge_ver = file_ver("/assets/snipe-for-baddies/icons/hub-badge.webp")
    return (
        '<header class="sfb-header">\n'
        '  <div class="sfb-header-inner">\n'
        '    <a class="sfb-brand" href="/snipe-for-baddies/" aria-label="Snipe for Baddies Guide home">\n'
        f'      <img src="/assets/snipe-for-baddies/icons/hub-badge.webp?v={badge_ver}" alt="" width="36" height="36">\n'
        '      <span>Snipe for Baddies<span class="sfb-brand-sub">Roblox Guide &amp; Wiki</span></span>\n'
        '    </a>\n'
        '    <nav class="sfb-nav-wide" aria-label="Snipe for Baddies sections">\n'
        "      " + "\n      ".join(wide_links) + "\n"
        "    </nav>\n"
        '    <details class="sfb-nav-mobile">\n'
        "      <summary>Menu</summary>\n"
        '      <nav class="sfb-nav-mobile-panel" aria-label="Mobile sections">\n'
        "        " + "\n        ".join(mob_links) + "\n"
        "      </nav>\n"
        "    </details>\n"
        "  </div>\n"
        "</header>"
    )


def render_footer(pages_cfg: dict) -> str:
    ft = pages_cfg["footer"]
    year = pages_cfg["updated"][:4]
    cols_html = []
    for col in ft["columns"]:
        lis = "\n".join(
            f'          <li><a href="{html.escape(l["href"])}">{html.escape(l["label"])}</a></li>'
            for l in col["links"]
        )
        cols_html.append(
            f'      <nav class="sfb-footer-col" aria-label="{html.escape(col["heading"])}">\n'
            f'        <h2 class="sfb-footer-h">{html.escape(col["heading"])}</h2>\n'
            f"        <ul>\n{lis}\n        </ul>\n"
            "      </nav>"
        )
    recent_lis = "\n".join(
        f'          <li><a href="{html.escape(u["href"])}">{html.escape(u["title"])}</a></li>'
        for u in pages_cfg["latest_updates"][:3]
    )
    off_lis = "\n".join(
        f'          <li><a href="{html.escape(o["href"])}" target="_blank" rel="noopener noreferrer">{html.escape(o["label"])}</a></li>'
        for o in ft["official"]
    )
    info_links = "\n".join(
        f'        <a href="{html.escape(i["href"])}">{html.escape(i["label"])}</a>'
        for i in ft["info"]
    )
    return (
        '<footer class="sfb-footer">\n'
        '  <div class="sfb-footer-inner">\n'
        '    <div class="sfb-footer-grid">\n'
        '      <div class="sfb-footer-brand">\n'
        '        <h2 class="sfb-footer-name">Snipe for Baddies Guide</h2>\n'
        f'        <p>{html.escape(ft["tagline"])}</p>\n'
        f'        <p>{html.escape(ft["disclaimer"])}</p>\n'
        f'        <p>Current version: {html.escape(pages_cfg["version_label"])} &middot; Updated {html.escape(pages_cfg["updated"])}</p>\n'
        "      </div>\n"
        + "\n".join(cols_html)
        + "\n"
        '      <nav class="sfb-footer-col" aria-label="Latest updates and official links">\n'
        '        <h2 class="sfb-footer-h">Latest &amp; Official</h2>\n'
        "        <ul>\n"
        + recent_lis
        + "\n"
        + off_lis
        + "\n        </ul>\n"
        "      </nav>\n"
        "    </div>\n"
        '    <div class="sfb-footer-bottom">\n'
        f'      <span>&copy; {year} DressmakerGame.com &middot; Unofficial fan guide</span>\n'
        '      <div class="sfb-footer-info">\n'
        + info_links
        + "\n      </div>\n"
        "    </div>\n"
        "  </div>\n"
        "</footer>"
    )


def render_related(pages_cfg: dict, related_slugs: list[str]) -> str:
    if not related_slugs:
        return ""
    by_slug = {p["slug"]: p for p in pages_cfg["pages"]}
    icon_map = {
        "hub": "/assets/snipe-for-baddies/icons/hub-badge.webp",
        "codes": "/assets/snipe-for-baddies/icons/gp-x2-cash.webp",
        "how-to-play": "/assets/snipe-for-baddies/icons/badge-rookie-baddie.webp",
        "zones-and-updates": "/assets/snipe-for-baddies/icons/zone-doki-doki.webp",
        "gamepasses-and-upgrades": "/assets/snipe-for-baddies/icons/gp-luck-x4.webp",
    }
    label_map = {
        "hub": ("Snipe for Baddies Hub", "Overview, live status, and quick task index."),
        "codes": ("Active Redeem Codes", "Copy all working Update 4 codes and Shop steps."),
        "how-to-play": ("How to Play Guide", "Range dummies, Luck Dice, base upgrades, and weather."),
        "zones-and-updates": ("Zones, Secrets & Badges", "All 16+1 zones, 3 lobby secrets, and 6 Roblox badges."),
        "gamepasses-and-upgrades": ("Gamepasses & Gun Upgrades", "6-pass Robux calculator (1,624 R$) and F2P path."),
    }
    cards = []
    for sl in related_slugs:
        p = by_slug[sl]
        ic = icon_map[sl]
        v = file_ver(ic)
        title, sub = label_map[sl]
        cards.append(
            f'      <a class="sfb-related-card" href="{html.escape(p["url"])}">\n'
            f'        <img class="sfb-icon-slot" src="{ic}?v={v}" alt="" width="44" height="44" loading="lazy" decoding="async">\n'
            f"        <div><strong>{html.escape(title)}</strong><span>{html.escape(sub)}</span></div>\n"
            "      </a>"
        )
    return (
        '  <section id="related-guides" class="sfb-section">\n'
        "    <h2>Next Snipe for Baddies Guides</h2>\n"
        '    <div class="sfb-related-grid">\n'
        + "\n".join(cards)
        + "\n    </div>\n"
        "  </section>"
    )


def render_figure(rel_img: str, alt: str, caption: str | None = None, eager: bool = False) -> str:
    w, h = img_dims(rel_img)
    v = file_ver(rel_img)
    load_attr = "" if eager else ' loading="lazy"'
    cap = f"\n    <figcaption>{html.escape(caption)}</figcaption>" if caption else ""
    return (
        '  <figure class="sfb-figure">\n'
        f'    <img src="{rel_img}?v={v}" alt="{html.escape(alt, quote=True)}" width="{w}" height="{h}"{load_attr} decoding="async">{cap}\n'
        "  </figure>"
    )


def render_shell(
    pages_cfg: dict,
    page: dict,
    body_html: str,
    *,
    og_image: str,
    extra_css: list[str] | None = None,
    extra_js: list[str] | None = None,
    extra_ld: list[str] | None = None,
    body_class_extra: str = "snipe-for-baddies-guide",
) -> str:
    origin = pages_cfg["site_origin"]
    canonical = origin + page["url"]
    theme_v = file_ver("/assets/snipe-for-baddies/theme.css")
    css_tags = [f'  <link rel="stylesheet" href="/assets/snipe-for-baddies/theme.css?v={theme_v}">']
    for c in extra_css or []:
        cv = file_ver(c)
        css_tags.append(f'  <link rel="stylesheet" href="{c}?v={cv}">')

    adsense_tag = ""
    if not page.get("trust"):
        adsense_tag = '  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-8830315294299920" crossorigin="anonymous"></script>\n'

    js_tags = []
    for j in extra_js or []:
        jv = file_ver(j)
        js_tags.append(f'  <script defer src="{j}?v={jv}"></script>')

    ld_blocks = "\n".join(extra_ld or [])
    header_html = render_header(pages_cfg, page["slug"])
    footer_html = render_footer(pages_cfg)

    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1.0">\n'
        f'  <title>{html.escape(page["title"])}</title>\n'
        f'  <meta name="description" content="{html.escape(page["description"], quote=True)}">\n'
        f'  <link rel="canonical" href="{html.escape(canonical, quote=True)}">\n'
        '  <meta name="robots" content="index, follow">\n'
        f'  <meta property="og:title" content="{html.escape(page["title"], quote=True)}">\n'
        f'  <meta property="og:description" content="{html.escape(page["description"], quote=True)}">\n'
        '  <meta property="og:type" content="article">\n'
        f'  <meta property="og:url" content="{html.escape(canonical, quote=True)}">\n'
        f'  <meta property="og:image" content="{origin}{og_image}">\n'
        '  <meta name="twitter:card" content="summary_large_image">\n'
        '  <link rel="icon" href="/favicon.ico">\n'
        '  <link rel="apple-touch-icon" href="/apple-touch-icon.png">\n'
        '  <script defer src="https://stats.megabonk.org/script.js" data-website-id="70babeba-7de2-44a5-a72a-a0d9ac469573"></script>\n'
        '  <script async src="https://www.googletagmanager.com/gtag/js?id=G-RVY53PS7NP"></script>\n'
        f"  <script>\n{GA4_INLINE}\n  </script>\n"
        f"{adsense_tag}"
        + "\n".join(css_tags)
        + "\n"
        + (ld_blocks + "\n" if ld_blocks else "")
        + "</head>\n"
        f'<body class="snipe-for-baddies-theme {body_class_extra}" data-format="{html.escape(page["format"])}">\n'
        '  <a class="sfb-skip" href="#main-content">Skip to main content</a>\n'
        f"{header_html}\n"
        f"{body_html}\n"
        f"{footer_html}\n"
        + ("\n".join(js_tags) + "\n" if js_tags else "")
        + "</body>\n"
        "</html>\n"
    )


def build_hub(pages_cfg: dict, codes_cfg: dict, zones_cfg: dict, gp_cfg: dict, ref_dt: dt.datetime) -> str:
    page = next(p for p in pages_cfg["pages"] if p["slug"] == "hub")
    active_codes, _ = split_codes(codes_cfg, ref_dt)
    hero_img = "/assets/snipe-for-baddies/promo/hero-snipe-baddies.webp"
    hw, hh = img_dims(hero_img)
    hv = file_ver(hero_img)
    metrics = zones_cfg["snapshot_metrics"]

    ref_date = ref_dt.date().isoformat()
    data_updated = codes_cfg["updated"]
    display_date = ref_date if ref_date <= data_updated else data_updated
    overdue = is_review_overdue(codes_cfg, ref_dt)
    if active_codes:
        mini_btns = "\n".join(
            f'            <span class="sfb-mini-code-chip" data-code-wrap><code data-code-text>{html.escape(c["code"])}</code><button type="button" class="sfb-mini-code-btn" data-copy-code="{html.escape(c["code"])}" aria-label="Copy {html.escape(c["code"])}">Copy</button></span>'
            for c in active_codes
        )
        codes_head_lbl = (
            f"{len(active_codes)} Listed Codes (re-check due after {codes_cfg['review_by']})"
            if overdue
            else f"{len(active_codes)} Active Codes as of {display_date}"
        )
    else:
        mini_btns = f'            <span>No active codes listed as of {html.escape(display_date)}.</span>'
        codes_head_lbl = f"0 Active Codes as of {display_date}"

    lead_cards = []
    sub_cards = []
    for c in pages_cfg["hub_cards"]:
        iv = file_ver(c["icon"])
        card_html = (
            f'      <a class="sfb-entry-card" href="{html.escape(c["href"])}">\n'
            '        <div class="sfb-entry-card-top">\n'
            f'          <img src="{c["icon"]}?v={iv}" alt="" width="52" height="52" loading="lazy" decoding="async">\n'
            f'          <h3>{html.escape(c["title"])}</h3>\n'
            "        </div>\n"
            f'        <p>{html.escape(c["summary"])}</p>\n'
            f'        <span class="sfb-entry-cta">{html.escape(c["cta"])} &rarr;</span>\n'
            "      </a>"
        )
        if c["tier"] == "lead":
            lead_cards.append(card_html)
        else:
            sub_cards.append(card_html)

    badge_cards = []
    for b in zones_cfg["badges"]:
        bv = file_ver(b["icon"])
        badge_cards.append(
            '      <div class="sfb-badge-card">\n'
            f'        <img src="{b["icon"]}?v={bv}" alt="" width="56" height="56" loading="lazy" decoding="async">\n'
            '        <div class="sfb-badge-info">\n'
            f'          <strong>{html.escape(b["name"])}</strong>\n'
            f'          <span>{html.escape(b["requirement"])}</span>\n'
            f'          <span class="sfb-badge-stat">{b["awarded_total"]:,} total &middot; +{b["awarded_24h"]:,} in 24h</span>\n'
            "        </div>\n"
            "      </div>"
        )

    update_cards = []
    for u in pages_cfg["latest_updates"]:
        uw, uh = img_dims(u["image"])
        uv = file_ver(u["image"])
        update_cards.append(
            f'      <a class="sfb-update-card" href="{html.escape(u["href"])}">\n'
            f'        <img src="{u["image"]}?v={uv}" alt="{html.escape(u["alt"], quote=True)}" width="{uw}" height="{uh}" loading="lazy" decoding="async">\n'
            '        <div class="sfb-update-body">\n'
            f'          <span class="sfb-update-date">{html.escape(u["date"])}</span>\n'
            f'          <h3>{html.escape(u["title"])}</h3>\n'
            f'          <p>{html.escape(u["summary"])}</p>\n'
            "        </div>\n"
            "      </a>"
        )

    faqs = [
        {
            "q": "What are the active Snipe for Baddies codes right now?",
            "a": (
                f"There are {len(active_codes)} codes last checked on {display_date} (scheduled re-check due after {codes_cfg['review_by']}): "
                + ", ".join(c["code"] for c in active_codes)
                + ". Open the Shop menu on the left side of the screen, scroll to the bottom Codes box, enter a code, and press REDEEM."
                if (active_codes and overdue)
                else (
                    f"There are {len(active_codes)} active codes listed as of {display_date}: "
                    + ", ".join(c["code"] for c in active_codes)
                    + ". Open the Shop menu on the left side of the screen, scroll to the bottom Codes box, enter a code, and press REDEEM."
                    if active_codes
                    else f"No active codes are confirmed as of {display_date}. Check the Codes page for the latest developer drops."
                )
            ),
        },
        {
            "q": "How many zones are in Snipe for Baddies?",
            "a": f"There are {zones_cfg['live_zone_count']} live zones as of Update 4 (10 launch biomes from Farm to Dino plus Volcano, Sakura, Robot City, Kingdom, Myth, and Fruit), with a 17th zone (Doki Doki) scheduled for January 2, 2027 at 19:00 UTC.",
        },
        {
            "q": "Is Snipe for Baddies the same game as Roblox Baddies?",
            "a": "No. Snipe for Baddies is a sniper collection tycoon by husco2_mm2 where you roll Luck Dice and build a passive-income base. Roblox Baddies is a separate street-fighting game with melee weapons like spiked purses and knuckles.",
        },
        {
            "q": "How do you get rarer baddies and mutations?",
            "a": "Train your Range on the dummy to unlock higher zones, buy better snipers from the Gun Shop to roll more Luck Dice per shot, hunt during weather events like Golden Hour or Starfall, and save Lucky Snipes for guaranteed Gold-or-better huge catches.",
        },
        {
            "q": "What is the best first Gamepass to buy in Snipe for Baddies?",
            "a": f"Start with x2 Cash (129 R$) and x2 Range (149 R$) for 278 R$ total. All 6 official gamepasses add up to {gp_cfg['total_all_passes_robux']:,} R$, and better free in-game snipers cover early luck needs before buying Luck x2 or Luck x4.",
        },
        {
            "q": "How do you get the limited Noelle baddie?",
            "a": "Noelle is listed in the official experience description as a limited Christmas baddie capped at 2,000 copies ever. Once all 2,000 copies are claimed, only standard biome baddies, Mystery silhouettes, and upcoming event zones remain obtainable.",
        },
    ]
    faq_html, faq_ld = render_faq_section(faqs, "Snipe for Baddies Frequently Asked Questions")

    web_ld = json_ld_script(
        {
            "@context": "https://schema.org",
            "@type": "WebPage",
            "name": page["title"],
            "url": pages_cfg["site_origin"] + page["url"],
            "dateModified": pages_cfg["updated"],
            "description": page["description"],
        }
    )

    body = (
        '<main id="main-content" class="sfb-hub-main">\n'
        '  <section class="sfb-hero-band">\n'
        '    <div class="sfb-hero-inner">\n'
        '      <div class="sfb-hero-copy">\n'
        '        <span class="sfb-hero-kicker">Unofficial Fan Guide &middot; Roblox</span>\n'
        '        <h1>Snipe for Baddies Guide &amp; Wiki</h1>\n'
        '        <p class="sfb-hero-status">\n'
        '          <span>Free on Roblox</span>\n'
        f'          <span>&middot; {html.escape(pages_cfg["version_label"])}</span>\n'
        f'          <span>&middot; Updated {html.escape(pages_cfg["updated"])}</span>\n'
        "        </p>\n"
        '        <p class="sfb-hero-desc">Copy active Update 4 codes, plan your route across all 16 live zones plus the January 2 Doki Doki event, track the 3 daily lobby secrets, and budget all 6 official Robux gamepasses.</p>\n'
        '        <div class="sfb-hero-actions">\n'
        '          <a class="sfb-hero-cta" href="/snipe-for-baddies/codes/">Open Active Codes</a>\n'
        f'          <a class="sfb-hero-cta sfb-hero-cta-alt" href="{html.escape(pages_cfg["roblox_url"])}" target="_blank" rel="noopener noreferrer">Play on Roblox</a>\n'
        "        </div>\n"
        '        <div class="sfb-hero-codes">\n'
        '          <div class="sfb-hero-codes-head">\n'
        f"            <span>{html.escape(codes_head_lbl)}</span>\n"
        '            <a href="/snipe-for-baddies/codes/">Redeem guide &rarr;</a>\n'
        "          </div>\n"
        '          <div class="sfb-mini-code-list">\n'
        + mini_btns
        + "\n          </div>\n"
        "        </div>\n"
        "      </div>\n"
        '      <div class="sfb-hero-visual">\n'
        '        <div class="sfb-scope-frame">\n'
        f'          <img src="{hero_img}?v={hv}" alt="Snipe for Baddies official Roblox key art showing a pink heart sniper scope targeting an anime baddie under a red moon" width="{hw}" height="{hh}" fetchpriority="high" decoding="async">\n'
        "        </div>\n"
        '        <div class="sfb-hero-metrics">\n'
        '          <div class="sfb-metric-chip">\n'
        f'            <span class="sfb-metric-num">{zones_cfg["live_zone_count"]}+1</span>\n'
        '            <span class="sfb-metric-lbl">Live + Jan 2 Zones</span>\n'
        "          </div>\n"
        '          <div class="sfb-metric-chip">\n'
        f'            <span class="sfb-metric-num">{html.escape(metrics["approval"])}</span>\n'
        '            <span class="sfb-metric-lbl">Roblox Approval</span>\n'
        "          </div>\n"
        '          <div class="sfb-metric-chip">\n'
        f'            <span class="sfb-metric-num">+{html.escape(metrics["new_players_24h"])}</span>\n'
        '            <span class="sfb-metric-lbl">Rookie Badges (24h, Dec 28 UTC)</span>\n'
        "          </div>\n"
        "        </div>\n"
        "      </div>\n"
        "    </div>\n"
        "  </section>\n"
        '  <div class="sfb-hub-wrap">\n'
        '    <section class="sfb-hub-section" data-hub-entries>\n'
        "      <h2>Start Here: Core Snipe for Baddies Tools &amp; Guides</h2>\n"
        '      <div class="sfb-entries-lead">\n'
        + "\n".join(lead_cards)
        + "\n      </div>\n"
        '      <div class="sfb-entries-sub">\n'
        + "\n".join(sub_cards)
        + "\n      </div>\n"
        "    </section>\n"
        '    <section class="sfb-hub-section">\n'
        "      <h2>Latest Official Updates &amp; Upcoming Event</h2>\n"
        '      <div class="sfb-update-grid">\n'
        + "\n".join(update_cards)
        + "\n      </div>\n"
        "    </section>\n"
        '    <section class="sfb-hub-section">\n'
        "      <h2>Official Roblox Badges Snapshot</h2>\n"
        '      <div class="sfb-badge-grid">\n'
        + "\n".join(badge_cards)
        + "\n      </div>\n"
        "    </section>\n"
        '    <section class="sfb-section sfb-prose">\n'
        "      <h2>About Snipe for Baddies on Roblox</h2>\n"
        f'      <p>Created by Roblox group <a href="{html.escape(pages_cfg["roblox_group_url"])}" target="_blank" rel="noopener noreferrer">husco2_mm2</a> (with co-hosts Royaux and Husco), Snipe for Baddies combines range-training progression with sniper Luck Dice rolls. Every hit rolls for catch size (Big, Huge, Colossal) and mutations (Silver, Gold, Ruby, Rainbow, plus event Meteor x15 and Blood Moon Demon boosts). Placed baddies earn passive Cash per second inside your 6-player server plot so you can unlock stronger snipers, base slots, and higher biomes.</p>\n'
        '      <p>If you landed here looking for melee weapons like Spiked Knuckles or Kitty Purse, that belongs to the separate Roblox Baddies fighting game. Everything in this hub covers the sniper collection tycoon launched in December 2026.</p>\n'
        "    </section>\n"
        f"    {faq_html}\n"
        "  </div>\n"
        "</main>"
    )

    return render_shell(
        pages_cfg,
        page,
        body,
        og_image=hero_img,
        extra_css=["/assets/snipe-for-baddies/hub.css"],
        extra_js=["/assets/snipe-for-baddies/codes-tool.js"],
        extra_ld=[web_ld, faq_ld],
        body_class_extra="snipe-for-baddies-hub",
    )


def build_codes(pages_cfg: dict, codes_cfg: dict, ref_dt: dt.datetime) -> str:
    page = next(p for p in pages_cfg["pages"] if p["slug"] == "codes")
    ref_date = ref_dt.date().isoformat()
    data_updated = codes_cfg["updated"]
    display_date = ref_date if ref_date <= data_updated else data_updated
    active_codes, expired_codes = split_codes(codes_cfg, ref_dt)
    overdue = is_review_overdue(codes_cfg, ref_dt)
    cash_codes = [c for c in active_codes if int(c.get("reward_cash", 0)) > 0]
    other_codes = [c for c in active_codes if int(c.get("reward_cash", 0)) <= 0]
    total_confirmed_cash = sum(int(c.get("reward_cash", 0)) for c in cash_codes)

    crumb_html, crumb_ld = render_breadcrumbs(
        pages_cfg["site_origin"],
        page["url"],
        [("Snipe for Baddies", "/snipe-for-baddies/"), ("Codes", None)],
    )

    rows = []
    for c in active_codes:
        rows.append(
            f'          <tr data-code-row>\n'
            f'            <td><span class="sfb-code-pill" data-code-text>{html.escape(c["code"])}</span></td>\n'
            f'            <td><button type="button" class="sfb-copy-btn" data-copy-code="{html.escape(c["code"])}">Copy</button></td>\n'
            f'            <td>{html.escape(c["reward"])}</td>\n'
            f'            <td class="sfb-col-hide-sm">{html.escape(c["added"])}</td>\n'
            "          </tr>"
        )
    if not rows:
        rows.append(
            f'          <tr><td colspan="4" class="sfb-table-empty">No active Snipe for Baddies codes are listed as of {html.escape(display_date)}. Check back after the next developer event.</td></tr>'
        )

    exp_rows = []
    for e in expired_codes:
        exp_rows.append(
            "          <tr>\n"
            f'            <td><span class="sfb-code-pill">{html.escape(e["code"])}</span></td>\n'
            f'            <td>{html.escape(e["reward"])}</td>\n'
            f'            <td>{html.escape(e.get("expires_at") or "Expired")}</td>\n'
            f'            <td class="sfb-col-hide-sm">{html.escape(e["note"])}</td>\n'
            "          </tr>"
        )
    if not exp_rows:
        exp_rows.append(
            f'          <tr><td colspan="4" class="sfb-table-empty">No expired codes recorded on or before {html.escape(display_date)}.</td></tr>'
        )

    review_banner = (
        f'    <p><strong>Scheduled re-check notice:</strong> The listed codes were last verified on {html.escape(data_updated)} and passed their {html.escape(codes_cfg["review_by"])} review window; confirm rewards in-game before spending Cash.</p>\n'
        if overdue
        else ""
    )

    fig_redeem = render_figure(
        "/assets/snipe-for-baddies/frames/codes-redeem-box.webp",
        "In-game Snipe for Baddies Shop menu scrolled to the bottom Codes box showing Enter code here input, green REDEEM button, and Code redeemed confirmation",
        "Shop menu scrolled to the bottom Codes box with the green REDEEM button and Code redeemed banner.",
        eager=True,
    )
    fig_shop = render_figure(
        "/assets/snipe-for-baddies/frames/shop-menu-passes.webp",
        "In-game Snipe for Baddies Shop button on the left sidebar opening the Passes, Eggs, Cash, Range, Dice, and Lucky tabs",
        "Tap the pink Shop basket on the left HUD, then scroll all the way down past the Gamepasses section.",
    )

    if not active_codes:
        lead_text = f"0 active codes are listed as of {display_date}. Bookmark this page or claim the in-game Free Chest and Daily Gifts below while waiting for the next developer code drop."
        cash_faq_ans = f"No active codes are listed as of {display_date} (0 Cash currently available from codes). Use the Free Chest, Gifts, and Daily Quests below for free Cash until the next update code drops."
    else:
        cash_parts = ", ".join(f"{c['code']} ({int(c['reward_cash']):,} Cash)" for c in cash_codes)
        other_names = ", ".join(c["code"] for c in other_codes)
        if cash_codes and other_codes:
            lead_text = f"{len(active_codes)} active codes listed as of {display_date} ({total_confirmed_cash:,} community-reported Cash from {len(cash_codes)} Cash codes plus {len(other_codes)} additional free-reward codes). Redeem them before training so you can skip starter guns faster."
            cash_faq_ans = f"As of {display_date}, community-reported Cash totals {total_confirmed_cash:,} Cash across {cash_parts}, while {other_names} are listed for additional free rewards with unlisted exact amounts."
        elif cash_codes:
            lead_text = f"{len(active_codes)} active code(s) listed as of {display_date} ({total_confirmed_cash:,} community-reported Cash). Redeem before training to speed up early Gun Shop upgrades."
            cash_faq_ans = f"As of {display_date}, active Cash codes total {total_confirmed_cash:,} Cash from {cash_parts}."
        else:
            lead_text = f"{len(active_codes)} active free-reward code(s) listed as of {display_date}. Redeem inside Shop -> Codes to claim free in-game rewards."
            cash_faq_ans = f"As of {display_date}, {len(active_codes)} active code(s) ({other_names}) are listed for free rewards, with no fixed Cash amount confirmed."

    expired_example = expired_codes[0]["code"] if expired_codes else "older holiday codes"
    faqs = [
        {
            "q": "Why is my Snipe for Baddies code not working?",
            "a": f"Codes are case-sensitive in Roblox and reject trailing spaces. Copy directly from the table above without extra spaces, check that you are not entering an expired code like {expired_example}, and rejoin a newer server right after a patch.",
        },
        {
            "q": "How much free Cash do active Snipe for Baddies codes give?",
            "a": cash_faq_ans,
        },
        {
            "q": "Where do I type codes in Snipe for Baddies?",
            "a": "Click the pink Shop basket button on the left side of the screen, scroll down past the For You offers and Gamepasses to the orange Codes box labeled Got a code?, enter the code, and hit REDEEM.",
        },
        {
            "q": "When will the next Snipe for Baddies code drop?",
            "a": "New codes normally release alongside major zone updates and live Admin Abuse events. The next official milestone is the New Zone Doki Doki event on January 2, 2027 at 19:00 UTC.",
        },
    ]
    faq_html, faq_ld = render_faq_section(faqs)
    rel_html = render_related(pages_cfg, page["related"])

    body = (
        '<main id="main-content" class="sfb-guide-main">\n'
        f"{crumb_html}\n"
        '  <div class="sfb-page-head">\n'
        "    <h1>Snipe for Baddies Codes (December 2026)</h1>\n"
        f'    <p class="sfb-byline">DressmakerGame.com &middot; Updated {html.escape(display_date)} &middot; {html.escape(codes_cfg["patch"])}</p>\n'
        f'    <p class="sfb-lead">{html.escape(lead_text)}</p>\n'
        "  </div>\n"
        '  <div class="sfb-answer-box">\n'
        f'    <p><strong>{len(active_codes)} active codes &middot; updated {html.escape(display_date)}</strong> (next review by {html.escape(codes_cfg["review_by"])}).</p>\n'
        f"{review_banner}"
        '    <div class="sfb-controls">\n'
        '      <div class="sfb-field">\n'
        '        <label for="sfb-code-search">Filter codes or rewards</label>\n'
        '        <input id="sfb-code-search" type="search" placeholder="Filter by code name or reward...">\n'
        "      </div>\n"
        "    </div>\n"
        f'    <p id="sfb-codes-count" class="sfb-count-line" aria-live="polite">Showing {len(active_codes)} of {len(active_codes)} active codes.</p>\n'
        '    <div class="sfb-table-wrap">\n'
        '      <table class="sfb-table sfb-table-compact">\n'
        "        <thead>\n"
        '          <tr><th>Code</th><th>Copy</th><th>Reward</th><th class="sfb-col-hide-sm">Added</th></tr>\n'
        "        </thead>\n"
        '        <tbody id="sfb-codes-tbody">\n'
        + "\n".join(rows)
        + '\n          <tr id="sfb-codes-empty" hidden><td colspan="4" class="sfb-table-empty">No matching active codes found. Clear the filter to show all active codes.</td></tr>\n'
        "        </tbody>\n"
        "      </table>\n"
        "    </div>\n"
        "  </div>\n"
        '  <nav class="sfb-toc" aria-label="On this page">\n'
        '    <a href="#how-to-redeem">How to Redeem</a>\n'
        '    <a href="#expired-codes">Expired Codes</a>\n'
        '    <a href="#more-free-rewards">More Free Rewards</a>\n'
        '    <a href="#where-codes-post">Where New Codes Drop</a>\n'
        '    <a href="#faq">FAQ</a>\n'
        "  </nav>\n"
        '  <section id="how-to-redeem" class="sfb-section sfb-prose">\n'
        "    <h2>How to Redeem Snipe for Baddies Codes</h2>\n"
        '    <ol class="sfb-steps">\n'
        f'      <li>Launch <a href="{html.escape(pages_cfg["roblox_url"])}" target="_blank" rel="noopener noreferrer">Snipe for Baddies on Roblox</a> and load into your base plot.</li>\n'
        '      <li>Click the pink <strong>Shop</strong> basket button on the left side of the screen (above the blue Index book).</li>\n'
        '      <li>Scroll all the way down past the For You bundles, Gamepasses, and Lucky Snipe packs until you reach the orange <strong>Codes</strong> box.</li>\n'
        '      <li>Paste one code into the <strong>Enter code here</strong> field and click the bright green <strong>REDEEM</strong> button.</li>\n'
        '      <li>Look for the green <strong>Code redeemed!</strong> banner at the bottom of the screen and verify your updated in-game Cash or reward popup.</li>\n'
        "    </ol>\n"
        f"{fig_redeem}\n"
        f"{fig_shop}\n"
        "  </section>\n"
        '  <section id="expired-codes" class="sfb-section">\n'
        "    <h2>Expired Snipe for Baddies Codes</h2>\n"
        '    <div class="sfb-table-wrap">\n'
        '      <table class="sfb-table sfb-table-compact">\n'
        "        <thead>\n"
        '          <tr><th>Code</th><th>Former Reward</th><th>Expired</th><th class="sfb-col-hide-sm">Notes</th></tr>\n'
        "        </thead>\n"
        "        <tbody>\n"
        + "\n".join(exp_rows)
        + "\n        </tbody>\n"
        "      </table>\n"
        "    </div>\n"
        "  </section>\n"
        '  <section id="more-free-rewards" class="sfb-section sfb-prose">\n'
        "    <h2>More Free Cash &amp; Lucky Snipes Without Codes</h2>\n"
        '    <div class="sfb-grid-3">\n'
        '      <div class="sfb-card"><h3>Free Lobby Chest</h3><p>Walk behind your training dummy toward the Gun Shop and claim the golden FREE chest whenever Ready to claim appears.</p></div>\n'
        '      <div class="sfb-card"><h3>Gifts &amp; Daily Quests</h3><p>Open the Gifts and Daily icons on the left HUD for Playtime Cash, Daily login rewards, and free 2x Range boosts.</p></div>\n'
        '      <div class="sfb-card"><h3>Invite a Friend (+3 Lucky Snipes)</h3><p>Use the Invite button in the lower-right HUD to earn +3 free Lucky Snipes without spending Robux.</p></div>\n'
        "    </div>\n"
        '    <p>Once you claim your starter Cash, spend it on your next Gun Shop tier and base slots using our <a href="/snipe-for-baddies/how-to-play/">Beginner Loop Guide</a> or compare permanent boosts in the <a href="/snipe-for-baddies/gamepasses-and-upgrades/">Gamepasses Calculator</a>.</p>\n'
        "  </section>\n"
        '  <section id="where-codes-post" class="sfb-section sfb-prose">\n'
        "    <h2>Where New Codes Are Posted</h2>\n"
        f'    <p>Developers Royaux and Husco drop new codes during weekly zone expansions and live Admin Abuse events announced through the official <a href="{html.escape(pages_cfg["roblox_group_url"])}" target="_blank" rel="noopener noreferrer">husco2_mm2 Roblox community</a> and in-game event banners. With the Doki Doki zone scheduled for January 2, 2027 (19:00 UTC), bookmark this page to grab the next drop as soon as it goes live.</p>\n'
        "  </section>\n"
        f"{faq_html}\n"
        f"{rel_html}\n"
        "</main>"
    )

    return render_shell(
        pages_cfg,
        page,
        body,
        og_image="/assets/snipe-for-baddies/frames/codes-redeem-box.webp",
        extra_js=["/assets/snipe-for-baddies/codes-tool.js"],
        extra_ld=[crumb_ld, faq_ld],
    )


def build_how_to_play(pages_cfg: dict, zones_cfg: dict) -> str:
    page = next(p for p in pages_cfg["pages"] if p["slug"] == "how-to-play")
    crumb_html, crumb_ld = render_breadcrumbs(
        pages_cfg["site_origin"],
        page["url"],
        [("Snipe for Baddies", "/snipe-for-baddies/"), ("How to Play", None)],
    )

    fig_lobby = render_figure(
        "/assets/snipe-for-baddies/frames/lobby-dummy-gunshop.webp",
        "Snipe for Baddies lobby showing the red training dummy circle giving +1 range per shot, Gun Shop booth, Free Chest, Cash Egg, and Golden Hour timer",
        "Core lobby layout: stand in the red circle to shoot the Training Dummy (+1 Range/shot), then visit the Gun Shop, Free Chest, and Cash Egg behind it.",
        eager=True,
    )
    fig_base = render_figure(
        "/assets/snipe-for-baddies/frames/base-upgrades-signs.webp",
        "Player base entrance showing the Cardboard to Straw fence upgrade sign for $1.5K on the left and the 8 to 10 placement slot upgrade sign for $20K on the right",
        "Base entrance upgrade signs: upgrade fences on the left ($1.5K Cardboard to Straw) and expand base slots on the right (8 to 10 slots for $20K).",
    )
    fig_snow = render_figure(
        "/assets/snipe-for-baddies/frames/gun-unlock-snow-range.webp",
        "Mid-game progression HUD showing Snow 69K of 75K range progress bar, Glass Hunter gun unlock banner for $600K, and +250 per shot training dummy",
        "Mid-game checkpoint: track your next zone Range gate at top center (Snow unlocks at 75K Range) and buy unlocked snipers like Glass Hunter ($600K).",
    )

    faqs = [
        {
            "q": "How do you increase Range quickly in Snipe for Baddies?",
            "a": "Stand inside the red circle in front of your Training Dummy and fire continuously, claim 2x Range boosts from the Gifts menu, and move up to higher zone dummies (such as Lava, Blossom, and +250/shot dummies) as soon as you unlock them.",
        },
        {
            "q": "How many baddies can you place in your base at the start?",
            "a": "New bases start with 8 placement slots. Walk to the right-side sign at your base entrance to upgrade from 8 to 10 slots for $20K Cash, or add +4 permanent slots with the +4 PLACE BADDIES gamepass.",
        },
        {
            "q": "How do you stop lag or huge baddies from blocking your view?",
            "a": "Open the Settings menu to toggle off Others' Baddies or My Baddies visibility, and switch on the Low Graphics mode introduced in Update 3 for smoother performance on mobile and lower-end devices.",
        },
        {
            "q": "What does Lucky Snipe do in the top-right corner?",
            "a": "Activating a Lucky Snipe guarantees a Gold or better mutation and a HUGE or bigger catch size on your shot. Save free Lucky Snipes from codes and friend invites for your highest unlocked zone.",
        },
    ]
    faq_html, faq_ld = render_faq_section(faqs)
    rel_html = render_related(pages_cfg, page["related"])

    body = (
        '<main id="main-content" class="sfb-guide-main">\n'
        f"{crumb_html}\n"
        '  <div class="sfb-page-head">\n'
        "    <h1>Snipe for Baddies Beginner Guide: How to Play</h1>\n"
        f'    <p class="sfb-byline">DressmakerGame.com &middot; Updated {html.escape(pages_cfg["updated"])} &middot; {html.escape(pages_cfg["version_label"])}</p>\n'
        '    <p class="sfb-lead">Follow this first-30-minute loop to train Range efficiently, buy higher-dice snipers in the right order, expand your base slots, and catch mutated baddies during weather events.</p>\n'
        "  </div>\n"
        '  <div class="sfb-answer-box sfb-prose">\n'
        '    <p class="sfb-answer-title">First 30 Minutes: 6-Step Starter Route</p>\n'
        '    <ol class="sfb-steps">\n'
        '      <li><strong>Redeem active codes first:</strong> Claim the currently active <a href="/snipe-for-baddies/codes/">Snipe for Baddies codes</a> inside Shop &rarr; Codes for free starter Cash and rewards.</li>\n'
        '      <li><strong>Train Range on the dummy:</strong> Step into the red circle in front of your Training Dummy (+1 Range/shot at start) until you clear the Forest Range gate.</li>\n'
        '      <li><strong>Aim and roll Luck Dice:</strong> Walk to the shooting lane, zoom in with your scope, hit a baddie, and roll Luck Dice for Size and Mutation multipliers.</li>\n'
        '      <li><strong>Fill all 8 starter base slots:</strong> Place your highest $/s catches inside your plot and use the Update 3 smarter <strong>Equip Best</strong> flow as soon as stronger catches drop.</li>\n'
        '      <li><strong>Upgrade gun before saving huge cash:</strong> Buy the next sniper in the Gun Shop as soon as you can afford it—more Luck Dice per shot beats hoarding Cash.</li>\n'
        '      <li><strong>Expand slots and collect freebies:</strong> Grab the golden Free Chest, open Gifts/Daily Quests on the left HUD, and save $20K for the 8 &rarr; 10 base slot sign.</li>\n'
        "    </ol>\n"
        "  </div>\n"
        '  <nav class="sfb-toc" aria-label="On this page">\n'
        '    <a href="#core-loop">Core Loop &amp; Lobby</a>\n'
        '    <a href="#mutations-sizes">Mutations &amp; Sizes</a>\n'
        '    <a href="#weather-events">Weather Events</a>\n'
        '    <a href="#base-and-lag">Base Upgrades &amp; Lag Fixes</a>\n'
        '    <a href="#common-mistakes">Common Mistakes</a>\n'
        '    <a href="#faq">FAQ</a>\n'
        "  </nav>\n"
        '  <section id="core-loop" class="sfb-section sfb-prose">\n'
        "    <h2>Core Progression Loop &amp; Lobby Landmarks</h2>\n"
        '    <p>Every zone gate in Snipe for Baddies is locked behind your total <strong>Range</strong> stat (visible at bottom-left and in the top-center zone bar—for example, Snow unlocks at 75K Range). Training dummies scale sharply as you move to newer zones, jumping from +1/shot in the starter courtyard up to +250/shot and dedicated Lava, Blossom, and Myth/Fruit dummies.</p>\n'
        '    <p>Right behind your starter dummy sit three high-value landmarks: the <strong>Gun Shop</strong> (21 launch guns plus expansion zone snipers), the golden <strong>Free Chest</strong>, and the <strong>Cash Egg</strong> incubator (hatching companion pets such as Lava Lizard at 28% odds to boost your earnings).</p>\n'
        f"{fig_lobby}\n"
        f"{fig_snow}\n"
        "  </section>\n"
        '  <section id="mutations-sizes" class="sfb-section">\n'
        "    <h2>Luck Dice: Catch Sizes &amp; Mutations</h2>\n"
        '    <p>Each successful snipe automatically rolls your gun\'s Luck Dice pool to determine two multipliers that stack on the baddie\'s passive Cash per second:</p>\n'
        '    <div class="sfb-table-wrap">\n'
        '      <table class="sfb-table sfb-table-compact">\n'
        "        <thead>\n"
        "          <tr><th>Category</th><th>Tiers / Variants</th><th>How to Boost Odds</th></tr>\n"
        "        </thead>\n"
        "        <tbody>\n"
        "          <tr><td><strong>Catch Size</strong></td><td>Standard &rarr; BIG &rarr; HUGE &rarr; COLOSSAL</td><td>Buy higher-tier snipers for more dice; toggle Lucky Snipe for guaranteed HUGE or bigger.</td></tr>\n"
        "          <tr><td><strong>Standard Mutations</strong></td><td>Silver &rarr; Gold &rarr; Ruby &rarr; RAINBOW</td><td>Upgrade guns, hunt during Rainbow or Golden Hour weather, or use Myth zone lightning for Gold.</td></tr>\n"
        "          <tr><td><strong>Admin Abuse Mutations</strong></td><td>METEOR (x15) &middot; DEMON (5x Blood Moon chance)</td><td>Join live Admin Abuse events: snipe the glowing baddie in a Meteor crater for x15 METEOR, or fire continuously during Blood Moon.</td></tr>\n"
        "        </tbody>\n"
        "      </table>\n"
        "    </div>\n"
        "  </section>\n"
        '  <section id="weather-events" class="sfb-section">\n'
        "    <h2>Weather Events &amp; Zone Mechanics</h2>\n"
        '    <p>Watch the lower-right HUD countdown (<code>NEXT WEATHER EVENT IN ...</code>) and active timer. All 5 official weather events rotate server-wide, plus two special Update 4 zone hazards:</p>\n'
        '    <div class="sfb-table-wrap">\n'
        '      <table class="sfb-table sfb-table-compact">\n'
        "        <thead>\n"
        "          <tr><th>Event / Hazard</th><th>Where It Triggers</th><th>Best Action</th></tr>\n"
        "        </thead>\n"
        "        <tbody>\n"
        "          <tr><td><strong>Golden Hour</strong></td><td>Server-wide rotation</td><td>Prioritize sniping over dummy training to roll Gold mutations and stack base $/s.</td></tr>\n"
        "          <tr><td><strong>Rain &amp; Snowfall</strong></td><td>Server-wide rotation</td><td>Stay on your highest unlocked biome lane while bonus multipliers are active.</td></tr>\n"
        "          <tr><td><strong>Rainbow &amp; Starfall</strong></td><td>Server-wide rotation</td><td>Activate saved Lucky Snipes here to chase Rainbow Baddie and Ultra Rare badges.</td></tr>\n"
        "          <tr><td><strong>Olympus Lightning (Myth)</strong></td><td>Myth Zone (Update 4)</td><td>Wait for lightning strikes in Olympus to turn active baddies into GOLD before shooting.</td></tr>\n"
        "          <tr><td><strong>Falling Fruit (Fruit)</strong></td><td>Fruit Zone (Update 4)</td><td>Grab falling fruit around the tropical juice waterfalls for instant bonus Cash.</td></tr>\n"
        "        </tbody>\n"
        "      </table>\n"
        "    </div>\n"
        "  </section>\n"
        '  <section id="base-and-lag" class="sfb-section sfb-prose">\n'
        "    <h2>Base Entrance Upgrades &amp; Lag Prevention</h2>\n"
        '    <p>At the front gate of your plot, two wooden signs control your base capacity and tier. The left sign upgrades your base fence theme (starting at <strong>Cardboard &rarr; Straw for $1.5K</strong> and scaling through late tiers like <strong>Plush &rarr; Disco for $60M</strong>). The right sign permanently expands how many baddies can generate income simultaneously (starting with <strong>8 &rarr; 10 slots for $20K</strong>).</p>\n'
        '    <p>When a 6-player server fills with Huge and Colossal baddies, open <strong>Settings</strong> and disable <strong>Others\' Baddies</strong> (or <strong>My Baddies</strong>) to clear visual clutter, and enable Update 3\'s <strong>Low Graphics</strong> toggle. You can also check your full multipliers in the <strong>My Stats</strong> window.</p>\n'
        f"{fig_base}\n"
        "  </section>\n"
        '  <section id="common-mistakes" class="sfb-section sfb-prose">\n'
        "    <h2>4 Common Beginner Mistakes to Avoid</h2>\n"
        "    <ul>\n"
        '      <li><strong>Burning Lucky Snipes in Farm:</strong> Save your free Lucky Snipes (such as Invite a Friend bonuses) until you unlock Forest or higher zones, so the guaranteed Gold-or-better, HUGE-or-bigger catch applies to higher-biome baddies instead of starter Farm targets.</li>\n'
        '      <li><strong>Skipping Gun Shop upgrades:</strong> Each new sniper adds more Luck Dice per shot. Holding Cash for a cosmetic fence upgrade before buying your next gun slows your entire progression.</li>\n'
        '      <li><strong>Ignoring Daily Lobby Secrets:</strong> Since Update 2, finding the Hidden Wall, Golden Star, and Ghost in the lobby grants a daily bonus on your next catch. See all three in our <a href="/snipe-for-baddies/zones-and-updates/#lobby-secrets">Zones &amp; Secrets guide</a>.</li>\n'
        '      <li><strong>Confusing Luck passes with early value:</strong> Buying Luck x4 before unlocking mid-tier biomes wastes Robux compared to <a href="/snipe-for-baddies/gamepasses-and-upgrades/?preset=starter">x2 Cash + x2 Range (278 R$)</a>.</li>\n'
        "    </ul>\n"
        "  </section>\n"
        f"{faq_html}\n"
        f"{rel_html}\n"
        "</main>"
    )

    return render_shell(
        pages_cfg,
        page,
        body,
        og_image="/assets/snipe-for-baddies/frames/lobby-dummy-gunshop.webp",
        extra_ld=[crumb_ld, faq_ld],
    )


def build_zones(pages_cfg: dict, zones_cfg: dict) -> str:
    page = next(p for p in pages_cfg["pages"] if p["slug"] == "zones-and-updates")
    crumb_html, crumb_ld = render_breadcrumbs(
        pages_cfg["site_origin"],
        page["url"],
        [("Snipe for Baddies", "/snipe-for-baddies/"), ("Zones & Updates", None)],
    )

    zone_rows = []
    for z in zones_cfg["zones"]:
        iv = file_ver(z["icon"])
        badge_cls = "sfb-badge-green" if z["status_key"] == "live" else "sfb-badge-gold"
        zone_rows.append(
            f'          <tr id="zone-{html.escape(z["id"])}" data-zone-row data-order="{z["order"]}" data-name="{html.escape(z["name"], quote=True)}" data-release="{html.escape(z["release_key"])}" data-status="{html.escape(z["status_key"])}">\n'
            f'            <td>{z["order"]}</td>\n'
            f'            <td><span class="sfb-entity-cell"><img class="sfb-icon-slot" src="{z["icon"]}?v={iv}" alt="" width="44" height="44" loading="lazy" decoding="async"><strong>{html.escape(z["name"])}</strong></span></td>\n'
            f'            <td>{html.escape(z["release_label"])}</td>\n'
            f'            <td><span class="sfb-badge {badge_cls}">{html.escape(z["status_label"])}</span></td>\n'
            f'            <td>{html.escape(z["key_targets"])}</td>\n'
            f'            <td>{html.escape(z["highlights"])}</td>\n'
            "          </tr>"
        )

    rarity_rows = []
    for r in zones_cfg["rarities"]:
        rarity_rows.append(
            "          <tr>\n"
            f'            <td><strong>{html.escape(r["tier"])}</strong></td>\n'
            f'            <td>{html.escape(r["odds"])}</td>\n'
            f'            <td>{html.escape(r["added_in"])}</td>\n'
            f'            <td>{html.escape(r["signature"])}</td>\n'
            "          </tr>"
        )

    secret_cards = []
    for s in zones_cfg["lobby_secrets"]:
        secret_cards.append(
            '      <div class="sfb-card">\n'
            f'        <h3>{html.escape(s["name"])}</h3>\n'
            f'        <p><strong>Reward:</strong> {html.escape(s["reward"])}</p>\n'
            f'        <p>{html.escape(s["tip"])}</p>\n'
            "      </div>"
        )

    badge_rows = []
    for b in zones_cfg["badges"]:
        bv = file_ver(b["icon"])
        badge_rows.append(
            "          <tr>\n"
            f'            <td><span class="sfb-entity-cell"><img class="sfb-icon-slot" src="{b["icon"]}?v={bv}" alt="" width="44" height="44" loading="lazy" decoding="async"><strong>{html.escape(b["name"])}</strong></span></td>\n'
            f'            <td>{html.escape(b["requirement"])}</td>\n'
            f'            <td>{b["awarded_total"]:,}</td>\n'
            f'            <td>+{b["awarded_24h"]:,}</td>\n'
            f'            <td>{html.escape(b["win_rate_pct"])}</td>\n'
            "          </tr>"
        )

    fig_snow = render_figure(
        "/assets/snipe-for-baddies/frames/gun-unlock-snow-range.webp",
        "In-game Snipe for Baddies HUD displaying the Snow zone 69K of 75K range unlock meter and Glass Hunter unlock banner",
        "Example zone unlock gate: the top progress bar tracks your exact Range needed for the next biome (Snow at 75K Range).",
    )

    faqs = [
        {
            "q": "When does the Doki Doki zone release in Snipe for Baddies?",
            "a": "The official Roblox Virtual Event for NEW ZONE DOKI DOKI is scheduled for January 2, 2027 at 19:00 UTC (running to 20:00 UTC), adding 4 characters: Monika, Sayori, Yuri, and Natsuki.",
        },
        {
            "q": "What is the rarest baddie in Snipe for Baddies right now?",
            "a": "As of Update 4 (December 25, 2026), Tutti, the Tutti Frutti Goddess in the Fruit zone holds the top INFINITY rarity tier, above Update 3's Godly Queen of Queens and Update 2's Celestial Phenixa (1 in 2,000,000).",
        },
        {
            "q": "What do the 3 hidden lobby secrets unlock?",
            "a": "Finding the Hidden Wall, Golden Star, and Lobby Ghost each gives a daily bonus on your next catch, and finding all three unlocks the SECRET HUNTER badge plus a Rainbow Trail.",
        },
        {
            "q": "How many players have unlocked the Master Baddie Roblox badge?",
            "a": "According to the official Roblox Badges API snapshot on December 28, 2026, only 47 players worldwide have earned Master Baddie (complete the entire Baddies Index), compared to 332,466 players with Rookie baddie.",
        },
    ]
    faq_html, faq_ld = render_faq_section(faqs)
    rel_html = render_related(pages_cfg, page["related"])

    total_zones = len(zones_cfg["zones"])
    body = (
        '<main id="main-content" class="sfb-guide-main">\n'
        f"{crumb_html}\n"
        '  <div class="sfb-page-head">\n'
        "    <h1>Snipe for Baddies Zones, Updates, Secrets &amp; Badges</h1>\n"
        f'    <p class="sfb-byline">DressmakerGame.com &middot; Updated {html.escape(zones_cfg["updated"])} &middot; {html.escape(pages_cfg["version_label"])}</p>\n'
        f'    <p class="sfb-lead">Snipe for Baddies has expanded from 10 launch biomes to {zones_cfg["live_zone_count"]} live zones through Update 4 (Myth &amp; Fruit), with Doki Doki arriving January 2, 2027. Filter every zone below or jump straight to rarities, the 3 daily lobby secrets, and official badge rates.</p>\n'
        "  </div>\n"
        '  <section id="zone-database" class="sfb-section">\n'
        f"    <h2>All {total_zones} Zones Database ({zones_cfg['live_zone_count']} Live + 1 Upcoming)</h2>\n"
        '    <div class="sfb-controls">\n'
        '      <div class="sfb-field">\n'
        '        <label for="sfb-zone-search">Search zone, baddie, or mechanic</label>\n'
        '        <input id="sfb-zone-search" type="search" placeholder="Type Fruit, Sakura, Doki, or lightning...">\n'
        "      </div>\n"
        '      <div class="sfb-field">\n'
        '        <label for="sfb-zone-release">Filter by update</label>\n'
        '        <select id="sfb-zone-release">\n'
        '          <option value="all">All Releases (17)</option>\n'
        '          <option value="launch">Launch Base 10</option>\n'
        '          <option value="update-2">Update 2 (Volcano &amp; Sakura)</option>\n'
        '          <option value="update-3">Update 3 (Robot City &amp; Kingdom)</option>\n'
        '          <option value="update-4">Update 4 (Myth &amp; Fruit)</option>\n'
        '          <option value="doki-doki">Upcoming Jan 2 (Doki Doki)</option>\n'
        "        </select>\n"
        "      </div>\n"
        '      <div class="sfb-field">\n'
        '        <label for="sfb-zone-status">Status</label>\n'
        '        <select id="sfb-zone-status">\n'
        '          <option value="all">All Statuses</option>\n'
        '          <option value="live">Live Now (16)</option>\n'
        '          <option value="upcoming">Upcoming Event (1)</option>\n'
        "        </select>\n"
        "      </div>\n"
        '      <div class="sfb-field">\n'
        '        <label for="sfb-zone-sort">Sort by</label>\n'
        '        <select id="sfb-zone-sort">\n'
        '          <option value="order-asc">Progression Order (1 to 17)</option>\n'
        '          <option value="order-desc">Newest Updates First</option>\n'
        '          <option value="name-asc">Zone Name (A to Z)</option>\n'
        "        </select>\n"
        "      </div>\n"
        '      <button type="button" id="sfb-zone-reset" class="sfb-btn sfb-btn-sec">Reset</button>\n'
        "    </div>\n"
        f'    <p id="sfb-zones-count" class="sfb-count-line" aria-live="polite">Showing {total_zones} of {total_zones} tracked zones.</p>\n'
        '    <div class="sfb-table-wrap">\n'
        '      <table class="sfb-table">\n'
        "        <thead>\n"
        "          <tr><th>#</th><th>Zone</th><th>Release</th><th>Status</th><th>Key Targets &amp; Gear</th><th>Mechanics &amp; Rewards</th></tr>\n"
        "        </thead>\n"
        '        <tbody id="sfb-zones-tbody">\n'
        + "\n".join(zone_rows)
        + '\n          <tr id="sfb-zones-empty" hidden><td colspan="6" class="sfb-table-empty">No zones match your current filter. Click Reset to view all 17 zones.</td></tr>\n'
        "        </tbody>\n"
        "      </table>\n"
        "    </div>\n"
        "  </section>\n"
        '  <nav class="sfb-toc" aria-label="On this page">\n'
        '    <a href="#zone-database">Zones Database</a>\n'
        '    <a href="#rarities">Rarity Ladder</a>\n'
        '    <a href="#lobby-secrets">3 Lobby Secrets &amp; Noelle</a>\n'
        '    <a href="#badges">All 6 Roblox Badges</a>\n'
        '    <a href="#faq">FAQ</a>\n'
        "  </nav>\n"
        '  <section id="rarities" class="sfb-section sfb-prose">\n'
        "    <h2>Rarity Ladder (Rare to Infinity)</h2>\n"
        '    <p>Each major update has raised the ceiling on rare index catches. Use higher zone snipers and <a href="/snipe-for-baddies/how-to-play/#weather-events">server weather events</a> when targeting Celestial, Godly, and Infinity drops.</p>\n'
        '    <div class="sfb-table-wrap">\n'
        '      <table class="sfb-table sfb-table-compact">\n'
        "        <thead>\n"
        "          <tr><th>Rarity Tier</th><th>Official Odds</th><th>Introduced</th><th>Signature Baddie / Milestone</th></tr>\n"
        "        </thead>\n"
        "        <tbody>\n"
        + "\n".join(rarity_rows)
        + "\n        </tbody>\n"
        "      </table>\n"
        "    </div>\n"
        f"{fig_snow}\n"
        "  </section>\n"
        '  <section id="lobby-secrets" class="sfb-section sfb-prose">\n'
        "    <h2>3 Daily Lobby Secrets &amp; Limited Noelle</h2>\n"
        '    <p>Update 2 hid three repeatable secrets inside the main lobby. Checking all three refreshes daily catch bonuses and unlocks the <strong>SECRET HUNTER</strong> achievement plus a <strong>Rainbow Trail</strong>:</p>\n'
        '    <div class="sfb-grid-3">\n'
        + "\n".join(secret_cards)
        + "\n    </div>\n"
        '    <h3>Limited Christmas Baddie: Noelle (2,000 Copies)</h3>\n'
        f'    <p>Official experience notes confirm <strong>Noelle</strong> is capped at <strong>2,000 copies ever</strong> across all servers. Keep an eye on official update timers on <a href="{html.escape(pages_cfg["roblox_url"])}" target="_blank" rel="noopener noreferrer">the Roblox experience page</a> before limited drops sell out, and stack free Cash from <a href="/snipe-for-baddies/codes/">active codes</a> before event launches.</p>\n'
        "  </section>\n"
        '  <section id="badges" class="sfb-section">\n'
        "    <h2>All 6 Official Roblox Badges &amp; Unlock Rates</h2>\n"
        f'    <p>Data: Official Roblox Badges API snapshot ({html.escape(zones_cfg["snapshot_metrics"]["snapshot_utc"])}).</p>\n'
        '    <div class="sfb-table-wrap">\n'
        '      <table class="sfb-table">\n'
        "        <thead>\n"
        "          <tr><th>Badge</th><th>Requirement</th><th>Total Awarded</th><th>Past 24h</th><th>Win Rate</th></tr>\n"
        "        </thead>\n"
        "        <tbody>\n"
        + "\n".join(badge_rows)
        + "\n        </tbody>\n"
        "      </table>\n"
        "    </div>\n"
        "  </section>\n"
        f"{faq_html}\n"
        f"{rel_html}\n"
        "</main>"
    )

    return render_shell(
        pages_cfg,
        page,
        body,
        og_image="/assets/snipe-for-baddies/frames/gun-unlock-snow-range.webp",
        extra_js=["/assets/snipe-for-baddies/zones-filter.js"],
        extra_ld=[crumb_ld, faq_ld],
    )


def build_gamepasses(pages_cfg: dict, gp_cfg: dict) -> str:
    page = next(p for p in pages_cfg["pages"] if p["slug"] == "gamepasses-and-upgrades")
    crumb_html, crumb_ld = render_breadcrumbs(
        pages_cfg["site_origin"],
        page["url"],
        [("Snipe for Baddies", "/snipe-for-baddies/"), ("Gamepasses & Upgrades", None)],
    )

    passes = gp_cfg["gamepasses"]
    total_all = sum(int(g["price_robux"]) for g in passes)
    assert total_all == int(gp_cfg["total_all_passes_robux"]), "Gamepass total arithmetic mismatch"

    gp_rows = []
    for g in passes:
        iv = file_ver(g["icon"])
        tier_cls = "sfb-badge-green" if g["tier"] == "S" else ("sfb-badge-gold" if g["tier"] == "A" else "sfb-badge-pink")
        checked = " checked" if g["id"] in ("2107607440", "2109178453") else ""
        gp_rows.append(
            f'          <tr data-gp-row data-price="{int(g["price_robux"])}" data-tier="{html.escape(g["tier"])}">\n'
            f'            <td class="sfb-check-cell"><input type="checkbox" aria-label="Select {html.escape(g["name"])}" data-gp-id="{html.escape(g["id"])}" data-gp-price="{int(g["price_robux"])}" data-gp-name="{html.escape(g["name"])}" data-gp-short="{html.escape(g["short_label"])}"{checked}></td>\n'
            f'            <td><span class="sfb-entity-cell"><img class="sfb-icon-slot" src="{g["icon"]}?v={iv}" alt="" width="44" height="44" loading="lazy" decoding="async"><strong>{html.escape(g["name"])}</strong></span></td>\n'
            f'            <td><strong>R${int(g["price_robux"]):,}</strong></td>\n'
            f'            <td><span class="sfb-badge {tier_cls}">Tier {html.escape(g["tier"])}</span></td>\n'
            f'            <td>{html.escape(g["role"])}</td>\n'
            f'            <td>{html.escape(g["verdict"])}</td>\n'
            "          </tr>"
        )

    gun_rows = []
    for gun in gp_cfg["verified_guns"]:
        gun_rows.append(
            "          <tr>\n"
            f'            <td><strong>{html.escape(gun["name"])}</strong></td>\n'
            f'            <td>{html.escape(gun["stage"])}</td>\n'
            f'            <td>{html.escape(gun["cost_label"])}</td>\n'
            f'            <td><span class="sfb-badge sfb-badge-sky">{html.escape(gun["source_tag"])}</span></td>\n'
            f'            <td>{html.escape(gun["notes"])}</td>\n'
            "          </tr>"
        )

    fig_shop = render_figure(
        "/assets/snipe-for-baddies/frames/shop-menu-passes.webp",
        "In-game Snipe for Baddies Shop Passes tab showing x2 Cash, x2 Range, and For You starter offers",
        "In-game Shop Passes tab showing x2 Cash and x2 Range below the For You offers.",
        eager=True,
    )
    fig_base = render_figure(
        "/assets/snipe-for-baddies/frames/base-upgrades-signs.webp",
        "In-game base signs showing Cardboard to Straw fence upgrade for $1.5K and 8 to 10 placement slots for $20K",
        "Before buying +4 PLACE BADDIES (299 R$), unlock your free Cash base slot upgrade (8 to 10 slots for $20K).",
    )

    faqs = [
        {
            "q": "How much do all Snipe for Baddies gamepasses cost together?",
            "a": f"All 6 official gamepasses cost {total_all:,} Robux at base Roblox pricing: x2 Cash (129 R$), x2 Range (149 R$), Auto Snipe (249 R$), +4 PLACE BADDIES (299 R$), Luck x2 (299 R$), and Luck x4 (499 R$).",
        },
        {
            "q": "Should I buy Luck x2 or x2 Cash first?",
            "a": "Buy x2 Cash (129 R$) and x2 Range (149 R$) first. Doubling Cash unlocks higher-tier snipers faster, and better guns permanently add more Luck Dice per shot without needing Robux.",
        },
        {
            "q": "Can I reach late-game zones like Myth and Fruit completely free-to-play?",
            "a": "Yes. Standard progression—including zones, regular Gun Shop snipers, Cash-based base slot signs (such as 8 to 10 slots for $20K), and index trails—is unlockable without Robux, while the 6 paid Gamepasses (including +4 PLACE BADDIES) act as optional permanent accelerators.",
        },
        {
            "q": "Why do in-game Lucky Snipe pack prices differ between screenshots?",
            "a": "Roblox applies regional pricing to developer products such as +1/+3/+10 Lucky Snipe packs, so exact Robux numbers can vary by account region. Our calculator uses official Roblox Gamepasses API base Robux prices.",
        },
    ]
    faq_html, faq_ld = render_faq_section(faqs)
    rel_html = render_related(pages_cfg, page["related"])

    app_ld = json_ld_script(
        {
            "@context": "https://schema.org",
            "@type": "WebApplication",
            "name": "Snipe for Baddies Gamepass Robux Calculator",
            "applicationCategory": "GameApplication",
            "operatingSystem": "Web",
            "url": pages_cfg["site_origin"] + page["url"],
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
        }
    )

    body = (
        '<main id="main-content" class="sfb-guide-main">\n'
        f"{crumb_html}\n"
        '  <div class="sfb-page-head">\n'
        "    <h1>Snipe for Baddies Gamepasses Calculator &amp; Gun Upgrades</h1>\n"
        f'    <p class="sfb-byline">DressmakerGame.com &middot; Updated {html.escape(gp_cfg["updated"])} &middot; {html.escape(pages_cfg["version_label"])}</p>\n'
        f'    <p class="sfb-lead">Compare all 6 official Snipe for Baddies gamepasses ({total_all:,} R$ total) with instant budget presets, then follow the verified Gun Shop and free-to-play upgrade order.</p>\n'
        "  </div>\n"
        '  <section id="calculator" class="sfb-section">\n'
        "    <h2>Official 6-Gamepass Robux Budget Calculator</h2>\n"
        f'    <p>Data: Official Roblox Gamepasses API base pricing ({html.escape(gp_cfg["updated"])}). Pick a preset or toggle individual passes below.</p>\n'
        '    <div class="sfb-controls">\n'
        '      <div class="sfb-field">\n'
        '        <label for="sfb-gp-sort">Sort passes</label>\n'
        '        <select id="sfb-gp-sort">\n'
        '          <option value="priority">Buy Priority (S to B)</option>\n'
        '          <option value="price-asc">Robux Price (Low to High)</option>\n'
        '          <option value="price-desc">Robux Price (High to Low)</option>\n'
        "        </select>\n"
        "      </div>\n"
        "    </div>\n"
        '    <div class="sfb-preset-row" role="group" aria-label="Robux budget presets">\n'
        '      <button type="button" class="sfb-preset-btn" data-gp-preset="f2p" aria-pressed="false">F2P (0 R$)</button>\n'
        '      <button type="button" class="sfb-preset-btn" data-gp-preset="starter" aria-pressed="true">Starter Value (278 R$)</button>\n'
        '      <button type="button" class="sfb-preset-btn" data-gp-preset="afk" aria-pressed="false">AFK Grinder (527 R$)</button>\n'
        f'      <button type="button" class="sfb-preset-btn" data-gp-preset="all" aria-pressed="false">All 6 Passes ({total_all:,} R$)</button>\n'
        "    </div>\n"
        '    <div class="sfb-calc-summary" aria-live="polite">\n'
        '      <div class="sfb-calc-stat"><span class="sfb-calc-stat-label">Selected Total</span><span id="sfb-gp-total" class="sfb-calc-stat-val">R$278</span></div>\n'
        '      <div class="sfb-calc-stat"><span class="sfb-calc-stat-label">Passes Chosen</span><span id="sfb-gp-count" class="sfb-calc-stat-val">2 / 6 passes</span></div>\n'
        '      <div class="sfb-calc-stat"><span class="sfb-calc-stat-label">Active Stack</span><span id="sfb-gp-effect" class="sfb-calc-stat-val">x2 Cash + x2 Range</span></div>\n'
        "    </div>\n"
        '    <div class="sfb-table-wrap">\n'
        '      <table class="sfb-table">\n'
        "        <thead>\n"
        "          <tr><th>Pick</th><th>Gamepass</th><th>Base Price</th><th>Priority</th><th>Effect</th><th>Recommendation</th></tr>\n"
        "        </thead>\n"
        '        <tbody id="sfb-gp-tbody">\n'
        + "\n".join(gp_rows)
        + "\n        </tbody>\n"
        "      </table>\n"
        "    </div>\n"
        "  </section>\n"
        '  <nav class="sfb-toc" aria-label="On this page">\n'
        '    <a href="#calculator">Robux Calculator</a>\n'
        '    <a href="#guns-list">Verified Snipers &amp; Luck Dice</a>\n'
        '    <a href="#f2p-route">F2P Upgrade Priority</a>\n'
        '    <a href="#faq">FAQ</a>\n'
        "  </nav>\n"
        '  <section id="guns-list" class="sfb-section sfb-prose">\n'
        "    <h2>Verified Snipers &amp; How Gun Upgrades Scale Luck Dice</h2>\n"
        '    <p>Snipe for Baddies launched with <strong>21 base guns</strong> and has added dedicated zone snipers across Update 2 (4 new snipers), Update 3 (Robot City &amp; Kingdom snipers), and Update 4 (4 Myth &amp; Fruit snipers). Every weapon step adds more <strong>Luck Dice</strong> per shot, raising your odds of Big/Huge/Colossal catches and Rainbow or Celestial+ rarities. Below are the confirmed weapons and verified price checkpoints (unverified mid-tier Gun Shop costs are omitted rather than guessed):</p>\n'
        '    <div class="sfb-table-wrap">\n'
        '      <table class="sfb-table">\n'
        "        <thead>\n"
        "          <tr><th>Sniper Name</th><th>Progression Stage</th><th>Verified Cost / Tier</th><th>Source Level</th><th>Notes</th></tr>\n"
        "        </thead>\n"
        "        <tbody>\n"
        + "\n".join(gun_rows)
        + "\n        </tbody>\n"
        "      </table>\n"
        "    </div>\n"
        f"{fig_shop}\n"
        "  </section>\n"
        '  <section id="f2p-route" class="sfb-section sfb-prose">\n'
        "    <h2>Best Free-to-Play Upgrade Order (0 Robux)</h2>\n"
        '    <ol class="sfb-steps">\n'
        '      <li><strong>Codes + Free Chest:</strong> Redeem all active <a href="/snipe-for-baddies/codes/">Snipe for Baddies codes</a> and open the golden Free Chest behind the dummy for starter Cash.</li>\n'
        '      <li><strong>Next Gun Shop Tier first:</strong> Always prioritize the next sniper before buying cosmetic fence tiers—extra Luck Dice boost income faster than anything else.</li>\n'
        '      <li><strong>Base Slot Sign ($20K):</strong> Expand from 8 to 10 placed baddies as soon as your mid-tier catches fill the starter plot.</li>\n'
        '      <li><strong>Cash Egg &amp; Daily Secrets:</strong> Hatch Cash Eggs and check the <a href="/snipe-for-baddies/zones-and-updates/#lobby-secrets">3 daily lobby secrets</a> for free multiplier bonuses.</li>\n'
        f'      <li><strong>Optional Robux spend:</strong> If you later decide to spend on <a href="{html.escape(pages_cfg["roblox_url"])}" target="_blank" rel="noopener noreferrer">the official Roblox page</a>, stick to x2 Cash (129 R$) and x2 Range (149 R$) first.</li>\n'
        "    </ol>\n"
        f"{fig_base}\n"
        "  </section>\n"
        f"{faq_html}\n"
        f"{rel_html}\n"
        "</main>"
    )

    return render_shell(
        pages_cfg,
        page,
        body,
        og_image="/assets/snipe-for-baddies/frames/shop-menu-passes.webp",
        extra_js=["/assets/snipe-for-baddies/gamepasses-calc.js"],
        extra_ld=[crumb_ld, app_ld, faq_ld],
    )


def build_about(pages_cfg: dict) -> str:
    page = next(p for p in pages_cfg["pages"] if p["slug"] == "about")
    fig_ref = render_figure(
        "/assets/snipe-for-baddies/frames/lobby-dummy-gunshop.webp",
        "In-game Snipe for Baddies lobby reference capture used to verify Gun Shop, Free Chest, and Training Dummy mechanics",
        "Reference gameplay capture used to cross-check lobby landmarks and HUD labels.",
    )
    body = (
        '<main id="main-content" class="sfb-guide-main">\n'
        '  <div class="sfb-page-head">\n'
        "    <h1>About the Snipe for Baddies Guide Hub</h1>\n"
        f'    <p class="sfb-byline">DressmakerGame.com &middot; Updated {html.escape(pages_cfg["updated"])} &middot; {html.escape(pages_cfg["version_label"])}</p>\n'
        '    <p class="sfb-lead">An independent, unofficial fan guide dedicated to the Roblox collection tycoon Snipe for Baddies (Universe ID 10780590016, Place ID 95157313540507).</p>\n'
        "  </div>\n"
        '  <section class="sfb-section sfb-prose">\n'
        "    <h2>Editorial Scope &amp; Independence</h2>\n"
        '    <p>This hub is hosted on DressmakerGame.com alongside our fashion and Roblox collection guides. We are not affiliated with, endorsed by, or sponsored by husco2_mm2, Royaux, or Roblox Corporation. All game names, badges, and artwork belong to their respective creators.</p>\n'
        '    <p>We strictly separate Snipe for Baddies (sniper collection tycoon) from similarly named Roblox experiences such as the melee fighting game Roblox Baddies or Snipe for Animals.</p>\n'
        "  </section>\n"
        '  <section class="sfb-section sfb-prose">\n'
        "    <h2>How We Verify Facts &amp; Updates</h2>\n"
        "    <ul>\n"
        "      <li><strong>Official Roblox APIs:</strong> Zone release dates, Update 1 through Update 4 notes, the upcoming January 2, 2027 Doki Doki event, all 6 Gamepass base Robux prices, and all 6 Badge unlock totals are pulled directly from public Roblox Games, Virtual Events, Gamepasses, and Badges endpoints.</li>\n"
        "      <li><strong>Gameplay Frame Cross-Checks:</strong> Redeem steps, base upgrade signs ($1.5K Cardboard to Straw, $20K 8 to 10 slots), Snow 75K Range gate, and Glass Hunter ($600K) unlock popups are verified against current gameplay captures.</li>\n"
        "      <li><strong>Version Stamping:</strong> High-change pages display their last check date and scheduled review date. Unverified mid-tier sniper costs are omitted rather than estimated.</li>\n"
        "    </ul>\n"
        f"{fig_ref}\n"
        "  </section>\n"
        '  <section class="sfb-section sfb-prose">\n'
        "    <h2>Corrections &amp; Updates</h2>\n"
        f'    <p>Spotted an expired code, a new sniper price, or a change in the Doki Doki zone? Visit our <a href="/snipe-for-baddies/contact/">Contact page</a> or email <a href="mailto:{html.escape(pages_cfg["contact_email"])}">{html.escape(pages_cfg["contact_email"])}</a>. Privacy and analytics details are listed on the site-wide <a href="/privacy#snipe-for-baddies">Privacy Policy</a>.</p>\n'
        "  </section>\n"
        "</main>"
    )
    return render_shell(
        pages_cfg,
        page,
        body,
        og_image="/assets/snipe-for-baddies/promo/hero-snipe-baddies.webp",
    )


def build_contact(pages_cfg: dict) -> str:
    page = next(p for p in pages_cfg["pages"] if p["slug"] == "contact")
    email = pages_cfg["contact_email"]
    fig_ref = render_figure(
        "/assets/snipe-for-baddies/frames/codes-redeem-box.webp",
        "In-game Snipe for Baddies Shop Codes box reference capture for reporting expired or newly added codes",
        "In-game Codes prompt reference when submitting code expiration or reward reports.",
    )
    body = (
        '<main id="main-content" class="sfb-guide-main">\n'
        '  <div class="sfb-page-head">\n'
        "    <h1>Contact the Snipe for Baddies Guide Hub</h1>\n"
        f'    <p class="sfb-byline">DressmakerGame.com &middot; Updated {html.escape(pages_cfg["updated"])}</p>\n'
        '    <p class="sfb-lead">Send code expirations, verified Gun Shop prices, new zone details, or correction requests for the Snipe for Baddies hub.</p>\n'
        "  </div>\n"
        '  <section class="sfb-section sfb-prose">\n'
        "    <h2>Direct Editorial Email</h2>\n"
        f'    <p>Reach the DressmakerGame.com editorial desk at <a href="mailto:{html.escape(email)}">{html.escape(email)}</a>. Include the page URL and what changed in-game so we can review and update our JSON data sources promptly.</p>\n'
        "    <h3>Helpful Details to Include</h3>\n"
        "    <ul>\n"
        "      <li><strong>Code updates:</strong> Exact code spelling, reward granted, or error message shown in the Shop Codes box.</li>\n"
        "      <li><strong>Zone &amp; sniper data:</strong> Exact Range gate, Gun Shop price, or new rarity drop name after an update.</li>\n"
        "      <li><strong>Rights &amp; takedowns:</strong> Specific image or asset path and ownership details.</li>\n"
        "    </ul>\n"
        f"{fig_ref}\n"
        '    <p>Note: We are an unofficial fan site and cannot restore lost Roblox items, reverse Robux purchases, or grant Admin Abuse events. For account or billing support, contact Roblox Support directly.</p>\n'
        "  </section>\n"
        "</main>"
    )
    return render_shell(
        pages_cfg,
        page,
        body,
        og_image="/assets/snipe-for-baddies/promo/hero-snipe-baddies.webp",
    )


def write_lf(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.replace("\r\n", "\n").encode("utf-8"))


def write_preserve_eol(path: Path, text: str, orig_raw: bytes) -> None:
    eol = "\r\n" if b"\r\n" in orig_raw else "\n"
    normalized = text.replace("\r\n", "\n").replace("\n", eol).encode("utf-8")
    if normalized != orig_raw:
        path.write_bytes(normalized)


def sync_shared_files(pages_cfg: dict) -> None:
    # 1. data/more-games.json + scripts/sync_more_games.py
    mg_path = DATA_DIR / "more-games.json"
    mg_raw = mg_path.read_bytes()
    mg = json.loads(mg_raw.decode("utf-8"))
    sfb_entry = {
        "id": "snipe-for-baddies",
        "name": "Snipe for Baddies",
        "url": "/snipe-for-baddies/",
        "image": "/assets/snipe-for-baddies/promo/hero-snipe-baddies.webp",
        "width": 768,
        "height": 432,
        "alt": "Snipe for Baddies pink heart sniper scope showcase",
        "summary": "Active Update 4 Roblox codes, all 16+1 zones including Jan 2 Doki Doki, 3 lobby secrets, and 6-pass Robux calculator.",
        "action": "Open guide hub",
        "home_featured": True,
    }
    ids = [g["id"] for g in mg["games"]]
    if "snipe-for-baddies" in ids:
        mg["games"][ids.index("snipe-for-baddies")] = sfb_entry
    else:
        mg["games"].append(sfb_entry)
    write_preserve_eol(mg_path, json.dumps(mg, ensure_ascii=False, indent=2) + "\n", mg_raw)
    subprocess.run([sys.executable, str(ROOT / "scripts" / "sync_more_games.py")], check=True)

    # 2. games-like-dressmaker.html contextual entry (preserve existing TDK/H1/canonical/other entries)
    gld_path = ROOT / "games-like-dressmaker.html"
    gld_raw = gld_path.read_bytes()
    gld_txt = gld_raw.decode("utf-8").replace("\r\n", "\n")
    if "/snipe-for-baddies/" not in gld_txt:
        bullet_anchor = '<li><strong>Choose <a href="/dressmakers-dream-codes/"'
        idx = gld_txt.find(bullet_anchor)
        if idx == -1:
            raise RuntimeError("Missing dressmakers-dream-codes bullet anchor in games-like-dressmaker.html")
        end_li = gld_txt.find("</li>", idx)
        if end_li == -1:
            raise RuntimeError("Malformed bullet anchor in games-like-dressmaker.html")
        sfb_bullet = (
            '\n          <li><strong>Choose <a href="/snipe-for-baddies/" class="text-appleBlue underline font-medium">Snipe for Baddies</a></strong> '
            "if you want a fast-paced Roblox baddie collection tycoon with active Update 4 codes, 16 live zones plus the Jan 2 Doki Doki event, Luck Dice mutations, and a Robux gamepass calculator.</li>"
        )
        gld_txt = gld_txt[: end_li + 5] + sfb_bullet + gld_txt[end_li + 5 :]

        card_anchor = '<a href="/dressmakers-dream-codes/" class="block bg-white border border-black/5 rounded-2xl p-4 shadow-soft hover:shadow-md transition">'
        cidx = gld_txt.find(card_anchor)
        if cidx == -1:
            raise RuntimeError("Missing dressmakers-dream-codes card anchor in games-like-dressmaker.html")
        end_a = gld_txt.find("</a>", cidx)
        if end_a == -1:
            raise RuntimeError("Malformed card anchor in games-like-dressmaker.html")
        sfb_card = (
            '\n        <a href="/snipe-for-baddies/" class="block bg-white border border-black/5 rounded-2xl p-4 shadow-soft hover:shadow-md transition">\n'
            '          <div class="font-medium text-appleBlue">Snipe for Baddies Guide Hub &rarr;</div>\n'
            '          <p class="text-sm text-black/60 mt-1">Active Update 4 codes, 16+1 zones &amp; Doki Doki event, lobby secrets, and 6-pass Robux calculator.</p>\n'
            "        </a>"
        )
        gld_txt = gld_txt[: end_a + 4] + sfb_card + gld_txt[end_a + 4 :]
        write_preserve_eol(gld_path, gld_txt, gld_raw)

    # 3. privacy.html anchor section (#snipe-for-baddies)
    priv_path = ROOT / "privacy.html"
    priv_raw = priv_path.read_bytes()
    priv_txt = priv_raw.decode("utf-8").replace("\r\n", "\n")
    if 'id="snipe-for-baddies"' not in priv_txt:
        contact_h2 = '  <h2 class="mt-10 text-2xl font-bold">Contact</h2>'
        if contact_h2 not in priv_txt:
            raise RuntimeError("Missing Contact heading anchor in privacy.html")
        sfb_priv = (
            '  <h2 id="snipe-for-baddies" class="mt-10 text-2xl font-bold">Snipe for Baddies Guide Hub</h2>\n'
            '  <p class="mt-4">The Snipe for Baddies hub (<code>/snipe-for-baddies/</code>) uses the same site-wide Cloudflare hosting, Google Analytics 4, Umami analytics, and Google AdSense settings described above (with ads excluded from hub About and Contact pages). Its code copy/filter helper, zone database filter, and Robux gamepass calculator run locally in your browser without sending personal data to external servers.</p>\n\n'
        )
        priv_txt = priv_txt.replace(contact_h2, sfb_priv + contact_h2, 1)
        write_preserve_eol(priv_path, priv_txt, priv_raw)

    # 4. _redirects (append 14 clean 301 rules before /data/*)
    red_path = ROOT / "_redirects"
    red_raw = red_path.read_bytes()
    red_txt = red_raw.decode("utf-8").replace("\r\n", "\n")
    sfb_rules = [
        "/snipe-for-baddies.html  /snipe-for-baddies/  301",
        "/snipe-for-baddies/index.html  /snipe-for-baddies/  301",
        "/snipe-for-baddies/codes.html  /snipe-for-baddies/codes/  301",
        "/snipe-for-baddies/codes/index.html  /snipe-for-baddies/codes/  301",
        "/snipe-for-baddies/how-to-play.html  /snipe-for-baddies/how-to-play/  301",
        "/snipe-for-baddies/how-to-play/index.html  /snipe-for-baddies/how-to-play/  301",
        "/snipe-for-baddies/zones-and-updates.html  /snipe-for-baddies/zones-and-updates/  301",
        "/snipe-for-baddies/zones-and-updates/index.html  /snipe-for-baddies/zones-and-updates/  301",
        "/snipe-for-baddies/gamepasses-and-upgrades.html  /snipe-for-baddies/gamepasses-and-upgrades/  301",
        "/snipe-for-baddies/gamepasses-and-upgrades/index.html  /snipe-for-baddies/gamepasses-and-upgrades/  301",
        "/snipe-for-baddies/about.html  /snipe-for-baddies/about/  301",
        "/snipe-for-baddies/about/index.html  /snipe-for-baddies/about/  301",
        "/snipe-for-baddies/contact.html  /snipe-for-baddies/contact/  301",
        "/snipe-for-baddies/contact/index.html  /snipe-for-baddies/contact/  301",
    ]
    missing_rules = [r for r in sfb_rules if r not in red_txt]
    if missing_rules:
        anchor = "/data/*  /404.html  404"
        if anchor not in red_txt:
            raise RuntimeError("Missing /data/* anchor in _redirects")
        red_txt = red_txt.replace(anchor, "\n".join(missing_rules) + "\n" + anchor, 1)
        write_preserve_eol(red_path, red_txt, red_raw)

    # 5. sitemap.xml (in-place order-preserving append / update for our 7 URLs only)
    sm_path = ROOT / "sitemap.xml"
    sm_raw = sm_path.read_bytes()
    sm_txt = sm_raw.decode("utf-8").replace("\r\n", "\n")
    origin = pages_cfg["site_origin"]
    for p in pages_cfg["pages"]:
        full_url = origin + p["url"]
        loc_tag = f"<loc>{full_url}</loc>"
        if loc_tag in sm_txt:
            pat = re.compile(
                rf"(<url>\s*<loc>{re.escape(full_url)}</loc>\s*<lastmod>)([^<]+)(</lastmod>)",
                re.S,
            )
            sm_txt = pat.sub(rf"\g<1>{p['updated']}\g<3>", sm_txt, count=1)
        else:
            block = (
                "  <url>\n"
                f"    <loc>{full_url}</loc>\n"
                f"    <lastmod>{p['updated']}</lastmod>\n"
                "  </url>\n"
            )
            sm_txt = sm_txt.replace("</urlset>", block + "</urlset>", 1)
    write_preserve_eol(sm_path, sm_txt, sm_raw)

    # 6. config/integrations.json (in-place order-preserving registration)
    int_path = ROOT / "config" / "integrations.json"
    int_raw = int_path.read_bytes()
    int_cfg = json.loads(int_raw.decode("utf-8"))
    all_files = [p["file"] for p in pages_cfg["pages"]]
    content_files = [p["file"] for p in pages_cfg["pages"] if not p.get("trust")]
    trust_files = [p["file"] for p in pages_cfg["pages"] if p.get("trust")]

    for entry in int_cfg["integrations"]:
        eid = entry["id"]
        if eid in ("script-00", "script-02"):
            for f in all_files:
                if f not in entry["include"]:
                    entry["include"].append(f)
        elif eid == "adsense-existing-owner":
            for f in content_files:
                if f not in entry["include"]:
                    entry["include"].append(f)
            for f in trust_files:
                if f not in entry["exclude"]:
                    entry["exclude"].append(f)

    v_codes = file_ver("/assets/snipe-for-baddies/codes-tool.js")
    v_zones = file_ver("/assets/snipe-for-baddies/zones-filter.js")
    v_gp = file_ver("/assets/snipe-for-baddies/gamepasses-calc.js")

    local_scripts = [
        {
            "id": "snipe-for-baddies-codes-tool",
            "kind": "runtime",
            "enabled": True,
            "authorization": "2026-12-28 Snipe for Baddies GAME_HUB local client-side code filter and clipboard copy helper.",
            "include": [
                "snipe-for-baddies/index.html",
                "snipe-for-baddies/codes/index.html",
            ],
            "exclude": [],
            "checks": [
                {
                    "attrs": {"src": f"/assets/snipe-for-baddies/codes-tool.js?v={v_codes}"},
                    "boolean_attrs": ["defer"],
                    "count": 1,
                    "location": "body",
                    "tag": "script",
                }
            ],
        },
        {
            "id": "snipe-for-baddies-zones-filter",
            "kind": "runtime",
            "enabled": True,
            "authorization": "2026-12-28 Snipe for Baddies GAME_HUB local client-side zones database search and release filter.",
            "include": ["snipe-for-baddies/zones-and-updates/index.html"],
            "exclude": [],
            "checks": [
                {
                    "attrs": {"src": f"/assets/snipe-for-baddies/zones-filter.js?v={v_zones}"},
                    "boolean_attrs": ["defer"],
                    "count": 1,
                    "location": "body",
                    "tag": "script",
                }
            ],
        },
        {
            "id": "snipe-for-baddies-gamepasses-calc",
            "kind": "runtime",
            "enabled": True,
            "authorization": "2026-12-28 Snipe for Baddies GAME_HUB local client-side Robux gamepass budget calculator.",
            "include": ["snipe-for-baddies/gamepasses-and-upgrades/index.html"],
            "exclude": [],
            "checks": [
                {
                    "attrs": {"src": f"/assets/snipe-for-baddies/gamepasses-calc.js?v={v_gp}"},
                    "boolean_attrs": ["defer"],
                    "count": 1,
                    "location": "body",
                    "tag": "script",
                }
            ],
        },
    ]
    existing_ids = {e["id"]: idx for idx, e in enumerate(int_cfg["integrations"])}
    for spec in local_scripts:
        if spec["id"] in existing_ids:
            int_cfg["integrations"][existing_ids[spec["id"]]] = spec
        else:
            int_cfg["integrations"].append(spec)
    write_preserve_eol(int_path, json.dumps(int_cfg, ensure_ascii=False, indent=2) + "\n", int_raw)

    # 7. .gitattributes (lock LF for new hub files)
    ga_path = ROOT / ".gitattributes"
    ga_raw = ga_path.read_bytes()
    ga_txt = ga_raw.decode("utf-8").replace("\r\n", "\n")
    ga_lines = [
        "assets/snipe-for-baddies/*.css text eol=lf",
        "assets/snipe-for-baddies/*.js text eol=lf",
        "data/snipe-for-baddies-*.json text eol=lf",
        "scripts/build_snipe_for_baddies_hub.py text eol=lf",
        "snipe-for-baddies/**/*.html text eol=lf",
    ]
    add_lines = [ln for ln in ga_lines if ln not in ga_txt]
    if add_lines:
        if not ga_txt.endswith("\n"):
            ga_txt += "\n"
        ga_txt += "\n".join(add_lines) + "\n"
        write_preserve_eol(ga_path, ga_txt, ga_raw)


def run_self_test(pages_cfg: dict, codes_cfg: dict, zones_cfg: dict, gp_cfg: dict) -> None:
    # 1. Dual-clock historical replay: on 2026-12-25 UPDATE4 and Christmas (expires Dec 27) are active; Dec 26 codes must not leak
    dt_dec25 = parse_iso_end("2026-12-25")
    a_dec25, e_dec25 = split_codes(codes_cfg, dt_dec25)
    assert [c["code"] for c in a_dec25] == ["UPDATE4", "Christmas"], f"Historical replay failed: {[c['code'] for c in a_dec25]}"
    assert len(e_dec25) == 0, f"Unexpected expired codes on Dec 25: {[c['code'] for c in e_dec25]}"
    html_dec25 = build_codes(pages_cfg, codes_cfg, dt_dec25)
    assert "updated 2026-12-25" in html_dec25 and "6,000 Cash" in html_dec25
    assert "HUSCO" not in html_dec25, "Future code HUSCO leaked anywhere into Dec 25 HTML"
    assert "BADDIES" not in html_dec25 and "KING" not in html_dec25, "Future Dec 26 codes leaked into Dec 25 HTML"

    # 2. As-of updated date (2026-12-28): 4 active codes (12,000 Cash), 1 expired (Christmas)
    dt_now = parse_iso_end(codes_cfg["updated"])
    a_now, e_now = split_codes(codes_cfg, dt_now)
    assert len(a_now) == 4 and len(e_now) == 1, f"Current snapshot mismatch: active={len(a_now)} expired={len(e_now)}"
    assert not is_review_overdue(codes_cfg, dt_now), "Review should not be overdue on updated date"
    html_now = build_codes(pages_cfg, codes_cfg, dt_now)
    assert "12,000" in html_now and "UPDATE4" in html_now and "HUSCO" in html_now
    assert "Lucky Snipe starter bundle" not in html_now, "Unverified Lucky Snipe bundle claim leaked"

    # 3. Overdue review_by check (2027-01-12 > 2027-01-11): must NOT fabricate Updated 2027-01-12, and hub must show re-check notice
    dt_over = parse_iso_end("2027-01-12")
    assert is_review_overdue(codes_cfg, dt_over), "Overdue review_by check failed"
    html_over = build_codes(pages_cfg, codes_cfg, dt_over)
    assert "Scheduled re-check notice" in html_over, "Overdue banner missing in rendered codes HTML"
    assert "Updated 2026-12-28" in html_over and "Updated 2027-01-12" not in html_over, "Overdue replay fabricated future Updated date"
    hub_over = build_hub(pages_cfg, codes_cfg, zones_cfg, gp_cfg, dt_over)
    assert "re-check due after 2027-01-11" in hub_over, "Hub mini-codes header missed overdue re-check notice"

    # 4. Zero-active-codes fallback check across table, lead, FAQ, and JSON-LD (zero contradiction)
    zero_cfg = json.loads(json.dumps(codes_cfg))
    for item in zero_cfg["codes"]:
        item["status"] = "expired"
        item["expires_at"] = "2026-12-27"
    html_zero = build_codes(pages_cfg, zero_cfg, dt_now)
    assert "No active Snipe for Baddies codes are listed as of 2026-12-28." in html_zero
    assert "0 Cash currently available from codes" in html_zero
    assert "6,000 Cash each" not in html_zero, "Stale 6,000 Cash claim leaked into zero-active FAQ"
    hub_zero = build_hub(pages_cfg, zero_cfg, zones_cfg, gp_cfg, dt_now)
    assert "0 Active Codes as of 2026-12-28" in hub_zero and "No active codes are confirmed as of 2026-12-28." in hub_zero

    # 5. Gamepasses total arithmetic (6 passes = 1,624 R$) + negative mutation assertion
    gp_sum = sum(int(g["price_robux"]) for g in gp_cfg["gamepasses"])
    assert len(gp_cfg["gamepasses"]) == 6 and gp_sum == 1624, f"Gamepass sum mismatch: {gp_sum}"
    mutated = json.loads(json.dumps(gp_cfg))
    mutated["gamepasses"].pop()
    try:
        build_gamepasses(pages_cfg, mutated)
        raise AssertionError("Expected negative mutation assertion to fail when removing a gamepass")
    except AssertionError as exc:
        if "Gamepass total arithmetic mismatch" not in str(exc):
            raise

    # 6. Zones count integrity (16 live + 1 upcoming = 17)
    live_z = [z for z in zones_cfg["zones"] if z["status_key"] == "live"]
    up_z = [z for z in zones_cfg["zones"] if z["status_key"] == "upcoming"]
    assert len(live_z) == zones_cfg["live_zone_count"] == 16
    assert len(up_z) == zones_cfg["upcoming_zone_count"] == 1

    # 7. Trust pages must never contain AdSense
    about_html = build_about(pages_cfg)
    contact_html = build_contact(pages_cfg)
    assert "adsbygoogle" not in about_html and "adsbygoogle" not in contact_html, "AdSense leaked onto trust page"

    print("SELF_TEST_PASS: 7/7 full-output assertions passed (Dec 25 replay, Dec 28 snapshot, overdue review_by, zero-active FAQ/JSON-LD consistency, 1,624 R$ arithmetic + negative mutation, 16+1 zones, zero-ad trust pages).")


def main() -> int:
    ap = argparse.ArgumentParser(description="Build Snipe for Baddies GAME_HUB pages.")
    ap.add_argument("--as-of-updated", action="store_true", help="Evaluate time-sensitive codes as of data updated date.")
    ap.add_argument("--as-of", help="Override reference UTC date (YYYY-MM-DD).")
    ap.add_argument("--sync-shared", action="store_true", help="Also sync shared site files (more-games, privacy, _redirects, sitemap, integrations, .gitattributes).")
    ap.add_argument("--self-test", action="store_true", help="Run built-in regression assertions and exit.")
    args = ap.parse_args()

    pages_cfg = json.loads((DATA_DIR / "snipe-for-baddies-pages.json").read_text(encoding="utf-8"))
    codes_cfg = json.loads((DATA_DIR / "snipe-for-baddies-codes.json").read_text(encoding="utf-8"))
    zones_cfg = json.loads((DATA_DIR / "snipe-for-baddies-zones.json").read_text(encoding="utf-8"))
    gp_cfg = json.loads((DATA_DIR / "snipe-for-baddies-gamepasses.json").read_text(encoding="utf-8"))

    if args.self_test:
        run_self_test(pages_cfg, codes_cfg, zones_cfg, gp_cfg)
        return 0

    if args.as_of:
        ref_dt = parse_iso_end(args.as_of)
    elif args.as_of_updated:
        ref_dt = parse_iso_end(codes_cfg["updated"])
    else:
        ref_dt = dt.datetime.now(dt.timezone.utc)

    outputs = {
        "snipe-for-baddies/index.html": build_hub(pages_cfg, codes_cfg, zones_cfg, gp_cfg, ref_dt),
        "snipe-for-baddies/codes/index.html": build_codes(pages_cfg, codes_cfg, ref_dt),
        "snipe-for-baddies/how-to-play/index.html": build_how_to_play(pages_cfg, zones_cfg),
        "snipe-for-baddies/zones-and-updates/index.html": build_zones(pages_cfg, zones_cfg),
        "snipe-for-baddies/gamepasses-and-upgrades/index.html": build_gamepasses(pages_cfg, gp_cfg),
        "snipe-for-baddies/about/index.html": build_about(pages_cfg),
        "snipe-for-baddies/contact/index.html": build_contact(pages_cfg),
    }

    for rel, content in outputs.items():
        write_lf(ROOT / rel, content)
    print(f"BUILT: {len(outputs)} pages for /snipe-for-baddies/ (ref={ref_dt.date().isoformat()}).")

    if args.sync_shared:
        sync_shared_files(pages_cfg)
        print("SYNCED: shared site files updated in-place.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
