#!/usr/bin/env python3
"""Deterministic generator for the Dress to Impress GAME_HUB on dressmakergame.com."""
import argparse
import datetime as dt
import hashlib
import html
import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
TEXT_EXTS = {".css", ".js", ".json", ".html", ".svg", ".txt", ".xml"}

GA4_INLINE = """    window.dataLayer = window.dataLayer || [];
    function gtag(){dataLayer.push(arguments);}
    gtag('js', new Date());
    gtag('config', 'G-RVY53PS7NP');"""

SHOP_CAT_ICONS = {
    "Full Outfit": "/assets/dress-to-impress/icons/shop-outfit.webp",
    "Top": "/assets/dress-to-impress/icons/shop-outfit.webp",
    "Bottom": "/assets/dress-to-impress/icons/shop-outfit.webp",
    "Headwear": "/assets/dress-to-impress/icons/shop-headwear.webp",
    "Footwear": "/assets/dress-to-impress/icons/shop-footwear.webp",
    "Accessory": "/assets/dress-to-impress/icons/shop-prop.webp",
    "Prop": "/assets/dress-to-impress/icons/shop-prop.webp",
}

THEME_CAT_ICONS = {
    "Aesthetics": "/assets/dress-to-impress/icons/cat-aesthetics.webp",
    "Decades & History": "/assets/dress-to-impress/icons/cat-decades.webp",
    "Fantasy & Glamour": "/assets/dress-to-impress/icons/cat-fantasy.webp",
    "Events & Everyday": "/assets/dress-to-impress/icons/cat-events.webp",
}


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
    raise ValueError(f"Unsupported image format for stdlib dimension reader: {rel_path}")


def parse_iso(value: str) -> dt.datetime:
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
    if entry.get("status") != "active":
        return False
    added = entry.get("added")
    if added and parse_iso_start(added) > ref_dt:
        return False
    exp = entry.get("expires_at")
    if exp and parse_iso(exp) <= ref_dt:
        return False
    return True


def is_review_overdue(codes_cfg: dict, ref_dt: dt.datetime) -> bool:
    rb = codes_cfg.get("review_by")
    if not rb:
        return False
    return ref_dt > parse_iso(rb)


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
        '  <section id="faq">\n'
        f"    <h2>{html.escape(heading)}</h2>\n"
        '    <div class="dti-faq-list">\n'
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


def render_breadcrumbs(page_url: str, items: list[tuple[str, str | None]]) -> tuple[str, str]:
    parts = []
    ld_list = []
    for idx, (label, href) in enumerate(items, 1):
        cls = ' class="dti-crumb-mid"' if 1 < idx < len(items) else ""
        if href:
            parts.append(f'<a{cls} href="{html.escape(href)}">{html.escape(label)}</a>')
            full = "https://dressmakergame.com" + href if href.startswith("/") else href
        else:
            parts.append(f'<span aria-current="page">{html.escape(label)}</span>')
            full = page_url
        if idx < len(items):
            sep_cls = ' class="dti-crumb-mid"' if idx > 1 else ""
            parts.append(f'<span{sep_cls} aria-hidden="true">&rsaquo;</span>')
        ld_item = {"@type": "ListItem", "position": idx, "name": label}
        if href:
            ld_item["item"] = full
        ld_list.append(ld_item)
    nav_html = '  <nav class="dti-crumb" aria-label="Breadcrumb">' + " ".join(parts) + "</nav>"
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
    badge = "/assets/dress-to-impress/icons/hub-badge.webp"
    bw, bh = img_dims(badge)
    return (
        '<header class="dti-header">\n'
        '  <div class="dti-header-inner">\n'
        '    <a class="dti-brand" href="/dress-to-impress/" aria-label="Dress to Impress Guide home">\n'
        f'      <img src="{badge}" alt="" width="{bw}" height="{bh}">\n'
        '      <span class="dti-brand-name">Dress to Impress<span class="dti-brand-sub">Guide &amp; Tools</span></span>\n'
        '    </a>\n'
        '    <nav class="dti-nav-wide" aria-label="Dress to Impress sections">\n'
        "      " + "\n      ".join(wide_links) + "\n"
        "    </nav>\n"
        '    <details class="dti-nav-mobile">\n'
        "      <summary>Menu</summary>\n"
        '      <nav class="dti-nav-mobile-panel" aria-label="Mobile sections">\n'
        "        " + "\n        ".join(mob_links) + "\n"
        "      </nav>\n"
        "    </details>\n"
        "  </div>\n"
        "</header>"
    )


def render_footer(pages_cfg: dict) -> str:
    fcfg = pages_cfg["footer"]
    col_blocks = []
    for col in fcfg["columns"]:
        links = "\n".join(
            f'          <li><a href="{html.escape(lk["href"])}">{html.escape(lk["label"])}</a></li>'
            for lk in col["links"]
        )
        col_blocks.append(
            "      <div>\n"
            f'        <h3>{html.escape(col["heading"])}</h3>\n'
            "        <ul>\n"
            f"{links}\n"
            "        </ul>\n"
            "      </div>"
        )
    upd_links = "\n".join(
        f'          <li><a href="{html.escape(u["href"])}">{html.escape(u["title"])}</a></li>'
        for u in pages_cfg["latest_updates"]
    )
    off_links = "\n".join(
        f'          <li><a href="{html.escape(o["href"])}" target="_blank" rel="noopener noreferrer">{html.escape(o["label"])}</a></li>'
        for o in fcfg["official"]
    )
    info_links = "\n".join(
        f'      <a href="{html.escape(i["href"])}">{html.escape(i["label"])}</a>'
        for i in fcfg["info"]
    )
    return (
        '<footer class="dti-footer">\n'
        '  <div class="dti-footer-inner">\n'
        "    <div>\n"
        "      <h2>Dress to Impress Guide</h2>\n"
        f'      <p>{html.escape(fcfg["tagline"])}</p>\n'
        f'      <p>{html.escape(fcfg["disclaimer"])}</p>\n'
        "    </div>\n"
        + "\n".join(col_blocks)
        + "\n"
        "      <div>\n"
        f'        <h3>Latest ({html.escape(pages_cfg["updated_short"])})</h3>\n'
        "        <ul>\n"
        f"{upd_links}\n"
        f"{off_links}\n"
        "        </ul>\n"
        "      </div>\n"
        "  </div>\n"
        '  <div class="dti-footer-bottom">\n'
        f'    <span>DressmakerGame.com &middot; Updated {html.escape(pages_cfg["updated_display"])}</span>\n'
        '    <div class="dti-footer-info">\n'
        f"{info_links}\n"
        "    </div>\n"
        "  </div>\n"
        "</footer>"
    )


def render_related(
    current_slug: str,
    active_code_count: int,
    theme_count: int,
    rank_count: int,
    max_advent_day: int,
    gamepass_count: int = 16,
) -> str:
    all_cards = [
        ("hub", "/dress-to-impress/", "Dress to Impress (DTI) Hub", "Overview, live active codes preview, and Winter 2026 updates."),
        ("codes", "/dress-to-impress/codes/", f"Active DTI Codes ({active_code_count})", "Filterable copyable Roblox codes, expired checks, and mobile DLC steps."),
        ("gamepasses", "/dress-to-impress/gamepasses/", f"Gamepasses ({gamepass_count}) & Robux Calc", "Official Roblox API prices, Dec 24 set sale drops, and S–C priority planner."),
        ("beginners-and-layering-guide", "/dress-to-impress/beginners-and-layering-guide/", "Beginner, Layering & Item Adjustment", "First 30-minute DTI plan, free 30-round Adjustment unlock, hair combos, and save caps."),
        ("winter-update", "/dress-to-impress/winter-update/", "Winter Update & Snowflakes", f"11-item Snowflake Shop budget calculator, minigame rates, and Day 1–{max_advent_day} Lana Elf spots."),
        ("themes", "/dress-to-impress/themes/", f"No-VIP Theme Database ({theme_count})", "Searchable outfit formulas, 2+1 palettes, and free code pairings."),
        ("ranks-and-style-showdown", "/dress-to-impress/ranks-and-style-showdown/", f"Ranks ({rank_count}) & Style Showdown", "Interactive Star calculator, Pro Server unlock guide, and elimination rewards."),
    ]
    picked = [c for c in all_cards if c[0] != current_slug][:5]
    items = "\n".join(
        "      <a class=\"dti-related-card\" href=\"" + html.escape(href) + "\">\n"
        f'        <span class="dti-related-title">{html.escape(title)}</span>\n'
        f'        <p class="dti-related-desc">{html.escape(desc)}</p>\n'
        "      </a>"
        for _, href, title, desc in picked
    )
    return (
        '  <section class="dti-related" aria-label="Related Dress to Impress guides">\n'
        "    <h2>Next Dress to Impress Guides</h2>\n"
        '    <div class="dti-related-grid">\n'
        f"{items}\n"
        "    </div>\n"
        "  </section>"
    )


def render_shell(
    *,
    pages_cfg: dict,
    slug: str,
    title: str,
    description: str,
    canonical: str,
    og_image: str,
    data_format: str,
    body_class: str,
    include_hub_css: bool,
    include_ads: bool,
    extra_ld: list[str],
    main_html: str,
    body_scripts: list[str] | None = None,
) -> str:
    theme_v = file_ver("assets/dress-to-impress/theme.css")
    css_links = [f'  <link rel="stylesheet" href="/assets/dress-to-impress/theme.css?v={theme_v}">']
    if include_hub_css:
        hub_v = file_ver("assets/dress-to-impress/hub.css")
        css_links.append(f'  <link rel="stylesheet" href="/assets/dress-to-impress/hub.css?v={hub_v}">')

    ads_line = ""
    if include_ads:
        ads_line = '  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-8830315294299920" crossorigin="anonymous"></script>\n'

    scripts_html = ""
    if body_scripts:
        scripts_html = "\n".join(body_scripts) + "\n"

    og_full = "https://dressmakergame.com" + og_image if og_image.startswith("/") else og_image
    ld_block = "\n".join(extra_ld)

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)}</title>
  <meta name="description" content="{html.escape(description)}">
  <link rel="canonical" href="{html.escape(canonical)}">
  <link rel="icon" href="/favicon.ico" sizes="any">
  <link rel="apple-touch-icon" href="/apple-touch-icon.png">
  <meta property="og:type" content="website">
  <meta property="og:title" content="{html.escape(title)}">
  <meta property="og:description" content="{html.escape(description)}">
  <meta property="og:url" content="{html.escape(canonical)}">
  <meta property="og:image" content="{html.escape(og_full)}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{html.escape(title)}">
  <meta name="twitter:description" content="{html.escape(description)}">
  <meta name="twitter:image" content="{html.escape(og_full)}">
  <script defer src="https://stats.megabonk.org/script.js" data-website-id="70babeba-7de2-44a5-a72a-a0d9ac469573"></script>
  <script async src="https://www.googletagmanager.com/gtag/js?id=G-RVY53PS7NP"></script>
  <script>
{GA4_INLINE}
  </script>
{ads_line}{chr(10).join(css_links)}
{ld_block}
</head>
<body class="dress-to-impress-theme {body_class}" data-format="{data_format}">
  <a class="dti-skip" href="#main-content">Skip to content</a>
{render_header(pages_cfg, slug)}
<main id="main-content" class="dti-main">
{main_html}
</main>
{render_footer(pages_cfg)}
{scripts_html}</body>
</html>
"""
    lines = [ln.rstrip() for ln in doc.replace("\r\n", "\n").split("\n")]
    return "\n".join(lines).rstrip("\n") + "\n"


def build_hub(
    pages_cfg: dict,
    codes_cfg: dict,
    winter_cfg: dict,
    themes_cfg: dict,
    ranks_cfg: dict,
    gp_cfg: dict,
    ref_dt: dt.datetime,
) -> str:
    active_codes = [c for c in codes_cfg["active_codes"] if is_active_as_of(c, ref_dt)]
    active_count = len(active_codes)
    overdue = is_review_overdue(codes_cfg, ref_dt)
    theme_count = len(themes_cfg["themes"])
    shop_count = len(winter_cfg["shop_items"])
    shop_total = sum(int(i["cost"]) for i in winter_cfg["shop_items"])
    max_advent_day = max(int(d["day"]) for d in winter_cfg["advent_days"])
    rank_count = len(ranks_cfg["ranks"])
    gp_count = len(gp_cfg["gamepasses"])

    hero_img = "/assets/dress-to-impress/promo/hero-winter-2026.webp"
    hw, hh = img_dims(hero_img)

    cards_html = []
    for c in pages_cfg["hub_cards"]:
        iw, ih = img_dims(c["icon"])
        desc = c["desc"]
        if c["href"] == "/dress-to-impress/codes/":
            desc = f"Filterable list of {active_count} active Roblox codes, expired code checks, and mobile DLC doll code steps."
        elif c["href"] == "/dress-to-impress/themes/":
            desc = f"Searchable outfit formulas, 2+1 color palettes, and free code pairings for {theme_count} tricky aesthetics and decades."
        cards_html.append(
            f'    <a class="dti-task-card" href="{html.escape(c["href"])}">\n'
            f'      <img src="{html.escape(c["icon"])}" alt="" width="{iw}" height="{ih}">\n'
            "      <div>\n"
            f'        <div class="dti-task-title">{html.escape(c["title"])}</div>\n'
            f'        <span class="dti-task-badge">{html.escape(c["badge"])}</span>\n'
            f'        <p class="dti-task-desc">{html.escape(desc)}</p>\n'
            "      </div>\n"
            "    </a>"
        )

    preview_rows = []
    for c in active_codes[:5]:
        code_esc = html.escape(c["code"])
        preview_rows.append(
            "        <tr>\n"
            f"          <td><code>{code_esc}</code></td>\n"
            f"          <td>{html.escape(c['reward'])}</td>\n"
            f"          <td><span class=\"dti-tag\">{html.escape(c['category'])}</span></td>\n"
            f'          <td><button type="button" class="dti-btn dti-btn-secondary dti-btn-sm" data-copy-code="{code_esc}">Copy</button></td>\n'
            "        </tr>"
        )
    if not preview_rows:
        preview_rows.append(
            "        <tr>\n"
            "          <td colspan=\"4\">No active codes listed for the selected reference date. Check the full Codes page for status updates.</td>\n"
            "        </tr>"
        )

    review_banner = ""
    if overdue:
        review_banner = f' <span class="dti-tag dti-tag-new">Recheck due (past {html.escape(codes_cfg["review_by"])})</span>'

    updates_html = "\n".join(
        "      <li>\n"
        f'        <span class="dti-update-date">{html.escape(u["date"])}</span>'
        f'<a href="{html.escape(u["href"])}"><strong>{html.escape(u["title"])}</strong></a>\n'
        f'        <p style="margin:4px 0 0;font-size:0.9rem;color:var(--dti-muted);">{html.escape(u["summary"])}</p>\n'
        "      </li>"
        for u in pages_cfg["latest_updates"]
    )

    faqs = list(pages_cfg["hub_faqs"])
    faqs.insert(
        1,
        {
            "q": "How many active codes are currently listed for Dress to Impress?",
            "a": f"There are {active_count} active Roblox promo codes listed as of {codes_cfg['updated_display']}, led by the December 2026 Winter Update code SNOWBALL (Winter Puppy Pet).",
        },
    )
    faq_html, faq_ld = render_faq_section(faqs)
    codes_js_v = file_ver("assets/dress-to-impress/codes-tool.js")

    quick_chips = "\n".join(
        f'          <span class="dti-code-chip"><code>{html.escape(c["code"])}</code>'
        f'<button type="button" data-copy-code="{html.escape(c["code"])}">Copy</button></span>'
        for c in active_codes[:3]
    )

    lead_card = pages_cfg["hub_cards"][0]
    lead_desc = f"Filterable list of {active_count} active Roblox codes, expired code checks, and mobile DLC doll code steps."
    redeem_img = "/assets/dress-to-impress/frames/codes-redeem-ui.webp"
    rw, rh = img_dims(redeem_img)

    index_rows = []
    for idx, c in enumerate(pages_cfg["hub_cards"][1:], 2):
        iw, ih = img_dims(c["icon"])
        desc = c["desc"]
        if c["href"] == "/dress-to-impress/themes/":
            desc = f"Searchable outfit formulas, 2+1 color palettes, and free code pairings for {theme_count} tricky aesthetics and decades."
        index_rows.append(
            f'      <a class="dti-index-row" href="{html.escape(c["href"])}">\n'
            f'        <span class="dti-index-num">{idx:02d}</span>\n'
            f'        <img src="{html.escape(c["icon"])}" alt="" width="{iw}" height="{ih}">\n'
            '        <div class="dti-index-copy">\n'
            f'          <strong>{html.escape(c["title"])}</strong>\n'
            f'          <span>{html.escape(desc)}</span>\n'
            '        </div>\n'
            f'        <span class="dti-index-tag">{html.escape(c["badge"])}</span>\n'
            '      </a>'
        )

    main_html = f"""  <section class="dti-runway" aria-label="Dress to Impress hub overview">
    <img class="dti-runway-bg" src="{hero_img}" alt="" width="{hw}" height="{hh}">
    <div class="dti-wrap dti-runway-in">
      <div>
        <p class="dti-issue-line"><span class="dti-issue-tag">Winter Update 2026</span><span>Unofficial DTI Fan Guide &middot; Roblox Free to Play &middot; Updated {html.escape(pages_cfg["updated_display"])}</span></p>
        <h1>Dress to Impress <em>Guide &amp; Wiki</em></h1>
        <p class="dti-runway-lead">Copy {active_count} active December 2026 Dress to Impress (DTI) codes, compare all {gp_count} official gamepass prices, budget {shop_count} Snowflake Shop items ({shop_total:,} Snowflakes total), master 30-round Item Adjustment layering, search {theme_count} no-VIP theme formulas, and calculate your exact Star gap across {rank_count} ranks.</p>
        <div class="dti-hero-actions">
          <a class="dti-btn dti-btn-primary" href="/dress-to-impress/codes/">Copy {active_count} Live Codes</a>
          <a class="dti-btn dti-btn-secondary" href="/dress-to-impress/winter-update/">Snowflake Calculator</a>
        </div>
      </div>
      <figure class="dti-cover-frame">
        <span class="dti-cover-ribbon">Winter Gala &middot; Day 1&ndash;{max_advent_day}</span>
        <img src="{hero_img}" alt="Dress to Impress Winter Update 2026 promotional artwork featuring a winter royal avatar with frost crown" width="{hw}" height="{hh}">
      </figure>
    </div>
  </section>

  <div class="dti-wrap dti-code-ribbon-wrap">
    <div class="dti-code-ribbon" aria-label="Quick copy top active codes">
      <div class="dti-ribbon-label">
        <strong>{active_count} Active Codes Live</strong>
        <span>One-click copy &middot; {html.escape(codes_cfg["updated_display"])}</span>
      </div>
      <div class="dti-ribbon-chips">
{quick_chips}
      </div>
      <a class="dti-btn dti-btn-primary dti-btn-sm" href="/dress-to-impress/codes/">All {active_count} Codes &rarr;</a>
    </div>
  </div>

  <div class="dti-wrap">
  <section class="dti-editorial-spread" data-hub-entries aria-label="Core Dress to Impress guides">
    <a class="dti-lead-feature" href="{html.escape(lead_card["href"])}">
      <div class="dti-lead-feature-img">
        <img src="{redeem_img}" alt="" width="{rw}" height="{rh}">
      </div>
      <div class="dti-lead-feature-body">
        <span class="dti-lead-kicker">01 &middot; {html.escape(lead_card["badge"])}</span>
        <strong>{html.escape(lead_card["title"])}</strong>
        <p>{html.escape(lead_desc)}</p>
      </div>
    </a>
    <nav class="dti-index-list" aria-label="Runway tools and databases">
{chr(10).join(index_rows)}
    </nav>
  </section>

  <section class="dti-preview-box" aria-label="Latest active codes preview">
    <div class="dti-preview-top">
      <h2 style="margin:0;border:none;padding:0;">Latest Active Codes ({active_count} Total){review_banner}</h2>
      <div style="display:flex;flex-wrap:wrap;gap:8px;">
        <a class="dti-btn dti-btn-secondary dti-btn-sm" href="/dress-to-impress/codes/?cat=Full+Set#codes-table">Filter Full Sets</a>
        <a class="dti-btn dti-btn-primary dti-btn-sm" href="/dress-to-impress/codes/">View All {active_count} Codes</a>
      </div>
    </div>
    <p class="dti-scroll-hint">Swipe table horizontally to access the Copy buttons &rarr;</p>
    <div class="dti-table-wrap" style="margin:0;">
      <table class="dti-table">
        <thead>
          <tr>
            <th>Code</th>
            <th>Reward</th>
            <th>Category</th>
            <th>Copy</th>
          </tr>
        </thead>
        <tbody>
{chr(10).join(preview_rows)}
        </tbody>
      </table>
    </div>
  </section>

  <section aria-label="Latest updates">
    <h2>Latest Dress to Impress Updates</h2>
    <ul class="dti-updates-list">
{updates_html}
    </ul>
  </section>

  <section aria-label="Browse guides by category">
    <h2>Browse All Hub Sections</h2>
    <div class="dti-info-grid">
      <div class="dti-card">
        <h3>Codes &amp; Free Rewards</h3>
        <p>Filter {active_count} active codes by item type, avoid expired codes like 3YEARS and 10BILLION, and follow official desktop or mobile DLC doll steps.</p>
        <p><a href="/dress-to-impress/codes/">Open Active Codes Database &rarr;</a></p>
      </div>
      <div class="dti-card">
        <h3>Winter Update 2026 Event</h3>
        <p>Plan your {shop_total:,}-Snowflake shopping list, compare Santa's Workshop vs. Ice Skating yields, and track Day 1–Day {max_advent_day} Lana Elf locations.</p>
        <p><a href="/dress-to-impress/winter-update/">Open Winter Update &amp; Calculator &rarr;</a></p>
      </div>
      <div class="dti-card">
        <h3>No-VIP Theme Formulas</h3>
        <p>Search {theme_count} frequently missed themes (Acubi, Avant-Garde, Rococo, Gyaru, Dark Coquette) with free code pairings and 2+1 color palettes.</p>
        <p><a href="/dress-to-impress/themes/">Open Theme Formula Database &rarr;</a></p>
      </div>
      <div class="dti-card">
        <h3>Gamepasses &amp; Robux Planner</h3>
        <p>Compare all {gp_count} official Roblox API DTI gamepasses (including Dec 24 clothing set sale prices), S–C priority tiers, and Robux starter budgets.</p>
        <p><a href="/dress-to-impress/gamepasses/">Open Gamepasses Calculator &rarr;</a></p>
      </div>
      <div class="dti-card">
        <h3>Beginner, Layering &amp; Adjustment</h3>
        <p>Follow a 30-minute DTI roadmap, unlock Accessory Adjustment free in 30 rounds, master 18&ndash;24 item layering, hair combos, and 40/100 save limits.</p>
        <p><a href="/dress-to-impress/beginners-and-layering-guide/">Open Beginner &amp; Layering Guide &rarr;</a></p>
      </div>
      <div class="dti-card">
        <h3>Ranks &amp; Style Showdown</h3>
        <p>Check your distance to Pro Servers (3,000 Stars), Trend Setter (6,000), Top Model (25,000), and Fashion Goddess (150,000) plus 1–3 win Showdown rules.</p>
        <p><a href="/dress-to-impress/ranks-and-style-showdown/">Open Rank Calculator &amp; Showdown Guide &rarr;</a></p>
      </div>
    </div>
  </section>

  <section class="dti-prose" aria-label="About Dress to Impress">
    <h2>About Dress to Impress (DTI) on Roblox</h2>
    <p>Created by <strong>Dress To Impress Group</strong>, Dress to Impress (widely shortened to <strong>DTI</strong>) is a free multiplayer fashion competition on Roblox where up to 13 players per server style outfits around a rotating theme, walk the runway, and vote 1 to 5 stars to earn Ranks and unlock Pro Servers. Play directly on the <a href="{html.escape(pages_cfg["roblox_url"])}" target="_blank" rel="noopener noreferrer">official Dress to Impress Roblox page</a>, or redeem physical doll tokens via the <a href="{html.escape(pages_cfg["dlc_portal_url"])}" target="_blank" rel="noopener noreferrer">official Play Dress to Impress DLC portal</a>.</p>
  </section>

{faq_html}
  </div>"""

    return render_shell(
        pages_cfg=pages_cfg,
        slug="hub",
        title="Dress to Impress Guide & Wiki: Codes, Winter Calc & Themes",
        description=f"Copy {active_count} active Dress to Impress codes (Dec 2026), plan Winter Snowflake Shop costs, search {theme_count} no-VIP theme formulas, and calculate all {rank_count} ranks.",
        canonical="https://dressmakergame.com/dress-to-impress/",
        og_image=hero_img,
        data_format="hub",
        body_class="dress-to-impress-hub",
        include_hub_css=True,
        include_ads=True,
        extra_ld=[faq_ld],
        main_html=main_html,
        body_scripts=[f'  <script defer src="/assets/dress-to-impress/codes-tool.js?v={codes_js_v}"></script>'],
    )


def build_codes(
    pages_cfg: dict,
    codes_cfg: dict,
    winter_cfg: dict,
    themes_cfg: dict,
    ranks_cfg: dict,
    ref_dt: dt.datetime,
) -> str:
    active = [c for c in codes_cfg["active_codes"] if is_active_as_of(c, ref_dt)]
    active_count = len(active)
    overdue = is_review_overdue(codes_cfg, ref_dt)
    system_live = bool(codes_cfg.get("code_system_live", True))
    crumb_html, crumb_ld = render_breadcrumbs(
        "https://dressmakergame.com/dress-to-impress/codes/",
        [
            ("Dress to Impress Hub", "/dress-to-impress/"),
            ("Active Codes", None),
        ],
    )

    cats = sorted({c["category"] for c in active})
    cat_opts = "\n".join(
        f'        <option value="{html.escape(cat)}">{html.escape(cat)} ({sum(1 for c in active if c["category"] == cat)})</option>'
        for cat in cats
    )

    rows = []
    for c in active:
        code_esc = html.escape(c["code"])
        tag_cls = "dti-tag dti-tag-new" if c.get("tag") == "New Winter 2026" else "dti-tag"
        rows.append(
            f'        <tr data-code-row data-category="{html.escape(c["category"])}">\n'
            f'          <td><code>{code_esc}</code><br><span class="{tag_cls}" style="margin-top:4px;">{html.escape(c.get("tag", "Active"))}</span></td>\n'
            f'          <td><strong>{html.escape(c["reward"])}</strong><br><span style="font-size:0.84rem;color:var(--dti-muted);">{html.escape(c.get("note", ""))}</span></td>\n'
            f'          <td>{html.escape(c["category"])}</td>\n'
            f'          <td>{html.escape(c.get("added", codes_cfg["updated"]))}</td>\n'
            f'          <td><button type="button" class="dti-btn dti-btn-secondary dti-btn-sm" data-copy-code="{code_esc}">Copy</button></td>\n'
            "        </tr>"
        )
    if not rows:
        empty_msg = (
            "No active promo codes are currently listed for this date."
            if system_live
            else "The in-game code redemption box is currently disabled."
        )
        rows.append(
            "        <tr>\n"
            f'          <td colspan="5"><strong>0 active codes:</strong> {html.escape(empty_msg)}</td>\n'
            "        </tr>"
        )

    review_note = (
        f" Scheduled recheck passed ({codes_cfg['review_by']})—verify new drops in-game before redeeming older seasonal items."
        if overdue
        else ""
    )

    exp_rows = "\n".join(
        "        <tr>\n"
        f"          <td><code>{html.escape(e['code'])}</code></td>\n"
        f"          <td>{html.escape(e['reward'])}</td>\n"
        f"          <td>{html.escape(e['expired'])}</td>\n"
        "        </tr>"
        for e in codes_cfg["expired_codes"]
    )

    ui_img = "/assets/dress-to-impress/frames/codes-redeem-ui.webp"
    uw, uh = img_dims(ui_img)
    faq_html, faq_ld = render_faq_section(codes_cfg["faqs"])
    max_advent_day = max(int(d["day"]) for d in winter_cfg["advent_days"])
    related_html = render_related("codes", active_count, len(themes_cfg["themes"]), len(ranks_cfg["ranks"]), max_advent_day)
    js_v = file_ver("assets/dress-to-impress/codes-tool.js")

    main_html = f"""{crumb_html}
  <h1>Dress to Impress Codes ({html.escape(pages_cfg["updated_short"])})</h1>
  <p class="dti-meta">DressmakerGame.com &middot; Updated {html.escape(codes_cfg["updated_display"])} &middot; Winter Update 2026 &middot; {active_count} active codes</p>

  <div class="dti-answer-box">
    <p><strong>{active_count} active Dress to Impress (DTI) codes &middot; updated {html.escape(codes_cfg["updated_display"])}.</strong> Cross-checked across multiple community trackers and expired-code lists so recently retired codes like <code>3YEARS</code>, <code>ANNIVERSARY</code>, <code>10BILLION</code>, and <code>KATSEYE</code> are kept out of the active table. Availability may change without notice.{html.escape(review_note)}</p>
  </div>

  <div class="dti-filter-bar" role="region" aria-label="Filter Dress to Impress codes">
    <div class="dti-field">
      <label for="codes-search">Search code or reward</label>
      <input id="codes-search" type="search" placeholder="e.g. SNOWBALL, mermaid, boots, dress...">
    </div>
    <div class="dti-field">
      <label for="codes-category">Item Category</label>
      <select id="codes-category">
        <option value="all">All Categories ({active_count})</option>
{cat_opts}
      </select>
    </div>
  </div>
  <div class="dti-count-bar">
    <p id="codes-count" class="dti-count-line" aria-live="polite">Showing {active_count} of {active_count} active codes</p>
    <button id="codes-reset" type="button" class="dti-btn dti-btn-secondary dti-btn-sm">Reset filters</button>
  </div>

  <p class="dti-scroll-hint">Swipe table horizontally to access the Copy buttons &rarr;</p>
  <div id="codes-table" class="dti-table-wrap">
    <table id="dti-codes-table" class="dti-table">
      <thead>
        <tr>
          <th>Code</th>
          <th>Reward</th>
          <th>Category</th>
          <th>Added</th>
          <th>Copy</th>
        </tr>
      </thead>
      <tbody>
{chr(10).join(rows)}
      </tbody>
    </table>
  </div>

  <nav class="dti-toc" aria-label="On this page">
    <a href="#how-to-redeem">How to Redeem</a>
    <a href="#dlc-doll-codes">Mobile &amp; Doll DLC Codes</a>
    <a href="#expired-codes">Expired Codes ({len(codes_cfg["expired_codes"])})</a>
    <a href="#where-new-codes">Where New Codes Drop</a>
    <a href="#faq">FAQ</a>
  </nav>

  <section id="how-to-redeem" class="dti-prose">
    <h2>How to Redeem Dress to Impress Codes</h2>
    <ol>
      <li>Launch <a href="{html.escape(codes_cfg["official_url"])}" target="_blank" rel="noopener noreferrer">Dress to Impress on Roblox</a> and wait until your avatar loads into the lobby or dressing room.</li>
      <li>Select the <strong>Handbag (Codes)</strong> button on the left side of the screen.</li>
      <li>Paste an active code from the table above into the text field—watch for digits replacing letters such as <code>0</code> in <code>S3M_0W3N_Y4Y</code> and <code>11</code> in <code>CA11MEHHALEY</code>.</li>
      <li>Press <strong>Redeem</strong> to unlock the item immediately in your closet rewards tab (eyelashes from <code>SUBM15CY</code> now appear in Lana's Salon makeup menu).</li>
    </ol>
    <figure class="dti-figure">
      <img src="{ui_img}" alt="In-game Dress to Impress Codes popup showing the pink DLC Codes button at the top, code text box, and Redeem button" width="{uw}" height="{uh}" loading="lazy">
      <figcaption>In-game Codes popup showing the standard Redeem input field and the top pink DLC Codes button for physical merchandise tokens.</figcaption>
    </figure>
  </section>

  <section id="dlc-doll-codes" class="dti-prose">
    <h2>Physical Doll DLC Codes (Desktop vs. Mobile / iOS)</h2>
    <p>Scratch-off tokens packaged with physical Dress to Impress dolls are single-use and do not go into the standard promo text box:</p>
    <ul>
      <li><strong>Desktop &amp; Supported Devices:</strong> Open the in-game Codes popup, click the pink <strong>DLC Codes</strong> button along the top border, and enter your unique token.</li>
      <li><strong>Mobile / iOS Web Redemption:</strong> If the in-game DLC button is unavailable on your device, redeem your code on the <a href="{html.escape(codes_cfg["dlc_portal_url"])}" target="_blank" rel="noopener noreferrer">official Play Dress to Impress DLC portal</a>. According to official merchandise guidelines, you must <strong>log into Dress to Impress within 24 hours</strong> after web redemption or the claim expires and must be re-entered.</li>
    </ul>
  </section>

  <section id="expired-codes">
    <h2>Recently Expired &amp; Replaced Codes</h2>
    <p class="dti-prose">Several widely shared lists still show retired milestone and event codes as active. The codes below are confirmed expired as of {html.escape(codes_cfg["updated_display"])}:</p>
    <div class="dti-table-wrap">
      <table class="dti-table">
        <thead>
          <tr>
            <th>Expired Code</th>
            <th>Former Reward / Replacement</th>
            <th>Retired</th>
          </tr>
        </thead>
        <tbody>
{exp_rows}
        </tbody>
      </table>
    </div>
  </section>

  <section id="where-new-codes" class="dti-prose">
    <h2>Where New DTI Codes Are Posted</h2>
    <p>Dress To Impress Group drops new DTI codes alongside major seasonal events (such as the December 12 Winter Update code <code>SNOWBALL</code>), milestone visit targets, and creator collaborations. New items and event dates are announced on the official Roblox experience page and community channels. Pair your unlocked free items with our <a href="/dress-to-impress/themes/">No-VIP Theme Formula Database</a>, learn clean 18-item layering in our <a href="/dress-to-impress/beginners-and-layering-guide/">Beginner &amp; Layering Guide</a>, or compare paid passes in the <a href="/dress-to-impress/gamepasses/">DTI Gamepasses &amp; Robux Calculator</a>.</p>
  </section>

{faq_html}
{related_html}"""

    return render_shell(
        pages_cfg=pages_cfg,
        slug="codes",
        title=f"Dress to Impress Codes ({pages_cfg['updated_short']}): {active_count} Active & DLC",
        description=f"Copy all {active_count} active Roblox Dress to Impress codes including SNOWBALL (Dec 2026), check expired codes like 3YEARS, and redeem mobile doll DLC tokens.",
        canonical="https://dressmakergame.com/dress-to-impress/codes/",
        og_image=ui_img,
        data_format="codes",
        body_class="dress-to-impress-guide",
        include_hub_css=False,
        include_ads=True,
        extra_ld=[crumb_ld, faq_ld],
        main_html=main_html,
        body_scripts=[f'  <script defer src="/assets/dress-to-impress/codes-tool.js?v={js_v}"></script>'],
    )


def build_winter(
    pages_cfg: dict,
    codes_cfg: dict,
    winter_cfg: dict,
    themes_cfg: dict,
    ranks_cfg: dict,
    ref_dt: dt.datetime,
) -> str:
    active_count = len([c for c in codes_cfg["active_codes"] if is_active_as_of(c, ref_dt)])
    items = winter_cfg["shop_items"]
    total_items = len(items)
    total_cost = sum(int(i["cost"]) for i in items)
    payout_ref = int(winter_cfg["santas_workshop_payout_ref"])
    high_items = [i for i in items if i["priority"] == "High"]
    high_cost = sum(int(i["cost"]) for i in high_items)
    high_runs = (high_cost + payout_ref - 1) // payout_ref

    crumb_html, crumb_ld = render_breadcrumbs(
        "https://dressmakergame.com/dress-to-impress/winter-update/",
        [
            ("Dress to Impress Hub", "/dress-to-impress/"),
            ("Winter Update 2026", None),
        ],
    )

    cats = sorted({i["category"] for i in items})
    cat_opts = "\n".join(
        f'        <option value="{html.escape(cat)}">{html.escape(cat)} ({sum(1 for i in items if i["category"] == cat)})</option>'
        for cat in cats
    )

    shop_rows = []
    for it in items:
        icon = SHOP_CAT_ICONS.get(it["category"], "/assets/dress-to-impress/icons/shop-outfit.webp")
        iw, ih = img_dims(icon)
        checked = " checked" if it["priority"] == "High" else ""
        prio_cls = "dti-tag dti-tag-new" if it["priority"] == "High" else "dti-tag"
        shop_rows.append(
            f'        <tr data-shop-row data-name="{html.escape(it["name"])}" data-cost="{int(it["cost"])}" data-category="{html.escape(it["category"])}" data-priority="{html.escape(it["priority"])}">\n'
            f'          <td><div class="dti-cell-entity"><input class="dti-check" type="checkbox" aria-label="Select {html.escape(it["name"])}"{checked}><img class="dti-cell-icon" src="{icon}" alt="" width="{iw}" height="{ih}"><strong>{html.escape(it["name"])}</strong></div></td>\n'
            f'          <td>{html.escape(it["category"])}</td>\n'
            f'          <td><strong>{int(it["cost"]):,}</strong></td>\n'
            f'          <td><span class="{prio_cls}">{html.escape(it["priority"])}</span></td>\n'
            f'          <td>{html.escape(it["note"])}</td>\n'
            "        </tr>"
        )

    mg_rows = "\n".join(
        "        <tr>\n"
        f'          <td><strong>{html.escape(m["name"])}</strong></td>\n'
        f'          <td><span class="dti-tag dti-tag-frost">{html.escape(m["speed_tier"])}</span></td>\n'
        f'          <td>{html.escape(m["reported_yield"])}</td>\n'
        f'          <td>{html.escape(m["location"])} &mdash; {html.escape(m["tip"])}</td>\n'
        "        </tr>"
        for m in winter_cfg["minigames"]
    )

    adv_rows = "\n".join(
        "        <tr>\n"
        f'          <td><strong>Day {int(d["day"])}</strong><br><span style="font-size:0.82rem;color:var(--dti-muted);">{html.escape(d["date"])}</span></td>\n'
        f'          <td>{html.escape(d["server_type"])}</td>\n'
        f'          <td>{html.escape(d["location"])}</td>\n'
        f'          <td><strong>{html.escape(d["reward"])}</strong></td>\n'
        "        </tr>"
        for d in winter_cfg["advent_days"]
    )

    ui_list = "\n".join(f"      <li>{html.escape(u)}</li>" for u in winter_cfg["ui_changes"])

    bonus_cfg = winter_cfg.get("advent_completion_bonus")
    bonus_callout_html = ""
    if bonus_cfg:
        bonus_callout_html = (
            '\n    <div class="dti-callout-frost">\n'
            f'      <p><strong>15-Day Completion Bonus ({html.escape(bonus_cfg["name"])} + {html.escape(bonus_cfg["badge"])}):</strong> {html.escape(bonus_cfg["unlock"])} {html.escape(bonus_cfg["details"])}</p>\n'
            "    </div>"
        )

    secret_quest = winter_cfg.get("secret_quest")
    secret_toc_link = ""
    secret_section_html = ""
    if secret_quest:
        sq_id = html.escape(secret_quest["id"])
        sq_steps = "\n".join(f"      <li>{html.escape(st)}</li>" for st in secret_quest["steps"])
        secret_toc_link = f'\n    <a href="#{sq_id}">Secret Polar Bear Quest</a>'
        secret_section_html = (
            f'\n\n  <section id="{sq_id}" class="dti-prose">\n'
            f'    <h2>{html.escape(secret_quest["title"])}</h2>\n'
            f'    <p><strong>Reward (Added {html.escape(secret_quest["added"])}):</strong> {html.escape(secret_quest["reward"])}. {html.escape(secret_quest["no_code_note"])}</p>\n'
            "    <ol>\n"
            f"{sq_steps}\n"
            "    </ol>\n"
            "  </section>"
        )

    img_work = "/assets/dress-to-impress/frames/winter-santas-workshop-ui.webp"
    ww, wh = img_dims(img_work)
    img_map = "/assets/dress-to-impress/frames/winter-candy-cane-map.webp"
    mw, mh = img_dims(img_map)
    img_pat = "/assets/dress-to-impress/frames/winter-patterns-closet-ui.webp"
    pw, ph = img_dims(img_pat)

    faq_html, faq_ld = render_faq_section(winter_cfg["faqs"])
    max_advent_day = max(int(d["day"]) for d in winter_cfg["advent_days"])
    related_html = render_related("winter-update", active_count, len(themes_cfg["themes"]), len(ranks_cfg["ranks"]), max_advent_day)
    js_v = file_ver("assets/dress-to-impress/winter-calc.js")

    main_html = f"""{crumb_html}
  <h1>Dress to Impress Winter Update 2026: Snowflake Calculator &amp; Advent Calendar</h1>
  <p class="dti-meta">DressmakerGame.com &middot; Updated {html.escape(winter_cfg["updated_display"])} &middot; Launched Dec 12, 2026 &middot; {total_items} Snowflake Shop items</p>

  <p class="dti-prose">Use the interactive Dress to Impress (DTI) Snowflake Shop budget planner below to tick the winter items you want and estimate how many <strong>Santa's Workshop</strong> deliveries (~{payout_ref:,} Snowflakes each, community-reported) you still need. Standard runway rounds do not drop Snowflakes—farm Freeplay London minigames and Daily Tasks instead. Looking for the new Royal Regalia pass or December 24 Robux set sale prices? Check the <a href="/dress-to-impress/gamepasses/">DTI Gamepasses Calculator</a>.</p>

  <section id="snowflake-calculator" aria-label="Snowflake Shop budget calculator">
    <h2 style="margin-top:16px;">Snowflake Shop Budget Calculator</h2>
    <div class="dti-filter-bar">
      <div class="dti-field">
        <label for="owned-snowflakes">Your Current Snowflakes</label>
        <input id="owned-snowflakes" type="number" min="0" step="1" value="0" inputmode="numeric">
      </div>
      <div class="dti-field">
        <label for="shop-search">Search winter item</label>
        <input id="shop-search" type="search" placeholder="e.g. Antlers, Skates, Heels...">
      </div>
      <div class="dti-field">
        <label for="shop-category">Category</label>
        <select id="shop-category">
          <option value="all">All Categories ({total_items})</option>
{cat_opts}
        </select>
      </div>
      <div class="dti-field">
        <label for="shop-sort">Sort by</label>
        <select id="shop-sort">
          <option value="cost-desc">Cost (High to Low)</option>
          <option value="cost-asc">Cost (Low to High)</option>
          <option value="priority">Priority First</option>
          <option value="name">Item Name (A–Z)</option>
        </select>
      </div>
    </div>

    <div class="dti-count-bar">
      <p id="shop-count" class="dti-count-line" aria-live="polite">Showing {total_items} of {total_items} Snowflake Shop items</p>
      <div style="display:flex;flex-wrap:wrap;gap:8px;">
        <button id="pick-high-priority" type="button" class="dti-btn dti-btn-secondary dti-btn-sm">High Priority ({len(high_items)})</button>
        <button id="pick-all-items" type="button" class="dti-btn dti-btn-secondary dti-btn-sm">Select All ({total_items})</button>
        <button id="pick-clear-items" type="button" class="dti-btn dti-btn-secondary dti-btn-sm">Clear</button>
      </div>
    </div>

    <div class="dti-calc-grid" aria-live="polite">
      <div class="dti-calc-stat">
        <p class="dti-calc-label">Selected Items</p>
        <p id="calc-selected-count" class="dti-calc-val">{len(high_items)} / {total_items}</p>
        <p class="dti-calc-sub">High-priority defaults ticked</p>
      </div>
      <div class="dti-calc-stat">
        <p class="dti-calc-label">Selected Cost</p>
        <p id="calc-total-cost" class="dti-calc-val">{high_cost:,}</p>
        <p class="dti-calc-sub">Full 11-item set: {total_cost:,}</p>
      </div>
      <div class="dti-calc-stat">
        <p class="dti-calc-label">Remaining Needed</p>
        <p id="calc-remaining" class="dti-calc-val">{high_cost:,}</p>
        <p class="dti-calc-sub">Cost minus your Snowflakes</p>
      </div>
      <div class="dti-calc-stat">
        <p class="dti-calc-label">Est. Workshop Runs</p>
        <p id="calc-workshop-runs" class="dti-calc-val">{high_runs} runs</p>
        <p class="dti-calc-sub">Formula: ceil(Remain / {payout_ref:,})</p>
      </div>
    </div>

    <div class="dti-table-wrap">
      <table id="snowflake-shop-table" class="dti-table" data-payout="{payout_ref}">
        <thead>
          <tr>
            <th>Item (Tick to Budget)</th>
            <th>Category</th>
            <th>Snowflakes (Community-Reported)</th>
            <th>Priority</th>
            <th>Styling Value</th>
          </tr>
        </thead>
        <tbody>
{chr(10).join(shop_rows)}
        </tbody>
      </table>
    </div>
  </section>

  <nav class="dti-toc" aria-label="On this page">
    <a href="#farming-minigames">Best Snowflake Farming</a>
    <a href="#advent-calendar">Day 1–{max_advent_day} Lana Elf Locations</a>{secret_toc_link}
    <a href="#winter-ui-changes">40 Save Slots &amp; UI Changes</a>
    <a href="#faq">FAQ</a>
  </nav>

  <section id="farming-minigames">
    <h2>Best Ways to Farm Snowflakes (London Freeplay Map)</h2>
    <p class="dti-prose">Clear your daily tasks first, then loop <strong>Santa's Workshop</strong> deliveries or the central <strong>Ice Skating Rink</strong>. Play <strong>Cookie Cutter</strong> only until you grab its badge, as its snowflake rate lags behind deliveries.</p>
    <div class="dti-table-wrap">
      <table class="dti-table">
        <thead>
          <tr>
            <th>Activity</th>
            <th>Speed Tier</th>
            <th>Reported Yield</th>
            <th>Map Location &amp; Route Tip</th>
          </tr>
        </thead>
        <tbody>
{mg_rows}
        </tbody>
      </table>
    </div>
    <figure class="dti-figure">
      <img src="{img_work}" alt="In-game Dress to Impress Winter Update 2026 Santa Workshop interior with wrapped presents, holiday trees, and round timer" width="{ww}" height="{wh}" loading="lazy">
      <figcaption>Santa's Workshop gift-packing interior on the snowy London map—wrap gifts and deliver to marked NPCs for the fastest repeatable Snowflake loop.</figcaption>
    </figure>
  </section>

  <section id="advent-calendar">
    <h2>Advent Calendar: Day 1–Day {max_advent_day} Lana Elf Doll Locations</h2>
    <p class="dti-prose">{html.escape(winter_cfg["event_end_note"])} Click the hidden Lana Elf doll directly to check off that day. Note that Day 2, Day 4, Day 6, Day 9, and Day 13 spawn in or outside the <strong>post-round intermission lobby</strong> on Regular/Casual servers rather than Freeplay, while Day 7, Day 8, Day 10, Day 11, Day 12, Day 14, and Day 15 are located in the main dressing lobby area (available in Freeplay or Regular servers).</p>
    <div class="dti-table-wrap">
      <table class="dti-table">
        <thead>
          <tr>
            <th>Day</th>
            <th>Required Server</th>
            <th>Lana Elf Hiding Spot (Community-Reported)</th>
            <th>Reward</th>
          </tr>
        </thead>
        <tbody>
{adv_rows}
        </tbody>
      </table>
    </div>{bonus_callout_html}
    <figure class="dti-figure">
      <img src="{img_map}" alt="In-game Dress to Impress Winter Update 2026 snowy map terrain decorated with oversized red-and-white candy canes" width="{mw}" height="{mh}" loading="lazy">
      <figcaption>Snowy Winter Update 2026 outdoor terrain decorated with oversized red-and-white candy canes.</figcaption>
    </figure>
    <div class="dti-callout-frost">
      <p><strong>Free Winter Code Reminder:</strong> Claim the Puppy Pet code <code>SNOWBALL</code> on our <a href="/dress-to-impress/codes/">Active Codes page</a> before the seasonal event ends.</p>
    </div>
  </section>{secret_section_html}

  <section id="winter-ui-changes" class="dti-prose">
    <h2>Winter Update 2026 Quality-of-Life &amp; UI Changes</h2>
    <ul>
{ui_list}
    </ul>
    <figure class="dti-figure">
      <img src="{img_pat}" alt="In-game Dress to Impress Winter Update 2026 dressing room showing the redesigned Patterns filter panel and Wearing sidebar" width="{pw}" height="{ph}" loading="lazy">
      <figcaption>Redesigned Patterns panel and left-hand Wearing sidebar in the December 2026 Winter Update, making holiday prints and layered items faster to organize.</figcaption>
    </figure>
  </section>

{faq_html}
{related_html}"""

    return render_shell(
        pages_cfg=pages_cfg,
        slug="winter-update",
        title="Dress to Impress Winter 2026: Snowflake Calc & Elf Spots",
        description=f"Budget all {total_items} Winter Snowflake Shop items ({total_cost:,} total), compare London minigame farming rates, and find Day 1–{max_advent_day} Lana Elf Advent Calendar spots.",
        canonical="https://dressmakergame.com/dress-to-impress/winter-update/",
        og_image=img_work,
        data_format="database",
        body_class="dress-to-impress-guide",
        include_hub_css=False,
        include_ads=True,
        extra_ld=[crumb_ld, faq_ld],
        main_html=main_html,
        body_scripts=[f'  <script defer src="/assets/dress-to-impress/winter-calc.js?v={js_v}"></script>'],
    )


def build_themes(
    pages_cfg: dict,
    codes_cfg: dict,
    winter_cfg: dict,
    themes_cfg: dict,
    ranks_cfg: dict,
    ref_dt: dt.datetime,
) -> str:
    active_count = len([c for c in codes_cfg["active_codes"] if is_active_as_of(c, ref_dt)])
    themes = themes_cfg["themes"]
    total = len(themes)
    cats = sorted({t["category"] for t in themes})
    diffs = ["Tricky", "Medium", "Popular"]

    crumb_html, crumb_ld = render_breadcrumbs(
        "https://dressmakergame.com/dress-to-impress/themes/",
        [
            ("Dress to Impress Hub", "/dress-to-impress/"),
            ("No-VIP Theme Database", None),
        ],
    )

    cat_opts = "\n".join(
        f'        <option value="{html.escape(c)}">{html.escape(c)} ({sum(1 for t in themes if t["category"] == c)})</option>'
        for c in cats
    )
    diff_opts = "\n".join(
        f'        <option value="{d}">{d} ({sum(1 for t in themes if t["difficulty"] == d)})</option>'
        for d in diffs
    )

    rows = []
    for t in themes:
        icon = THEME_CAT_ICONS.get(t["category"], "/assets/dress-to-impress/icons/cat-aesthetics.webp")
        iw, ih = img_dims(icon)
        diff_cls = "dti-tag dti-tag-new" if t["difficulty"] == "Tricky" else "dti-tag"
        rows.append(
            f'        <tr data-theme-row data-name="{html.escape(t["theme"])}" data-category="{html.escape(t["category"])}" data-difficulty="{html.escape(t["difficulty"])}">\n'
            f'          <td><div class="dti-cell-entity"><img class="dti-cell-icon" src="{icon}" alt="" width="{iw}" height="{ih}"><div><strong>{html.escape(t["theme"])}</strong><br><span class="{diff_cls}" style="margin-top:3px;">{html.escape(t["difficulty"])}</span></div></div></td>\n'
            f'          <td>{html.escape(t["category"])}</td>\n'
            f'          <td>{html.escape(t["no_vip_pieces"])}</td>\n'
            f'          <td><strong>{html.escape(t["palette"])}</strong><br><span style="font-size:0.84rem;color:var(--dti-muted);">Free codes: {html.escape(t["free_code_item"])}</span></td>\n'
            f'          <td>{html.escape(t["avoid"])}</td>\n'
            "        </tr>"
        )

    img_sk = "/assets/dress-to-impress/frames/closet-skirts-styling-ui.webp"
    sw, sh = img_dims(img_sk)
    img_pat = "/assets/dress-to-impress/frames/winter-patterns-closet-ui.webp"
    pw, ph = img_dims(img_pat)

    faq_html, faq_ld = render_faq_section(themes_cfg["faqs"])
    max_advent_day = max(int(d["day"]) for d in winter_cfg["advent_days"])
    related_html = render_related("themes", active_count, total, len(ranks_cfg["ranks"]), max_advent_day)
    js_v = file_ver("assets/dress-to-impress/themes-tool.js")

    main_html = f"""{crumb_html}
  <h1>Dress to Impress Themes &amp; No-VIP Outfit Database ({total} Formulas)</h1>
  <p class="dti-meta">DressmakerGame.com &middot; Updated {html.escape(themes_cfg["updated_display"])} &middot; {total} curated runway prompts &middot; 4 style groups</p>

  <p class="dti-prose">Search any Dress to Impress (DTI) prompt below for a fast <strong>no-VIP outfit formula</strong>, a 2+1 color palette, and exact free code items that fit the brief.</p>

  <div class="dti-filter-bar" role="region" aria-label="Filter Dress to Impress themes">
    <div class="dti-field">
      <label for="theme-search">Search theme, item, or code</label>
      <input id="theme-search" type="search" placeholder="e.g. Acubi, Rococo, PIXIIUWU, pearl...">
    </div>
    <div class="dti-field">
      <label for="theme-category">Theme Group</label>
      <select id="theme-category">
        <option value="all">All 4 Groups ({total})</option>
{cat_opts}
      </select>
    </div>
    <div class="dti-field">
      <label for="theme-difficulty">Prompt Difficulty</label>
      <select id="theme-difficulty">
        <option value="all">All Difficulties ({total})</option>
{diff_opts}
      </select>
    </div>
    <div class="dti-field">
      <label for="theme-sort">Sort by</label>
      <select id="theme-sort">
        <option value="tricky">Tricky First</option>
        <option value="name">Theme Name (A–Z)</option>
        <option value="category">Theme Group (A–Z)</option>
      </select>
    </div>
  </div>
  <div class="dti-count-bar">
    <p id="theme-count" class="dti-count-line" aria-live="polite">Showing {total} of {total} theme formulas</p>
    <button id="theme-reset" type="button" class="dti-btn dti-btn-secondary dti-btn-sm">Reset filters</button>
  </div>

  <div id="theme-database" class="dti-table-wrap">
    <table id="dti-theme-db" class="dti-table">
      <thead>
        <tr>
          <th>Theme</th>
          <th>Group</th>
          <th>No-VIP Core Pieces</th>
          <th>2+1 Palette &amp; Free Code Items</th>
          <th>What to Avoid</th>
        </tr>
      </thead>
      <tbody>
{chr(10).join(rows)}
      </tbody>
    </table>
  </div>

  <section class="dti-prose">
    <h2>30-Second Formula for Any Unlisted Theme</h2>
    <p>Dress to Impress rotates through 350+ prompts, so you will occasionally roll a niche theme outside the {total} core entries above. Lock these four decisions in order before the timer drops under two minutes:</p>
    <ol>
      <li><strong>Pick a recognizable character:</strong> Turn broad prompts like <em>Beach</em> or <em>Going to Bed</em> into a specific role (surfer, resort guest, sleepover host) so voters read the silhouette immediately.</li>
      <li><strong>Apply the 2+1 color rule:</strong> Use two primary colors across your main top/bottom or gown and repeat one accent color on shoes, bag, and hair ribbons.</li>
      <li><strong>Pull free code staples first:</strong> Redeemed items from our <a href="/dress-to-impress/codes/">Active Codes page</a> (<code>PIXIIUWU</code>, <code>ITSJUSTNICHOLAS</code>, <code>LANA</code>, <code>LABOOTS</code>) give high-detail textures without VIP—and see our <a href="/dress-to-impress/beginners-and-layering-guide/">DTI Beginner &amp; Layering Guide</a> for 18-item layering and free 30-round Accessory Adjustment tips.</li>
      <li><strong>Match hair and Lana Salon makeup last:</strong> Swap eye/lip presets to match the mood (smokey for Goth/Vampire, soft blush for Coquette, crisp natural for Old Money).</li>
    </ol>
    <figure class="dti-figure">
      <img src="{img_sk}" alt="In-game Dress to Impress dressing booth showing the Wearing item slots on the left and categorized skirt racks on the right" width="{sw}" height="{sh}" loading="lazy">
      <figcaption>Use the Wearing sidebar to audit item layering quickly and recolor skirts or dresses into a cohesive 2+1 palette before walking.</figcaption>
    </figure>
    <figure class="dti-figure">
      <img src="{img_pat}" alt="In-game Dress to Impress Winter Update 2026 Patterns tab displaying filtered festive and fabric swatches" width="{pw}" height="{ph}" loading="lazy">
      <figcaption>The overhauled Patterns filter helps match plaids, florals, and metallics to historical decades without wasting seconds scrolling.</figcaption>
    </figure>
  </section>

{faq_html}
{related_html}"""

    return render_shell(
        pages_cfg=pages_cfg,
        slug="themes",
        title=f"Dress to Impress Themes Database: {total} No-VIP Outfit Formulas",
        description=f"Search {total} tricky and popular Roblox Dress to Impress themes with no-VIP outfit pieces, 2+1 color palettes, and matching free code items.",
        canonical="https://dressmakergame.com/dress-to-impress/themes/",
        og_image=img_sk,
        data_format="database",
        body_class="dress-to-impress-guide",
        include_hub_css=False,
        include_ads=True,
        extra_ld=[crumb_ld, faq_ld],
        main_html=main_html,
        body_scripts=[f'  <script defer src="/assets/dress-to-impress/themes-tool.js?v={js_v}"></script>'],
    )


def build_ranks(
    pages_cfg: dict,
    codes_cfg: dict,
    winter_cfg: dict,
    themes_cfg: dict,
    ranks_cfg: dict,
    ref_dt: dt.datetime,
) -> str:
    active_count = len([c for c in codes_cfg["active_codes"] if is_active_as_of(c, ref_dt)])
    ranks = ranks_cfg["ranks"]
    rank_count = len(ranks)

    crumb_html, crumb_ld = render_breadcrumbs(
        "https://dressmakergame.com/dress-to-impress/ranks-and-style-showdown/",
        [
            ("Dress to Impress Hub", "/dress-to-impress/"),
            ("Ranks & Style Showdown", None),
        ],
    )

    rank_rows = []
    for r in ranks:
        star_range = f"{int(r['min_stars']):,}+" if r["max_stars"] is None else f"{int(r['min_stars']):,} – {int(r['max_stars']):,}"
        hl = ' class="is-highlight"' if int(r["tier"]) == 1 else ""
        rank_rows.append(
            f'        <tr{hl} data-min-stars="{int(r["min_stars"])}" data-rank-name="{html.escape(r["name"])}" data-reward="{html.escape(r["reward"])}">\n'
            f'          <td><strong>{int(r["tier"])}. {html.escape(r["name"])}</strong></td>\n'
            f'          <td>{star_range}</td>\n'
            f'          <td>{html.escape(r["reward"])}</td>\n'
            f'          <td>{html.escape(r["server_perk"])}</td>\n'
            "        </tr>"
        )

    sd_rew_rows = "\n".join(
        "        <tr>\n"
        f'          <td><strong>{int(sr["wins"])} Win{"s" if int(sr["wins"]) > 1 else ""}</strong></td>\n'
        f'          <td><strong>{html.escape(sr["item"])}</strong></td>\n'
        f'          <td>{html.escape(sr["note"])}</td>\n'
        "        </tr>"
        for sr in ranks_cfg["showdown_rewards"]
    )

    sd_mod_rows = "\n".join(
        "        <tr>\n"
        f'          <td><strong>{html.escape(m["modifier"])}</strong></td>\n'
        f'          <td>{html.escape(m["impact"])}</td>\n'
        f'          <td>{html.escape(m["counter"])}</td>\n'
        "        </tr>"
        for m in ranks_cfg["showdown_modifiers"]
    )

    img_stage = "/assets/dress-to-impress/frames/style-showdown-voting-stage.webp"
    stw, sth = img_dims(img_stage)
    img_salon = "/assets/dress-to-impress/frames/salon-makeup-winter-ui.webp"
    saw, sah = img_dims(img_salon)
    img_closet = "/assets/dress-to-impress/frames/closet-skirts-styling-ui.webp"
    cw, ch = img_dims(img_closet)

    faq_html, faq_ld = render_faq_section(ranks_cfg["faqs"])
    max_advent_day = max(int(d["day"]) for d in winter_cfg["advent_days"])
    related_html = render_related("ranks-and-style-showdown", active_count, len(themes_cfg["themes"]), rank_count, max_advent_day)
    js_v = file_ver("assets/dress-to-impress/ranks-calc.js")

    main_html = f"""{crumb_html}
  <h1>Dress to Impress Ranks ({rank_count} Tiers), Star Calculator &amp; Style Showdown Guide</h1>
  <p class="dti-meta">DressmakerGame.com &middot; Updated {html.escape(ranks_cfg["updated_display"])} &middot; {rank_count} ranks &middot; Pro Servers at 3,000 Stars</p>

  <div class="dti-answer-box">
    <p><strong>First 5 priorities for climbing Ranks &amp; Style Showdown:</strong></p>
    <ol style="margin-bottom:0;">
      <li>Redeem all {active_count} free <a href="/dress-to-impress/codes/">active codes</a> for layered no-VIP staples.</li>
      <li>Use a 2+1 color palette plus matching Lana Salon makeup.</li>
      <li>Reach <strong>3,000 Stars (Runway Queen)</strong> to unlock <strong>Pro Servers</strong>.</li>
      <li>Equip rank rewards inside a booth under <strong>Trophy / Achievements</strong>.</li>
      <li>Always vote in 3-minute <strong>Style Showdown</strong> rounds—skipping votes may result in a Style Star penalty.</li>
    </ol>
  </div>

  <nav class="dti-toc" aria-label="On this page">
    <a href="#star-calculator">Interactive Star Calculator</a>
    <a href="#all-ranks">All {rank_count} Ranks &amp; Rewards</a>
    <a href="#style-showdown">Style Showdown Rules &amp; Rewards</a>
    <a href="#faq">FAQ</a>
  </nav>

  <section id="star-calculator" aria-label="Rank and Star progress calculator">
    <h2>Interactive Rank &amp; Star Progress Calculator</h2>
    <div class="dti-filter-bar">
      <div class="dti-field">
        <label for="current-stars">Enter Your Current Stars</label>
        <input id="current-stars" type="number" min="0" step="1" value="0" inputmode="numeric">
      </div>
    </div>
    <div class="dti-calc-grid" aria-live="polite">
      <div class="dti-calc-stat">
        <p class="dti-calc-label">Current Rank</p>
        <p id="rank-current" class="dti-calc-val">New Model</p>
        <p class="dti-calc-sub">Highlighted in table below</p>
      </div>
      <div class="dti-calc-stat">
        <p class="dti-calc-label">Next Rank Gap</p>
        <p id="rank-next-gap" class="dti-calc-val">50 to Rising Star</p>
        <p class="dti-calc-sub">Stars to next promotion</p>
      </div>
      <div class="dti-calc-stat">
        <p class="dti-calc-label">Pro Server (3,000)</p>
        <p id="rank-pro-gap" class="dti-calc-val">3,000 Stars needed</p>
        <p class="dti-calc-sub">Unlocks at Runway Queen</p>
      </div>
      <div class="dti-calc-stat">
        <p class="dti-calc-label">To Fashion Goddess</p>
        <p id="rank-max-gap" class="dti-calc-val">150,000 Stars</p>
        <p class="dti-calc-sub">Current max rank ceiling</p>
      </div>
    </div>
  </section>

  <section id="all-ranks">
    <h2>All {rank_count} Dress to Impress Ranks &amp; Unlocks</h2>
    <p class="dti-prose">Community-verified Star thresholds and unlocks across all {rank_count} ranks. Enter your Star count above to highlight your current tier automatically:</p>
    <div class="dti-table-wrap">
      <table id="ranks-table" class="dti-table" data-pro-stars="{int(ranks_cfg['pro_server_stars'])}" data-max-stars="{int(ranks[-1]['min_stars'])}">
        <thead>
          <tr>
            <th>Rank</th>
            <th>Stars Required</th>
            <th>Exclusive Reward (Community-Reported)</th>
            <th>Server Access</th>
          </tr>
        </thead>
        <tbody>
{chr(10).join(rank_rows)}
        </tbody>
      </table>
    </div>
    <figure class="dti-figure">
      <img src="{img_salon}" alt="In-game Dress to Impress Lana Salon eye makeup menu and color wheel inside the Winter 2026 lobby" width="{saw}" height="{sah}" loading="lazy">
      <figcaption>Matching eye makeup, eyelashes, and palette tones inside Lana's Salon helps separate high-star outfits from rushed looks in Pro Servers.</figcaption>
    </figure>
    <figure class="dti-figure">
      <img src="{img_closet}" alt="In-game Dress to Impress dressing booth showing Wearing slots and skirt racks for fast round assembly" width="{cw}" height="{ch}" loading="lazy">
      <figcaption>Keep 3–5 reliable base silhouettes memorized in the dressing booth—or check our Theme Database—so you finish hair and makeup with 60 seconds left.</figcaption>
    </figure>
  </section>

  <section id="style-showdown">
    <h2>Style Showdown Rules, Modifiers &amp; Win Rewards</h2>
    <p class="dti-prose"><strong>Style Showdown</strong> is Dress to Impress's multi-round elimination mode (minimum ~6 players to launch). Rounds compress styling time to roughly <strong>3 minutes</strong>, inject random round modifiers, require mandatory runway voting, and eliminate the lowest-scoring contestants until a final jury vote crowns the winner.</p>
    <figure class="dti-figure">
      <img src="{img_stage}" alt="In-game Dress to Impress Style Showdown stage displaying three contestants with the Vote for your 3 favorite outfits prompt" width="{stw}" height="{sth}" loading="lazy">
      <figcaption>Style Showdown runway voting phase: cast your votes before the timer ends, as skipping votes may result in a Style Star penalty.</figcaption>
    </figure>

    <h3>Exclusive Style Showdown Win Milestones</h3>
    <div class="dti-table-wrap">
      <table class="dti-table">
        <thead>
          <tr>
            <th>Milestone</th>
            <th>Unlocked Piece</th>
            <th>Notes</th>
          </tr>
        </thead>
        <tbody>
{sd_rew_rows}
        </tbody>
      </table>
    </div>

    <h3>How to Counter Style Showdown Round Modifiers</h3>
    <div class="dti-table-wrap">
      <table class="dti-table">
        <thead>
          <tr>
            <th>Modifier</th>
            <th>What Changes</th>
            <th>Best Adaptation</th>
          </tr>
        </thead>
        <tbody>
{sd_mod_rows}
        </tbody>
      </table>
    </div>
  </section>

{faq_html}
{related_html}"""

    return render_shell(
        pages_cfg=pages_cfg,
        slug="ranks-and-style-showdown",
        title=f"Dress to Impress Ranks ({rank_count}), Star Calc & Style Showdown",
        description=f"Calculate your exact Star gap across all {rank_count} Dress to Impress ranks (up to 150,000 Fashion Goddess), unlock Pro Servers, and win Style Showdown rewards.",
        canonical="https://dressmakergame.com/dress-to-impress/ranks-and-style-showdown/",
        og_image=img_stage,
        data_format="beginner",
        body_class="dress-to-impress-guide",
        include_hub_css=False,
        include_ads=True,
        extra_ld=[crumb_ld, faq_ld],
        main_html=main_html,
        body_scripts=[f'  <script defer src="/assets/dress-to-impress/ranks-calc.js?v={js_v}"></script>'],
    )


def build_gamepasses(
    pages_cfg: dict,
    codes_cfg: dict,
    winter_cfg: dict,
    themes_cfg: dict,
    ranks_cfg: dict,
    gp_cfg: dict,
    ref_dt: dt.datetime,
) -> str:
    active_count = len([c for c in codes_cfg["active_codes"] if is_active_as_of(c, ref_dt)])
    passes = gp_cfg["gamepasses"]
    total_passes = len(passes)
    for_sale = [g for g in passes if g["is_for_sale"]]
    sale_sets = [g for g in for_sale if g.get("on_sale")]
    starter_slugs = {"custom-makeup", "increased-item-limit"}
    starter_cost = sum(int(g["price_robux"]) for g in for_sale if g["slug"] in starter_slugs)
    utility_slugs = {"vip-pass", "custom-makeup", "materials-plus", "run-faster", "increased-item-limit"}
    utility_cost = sum(int(g["price_robux"]) for g in for_sale if g["slug"] in utility_slugs)

    crumb_html, crumb_ld = render_breadcrumbs(
        "https://dressmakergame.com/dress-to-impress/gamepasses/",
        [
            ("Dress to Impress Hub", "/dress-to-impress/"),
            ("Gamepasses & Robux Calc", None),
        ],
    )

    cats = ["Feature Pass", "Clothing Set", "Off-Sale"]
    cat_opts = "\n".join(
        f'        <option value="{html.escape(c)}">{html.escape(c)} ({sum(1 for g in passes if g["category"] == c)})</option>'
        for c in cats
    )
    tiers = ["S", "A", "B", "C", "Off-Sale"]
    tier_opts = "\n".join(
        f'        <option value="{html.escape(t)}">Tier {html.escape(t)} ({sum(1 for g in passes if g["tier"] == t)})</option>'
        if t != "Off-Sale"
        else f'        <option value="Off-Sale">Off-Sale ({sum(1 for g in passes if g["tier"] == "Off-Sale")})</option>'
        for t in tiers
    )

    rows = []
    for g in passes:
        iw, ih = img_dims(g["icon"])
        is_sale = bool(g["is_for_sale"])
        price = g["price_robux"]
        reg_price = g["regular_price_robux"]
        checked = " checked" if g["slug"] in starter_slugs else ""
        disabled = "" if is_sale else " disabled"
        tier = g["tier"]
        tier_cls = "dti-tag dti-tag-new" if tier in ("S", "A") else ("dti-tag dti-tag-frost" if tier == "B" else "dti-tag")
        if is_sale and price is not None:
            price_cell = f"<strong>{int(price):,}</strong>"
            if g.get("on_sale") and reg_price and int(reg_price) > int(price):
                save = int(reg_price) - int(price)
                price_cell += f'<br><span class="dti-tag dti-tag-new" style="margin-top:3px;">Sale -{save} R$</span>'
        else:
            price_cell = '<span class="dti-tag">Off-Sale</span>'

        rows.append(
            f'        <tr data-gp-row data-slug="{html.escape(g["slug"])}" data-name="{html.escape(g["name"])}" '
            f'data-category="{html.escape(g["category"])}" data-tier="{html.escape(tier)}" '
            f'data-for-sale="{"true" if is_sale else "false"}" data-on-sale="{"true" if g.get("on_sale") else "false"}" '
            f'data-price="{int(price) if price is not None else 0}">\n'
            f'          <td><div class="dti-cell-entity"><input class="dti-check" type="checkbox" aria-label="Select {html.escape(g["name"])}"{checked}{disabled}>'
            f'<img class="dti-cell-icon" src="{html.escape(g["icon"])}" alt="" width="{iw}" height="{ih}">'
            f'<div><strong>{html.escape(g["name"])}</strong><br><span style="font-size:0.8rem;color:var(--dti-muted);">{html.escape(g["category"])}</span></div></div></td>\n'
            f'          <td>{price_cell}</td>\n'
            f'          <td><span class="{tier_cls}">{html.escape(tier)}</span></td>\n'
            f'          <td>{html.escape(g["what_it_unlocks"])}</td>\n'
            f'          <td>{html.escape(g["verdict"])}</td>\n'
            "        </tr>"
        )

    plan_rows = "\n".join(
        "        <tr>\n"
        f'          <td><strong>{html.escape(p["tier_label"])}</strong></td>\n'
        f'          <td><strong>{int(p["total_robux"]):,} R$</strong></td>\n'
        f'          <td>{html.escape(p["picks"])}</td>\n'
        f'          <td>{html.escape(p["why"])}</td>\n'
        "        </tr>"
        for p in gp_cfg["budget_plans"]
    )

    faq_html, faq_ld = render_faq_section(gp_cfg["faqs"])
    max_advent_day = max(int(d["day"]) for d in winter_cfg["advent_days"])
    related_html = render_related("gamepasses", active_count, len(themes_cfg["themes"]), len(ranks_cfg["ranks"]), max_advent_day, total_passes)
    js_v = file_ver("assets/dress-to-impress/gamepasses-calc.js")

    main_html = f"""{crumb_html}
  <h1>Dress to Impress (DTI) Gamepasses: All {total_passes} Official Prices &amp; Robux Calculator</h1>
  <p class="dti-meta">DressmakerGame.com &middot; Updated {html.escape(gp_cfg["updated_display"])} &middot; {len(for_sale)} on sale ({len(sale_sets)} holiday sale drops) &middot; 1 off-sale</p>

  <p class="dti-prose">Compare all {total_passes} official Roblox API gamepasses in <strong>Dress to Impress (DTI)</strong>, filter by S&ndash;C value tier, and tick passes below to plan your Robux budget. If you are spending under 500 Robux, start with <strong>Custom Makeup (349 R$) + Increased Item Limit (129 R$)</strong> ({starter_cost:,} R$ total) before buying VIP or clothing sets.</p>

  <section id="gamepass-calculator" aria-label="Robux gamepass budget calculator">
    <h2 style="margin-top:16px;">Interactive DTI Robux Gamepass Calculator</h2>
    <div class="dti-filter-bar">
      <div class="dti-field">
        <label for="robux-budget">Your Robux Budget</label>
        <input id="robux-budget" type="number" min="0" step="1" value="500" inputmode="numeric">
      </div>
      <div class="dti-field">
        <label for="gp-search">Search pass or set</label>
        <input id="gp-search" type="search" placeholder="e.g. Custom Makeup, VIP, Royal...">
      </div>
      <div class="dti-field">
        <label for="gp-category">Pass Type</label>
        <select id="gp-category">
          <option value="all">All Types ({total_passes})</option>
{cat_opts}
        </select>
      </div>
      <div class="dti-field">
        <label for="gp-tier">Value Tier</label>
        <select id="gp-tier">
          <option value="all">All Tiers ({total_passes})</option>
{tier_opts}
        </select>
      </div>
      <div class="dti-field">
        <label for="gp-sort">Sort by</label>
        <select id="gp-sort">
          <option value="tier">Priority Tier (S &rarr; C)</option>
          <option value="price-asc">Price (Low to High)</option>
          <option value="price-desc">Price (High to Low)</option>
          <option value="name">Name (A&ndash;Z)</option>
        </select>
      </div>
    </div>

    <div class="dti-count-bar">
      <p id="gp-count" class="dti-count-line" aria-live="polite">Showing {total_passes} of {total_passes} official gamepasses</p>
      <div style="display:flex;flex-wrap:wrap;gap:8px;">
        <button id="pick-starter" type="button" class="dti-btn dti-btn-secondary dti-btn-sm">Best Starter ({starter_cost:,} R$)</button>
        <button id="pick-utility" type="button" class="dti-btn dti-btn-secondary dti-btn-sm">Core Utility ({utility_cost:,} R$)</button>
        <button id="pick-sale" type="button" class="dti-btn dti-btn-secondary dti-btn-sm">Dec 24 Sale Sets ({len(sale_sets)})</button>
        <button id="pick-clear" type="button" class="dti-btn dti-btn-secondary dti-btn-sm">Clear</button>
      </div>
    </div>

    <div class="dti-calc-grid" aria-live="polite">
      <div class="dti-calc-stat">
        <p class="dti-calc-label">Selected Passes</p>
        <p id="gp-selected-count" class="dti-calc-val">2 / {len(for_sale)} on sale</p>
        <p class="dti-calc-sub">Best starter pre-selected</p>
      </div>
      <div class="dti-calc-stat">
        <p class="dti-calc-label">Total Base Price</p>
        <p id="gp-total-cost" class="dti-calc-val">{starter_cost:,} R$</p>
        <p class="dti-calc-sub">Roblox API base Robux</p>
      </div>
      <div class="dti-calc-stat">
        <p class="dti-calc-label">Budget Balance</p>
        <p id="gp-budget-diff" class="dti-calc-val">{500 - starter_cost:,} R$ left</p>
        <p class="dti-calc-sub">Budget minus selected</p>
      </div>
      <div class="dti-calc-stat">
        <p class="dti-calc-label">Budget Status</p>
        <p id="gp-budget-status" class="dti-calc-val">Within Budget</p>
        <p class="dti-calc-sub">Check live in-game checkout</p>
      </div>
    </div>

    <p class="dti-scroll-hint">Swipe table horizontally to compare unlocks and verdicts &rarr;</p>
    <div class="dti-table-wrap">
      <table id="gamepasses-table" class="dti-table">
        <thead>
          <tr>
            <th>Gamepass (Tick to Budget)</th>
            <th>Base Robux</th>
            <th>Tier</th>
            <th>What It Unlocks</th>
            <th>Buying Verdict</th>
          </tr>
        </thead>
        <tbody>
{chr(10).join(rows)}
        </tbody>
      </table>
    </div>
    <p class="dti-prose" style="font-size:0.88rem;color:var(--dti-muted);">{html.escape(gp_cfg["sale_note"])}</p>
  </section>

  <nav class="dti-toc" aria-label="On this page">
    <a href="#budget-plans">Recommended Buy Order</a>
    <a href="#regional-and-gifting">Regional Pricing, Gifting &amp; Free Traps</a>
    <a href="#faq">FAQ</a>
  </nav>

  <section id="budget-plans">
    <h2>Best DTI Gamepasses to Buy First (By Robux Budget)</h2>
    <p class="dti-prose">Feature gamepasses improve every single round you play, whereas Robux clothing sets only fit narrow themes. Follow the exact buy order matching your budget:</p>
    <div class="dti-table-wrap">
      <table class="dti-table">
        <thead>
          <tr>
            <th>Budget Tier</th>
            <th>Base Cost</th>
            <th>Recommended Passes</th>
            <th>Why This Order Wins</th>
          </tr>
        </thead>
        <tbody>
{plan_rows}
        </tbody>
      </table>
    </div>
  </section>

  <section id="regional-and-gifting" class="dti-prose">
    <h2>Regional Pricing, Gifting Props &amp; What Not to Buy</h2>
    <ul>
      <li><strong>Do not pay 399 Robux for Accessory Adjustment:</strong> You can unlock Item Adjustment permanently for free by finishing 30 regular rounds (Style Showdown excluded). See exact steps in our <a href="/dress-to-impress/beginners-and-layering-guide/#item-adjustment">Beginner &amp; Item Adjustment Guide</a>.</li>
      <li><strong>Skip Monthly VIP (399 R$/month):</strong> Permanent VIP costs 799 Robux on the <a href="{html.escape(pages_cfg["roblox_url"])}" target="_blank" rel="noopener noreferrer">official Dress to Impress Roblox page</a>—just 1 Robux more than two months of recurring access.</li>
      <li><strong>Test Run Faster free first:</strong> Watch an in-game ad to activate the 0%&ndash;100% walk-speed slider free for 2 minutes before spending 149 Robux.</li>
      <li><strong>Regional Pricing vs. Gifting Props:</strong> Roblox adjusts individual checkout prices by country, so your personal Shop may display lower or higher Robux amounts than the base prices above. In-game gifting props always charge full base price regardless of regional pricing.</li>
      <li><strong>Grab free items before spending Robux:</strong> Redeem all {active_count} working codes on our <a href="/dress-to-impress/codes/">Active DTI Codes page</a> and farm free holiday pieces with the <a href="/dress-to-impress/winter-update/">Winter Update Snowflake Calculator</a> first.</li>
    </ul>
  </section>

{faq_html}
{related_html}"""

    return render_shell(
        pages_cfg=pages_cfg,
        slug="gamepasses",
        title=f"DTI Gamepasses: All {total_passes} Prices & Robux Budget Calculator",
        description=f"Compare all {total_passes} official Roblox Dress to Impress (DTI) gamepasses, Dec 24 sale drops, S–C priority tiers, and calculate your exact Robux budget.",
        canonical="https://dressmakergame.com/dress-to-impress/gamepasses/",
        og_image="/assets/dress-to-impress/icons/gp-custom-makeup.webp",
        data_format="database",
        body_class="dress-to-impress-guide",
        include_hub_css=False,
        include_ads=True,
        extra_ld=[crumb_ld, faq_ld],
        main_html=main_html,
        body_scripts=[f'  <script defer src="/assets/dress-to-impress/gamepasses-calc.js?v={js_v}"></script>'],
    )


def build_beginners(
    pages_cfg: dict,
    codes_cfg: dict,
    winter_cfg: dict,
    themes_cfg: dict,
    ranks_cfg: dict,
    gp_cfg: dict,
    beg_cfg: dict,
    ref_dt: dt.datetime,
) -> str:
    active_count = len([c for c in codes_cfg["active_codes"] if is_active_as_of(c, ref_dt)])
    crumb_html, crumb_ld = render_breadcrumbs(
        "https://dressmakergame.com/dress-to-impress/beginners-and-layering-guide/",
        [
            ("Dress to Impress Hub", "/dress-to-impress/"),
            ("Beginner & Layering Guide", None),
        ],
    )

    steps_html = "\n".join(f"      <li>{html.escape(s)}</li>" for s in beg_cfg["first_30_min"])
    axes_rows = "\n".join(
        "        <tr>\n"
        f'          <td><strong>{html.escape(a["control"])}</strong></td>\n'
        f'          <td><code>{html.escape(a["range"])}</code></td>\n'
        f'          <td>{html.escape(a["best_use"])}</td>\n'
        "        </tr>"
        for a in beg_cfg["adjustment_axes"]
    )
    limits_rows = "\n".join(
        "        <tr>\n"
        f'          <td><strong>{html.escape(r["system"])}</strong></td>\n'
        f'          <td><strong>{html.escape(r["limit"])}</strong></td>\n'
        f'          <td>{html.escape(r["how_to_expand"])}</td>\n'
        f'          <td>{html.escape(r["notes"])}</td>\n'
        "        </tr>"
        for r in beg_cfg["limits_table"]
    )
    layer_cards = "\n".join(
        '      <div class="dti-card">\n'
        f'        <h3>{html.escape(lr["rule"])}</h3>\n'
        f'        <p>{html.escape(lr["how"])}</p>\n'
        "      </div>"
        for lr in beg_cfg["layering_rules"]
    )
    hair_rows = "\n".join(
        "        <tr>\n"
        f'          <td><strong>{html.escape(h["name"])}</strong></td>\n'
        f'          <td><span class="dti-tag{" dti-tag-frost" if h["needs_adjustment"].startswith("No") else ""}">{html.escape(h["needs_adjustment"])}</span></td>\n'
        f'          <td>{html.escape(h["pieces"])}</td>\n'
        f'          <td>{html.escape(h["best_for"])}</td>\n'
        "        </tr>"
        for h in beg_cfg["hair_combos"]
    )
    mistakes_html = "\n".join(f"      <li>{html.escape(m)}</li>" for m in beg_cfg["mistakes"])

    img_closet = "/assets/dress-to-impress/frames/closet-skirts-styling-ui.webp"
    cw, ch = img_dims(img_closet)
    img_pat = "/assets/dress-to-impress/frames/winter-patterns-closet-ui.webp"
    pw, ph = img_dims(img_pat)
    img_salon = "/assets/dress-to-impress/frames/salon-makeup-winter-ui.webp"
    sw, sh = img_dims(img_salon)

    faq_html, faq_ld = render_faq_section(beg_cfg["faqs"])
    max_advent_day = max(int(d["day"]) for d in winter_cfg["advent_days"])
    related_html = render_related(
        "beginners-and-layering-guide",
        active_count,
        len(themes_cfg["themes"]),
        len(ranks_cfg["ranks"]),
        max_advent_day,
        len(gp_cfg["gamepasses"]),
    )

    main_html = f"""{crumb_html}
  <h1>Dress to Impress (DTI) Beginner, Layering &amp; Item Adjustment Guide</h1>
  <p class="dti-meta">DressmakerGame.com &middot; Updated {html.escape(beg_cfg["updated_display"])} &middot; Winter Update 2026 &middot; 18&rarr;24 items &middot; 40 outfit &amp; 100 pattern saves</p>

  <div class="dti-answer-box">
    <p><strong>First 30 minutes in Dress to Impress (DTI) &mdash; do these 6 things in order:</strong></p>
    <ol style="margin-bottom:0;">
{steps_html}
    </ol>
  </div>

  <nav class="dti-toc" aria-label="On this page">
    <a href="#item-adjustment">Free 30-Round Item Adjustment</a>
    <a href="#layering-and-hair">Layering &amp; Hair Combos</a>
    <a href="#save-limits">Save Caps (40 / 100 / Hair)</a>
    <a href="#common-mistakes">Beginner Mistakes</a>
    <a href="#faq">FAQ</a>
  </nav>

  <section id="item-adjustment">
    <h2>Accessory Adjustment (Item Adjustment): Free 30-Round Unlock &amp; Controls</h2>
    <p class="dti-prose">You do <strong>not</strong> need to buy the optional 399-Robux unlock to customize item placement. Complete <strong>30 full rounds in standard servers</strong> (Style Showdown does not count) and Accessory Adjustment unlocks permanently for free, letting you scale, rotate, and reposition compatible accessories and hairstyles:</p>
    <div class="dti-table-wrap">
      <table class="dti-table">
        <thead>
          <tr>
            <th>Adjustment Control</th>
            <th>Slider Range</th>
            <th>How to Use It Without Clipping</th>
          </tr>
        </thead>
        <tbody>
{axes_rows}
        </tbody>
      </table>
    </div>
    <figure class="dti-figure">
      <img src="{img_closet}" alt="In-game Dress to Impress dressing room showing the left-hand Wearing item slots alongside skirt racks for clean layering" width="{cw}" height="{ch}" loading="lazy">
      <figcaption>Track active item slots in the left-hand Wearing sidebar so you stay cleanly under the 18-item default cap (or 24 items with the Increased Item Limit pass).</figcaption>
    </figure>
  </section>

  <section id="layering-and-hair">
    <h2>Clean Layering Rules &amp; Starter Hair Combos (No VIP Required)</h2>
    <div class="dti-info-grid">
{layer_cards}
    </div>
    <figure class="dti-figure">
      <img src="{img_pat}" alt="In-game Dress to Impress Winter 2026 Patterns tab displaying filtered prints alongside the Wearing sidebar" width="{pw}" height="{ph}" loading="lazy">
      <figcaption>Use the Winter 2026 Patterns filter and 100-pattern save limit to pair one focal print with two matching solid colors across layered pieces.</figcaption>
    </figure>

    <h3>6 Reliable DTI Hair Combos (Beginner &amp; Adjusted)</h3>
    <p class="dti-prose">Save your two favorite starter combos inside your 2 free <strong>Custom Hair</strong> slots so you can equip layered hair in one click with 60 seconds left. Need outfit pairings for specific prompts? Search our <a href="/dress-to-impress/themes/">36-Theme No-VIP Database</a> or redeem all {active_count} staples on the <a href="/dress-to-impress/codes/">Active DTI Codes page</a>.</p>
    <div class="dti-table-wrap">
      <table class="dti-table">
        <thead>
          <tr>
            <th>Hair Combo</th>
            <th>Item Adjustment?</th>
            <th>Layering Pieces</th>
            <th>Best Runway Themes</th>
          </tr>
        </thead>
        <tbody>
{hair_rows}
        </tbody>
      </table>
    </div>
  </section>

  <section id="save-limits">
    <h2>DTI Item Caps, Outfit Saves &amp; Custom Hair Slots (Winter 2026)</h2>
    <p class="dti-prose">Winter Update 2026 expanded Dressing Booth saves to 40 outfits and saved patterns to 100, and relocated eyelashes and ears into Lana's Salon. Keep this quick reference handy when deciding whether to grind Ranks/Pink Cash or check our <a href="/dress-to-impress/gamepasses/">DTI Gamepasses Calculator</a>:</p>
    <div class="dti-table-wrap">
      <table class="dti-table">
        <thead>
          <tr>
            <th>System</th>
            <th>Current Limit</th>
            <th>How to Expand</th>
            <th>Practical Tip</th>
          </tr>
        </thead>
        <tbody>
{limits_rows}
        </tbody>
      </table>
    </div>
    <figure class="dti-figure">
      <img src="{img_salon}" alt="In-game Dress to Impress Lana Salon makeup station showing eye options and color wheel inside the Winter 2026 lobby" width="{sw}" height="{sh}" loading="lazy">
      <figcaption>Reserve the final 60&ndash;75 seconds of each round for Lana's Salon—eyelashes (including SUBM15CY), ears, hair, and makeup all live here after Winter 2026.</figcaption>
    </figure>
  </section>

  <section id="common-mistakes" class="dti-prose">
    <h2>5 Beginner Mistakes That Cost Runway Stars</h2>
    <ul>
{mistakes_html}
    </ul>
    <p>Ready to climb toward <strong>Pro Servers (3,000 Stars)</strong> or launch <a href="{html.escape(pages_cfg["roblox_url"])}" target="_blank" rel="noopener noreferrer">Dress to Impress on Roblox</a>? Track your exact promotion distance on our <a href="/dress-to-impress/ranks-and-style-showdown/">Ranks &amp; Style Showdown Guide</a>.</p>
  </section>

{faq_html}
{related_html}"""

    return render_shell(
        pages_cfg=pages_cfg,
        slug="beginners-and-layering-guide",
        title="DTI Beginner Guide: Layering, Hair Combos & Item Adjustment",
        description="Master Dress to Impress (DTI) fast: first 30-minute plan, free 30-round Accessory Adjustment unlock, 18–24 layering rules, hair combos, and 40/100 save caps.",
        canonical="https://dressmakergame.com/dress-to-impress/beginners-and-layering-guide/",
        og_image=img_closet,
        data_format="beginner",
        body_class="dress-to-impress-guide",
        include_hub_css=False,
        include_ads=True,
        extra_ld=[crumb_ld, faq_ld],
        main_html=main_html,
    )


def build_about(pages_cfg: dict, codes_cfg: dict, themes_cfg: dict, ranks_cfg: dict, ref_dt: dt.datetime) -> str:
    active_count = len([c for c in codes_cfg["active_codes"] if is_active_as_of(c, ref_dt)])
    crumb_html, crumb_ld = render_breadcrumbs(
        "https://dressmakergame.com/dress-to-impress/about/",
        [
            ("Dress to Impress Hub", "/dress-to-impress/"),
            ("About", None),
        ],
    )
    img_path = "/assets/dress-to-impress/frames/salon-makeup-winter-ui.webp"
    iw, ih = img_dims(img_path)
    main_html = f"""{crumb_html}
  <article class="dti-prose">
    <h1>About This Dress to Impress Guide Hub</h1>
    <p class="dti-meta">DressmakerGame.com &middot; Updated {html.escape(pages_cfg["updated_display"])}</p>
    <p>This Dress to Impress section on <strong>DressmakerGame.com</strong> is an unofficial fan reference built for Roblox fashion players. We are not affiliated with, endorsed by, or sponsored by <strong>Dress To Impress Group</strong> or <strong>Roblox Corporation</strong>.</p>
    <h2>How Information Is Maintained</h2>
    <ul>
      <li><strong>Official Metadata:</strong> Experience details, server caps, update timestamps, and physical doll DLC web redemption rules are checked directly against the Roblox Games API (Universe <code>{html.escape(pages_cfg["universe_id"])}</code>) and the official Play Dress to Impress portal.</li>
      <li><strong>Active &amp; Expired Codes:</strong> All {active_count} listed active codes and retired milestone codes are cross-checked across multiple independent trackers and live update footage so retired codes are removed promptly.</li>
      <li><strong>Tools &amp; Databases:</strong> The Winter Update Snowflake Shop calculator, {len(themes_cfg["themes"])}-theme no-VIP formula database, and {len(ranks_cfg["ranks"])}-rank Star calculator are generated from structured JSON data files so counts stay synchronized across pages.</li>
    </ul>
    <h2>Corrections &amp; Updates</h2>
    <p>If Dress To Impress Group releases a new promo code, adjusts Snowflake Shop prices, or adds new Advent Calendar days, please reach out on our <a href="/dress-to-impress/contact/">Contact &amp; Corrections page</a>.</p>
    <figure class="dti-figure">
      <img src="{img_path}" alt="In-game Dress to Impress Winter 2026 Lana Salon interface used as reference for UI documentation" width="{iw}" height="{ih}" loading="lazy">
    </figure>
  </article>"""
    return render_shell(
        pages_cfg=pages_cfg,
        slug="about",
        title="About This Dress to Impress Guide | DressmakerGame.com",
        description="Learn how the unofficial Dress to Impress guide hub on DressmakerGame.com tracks active codes, Winter Update 2026 Snowflake costs, themes, and ranks.",
        canonical="https://dressmakergame.com/dress-to-impress/about/",
        og_image="/assets/dress-to-impress/promo/hero-winter-2026.webp",
        data_format="other",
        body_class="dress-to-impress-guide",
        include_hub_css=False,
        include_ads=False,
        extra_ld=[crumb_ld],
        main_html=main_html,
    )


def build_contact(pages_cfg: dict) -> str:
    crumb_html, crumb_ld = render_breadcrumbs(
        "https://dressmakergame.com/dress-to-impress/contact/",
        [
            ("Dress to Impress Hub", "/dress-to-impress/"),
            ("Contact", None),
        ],
    )
    email = pages_cfg["contact_email"]
    img_path = "/assets/dress-to-impress/frames/codes-redeem-ui.webp"
    iw, ih = img_dims(img_path)
    main_html = f"""{crumb_html}
  <article class="dti-prose">
    <h1>Contact &amp; Corrections for Dress to Impress Guide</h1>
    <p class="dti-meta">DressmakerGame.com &middot; Updated {html.escape(pages_cfg["updated_display"])}</p>
    <p>Spot a newly dropped promo code, a newly expired code, a new Advent Calendar day location, or a Snowflake Shop price change in <strong>Dress to Impress</strong>? Email our editorial inbox at <a href="mailto:{html.escape(email)}">{html.escape(email)}</a>.</p>
    <h2>Useful Updates to Share</h2>
    <ul>
      <li><strong>Code status changes:</strong> Share the exact uppercase spelling, unlocked item name, or confirmation that a code now returns Invalid Code.</li>
      <li><strong>Winter Advent Calendar days:</strong> Include the day number, server type (Freeplay vs. post-round intermission lobby), hiding spot, and unlocked item.</li>
      <li><strong>Rank or Style Showdown changes:</strong> Let us know if new rank tiers, Star milestones, or elimination modifiers are added in future patches.</li>
    </ul>
    <h2>Official Game &amp; Merch Support</h2>
    <p>For Roblox account problems, Robux gamepass purchases, or physical doll token issues, contact <strong>Dress To Impress Group</strong> through the <a href="{html.escape(pages_cfg["roblox_url"])}" target="_blank" rel="noopener noreferrer">official Roblox experience page</a> or the <a href="{html.escape(pages_cfg["dlc_portal_url"])}" target="_blank" rel="noopener noreferrer">official Play Dress to Impress portal</a>.</p>
    <figure class="dti-figure">
      <img src="{img_path}" alt="In-game Dress to Impress Codes menu screenshot showing the code box and DLC Codes button" width="{iw}" height="{ih}" loading="lazy">
    </figure>
  </article>"""
    return render_shell(
        pages_cfg=pages_cfg,
        slug="contact",
        title="Contact & Corrections | Dress to Impress Guide",
        description="Report new or expired Dress to Impress codes, Advent Calendar spots, or rank changes to the DressmakerGame.com editorial team.",
        canonical="https://dressmakergame.com/dress-to-impress/contact/",
        og_image="/assets/dress-to-impress/promo/hero-winter-2026.webp",
        data_format="other",
        body_class="dress-to-impress-guide",
        include_hub_css=False,
        include_ads=False,
        extra_ld=[crumb_ld],
        main_html=main_html,
    )


def run_self_test(
    pages_cfg: dict,
    codes_cfg: dict,
    winter_cfg: dict,
    themes_cfg: dict,
    ranks_cfg: dict,
    gp_cfg: dict,
    beg_cfg: dict,
) -> None:
    """In-memory dual-clock & numeric consistency regression assertions (no assert statements)."""
    # 1. Historical replay before SNOWBALL release (2026-12-01) must exclude SNOWBALL
    hist_dt = parse_iso("2026-12-01")
    hist_codes = [c["code"] for c in codes_cfg["active_codes"] if is_active_as_of(c, hist_dt)]
    if "SNOWBALL" in hist_codes:
        raise RuntimeError("Self-test failed: historical replay 2026-12-01 leaked future code SNOWBALL")
    if len(hist_codes) != len(codes_cfg["active_codes"]) - 1:
        raise RuntimeError(f"Self-test failed: expected {len(codes_cfg['active_codes']) - 1} historical codes, got {len(hist_codes)}")

    # 2. Overdue review_by check (2027-01-05) must trigger review reminder without silently expiring codes
    over_dt = parse_iso("2027-01-05")
    if not is_review_overdue(codes_cfg, over_dt):
        raise RuntimeError("Self-test failed: overdue review_by was not detected")
    over_html = build_codes(pages_cfg, codes_cfg, winter_cfg, themes_cfg, ranks_cfg, over_dt)
    if "Scheduled recheck passed" not in over_html:
        raise RuntimeError("Self-test failed: overdue review notice missing in rendered codes page")

    # 3. Zero-active-codes empty state must render cleanly
    empty_cfg = dict(codes_cfg)
    empty_cfg["active_codes"] = []
    empty_html = build_codes(pages_cfg, empty_cfg, winter_cfg, themes_cfg, ranks_cfg, parse_iso(codes_cfg["updated"]))
    if "0 active codes" not in empty_html:
        raise RuntimeError("Self-test failed: zero-active-codes state missing")

    # 4. Numeric consistency for Snowflake Shop total & Advent Calendar day continuity
    shop_total = sum(int(i["cost"]) for i in winter_cfg["shop_items"])
    if shop_total != 652000:
        raise RuntimeError(f"Self-test failed: Snowflake Shop sum mismatch ({shop_total} != 652000)")
    advent_nums = [int(d["day"]) for d in winter_cfg["advent_days"]]
    if advent_nums != list(range(1, len(advent_nums) + 1)):
        raise RuntimeError(f"Self-test failed: Advent Calendar days not contiguous from 1: {advent_nums}")
    max_day = advent_nums[-1]
    winter_html = build_winter(pages_cfg, codes_cfg, winter_cfg, themes_cfg, ranks_cfg, parse_iso(codes_cfg["updated"]))
    hub_html = build_hub(pages_cfg, codes_cfg, winter_cfg, themes_cfg, ranks_cfg, gp_cfg, parse_iso(codes_cfg["updated"]))
    if f"Day 1–Day {max_day}" not in winter_html or f"Day {max_day}" not in hub_html:
        raise RuntimeError(f"Self-test failed: latest Advent Calendar day {max_day} missing in rendered winter/hub HTML")
    bonus_cfg = winter_cfg.get("advent_completion_bonus")
    if bonus_cfg and (bonus_cfg["name"] not in winter_html or bonus_cfg["name"] not in hub_html):
        raise RuntimeError(f"Self-test failed: Advent Calendar completion bonus {bonus_cfg['name']} missing in rendered winter/hub HTML")

    # 5. Active & expired code uniqueness and zero overlap
    act_codes = [c["code"] for c in codes_cfg["active_codes"]]
    exp_codes = [c["code"] for c in codes_cfg["expired_codes"]]
    if len(act_codes) != len(set(act_codes)):
        raise RuntimeError("Self-test failed: duplicate active codes found")
    if len(exp_codes) != len(set(exp_codes)):
        raise RuntimeError("Self-test failed: duplicate expired codes found")
    overlap = set(act_codes) & set(exp_codes)
    if overlap:
        raise RuntimeError(f"Self-test failed: codes in both active and expired: {sorted(overlap)}")

    # 6. Rank tier continuity (no gaps or overlaps) & Style Showdown 3-win milestones
    ranks = ranks_cfg["ranks"]
    if len(ranks) != 14 or ranks[0]["min_stars"] != 0 or ranks[-1]["max_stars"] is not None:
        raise RuntimeError("Self-test failed: rank tier count or endpoints invalid")
    for idx in range(len(ranks) - 1):
        if ranks[idx]["max_stars"] + 1 != ranks[idx + 1]["min_stars"]:
            raise RuntimeError(f"Self-test failed: rank gap/overlap between tier {idx + 1} and {idx + 2}")
    if [int(s["wins"]) for s in ranks_cfg["showdown_rewards"]] != [1, 2, 3]:
        raise RuntimeError("Self-test failed: Style Showdown rewards must cover 1, 2, 3 wins")

    # 7. Gamepasses single-source-of-truth & arithmetic + in-memory mutation test
    passes = gp_cfg["gamepasses"]
    if len(passes) != 16:
        raise RuntimeError(f"Self-test failed: expected 16 official gamepasses, got {len(passes)}")
    for_sale = [g for g in passes if g["is_for_sale"]]
    off_sale = [g for g in passes if not g["is_for_sale"]]
    if len(for_sale) != 15 or len(off_sale) != 1:
        raise RuntimeError(f"Self-test failed: expected 15 on-sale and 1 off-sale gamepass, got {len(for_sale)}/{len(off_sale)}")
    starter_sum = sum(int(g["price_robux"]) for g in for_sale if g["slug"] in ("custom-makeup", "increased-item-limit"))
    utility_sum = sum(int(g["price_robux"]) for g in for_sale if g["slug"] in ("vip-pass", "custom-makeup", "materials-plus", "run-faster", "increased-item-limit"))
    if starter_sum != int(gp_cfg["starter_budget_robux"]) or starter_sum != 478:
        raise RuntimeError(f"Self-test failed: starter Robux sum mismatch ({starter_sum})")
    if utility_sum != int(gp_cfg["core_utility_robux"]) or utility_sum != 1725:
        raise RuntimeError(f"Self-test failed: core utility Robux sum mismatch ({utility_sum})")
    sale_items = [g for g in for_sale if g.get("on_sale")]
    for g in sale_items:
        reg = g.get("regular_price_robux")
        cur = g.get("price_robux")
        if reg is None or cur is None or int(reg) <= int(cur):
            raise RuntimeError(f"Self-test failed: on_sale pass {g['slug']} has invalid price drop ({reg} -> {cur})")
    gp_html = build_gamepasses(pages_cfg, codes_cfg, winter_cfg, themes_cfg, ranks_cfg, gp_cfg, parse_iso(codes_cfg["updated"]))
    if f"({len(sale_items)} holiday sale drops)" not in gp_html or f"Dec 24 Sale Sets ({len(sale_items)})" not in gp_html:
        raise RuntimeError("Self-test failed: gamepasses sale count did not render accurately")
    for g in sale_items:
        save = int(g["regular_price_robux"]) - int(g["price_robux"])
        if f"Sale -{save} R$" not in gp_html:
            raise RuntimeError(f"Self-test failed: missing sale badge for {g['slug']} (-{save} R$)")
    mut_gp = dict(gp_cfg)
    mut_gp["gamepasses"] = passes[:-1]
    mut_html = build_gamepasses(pages_cfg, codes_cfg, winter_cfg, themes_cfg, ranks_cfg, mut_gp, parse_iso(codes_cfg["updated"]))
    if "All 15 Official Prices" not in mut_html or "All 16 Official Prices" in mut_html:
        raise RuntimeError("Self-test failed: gamepasses mutation test did not propagate count dynamically")

    # 8. Beginners & Layering guide structural assertions
    if len(beg_cfg["first_30_min"]) < 5 or len(beg_cfg["adjustment_axes"]) != 3 or len(beg_cfg["hair_combos"]) < 5:
        raise RuntimeError("Self-test failed: beginners guide required sections incomplete")
    beg_html = build_beginners(pages_cfg, codes_cfg, winter_cfg, themes_cfg, ranks_cfg, gp_cfg, beg_cfg, parse_iso(codes_cfg["updated"]))
    if "30 full rounds" not in beg_html or "40 saved slots" not in beg_html or "100 saved patterns" not in beg_html:
        raise RuntimeError("Self-test failed: beginners guide missing core verified limits")

    print("SELF_TEST PASS: historical replay, overdue review_by, 0-active-codes, Snowflake sum, code uniqueness, rank continuity, Showdown milestones, 16 gamepasses (+ mutation), and beginners guide verified.")


def read_preserve_nl(p: Path) -> tuple[str, str]:
    raw = p.read_bytes()
    nl = "\r\n" if b"\r\n" in raw else "\n"
    return raw.decode("utf-8").replace("\r\n", "\n"), nl


def write_preserve_nl(p: Path, text: str, nl: str) -> None:
    if nl == "\r\n":
        text = text.replace("\r\n", "\n").replace("\n", "\r\n")
    p.write_bytes(text.encode("utf-8"))


def sync_shared_files(pages_cfg: dict, codes_cfg: dict, themes_cfg: dict, ranks_cfg: dict, ref_dt: dt.datetime) -> None:
    active_count = len([c for c in codes_cfg["active_codes"] if is_active_as_of(c, ref_dt)])
    theme_count = len(themes_cfg["themes"])
    rank_count = len(ranks_cfg["ranks"])

    # 1. index.html
    p = ROOT / "index.html"
    t, nl = read_preserve_nl(p)
    if 'id="more-games"' in t and 'href="/dress-to-impress/"' in t:
        pass  # Managed in-place via data/more-games.json & scripts/sync_more_games.py
    else:
        marker = '          <li><a href="/slay-or-nay-ai-fashion-judges/">Slay or Nay Guide Hub</a></li>'
        add_line = '          <li><a href="/dress-to-impress/">Dress to Impress Guide Hub</a></li>'
        lines = [ln for ln in t.split("\n") if 'href="/dress-to-impress/"' not in ln]
        t = "\n".join(lines)
        if marker not in t:
            raise RuntimeError("Marker not found in index.html")
        t = t.replace(marker, marker + "\n" + add_line, 1)
        write_preserve_nl(p, t, nl)

    # 2. games-like-dressmaker.html
    p = ROOT / "games-like-dressmaker.html"
    t, nl = read_preserve_nl(p)
    m1 = '          <li><strong>Choose <a href="/slay-or-nay-ai-fashion-judges/" class="text-appleBlue underline font-medium">Slay or Nay AI Fashion Judges</a></strong> if you want a free Roblox runway styling game where three AI judges (Vera Voss, Cleo Gloss, and Jett Bravo) score your 4-minute outfits on a 30-point scale.</li>'
    a1 = f'          <li><strong>Choose <a href="/dress-to-impress/" class="text-appleBlue underline font-medium">Dress to Impress</a></strong> if you want Roblox\'s flagship multiplayer runway game with {active_count} active promo codes, seasonal Winter Snowflake minigames, {theme_count} no-VIP theme formulas, and {rank_count} competitive ranks.</li>'
    m2 = (
        '        <a href="/slay-or-nay-ai-fashion-judges/" class="block bg-white border border-black/5 rounded-2xl p-4 shadow-soft hover:shadow-md transition">\n'
        '          <div class="font-medium text-appleBlue">Slay or Nay AI Fashion Judges Guide &rarr;</div>\n'
        '          <p class="text-sm text-black/60 mt-1">30-point AI judge rubric, 24 theme formulas, and Dec 2026 code status.</p>\n'
        '        </a>'
    )
    a2 = (
        '        <a href="/dress-to-impress/" class="block bg-white border border-black/5 rounded-2xl p-4 shadow-soft hover:shadow-md transition">\n'
        '          <div class="font-medium text-appleBlue">Dress to Impress Guide Hub &rarr;</div>\n'
        f'          <p class="text-sm text-black/60 mt-1">{active_count} active Dec 2026 codes, Winter Snowflake calculator, {theme_count} no-VIP theme formulas, and {rank_count} ranks.</p>\n'
        '        </a>'
    )
    # Remove any prior dress-to-impress lines/cards cleanly
    import re
    t = re.sub(r'\n          <li><strong>Choose <a href="/dress-to-impress/"[^\n]*</li>', "", t)
    t = re.sub(r'\n        <a href="/dress-to-impress/" class="block[\s\S]*?</a>', "", t)
    if m1 not in t or m2 not in t:
        raise RuntimeError("Markers not found in games-like-dressmaker.html")
    t = t.replace(m1, m1 + "\n" + a1, 1).replace(m2, m2 + "\n" + a2, 1)
    write_preserve_nl(p, t, nl)

    # 3. privacy.html
    p = ROOT / "privacy.html"
    t, nl = read_preserve_nl(p)
    t = re.sub(r'  <h2 id="dress-to-impress"[\s\S]*?</p>\n\n', "", t)
    pm = '  <h2 class="mt-10 text-2xl font-bold">Contact</h2>'
    pa = (
        '  <h2 id="dress-to-impress" class="mt-10 text-2xl font-bold">Dress to Impress Guide Hub</h2>\n'
        '  <p class="mt-4">The Dress to Impress hub (<code>/dress-to-impress/</code>) uses the same site-wide Cloudflare hosting, Google Analytics 4, Umami analytics, and Google AdSense settings described above (with ads excluded from hub About and Contact pages). Its code filter/copy helper, Winter Snowflake budget calculator, Robux gamepass budget calculator, theme database filter, and Star rank calculator run locally in your browser without sending personal data to external servers.</p>\n\n'
    )
    if pm not in t:
        raise RuntimeError("Contact marker not found in privacy.html")
    t = t.replace(pm, pa + pm, 1)
    write_preserve_nl(p, t, nl)

    # 4. _redirects
    p = ROOT / "_redirects"
    t, nl = read_preserve_nl(p)
    t_lines = [ln for ln in t.split("\n") if not ln.startswith("/dress-to-impress")]
    t = "\n".join(t_lines)
    rm = "/slay-or-nay-ai-fashion-judges/contact/index.html  /slay-or-nay-ai-fashion-judges/contact/  301"
    dti_redirs = [
        "/dress-to-impress.html  /dress-to-impress/  301",
        "/dress-to-impress/index.html  /dress-to-impress/  301",
        "/dress-to-impress/codes.html  /dress-to-impress/codes/  301",
        "/dress-to-impress/codes/index.html  /dress-to-impress/codes/  301",
        "/dress-to-impress/winter-update.html  /dress-to-impress/winter-update/  301",
        "/dress-to-impress/winter-update/index.html  /dress-to-impress/winter-update/  301",
        "/dress-to-impress/themes.html  /dress-to-impress/themes/  301",
        "/dress-to-impress/themes/index.html  /dress-to-impress/themes/  301",
        "/dress-to-impress/gamepasses.html  /dress-to-impress/gamepasses/  301",
        "/dress-to-impress/gamepasses/index.html  /dress-to-impress/gamepasses/  301",
        "/dress-to-impress/beginners-and-layering-guide.html  /dress-to-impress/beginners-and-layering-guide/  301",
        "/dress-to-impress/beginners-and-layering-guide/index.html  /dress-to-impress/beginners-and-layering-guide/  301",
        "/dress-to-impress/ranks-and-style-showdown.html  /dress-to-impress/ranks-and-style-showdown/  301",
        "/dress-to-impress/ranks-and-style-showdown/index.html  /dress-to-impress/ranks-and-style-showdown/  301",
        "/dress-to-impress/about.html  /dress-to-impress/about/  301",
        "/dress-to-impress/about/index.html  /dress-to-impress/about/  301",
        "/dress-to-impress/contact.html  /dress-to-impress/contact/  301",
        "/dress-to-impress/contact/index.html  /dress-to-impress/contact/  301",
    ]
    if rm not in t:
        raise RuntimeError("Marker not found in _redirects")
    t = t.replace(rm, rm + "\n" + "\n".join(dti_redirs), 1)
    write_preserve_nl(p, t, nl)

    # 5. sitemap.xml (in-place order-preserving update)
    p = ROOT / "sitemap.xml"
    t, nl = read_preserve_nl(p)
    dti_url_pat = re.compile(r'\n  <url>\n    <loc>https://dressmakergame\.com/dress-to-impress/[^<]*</loc>[\s\S]*?</url>')
    urls = [
        ("https://dressmakergame.com/dress-to-impress/", "0.9"),
        ("https://dressmakergame.com/dress-to-impress/codes/", "0.9"),
        ("https://dressmakergame.com/dress-to-impress/winter-update/", "0.9"),
        ("https://dressmakergame.com/dress-to-impress/themes/", "0.8"),
        ("https://dressmakergame.com/dress-to-impress/gamepasses/", "0.8"),
        ("https://dressmakergame.com/dress-to-impress/beginners-and-layering-guide/", "0.8"),
        ("https://dressmakergame.com/dress-to-impress/ranks-and-style-showdown/", "0.8"),
        ("https://dressmakergame.com/dress-to-impress/about/", "0.4"),
        ("https://dressmakergame.com/dress-to-impress/contact/", "0.4"),
    ]
    page_updated = {pg["url"]: pg["updated"] for pg in pages_cfg["pages"]}
    blocks = [
        f"  <url>\n    <loc>{u}</loc>\n    <lastmod>{page_updated.get(u.removeprefix('https://dressmakergame.com'), pages_cfg['updated'])}</lastmod>\n    <changefreq>weekly</changefreq>\n    <priority>{prio}</priority>\n  </url>"
        for u, prio in urls
    ]
    joined_blocks = "\n" + "\n".join(blocks)
    first_match = dti_url_pat.search(t)
    if first_match:
        start_pos = first_match.start()
        t_clean = dti_url_pat.sub("", t)
        t = t_clean[:start_pos] + joined_blocks + t_clean[start_pos:]
    else:
        t = t.replace("\n</urlset>", joined_blocks + "\n</urlset>", 1)
    write_preserve_nl(p, t, nl)

    # 6. config/integrations.json
    p = ROOT / "config/integrations.json"
    raw_txt, nl = read_preserve_nl(p)
    cfg = json.loads(raw_txt)
    dti_all = [pg["path"] for pg in pages_cfg["pages"]]
    dti_content = [pg["path"] for pg in pages_cfg["pages"] if pg["ads"]]
    dti_trust = [pg["path"] for pg in pages_cfg["pages"] if not pg["ads"]]

    def replace_prefix_in_place(items: list[str], prefix: str, new_items: list[str]) -> list[str]:
        existing = [x for x in items if x.startswith(prefix)]
        if set(existing) == set(new_items) and len(existing) == len(new_items):
            return items
        first_idx = next((idx for idx, x in enumerate(items) if x.startswith(prefix)), None)
        cleaned = [x for x in items if not x.startswith(prefix)]
        if first_idx is None:
            cleaned.extend(new_items)
        else:
            cleaned[first_idx:first_idx] = new_items
        return cleaned

    dti_integ_idx = next((idx for idx, i in enumerate(cfg["integrations"]) if i["id"].startswith("dress-to-impress-")), None)
    cfg["integrations"] = [i for i in cfg["integrations"] if not i["id"].startswith("dress-to-impress-")]
    for integ in cfg["integrations"]:
        if integ["id"] in ("script-00", "script-01", "script-02"):
            inc_list = integ.get("include", [])
            if "**/*.html" not in inc_list:
                integ["include"] = replace_prefix_in_place(inc_list, "dress-to-impress/", dti_all)
            integ["exclude"] = [x for x in integ.get("exclude", []) if not x.startswith("dress-to-impress/")]
        elif integ["id"] == "adsense-existing-owner":
            integ["include"] = replace_prefix_in_place(integ.get("include", []), "dress-to-impress/", dti_content)
            integ["exclude"] = replace_prefix_in_place(integ.get("exclude", []), "dress-to-impress/", dti_trust)
        else:
            integ["include"] = [x for x in integ.get("include", []) if not x.startswith("dress-to-impress/")]
            integ["exclude"] = [x for x in integ.get("exclude", []) if not x.startswith("dress-to-impress/")]

    tool_specs = [
        ("dress-to-impress-codes-tool", "assets/dress-to-impress/codes-tool.js", ["dress-to-impress/index.html", "dress-to-impress/codes/index.html"], "2026-12-18 Dress to Impress GAME_HUB local client-side code filter and clipboard copy helper."),
        ("dress-to-impress-winter-calc", "assets/dress-to-impress/winter-calc.js", ["dress-to-impress/winter-update/index.html"], "2026-12-18 Dress to Impress GAME_HUB local client-side Winter Snowflake Shop budget calculator."),
        ("dress-to-impress-themes-tool", "assets/dress-to-impress/themes-tool.js", ["dress-to-impress/themes/index.html"], "2026-12-18 Dress to Impress GAME_HUB local client-side no-VIP theme formula database filter."),
        ("dress-to-impress-gamepasses-calc", "assets/dress-to-impress/gamepasses-calc.js", ["dress-to-impress/gamepasses/index.html"], "2026-12-25 Dress to Impress GAME_HUB local client-side Robux gamepass budget calculator."),
        ("dress-to-impress-ranks-calc", "assets/dress-to-impress/ranks-calc.js", ["dress-to-impress/ranks-and-style-showdown/index.html"], "2026-12-18 Dress to Impress GAME_HUB local client-side Star rank progress calculator."),
    ]
    new_tools = []
    for tid, rel, inc, auth in tool_specs:
        h8 = file_ver(rel)
        new_tools.append(
            {
                "id": tid,
                "kind": "runtime",
                "enabled": True,
                "authorization": auth,
                "include": inc,
                "exclude": [],
                "checks": [
                    {
                        "attrs": {"src": f"/{rel}?v={h8}"},
                        "boolean_attrs": ["defer"],
                        "count": 1,
                        "location": "body",
                        "tag": "script",
                    }
                ],
            }
        )
    if dti_integ_idx is None:
        cfg["integrations"].extend(new_tools)
    else:
        cfg["integrations"][dti_integ_idx:dti_integ_idx] = new_tools
    write_preserve_nl(p, json.dumps(cfg, indent=2, ensure_ascii=False) + "\n", nl)
    print("SYNCED shared files: index.html, games-like-dressmaker.html, privacy.html, _redirects, sitemap.xml, config/integrations.json")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Dress to Impress GAME_HUB pages.")
    parser.add_argument("--as-of", help="Reference ISO date/datetime for code filtering.")
    parser.add_argument("--as-of-updated", action="store_true", help="Anchor reference clock to data.updated for CI zero-drift.")
    parser.add_argument("--self-test", action="store_true", help="Run in-memory regression checks and exit.")
    parser.add_argument("--sync-shared", action="store_true", help="Also sync shared site files (links, privacy, redirects, sitemap, integrations).")
    args = parser.parse_args()

    pages_cfg = json.loads((DATA_DIR / "dress-to-impress-pages.json").read_text(encoding="utf-8"))
    codes_cfg = json.loads((DATA_DIR / "dress-to-impress-codes.json").read_text(encoding="utf-8"))
    winter_cfg = json.loads((DATA_DIR / "dress-to-impress-winter.json").read_text(encoding="utf-8"))
    themes_cfg = json.loads((DATA_DIR / "dress-to-impress-themes.json").read_text(encoding="utf-8"))
    ranks_cfg = json.loads((DATA_DIR / "dress-to-impress-ranks.json").read_text(encoding="utf-8"))
    gp_cfg = json.loads((DATA_DIR / "dress-to-impress-gamepasses.json").read_text(encoding="utf-8"))
    beg_cfg = json.loads((DATA_DIR / "dress-to-impress-beginners.json").read_text(encoding="utf-8"))

    if args.self_test:
        run_self_test(pages_cfg, codes_cfg, winter_cfg, themes_cfg, ranks_cfg, gp_cfg, beg_cfg)
        return

    if args.as_of:
        ref_dt = parse_iso(args.as_of)
    elif args.as_of_updated:
        ref_dt = parse_iso(codes_cfg["updated"])
    else:
        ref_dt = dt.datetime.now(dt.timezone.utc)

    outputs = {
        "dress-to-impress/index.html": build_hub(pages_cfg, codes_cfg, winter_cfg, themes_cfg, ranks_cfg, gp_cfg, ref_dt),
        "dress-to-impress/codes/index.html": build_codes(pages_cfg, codes_cfg, winter_cfg, themes_cfg, ranks_cfg, ref_dt),
        "dress-to-impress/winter-update/index.html": build_winter(pages_cfg, codes_cfg, winter_cfg, themes_cfg, ranks_cfg, ref_dt),
        "dress-to-impress/themes/index.html": build_themes(pages_cfg, codes_cfg, winter_cfg, themes_cfg, ranks_cfg, ref_dt),
        "dress-to-impress/gamepasses/index.html": build_gamepasses(pages_cfg, codes_cfg, winter_cfg, themes_cfg, ranks_cfg, gp_cfg, ref_dt),
        "dress-to-impress/beginners-and-layering-guide/index.html": build_beginners(pages_cfg, codes_cfg, winter_cfg, themes_cfg, ranks_cfg, gp_cfg, beg_cfg, ref_dt),
        "dress-to-impress/ranks-and-style-showdown/index.html": build_ranks(pages_cfg, codes_cfg, winter_cfg, themes_cfg, ranks_cfg, ref_dt),
        "dress-to-impress/about/index.html": build_about(pages_cfg, codes_cfg, themes_cfg, ranks_cfg, ref_dt),
        "dress-to-impress/contact/index.html": build_contact(pages_cfg),
    }

    for rel, content in outputs.items():
        out_path = ROOT / rel
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(content.encode("utf-8"))
        print(f"WROTE {rel} ({len(content.encode('utf-8'))} bytes)")

    if args.sync_shared:
        sync_shared_files(pages_cfg, codes_cfg, themes_cfg, ranks_cfg, ref_dt)


if __name__ == "__main__":
    main()
