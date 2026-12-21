#!/usr/bin/env python3
"""Deterministic generator for the Slay or Nay AI Fashion Judges GAME_HUB on dressmakergame.com."""
import argparse
import datetime as dt
import hashlib
import html
import json
from pathlib import Path
from PIL import Image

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
    p = ROOT / rel_path.lstrip("/")
    if not p.exists():
        raise FileNotFoundError(f"Required image asset missing: {rel_path}")
    with Image.open(p) as im:
        return im.size


def parse_iso(value: str) -> dt.datetime:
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
    exp = entry.get("expires_at")
    if not exp:
        return True
    return parse_iso(exp) > ref_dt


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
        '    <div class="sn-faq-list">\n'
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


def render_breadcrumbs(hub_url: str, items: list[tuple[str, str | None]]) -> tuple[str, str]:
    parts = []
    ld_list = []
    for idx, (label, href) in enumerate(items, 1):
        cls = ' class="sn-crumb-mid"' if 1 < idx < len(items) else ""
        if href:
            parts.append(f'<a{cls} href="{html.escape(href)}">{html.escape(label)}</a>')
            full = "https://dressmakergame.com" + href if href.startswith("/") else href
        else:
            parts.append(f'<span aria-current="page">{html.escape(label)}</span>')
            full = hub_url
        if idx < len(items):
            sep_cls = ' class="sn-crumb-mid"' if idx > 1 else ""
            parts.append(f'<span{sep_cls} aria-hidden="true">&rsaquo;</span>')
        ld_item = {"@type": "ListItem", "position": idx, "name": label}
        if href:
            ld_item["item"] = full
        ld_list.append(ld_item)
    nav_html = '  <nav class="sn-crumb" aria-label="Breadcrumb">' + " ".join(parts) + "</nav>"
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
    return (
        '<header class="sn-header">\n'
        '  <div class="sn-header-inner">\n'
        '    <a class="sn-brand" href="/slay-or-nay-ai-fashion-judges/" aria-label="Slay or Nay AI Fashion Judges Guide home">\n'
        '      <img src="/assets/slay-or-nay/icons/hub-badge.webp" alt="" width="34" height="34">\n'
        '      <span>Slay or Nay<span class="sn-brand-sub">AI Fashion Judges Guide</span></span>\n'
        '    </a>\n'
        '    <nav class="sn-nav-wide" aria-label="Slay or Nay sections">\n'
        "      " + "\n      ".join(wide_links) + "\n"
        "    </nav>\n"
        '    <details class="sn-nav-mobile">\n'
        '      <summary>Menu</summary>\n'
        '      <nav class="sn-nav-mobile-panel" aria-label="Mobile sections">\n'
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
            f'      <nav class="sn-footer-col" aria-label="{html.escape(col["heading"])}">\n'
            f'        <p class="sn-footer-h">{html.escape(col["heading"])}</p>\n'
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
        '<footer class="site-footer sn-footer" data-reg="slay-or-nay">\n'
        '  <div class="sn-footer-wrap">\n'
        '    <div class="sn-footer-grid">\n'
        '      <div>\n'
        '        <p class="sn-footer-name">Slay or Nay AI Fashion Judges Guide</p>\n'
        f'        <p class="sn-footer-desc">{html.escape(ft["tagline"])}</p>\n'
        f'        <p class="sn-footer-note">{html.escape(ft["disclaimer"])} Updated {html.escape(pages_cfg["updated_display"])}.</p>\n'
        '      </div>\n'
        + "\n".join(cols_html)
        + "\n"
        '      <nav class="sn-footer-col" aria-label="Latest Updates and Official">\n'
        '        <p class="sn-footer-h">Latest &amp; Official</p>\n'
        '        <ul>\n'
        f"{recent_lis}\n"
        f"{off_lis}\n"
        '        </ul>\n'
        '      </nav>\n'
        '    </div>\n'
        '    <div class="sn-footer-bottom">\n'
        f'      <p>&copy; {html.escape(year)} DressmakerGame.com &middot; Slay or Nay Guide Hub</p>\n'
        '      <div class="sn-footer-info">\n'
        f"{info_links}\n"
        '      </div>\n'
        '    </div>\n'
        '  </div>\n'
        '</footer>'
    )


def render_related(current_slug: str, theme_count: int) -> str:
    all_items = [
        ("hub", "Slay or Nay Hub Overview", "Return to the main guide hub, judge snapshot, and quick FAQ.", "/slay-or-nay-ai-fashion-judges/"),
        ("ai-judges-guide", "AI Judges & 4-Minute Guide", "How Vera Voss, Cleo Gloss, and Jett Bravo score outfits on the 30-point panel.", "/slay-or-nay-ai-fashion-judges/ai-judges-guide/"),
        ("codes", "Codes & Free Coins Guide", "Check live code status and official Coins, Ribbons, and unlock notes.", "/slay-or-nay-ai-fashion-judges/codes/"),
        ("themes", "Theme Outfit Formula Database", f"Filter {theme_count} theme prompts with catalog search terms and statement pieces.", "/slay-or-nay-ai-fashion-judges/themes/"),
    ]
    cards = []
    for slug, title, desc, href in all_items:
        if slug == current_slug:
            continue
        cards.append(
            f'      <a class="sn-related-card" href="{html.escape(href)}">\n'
            f"        <strong>{html.escape(title)}</strong>\n"
            f"        <span>{html.escape(desc)}</span>\n"
            "      </a>"
        )
    return (
        '  <section class="sn-related" aria-labelledby="related-heading">\n'
        '    <h2 id="related-heading">Related Slay or Nay Guides</h2>\n'
        '    <div class="sn-related-grid">\n'
        + "\n".join(cards)
        + "\n    </div>\n"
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
    extra_scripts: list[str] | None = None,
) -> str:
    theme_v = file_ver("assets/slay-or-nay/theme.css")
    hub_link = (
        f'  <link rel="stylesheet" href="/assets/slay-or-nay/hub.css?v={file_ver("assets/slay-or-nay/hub.css")}">\n'
        if include_hub_css
        else ""
    )
    ads_block = (
        '  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-8830315294299920"\n'
        '       crossorigin="anonymous"></script>\n'
        if include_ads
        else ""
    )
    ld_block = "\n".join(extra_ld)
    script_tags = "\n".join(extra_scripts or [])
    html_out = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(title)}</title>
  <meta name="description" content="{html.escape(description)}">
  <link rel="canonical" href="{html.escape(canonical)}">
  <meta property="og:type" content="website">
  <meta property="og:title" content="{html.escape(title)}">
  <meta property="og:description" content="{html.escape(description)}">
  <meta property="og:url" content="{html.escape(canonical)}">
  <meta property="og:image" content="https://dressmakergame.com{html.escape(og_image)}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{html.escape(title)}">
  <meta name="twitter:description" content="{html.escape(description)}">
  <meta name="twitter:image" content="https://dressmakergame.com{html.escape(og_image)}">
  <link rel="icon" href="/favicon.ico">
  <link rel="apple-touch-icon" href="/apple-touch-icon.png">
{ads_block}  <link rel="stylesheet" href="/assets/slay-or-nay/theme.css?v={theme_v}">
{hub_link}{ld_block}
  <script async src="https://www.googletagmanager.com/gtag/js?id=G-RVY53PS7NP"></script>
  <script>
{GA4_INLINE}
  </script>
  <script defer src="https://stats.megabonk.org/script.js" data-website-id="70babeba-7de2-44a5-a72a-a0d9ac469573"></script>
</head>
<body class="slay-or-nay-theme {html.escape(body_class)}" data-format="{html.escape(data_format)}">
<a class="sn-skip" href="#main">Skip to content</a>
{render_header(pages_cfg, slug)}
<main id="main" class="sn-main">
{main_html}
</main>
{render_footer(pages_cfg)}
{script_tags}
</body>
</html>
"""
    return html_out.replace("\r\n", "\n")


def build_hub(pages_cfg: dict, codes_cfg: dict, themes_cfg: dict, ref_dt: dt.datetime) -> str:
    active_codes = [c for c in codes_cfg["active_codes"] if is_active_as_of(c, ref_dt)]
    theme_count = len(themes_cfg["themes"])
    verified_theme_count = sum(1 for t in themes_cfg["themes"] if t["status"].startswith("Verified"))
    hero_path = "/assets/slay-or-nay/promo/hero-judges-runway.webp"
    hero_w, hero_h = img_dims(hero_path)

    console_items = []
    for c in pages_cfg["hub_cards"]:
        badge = f"{len(active_codes)} Active Codes" if c["href"].endswith("/codes/") else c["badge"]
        console_items.append(
            f'      <a class="sn-console-item" href="{html.escape(c["href"])}">\n'
            f'        <img src="{html.escape(c["icon"])}" alt="" width="46" height="46">\n'
            '        <div class="sn-console-copy">\n'
            f'          <strong>{html.escape(c["title"])}</strong>\n'
            f'          <p>{html.escape(c["desc"])}</p>\n'
            '        </div>\n'
            f'        <span class="sn-console-badge">{html.escape(badge)}</span>\n'
            '      </a>'
        )
    runway_bg = "/assets/slay-or-nay/frames/runway-neon-theme.webp"
    rb_w, rb_h = img_dims(runway_bg)
    score_shot = "/assets/slay-or-nay/frames/judges-panel-score-30.webp"
    ss_w, ss_h = img_dims(score_shot)

    updates_html = []
    for u in pages_cfg["latest_updates"]:
        updates_html.append(
            '    <li>\n'
            f'      <span class="sn-update-date">{html.escape(u["date"])}</span>\n'
            f'      <a href="{html.escape(u["href"])}"><strong>{html.escape(u["title"])}</strong></a>\n'
            f'      <p style="margin:4px 0 0;color:var(--sn-muted);font-size:0.9rem;">{html.escape(u["summary"])}</p>\n'
            '    </li>'
        )
    faq_html, faq_ld = render_faq_section(pages_cfg["hub_faqs"])
    main_html = f"""  <section class="sn-studio" aria-label="Game overview">
    <img class="sn-studio-bg" src="{runway_bg}" alt="" width="{rb_w}" height="{rb_h}">
    <div class="sn-wrap sn-studio-in">
      <div>
        <p class="sn-live-badge"><span class="sn-live-pill">30-Point AI Panel</span><span>Unofficial Fan Guide &middot; {html.escape(pages_cfg["status_line"])}</span></p>
        <h1>Slay or Nay AI Fashion Judges Guide &amp; Wiki</h1>
        <p class="sn-studio-lead">Beat Vera Voss, Cleo Gloss, and Jett Bravo on the 30-point runway panel, check live code status, and filter {theme_count} outfit formulas in a 4-minute round.</p>
        <div class="sn-hero-actions">
          <a class="sn-btn sn-btn-primary" href="/slay-or-nay-ai-fashion-judges/ai-judges-guide/">AI Judges Scoring Rubric</a>
          <a class="sn-btn sn-btn-secondary" href="{html.escape(pages_cfg["roblox_url"])}" target="_blank" rel="noopener noreferrer">Play on Roblox</a>
        </div>
      </div>
      <figure class="sn-stage-screen">
        <img src="{hero_path}" alt="Slay or Nay AI Fashion Judges runway model posing in front of Vera Voss, Cleo Gloss, and Jett Bravo" width="{hero_w}" height="{hero_h}">
        <div class="sn-score-bar"><span>3 AI Judges &middot; 30.0 Max</span><span>+ 5&#9733; Audience Vote</span></div>
      </figure>
    </div>
  </section>

  <section class="sn-wrap sn-judges-desk-wrap" aria-label="Meet the 3 AI fashion judges">
    <div class="sn-judges-desk">
      <a class="sn-judge-seat seat-vera" href="/slay-or-nay-ai-fashion-judges/ai-judges-guide/">
        <img src="/assets/slay-or-nay/icons/judge-vera.webp" alt="" width="58" height="58">
        <div>
          <span class="sn-badge sn-badge-vera">0.0 &ndash; 10.0 pts</span>
          <strong>Vera Voss</strong>
          <small>Theme accuracy &middot; Bow badge judge</small>
        </div>
      </a>
      <a class="sn-judge-seat seat-cleo" href="/slay-or-nay-ai-fashion-judges/ai-judges-guide/">
        <img src="/assets/slay-or-nay/icons/judge-cleo.webp" alt="" width="58" height="58">
        <div>
          <span class="sn-badge sn-badge-cleo">0.0 &ndash; 10.0 pts</span>
          <strong>Cleo Gloss</strong>
          <small>Color harmony &middot; Flower badge judge</small>
        </div>
      </a>
      <a class="sn-judge-seat seat-jett" href="/slay-or-nay-ai-fashion-judges/ai-judges-guide/">
        <img src="/assets/slay-or-nay/icons/judge-jett.webp" alt="" width="58" height="58">
        <div>
          <span class="sn-badge sn-badge-jett">0.0 &ndash; 10.0 pts</span>
          <strong>Jett Bravo</strong>
          <small>Bold statement piece &middot; Star badge judge</small>
        </div>
      </a>
    </div>
  </section>

  <div class="sn-wrap">
  <section class="sn-console-grid" data-hub-entries aria-label="Quick guide entries and 4-minute split">
    <nav class="sn-console-list" aria-label="Quick guide entries">
{chr(10).join(console_items)}
    </nav>
    <aside class="sn-timer-box" aria-label="4-minute styling timer split">
      <h2>4-Minute Runway Split</h2>
      <div class="sn-timer-steps">
        <div class="sn-timer-step"><strong>0:00&ndash;1:30</strong><span>Lock Vera's theme silhouette &amp; hair</span></div>
        <div class="sn-timer-step"><strong>1:30&ndash;3:00</strong><span>Unify Cleo's 2+1 palette &amp; shoes</span></div>
        <div class="sn-timer-step"><strong>3:00&ndash;4:00</strong><span>Add Jett's bold focal wings/hat/prop</span></div>
      </div>
      <div class="sn-timer-shot">
        <img src="{score_shot}" alt="Slay or Nay 30-point AI judges panel scoreboard screen" width="{ss_w}" height="{ss_h}">
      </div>
      <p style="margin:0;font-size:0.86rem;color:var(--sn-muted);">{len(active_codes)} Active Codes &middot; {verified_theme_count} Verified Themes &middot; <a href="/slay-or-nay-ai-fashion-judges/themes/">Search all {theme_count} formulas &rarr;</a></p>
    </aside>
  </section>

  <section aria-labelledby="updates-heading">
    <h2 id="updates-heading">Latest Updates</h2>
    <ul class="sn-updates-list">
{chr(10).join(updates_html)}
    </ul>
  </section>

  <section aria-labelledby="sections-heading">
    <h2 id="sections-heading">Browse by Task</h2>
    <div class="sn-grid-3">
      <article class="sn-card">
        <h3>Scoring &amp; Strategy</h3>
        <p>Learn the 30-point judge panel, 4-minute closet split, and common styling mistakes in <a href="/slay-or-nay-ai-fashion-judges/ai-judges-guide/">AI Judges &amp; 4-Minute Guide</a>.</p>
      </article>
      <article class="sn-card">
        <h3>Theme Styling Reference</h3>
        <p>Search {theme_count} runway formulas ({verified_theme_count} official/in-game verified plus {theme_count - verified_theme_count} general runway archetypes) in the <a href="/slay-or-nay-ai-fashion-judges/themes/">Theme Outfit Database</a>.</p>
      </article>
      <article class="sn-card">
        <h3>Codes, Coins &amp; Unlocks</h3>
        <p>Check code status ({len(active_codes)} active as of {html.escape(pages_cfg["updated_display"])}) and official unlock categories on <a href="/slay-or-nay-ai-fashion-judges/codes/">Codes &amp; Free Coins</a>.</p>
      </article>
    </div>
  </section>

  <section class="sn-prose" aria-labelledby="about-game-heading">
    <h2 id="about-game-heading">About Slay or Nay AI Fashion Judges</h2>
    <p>Created by <strong>Pop Studio Games</strong> on Roblox (launched October 22, 2026), Slay or Nay puts up to 6 models in a 4-minute styling round across 100+ rotating themes. Your runway look is evaluated by three specialized AI judges&mdash;Vera Voss, Cleo Gloss, and Jett Bravo&mdash;while spectators cast 1-to-5 star votes for the audience favorite.</p>
    <p>Winning podium spots earns coins and ribbons, and players can unlock new walks and poses, change faces and bodies, save outfits in the Looks Book, or buy the Roblox catalog items they wore after the show.</p>
  </section>

{faq_html}
  </div>"""

    return render_shell(
        pages_cfg=pages_cfg,
        slug="hub",
        title="Slay or Nay AI Fashion Judges Guide & Wiki (Roblox)",
        description=f"Unofficial Slay or Nay AI Fashion Judges guide: 30-point judge rubric (Vera Voss, Cleo Gloss, Jett Bravo), {theme_count} theme formulas, and {pages_cfg['updated_short']} codes.",
        canonical="https://dressmakergame.com/slay-or-nay-ai-fashion-judges/",
        og_image=hero_path,
        data_format="hub",
        body_class="slay-or-nay-hub",
        include_hub_css=True,
        include_ads=True,
        extra_ld=[faq_ld],
        main_html=main_html,
    )


def build_ai_judges(pages_cfg: dict, theme_count: int) -> str:
    crumb_html, crumb_ld = render_breadcrumbs(
        "https://dressmakergame.com/slay-or-nay-ai-fashion-judges/ai-judges-guide/",
        [
            ("Slay or Nay Hub", "/slay-or-nay-ai-fashion-judges/"),
            ("AI Judges Guide", None),
        ],
    )
    img1 = "/assets/slay-or-nay/frames/judges-panel-score-30.webp"
    img2 = "/assets/slay-or-nay/frames/judges-badges-pie-ui.webp"
    img3 = "/assets/slay-or-nay/frames/runway-audience-stars.webp"
    w1, h1 = img_dims(img1)
    w2, h2 = img_dims(img2)
    w3, h3 = img_dims(img3)

    faqs = [
        {
            "q": "What is the maximum AI judge score in Slay or Nay?",
            "a": "Each of the three AI judges (Vera Voss, Cleo Gloss, and Jett Bravo) scores your outfit from 0.0 to 10.0 with one decimal place, making 30.0 the maximum combined AI score."
        },
        {
            "q": "Why might Jett Bravo score an outfit lower than Vera Voss and Cleo Gloss?",
            "a": "Jett Bravo specifically looks for one bold statement piece. A neat, on-theme outfit without a clear focal accessory (such as wings, a dramatic hat, cape, or handheld prop) can satisfy Vera and Cleo while leaving Jett's score lower."
        },
        {
            "q": "Do player star votes affect the AI judge score?",
            "a": "Player ratings use a separate 1-to-5 star bar (shown as Players Star on the scoreboard) to decide the audience favorite award alongside the 30-point AI judge panel."
        },
        {
            "q": "How do I save an outfit for later rounds?",
            "a": "Use your in-game Looks Book to save favorite combinations so you can reuse or adapt them faster when a similar theme returns."
        },
    ]
    faq_html, faq_ld = render_faq_section(faqs)
    main_html = f"""{crumb_html}
  <h1>Slay or Nay AI Fashion Judges: Scoring Rubric &amp; 4-Minute Guide</h1>
  <p class="sn-meta">DressmakerGame.com &middot; Updated {html.escape(pages_cfg["updated_display"])} &middot; Roblox</p>

  <div class="sn-answer-box">
    <h2>Recommended 4-Minute Styling Order</h2>
    <p>Cover all three AI judges in one round (final scores depend on your outfit and the active theme):</p>
    <ol>
      <li><strong>4:00&ndash;3:00 (Vera Voss):</strong> Read the theme pill at the top, search 1&ndash;2 literal keywords in the Roblox catalog, and lock in your main outfit and hair.</li>
      <li><strong>3:00&ndash;2:00 (Cleo Gloss):</strong> Match shoes, legwear, and face styling to a tight 2&ndash;3 color palette so nothing clashes.</li>
      <li><strong>2:00&ndash;1:00 (Jett Bravo):</strong> Add one unmistakable statement piece (hat, wings, cape, briefcase, or oversized bow) that fits your palette.</li>
      <li><strong>1:00&ndash;0:00 (Runway Prep):</strong> Equip a matching runway walk and pose, remove clipping layers, and save strong looks to your <strong>Looks Book</strong>.</li>
    </ol>
  </div>

  <figure class="sn-figure">
    <img src="{img1}" alt="In-game Slay or Nay AI judge desk displaying Vera Voss 6.9, Cleo Gloss 7.4, Jett Bravo 8.5, 22.8 out of 30 lead card, and Players 3.0 star rating" width="{w1}" height="{h1}">
    <figcaption>Single-round in-game example: Vera Voss (6.9), Cleo Gloss (7.4), and Jett Bravo (8.5) sum to 22.8 / 30, while the audience star vote tracks separately at Players 3.0.</figcaption>
  </figure>

  <nav class="sn-toc" aria-label="On this page">
    <a href="#judge-rubric">30-Point Judge Rubric</a>
    <a href="#four-minute-plan">4-Minute Closet Split</a>
    <a href="#audience-votes">Audience 5-Star Vote</a>
    <a href="#nay-mistakes">Common Styling Mistakes</a>
    <a href="#faq">FAQ</a>
  </nav>

  <section id="judge-rubric">
    <h2>30-Point AI Judge Rubric: Vera Voss, Cleo Gloss &amp; Jett Bravo</h2>
    <p class="sn-prose">Each runway show pits up to 6 models against the same three AI judges. Every judge outputs a decimal score from <strong>0.0 to 10.0</strong>, summing to a <strong>30.0-point total</strong> on the live leader card. Because all three scores add together equally, missing any single judge's focus pulls your combined total down.</p>
    <div class="sn-table-wrap">
      <table class="sn-table">
        <thead>
          <tr>
            <th>AI Judge</th>
            <th>Badge &amp; Scale</th>
            <th>What They Score</th>
            <th>Practical Styling Focus</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td>
              <div class="sn-table-cell-icon">
                <img class="sn-icon-chip" src="/assets/slay-or-nay/icons/judge-vera.webp" alt="" width="40" height="40">
                <span>Vera Voss</span>
              </div>
            </td>
            <td><span class="sn-badge sn-badge-vera">Bow &middot; 0&ndash;10</span></td>
            <td>Strict theme adherence across clothing, hair, and overall silhouette.</td>
            <td>Search the exact theme keyword in the catalog (e.g., <em>pirate</em>, <em>mermaid</em>, <em>suit</em>, <em>leotard</em>) instead of wearing a generic dress.</td>
          </tr>
          <tr>
            <td>
              <div class="sn-table-cell-icon">
                <img class="sn-icon-chip" src="/assets/slay-or-nay/icons/judge-cleo.webp" alt="" width="40" height="40">
                <span>Cleo Gloss</span>
              </div>
            </td>
            <td><span class="sn-badge sn-badge-cleo">Flower &middot; 0&ndash;10</span></td>
            <td>Color harmony and palette coordination from head to toe.</td>
            <td>Stick to 2 main colors plus 1 neutral (white, black, silver, or gold). Match shoes and hair accessories back to your primary color.</td>
          </tr>
          <tr>
            <td>
              <div class="sn-table-cell-icon">
                <img class="sn-icon-chip" src="/assets/slay-or-nay/icons/judge-jett.webp" alt="" width="40" height="40">
                <span>Jett Bravo</span>
              </div>
            </td>
            <td><span class="sn-badge sn-badge-jett">Star &middot; 0&ndash;10</span></td>
            <td>One bold, standout statement piece that gives the look personality.</td>
            <td>Add a high-contrast centerpiece: oversized hat, headphones, wings, dramatic cape, briefcase, or glowing visor. Avoid cluttering 5 competing props.</td>
          </tr>
        </tbody>
      </table>
    </div>
    <figure class="sn-figure">
      <img src="{img2}" alt="Updated Slay or Nay judge desk showing Vera Voss bow badge 8.9, Cleo Gloss flower badge 8.1, Jett Bravo star badge 7.5, and Pie a Judge button" width="{w2}" height="{h2}" loading="lazy">
      <figcaption>Updated judge desk UI example displaying each judge's signature badge (bow, flower, star), a 24.5 / 30 running total, and the Pie a Judge / Vote Next buttons.</figcaption>
    </figure>
  </section>

  <section id="four-minute-plan">
    <h2>4-Minute Closet Time Split</h2>
    <p class="sn-prose">The catalog contains thousands of real Roblox items, so browsing by scrolling often leaves you with mismatched shoes or no statement piece. This table matches the four 1-minute blocks above:</p>
    <div class="sn-table-wrap">
      <table class="sn-table">
        <thead>
          <tr>
            <th>Clock Window</th>
            <th>Target Judge</th>
            <th>Exact Action in the Closet</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <td><strong>4:00 &rarr; 3:00</strong></td>
            <td>Vera Voss</td>
            <td>Type 1&ndash;2 theme nouns in the search box and lock in your dress or top/bottom combo plus hair.</td>
          </tr>
          <tr>
            <td><strong>3:00 &rarr; 2:00</strong></td>
            <td>Cleo Gloss</td>
            <td>Pick matching shoes, legwear, and face makeup that echo your main outfit palette.</td>
          </tr>
          <tr>
            <td><strong>2:00 &rarr; 1:00</strong></td>
            <td>Jett Bravo</td>
            <td>Equip one bold statement accessory (headpiece, wings, coat, or handheld prop) that stays inside your palette.</td>
          </tr>
          <tr>
            <td><strong>1:00 &rarr; 0:00</strong></td>
            <td>Runway Prep</td>
            <td>Select a runway walk and pose, remove clipping layers, and save the outfit to your Looks Book if you want to reuse it.</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p class="sn-prose">Need fast catalog keywords for specific prompts? Keep the <a href="/slay-or-nay-ai-fashion-judges/themes/">Theme Outfit Formula Database</a> open in a second tab during intermission.</p>
  </section>

  <section id="audience-votes">
    <h2>Audience 5-Star Voting &amp; Runway Presence</h2>
    <p class="sn-prose">While the AI panel calculates the 30-point score, spectators rate each model on a <strong>1-to-5 star bar</strong> during the walk to crown the audience's favorite. You can also use the <strong>Vote Next</strong> button during the show to vote on the upcoming theme.</p>
    <figure class="sn-figure">
      <img src="{img3}" alt="In-game Gymnastics theme runway walk with the 1-to-5 star audience rating bar in the lower right corner" width="{w3}" height="{h3}" loading="lazy">
      <figcaption>During each model's walk, spectators cast 1-to-5 star ratings while the Vote Next button lets players choose the upcoming theme.</figcaption>
    </figure>
    <ul class="sn-prose">
      <li><strong>Clean silhouette beats clutter:</strong> Other players judge your look in seconds on mobile and desktop screens. A crisp silhouette reads more clearly than overlapping capes.</li>
      <li><strong>Match your walk and pose:</strong> Custom walks and poses help sell the theme on the runway. See the <a href="/slay-or-nay-ai-fashion-judges/codes/">Codes &amp; Free Coins Guide</a> for an overview of official unlock categories.</li>
    </ul>
  </section>

  <section id="nay-mistakes" class="sn-prose">
    <h2>Common Styling Mistakes to Avoid</h2>
    <ul>
      <li><strong>Skipping Jett's statement piece:</strong> Wearing a plain, on-theme outfit without one standout focal accessory leaves Jett Bravo with little to reward.</li>
      <li><strong>Clashing neon accents on muted themes:</strong> Bright pink or neon green hair on a <em>Fall</em> or <em>Desert</em> prompt breaks color coordination for Cleo Gloss.</li>
      <li><strong>Leaving footwear for the final seconds:</strong> Default shoes clash with coordinated outfits. Pick shoes right after your main garment during the 3:00&ndash;2:00 window.</li>
      <li><strong>Missing the closet window:</strong> Up to 6 models fit per show. Walk into a lobby closet early during intermission so you do not sit out a round.</li>
    </ul>
    <p>Ready to try this 4-minute split? Launch the official <a href="{html.escape(pages_cfg["roblox_url"])}" target="_blank" rel="noopener noreferrer">Slay or Nay Roblox experience</a> and save your best combinations in the Looks Book.</p>
  </section>

{faq_html}
{render_related("ai-judges-guide", theme_count)}"""

    return render_shell(
        pages_cfg=pages_cfg,
        slug="ai-judges-guide",
        title="Slay or Nay AI Judges Guide: 30-Point Rubric & Tips",
        description="How Vera Voss, Cleo Gloss, and Jett Bravo score outfits in Slay or Nay on Roblox: 30-point rubric, 4-minute closet split, and crowd tips.",
        canonical="https://dressmakergame.com/slay-or-nay-ai-fashion-judges/ai-judges-guide/",
        og_image=img1,
        data_format="beginner",
        body_class="slay-or-nay-guide",
        include_hub_css=False,
        include_ads=True,
        extra_ld=[crumb_ld, faq_ld],
        main_html=main_html,
    )


def build_codes(pages_cfg: dict, codes_cfg: dict, ref_dt: dt.datetime, theme_count: int) -> str:
    crumb_html, crumb_ld = render_breadcrumbs(
        "https://dressmakergame.com/slay-or-nay-ai-fashion-judges/codes/",
        [
            ("Slay or Nay Hub", "/slay-or-nay-ai-fashion-judges/"),
            ("Codes & Free Coins", None),
        ],
    )
    active = [c for c in codes_cfg["active_codes"] if is_active_as_of(c, ref_dt)]
    system_live = bool(codes_cfg.get("code_system_live", False))
    img1 = "/assets/slay-or-nay/frames/runway-secret-agent.webp"
    img2 = "/assets/slay-or-nay/frames/runway-fall-rising-star.webp"
    w1, h1 = img_dims(img1)
    w2, h2 = img_dims(img2)

    if active:
        code_rows = []
        for c in active:
            code_esc = html.escape(c["code"])
            code_rows.append(
                "        <tr>\n"
                f"          <td><code>{code_esc}</code></td>\n"
                f"          <td>{html.escape(c['reward'])}</td>\n"
                f"          <td>{html.escape(c.get('added', codes_cfg['updated']))}</td>\n"
                f'          <td><button type="button" class="sn-btn sn-btn-secondary" data-copy-code="{code_esc}">Copy</button></td>\n'
                "        </tr>"
            )
        codes_tbody = "\n".join(code_rows)
        status_note = f"<strong>{len(active)} active codes &middot; updated {html.escape(codes_cfg['updated_display'])}.</strong> Listed from official Pop Studio Games announcements. Use the Copy button in the table below."
    elif system_live:
        codes_tbody = (
            "        <tr>\n"
            "          <td><strong>No active codes</strong></td>\n"
            "          <td>Code redemption is live, but no active codes are currently listed</td>\n"
            f"          <td>Checked {html.escape(codes_cfg['updated_display'])}</td>\n"
            "          <td>N/A</td>\n"
            "        </tr>"
        )
        status_note = f"<strong>0 active codes &middot; updated {html.escape(codes_cfg['updated_display'])}.</strong> No active codes are currently listed by Pop Studio Games. Check back after the next milestone or update."
    else:
        codes_tbody = (
            "        <tr>\n"
            "          <td><strong>No active codes</strong></td>\n"
            "          <td>Pop Studio Games has not added a promo code system yet</td>\n"
            f"          <td>Checked {html.escape(codes_cfg['updated_display'])}</td>\n"
            "          <td>N/A</td>\n"
            "        </tr>"
        )
        status_note = f"<strong>0 active codes &middot; updated {html.escape(codes_cfg['updated_display'])}.</strong> Pop Studio Games has not added a text code redemption box to Slay or Nay AI Fashion Judges yet. Coins, ribbons, and cosmetic unlocks are earned through regular runway shows."

    method_rows = "\n".join(
        "        <tr>\n"
        f"          <td><strong>{html.escape(m['method'])}</strong></td>\n"
        f"          <td>{html.escape(m['reward'])}</td>\n"
        f"          <td>{html.escape(m['how'])}</td>\n"
        "        </tr>"
        for m in codes_cfg["currency_methods"]
    )
    unlock_rows = "\n".join(
        "        <tr>\n"
        f"          <td><strong>{html.escape(u['category'])}</strong></td>\n"
        f"          <td>{html.escape(u['currency'])}</td>\n"
        f"          <td>{html.escape(u['priority'])}</td>\n"
        f"          <td>{html.escape(u['why'])}</td>\n"
        "        </tr>"
        for u in codes_cfg["unlock_categories"]
    )
    faq_html, faq_ld = render_faq_section(codes_cfg["faqs"])
    copy_v = file_ver("assets/slay-or-nay/codes-copy.js")

    main_html = f"""{crumb_html}
  <h1>Slay or Nay AI Fashion Judges Codes &amp; Free Coins Guide</h1>
  <p class="sn-meta">DressmakerGame.com &middot; Updated {html.escape(codes_cfg["updated_display"])} &middot; {len(active)} active codes</p>

  <div class="sn-answer-box">
    <p>{status_note}</p>
  </div>

  <div class="sn-table-wrap">
    <table class="sn-table">
      <thead>
        <tr>
          <th>Code</th>
          <th>Reward / Status</th>
          <th>Checked</th>
          <th>Copy</th>
        </tr>
      </thead>
      <tbody>
{codes_tbody}
      </tbody>
    </table>
  </div>

  <nav class="sn-toc" aria-label="On this page">
    <a href="#where-codes-appear">Where New Codes Will Appear</a>
    <a href="#free-currency-methods">How Coins &amp; Ribbons Work</a>
    <a href="#unlock-priority">Official Unlock Categories</a>
    <a href="#fake-codes-scripts">Avoid Fake Codes &amp; Scripts</a>
    <a href="#faq">FAQ</a>
  </nav>

  <section id="where-codes-appear" class="sn-prose">
    <h2>How to Check for Official Codes</h2>
    <p>If Pop Studio Games rolls out milestone rewards or a code box in a future patch, announcements will appear on the official <a href="{html.escape(codes_cfg["official_url"])}" target="_blank" rel="noopener noreferrer">Slay or Nay Roblox experience page</a> and the Pop Studio Games group description.</p>
    <ol>
      <li>Open the official Roblox page and check the description for update notes or milestone tags.</li>
      <li>Join the <strong>Pop Studio Games</strong> Roblox group to follow update posts directly.</li>
      <li>Check back here&mdash;this page tracks the official listing (latest check: <strong>{html.escape(codes_cfg["updated_display"])}</strong>) and will display copyable codes above once a redemption menu is released.</li>
    </ol>
    <figure class="sn-figure">
      <img src="{img1}" alt="In-game Secret Agent runway showing a model nameplate displaying New Face and 0 Fans alongside the Vote Next button" width="{w1}" height="{h1}" loading="lazy">
      <figcaption>In-game runway example showing a player nameplate with the New Face title and 0 Fans counter beside the Vote Next button.</figcaption>
    </figure>
  </section>

  <section id="free-currency-methods">
    <h2>How to Earn Coins &amp; Ribbons Without Codes</h2>
    <p class="sn-prose">According to the official Roblox description, progression centers on playing 4-minute runway shows, competing for the podium, and participating in crowd voting.</p>
    <div class="sn-table-wrap">
      <table class="sn-table">
        <thead>
          <tr>
            <th>Activity</th>
            <th>Role in Progression</th>
            <th>Practical Tip</th>
          </tr>
        </thead>
        <tbody>
{method_rows}
        </tbody>
      </table>
    </div>
    <figure class="sn-figure">
      <img src="{img2}" alt="In-game Fall runway showing a nameplate displaying Rising Star and 1,680 Fans in the bottom-left corner" width="{w2}" height="{h2}" loading="lazy">
      <figcaption>In-game nameplate example showing a player with the Rising Star title and 1,680 Fans during a Fall runway round.</figcaption>
    </figure>
  </section>

  <section id="unlock-priority">
    <h2>Official Unlock Categories</h2>
    <div class="sn-table-wrap">
      <table class="sn-table">
        <thead>
          <tr>
            <th>Unlock Category</th>
            <th>Source</th>
            <th>Suggested Priority</th>
            <th>Why It Helps</th>
          </tr>
        </thead>
        <tbody>
{unlock_rows}
        </tbody>
      </table>
    </div>
    <p class="sn-prose">Combine your walks and poses with the 3-judge checklist in our <a href="/slay-or-nay-ai-fashion-judges/ai-judges-guide/">AI Judges Scoring Guide</a> and the <a href="/slay-or-nay-ai-fashion-judges/themes/">Theme Outfit Database</a>.</p>
  </section>

  <section id="fake-codes-scripts" class="sn-prose">
    <h2>Avoid Fake Code Lists &amp; Exploit Scripts</h2>
    <ul>
      <li><strong>Mixed-up game names:</strong> Codes for <em>Dress to Impress</em>, <em>Slay the Runway</em>, or anime <em>Slayer</em> games are unrelated and will not redeem in Slay or Nay.</li>
      <li><strong>No Roblox scripts:</strong> Any site offering a "Slay or Nay auto-win script" or "infinite coins Pastebin" violates Roblox Terms of Service and puts your account at immediate ban or theft risk.</li>
      <li><strong>Post-show catalog purchases are optional:</strong> Buying the Roblox catalog pieces you wore after a show spends real Robux to add them to your Roblox avatar&mdash;it is not required to play rounds.</li>
    </ul>
  </section>

{faq_html}
{render_related("codes", theme_count)}"""

    return render_shell(
        pages_cfg=pages_cfg,
        slug="codes",
        title=f"Slay or Nay Codes ({codes_cfg['updated_short']}) & Free Coins Guide",
        description=f"Are there working Slay or Nay AI Fashion Judges codes? Checked {codes_cfg['updated_display']}: {len(active)} active codes. See official Coins, Ribbons, and unlock notes.",
        canonical="https://dressmakergame.com/slay-or-nay-ai-fashion-judges/codes/",
        og_image=img1,
        data_format="codes",
        body_class="slay-or-nay-guide",
        include_hub_css=False,
        include_ads=True,
        extra_ld=[crumb_ld, faq_ld],
        main_html=main_html,
        extra_scripts=[f'<script defer src="/assets/slay-or-nay/codes-copy.js?v={copy_v}"></script>'],
    )


def build_themes(pages_cfg: dict, themes_cfg: dict) -> str:
    crumb_html, crumb_ld = render_breadcrumbs(
        "https://dressmakergame.com/slay-or-nay-ai-fashion-judges/themes/",
        [
            ("Slay or Nay Hub", "/slay-or-nay-ai-fashion-judges/"),
            ("Theme Database", None),
        ],
    )
    themes = themes_cfg["themes"]
    total = len(themes)
    verified_count = sum(1 for t in themes if t["status"].startswith("Verified"))
    archetype_count = total - verified_count
    categories = sorted({t["category"] for t in themes})
    cat_options = "\n".join(
        f'          <option value="{html.escape(c)}">{html.escape(c)}</option>' for c in categories
    )
    neon_img = "/assets/slay-or-nay/frames/runway-neon-theme.webp"
    nw, nh = img_dims(neon_img)

    rows = []
    for t in themes:
        is_verified = t["status"].startswith("Verified")
        rank = "1" if t["status"] == "Verified Official" else ("2" if is_verified else "3")
        st_group = "verified" if is_verified else "archetype"
        badge_cls = "sn-badge-verified" if is_verified else "sn-badge-archetype"
        rows.append(
            f'        <tr data-theme-row data-name="{html.escape(t["name"])}" '
            f'data-category="{html.escape(t["category"])}" '
            f'data-status-group="{st_group}" data-status-rank="{rank}">\n'
            "          <td>\n"
            '            <div class="sn-table-cell-icon">\n'
            f'              <img class="sn-icon-chip" src="{html.escape(t["icon"])}" alt="" width="40" height="40" loading="lazy">\n'
            f'              <div><div>{html.escape(t["name"])}</div><span class="sn-badge {badge_cls}">{html.escape(t["status"])}</span></div>\n'
            "            </div>\n"
            "          </td>\n"
            f"          <td>{html.escape(t['category'])}</td>\n"
            f"          <td>{html.escape(t['vera_keywords'])}</td>\n"
            f"          <td>{html.escape(t['cleo_palette'])}</td>\n"
            f"          <td>{html.escape(t['jett_statement'])}</td>\n"
            "        </tr>"
        )

    faqs = [
        {
            "q": "How many themes are in Slay or Nay AI Fashion Judges?",
            "a": f"Pop Studio Games lists over 100 rotating themes in the official experience description. This database tracks {verified_count} official/in-game verified prompts plus {archetype_count} general runway archetypes so you can match Vera, Cleo, and Jett quickly."
        },
        {
            "q": "What is the difference between Verified and Runway Archetype entries in this table?",
            "a": "Verified Official and Verified In-Game rows were directly observed in the Roblox game description or live runway gameplay tags. Runway Archetypes are styling ideas and have not been verified as actual Slay or Nay theme names."
        },
        {
            "q": "How should I use the Vera catalog keywords during the 4-minute timer?",
            "a": "Type one short noun from the Vera column (such as corset, blazer, beret, or leotard) into the in-game catalog search bar to pull matching pieces immediately without scrolling through unrelated tabs."
        },
    ]
    faq_html, faq_ld = render_faq_section(faqs)
    filter_v = file_ver("assets/slay-or-nay/themes-filter.js")

    main_html = f"""{crumb_html}
  <h1>Slay or Nay Theme Outfit Database ({total} Styling Formulas)</h1>
  <p class="sn-meta">DressmakerGame.com &middot; Updated {html.escape(themes_cfg["updated_display"])} &middot; {verified_count} Verified + {archetype_count} Runway Archetypes</p>

  <p class="sn-prose">Search any prompt below to grab <strong>Vera Voss</strong> catalog keywords, a <strong>Cleo Gloss</strong> color palette, and one <strong>Jett Bravo</strong> statement piece in seconds. Verified rows are pinned to the top by default.</p>

  <div class="sn-filter-bar" role="region" aria-label="Theme formula filters">
    <div class="sn-field">
      <label for="theme-search">Search theme, item, or color</label>
      <input id="theme-search" type="search" placeholder="e.g. Pirate, Neon, beret, wings...">
    </div>
    <div class="sn-field">
      <label for="theme-category">Style Category</label>
      <select id="theme-category">
        <option value="all">All Categories ({total})</option>
{cat_options}
      </select>
    </div>
    <div class="sn-field">
      <label for="theme-status">Verification Tier</label>
      <select id="theme-status">
        <option value="all">All Prompts ({total})</option>
        <option value="verified">Verified Official / In-Game ({verified_count})</option>
        <option value="archetype">Runway Archetypes ({archetype_count})</option>
      </select>
    </div>
    <div class="sn-field">
      <label for="theme-sort">Sort by</label>
      <select id="theme-sort">
        <option value="verified">Verified First</option>
        <option value="name">Theme Name (A-Z)</option>
        <option value="category">Category (A-Z)</option>
      </select>
    </div>
  </div>
  <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;">
    <p id="theme-count" class="sn-count-line" aria-live="polite" style="margin:0;">Showing {total} of {total} theme formulas</p>
    <button id="theme-reset" type="button" class="sn-btn sn-btn-secondary" style="min-height:38px;padding:6px 12px;font-size:0.86rem;">Reset filters</button>
  </div>

  <div id="theme-database" class="sn-table-wrap">
    <table id="theme-db-table" class="sn-table">
      <thead>
        <tr>
          <th>Theme Prompt</th>
          <th>Category</th>
          <th>Vera Voss (Catalog Keywords)</th>
          <th>Cleo Gloss (Color Palette)</th>
          <th>Jett Bravo (Statement Piece)</th>
        </tr>
      </thead>
      <tbody>
{chr(10).join(rows)}
      </tbody>
    </table>
  </div>

  <section class="sn-prose">
    <h2>How to Adapt Any Unknown Theme in 30 Seconds</h2>
    <p>With 100+ briefs in rotation, you will occasionally draw a theme that is not listed above. Apply the same three-part rule before touching the catalog:</p>
    <ol>
      <li><strong>Anchor the silhouette (Vera):</strong> Pick one iconic garment tied to the word (coat, gown, armor, jersey, or uniform).</li>
      <li><strong>Lock 2&ndash;3 colors (Cleo):</strong> Match your hair accent and footwear back to your main garment so nothing clashes under runway lights.</li>
      <li><strong>Add one focal accessory (Jett):</strong> Finish with a hat, eyewear, wings, or handheld prop that reads clearly from the judge desk.</li>
    </ol>
    <figure class="sn-figure">
      <img src="{neon_img}" alt="In-game Neon theme runway outfit combining black and glowing pink cyber pieces with a bold bow prop" width="{nw}" height="{nh}" loading="lazy">
      <figcaption>In-game Neon theme example: black base + glowing pink palette (Cleo) with neon cyber graphics (Vera) and a glowing bow statement piece (Jett).</figcaption>
    </figure>
    <p>For the exact 30-point scoring breakdown and 4-minute timer split, read our <a href="/slay-or-nay-ai-fashion-judges/ai-judges-guide/">AI Judges Scoring Guide</a>.</p>
  </section>

{faq_html}
{render_related("themes", total)}"""

    return render_shell(
        pages_cfg=pages_cfg,
        slug="themes",
        title=f"Slay or Nay Themes List & Outfit Formulas ({total} Prompts)",
        description="Searchable Slay or Nay AI Fashion Judges theme database with Vera Voss catalog keywords, Cleo Gloss color palettes, and Jett Bravo statement pieces.",
        canonical="https://dressmakergame.com/slay-or-nay-ai-fashion-judges/themes/",
        og_image=neon_img,
        data_format="database",
        body_class="slay-or-nay-guide",
        include_hub_css=False,
        include_ads=True,
        extra_ld=[crumb_ld, faq_ld],
        main_html=main_html,
        extra_scripts=[f'<script defer src="/assets/slay-or-nay/themes-filter.js?v={filter_v}"></script>'],
    )


def build_about(pages_cfg: dict) -> str:
    crumb_html, crumb_ld = render_breadcrumbs(
        "https://dressmakergame.com/slay-or-nay-ai-fashion-judges/about/",
        [
            ("Slay or Nay Hub", "/slay-or-nay-ai-fashion-judges/"),
            ("About", None),
        ],
    )
    img_path = "/assets/slay-or-nay/frames/judges-panel-score-30.webp"
    iw, ih = img_dims(img_path)
    main_html = f"""{crumb_html}
  <article class="sn-prose">
    <h1>About This Slay or Nay AI Fashion Judges Guide</h1>
    <p class="sn-meta">DressmakerGame.com &middot; Updated {html.escape(pages_cfg["updated_display"])}</p>
    <p>This guide hub is an independent, unofficial fan resource hosted on DressmakerGame.com for players of <strong>Slay or Nay AI Fashion Judges</strong> on Roblox. We are not affiliated with, endorsed by, or sponsored by <strong>Pop Studio Games</strong> or <strong>Roblox Corporation</strong>.</p>
    <h2>What This Hub Covers</h2>
    <ul>
      <li><strong>AI Judges &amp; 4-Minute Guide:</strong> Scoring breakdown for Vera Voss, Cleo Gloss, and Jett Bravo on the 30-point scale plus audience 5-star voting.</li>
      <li><strong>Theme Outfit Database:</strong> Searchable styling formulas separating official/in-game verified prompts from general runway archetypes.</li>
      <li><strong>Codes &amp; Free Coins:</strong> Transparent code availability tracking alongside official Coins, Ribbons, and unlock notes.</li>
    </ul>
    <h2>How Information Is Maintained</h2>
    <p>Game metadata, update timestamps, and feature availability are checked against the official Roblox experience listing (Root Place <code>91422368408587</code>, Universe <code>10772471673</code>) and verified in-game runway footage. Current pages reflect the experience status as of <strong>{html.escape(pages_cfg["updated_display"])}</strong>.</p>
    <figure class="sn-figure">
      <img src="{img_path}" alt="In-game Slay or Nay judge scoring desk used to verify the 30-point rubric" width="{iw}" height="{ih}" loading="lazy">
    </figure>
    <h2>Corrections &amp; Updates</h2>
    <p>If Pop Studio Games launches a promo code menu, adjusts AI judge scoring, or adds major new themes, please let us know via our <a href="/slay-or-nay-ai-fashion-judges/contact/">Contact &amp; Corrections page</a>.</p>
  </article>"""
    return render_shell(
        pages_cfg=pages_cfg,
        slug="about",
        title="About This Slay or Nay AI Fashion Judges Guide",
        description="Learn how the unofficial Slay or Nay AI Fashion Judges guide hub on DressmakerGame.com verifies game data, themes, and code status.",
        canonical="https://dressmakergame.com/slay-or-nay-ai-fashion-judges/about/",
        og_image="/assets/slay-or-nay/promo/hero-judges-runway.webp",
        data_format="other",
        body_class="slay-or-nay-guide",
        include_hub_css=False,
        include_ads=False,
        extra_ld=[crumb_ld],
        main_html=main_html,
    )


def build_contact(pages_cfg: dict) -> str:
    crumb_html, crumb_ld = render_breadcrumbs(
        "https://dressmakergame.com/slay-or-nay-ai-fashion-judges/contact/",
        [
            ("Slay or Nay Hub", "/slay-or-nay-ai-fashion-judges/"),
            ("Contact", None),
        ],
    )
    email = pages_cfg["contact_email"]
    img_path = "/assets/slay-or-nay/frames/runway-secret-agent.webp"
    iw, ih = img_dims(img_path)
    main_html = f"""{crumb_html}
  <article class="sn-prose">
    <h1>Contact &amp; Corrections for Slay or Nay Guide</h1>
    <p class="sn-meta">DressmakerGame.com &middot; Updated {html.escape(pages_cfg["updated_display"])}</p>
    <p>Spot a newly released promo code, a new rotating theme, or a UI change in <strong>Slay or Nay AI Fashion Judges</strong>? Email our editorial inbox at <a href="mailto:{html.escape(email)}">{html.escape(email)}</a>.</p>
    <h2>Helpful Reports to Send</h2>
    <ul>
      <li><strong>New promo codes:</strong> Include the exact code spelling, reward received, and where Pop Studio Games posted it.</li>
      <li><strong>Verified in-game themes:</strong> Share the exact theme title shown on the top runway pill so we can promote it to Verified In-Game in the Theme Database.</li>
      <li><strong>Scoring or UI changes:</strong> Let us know if judge panels, round timers, or Looks Book limits change after a Roblox update.</li>
    </ul>
    <h2>Official Game Support</h2>
    <p>For Roblox account issues, Robux purchases, or bug reports inside the game itself, contact <strong>Pop Studio Games</strong> directly through the official <a href="{html.escape(pages_cfg["roblox_url"])}" target="_blank" rel="noopener noreferrer">Slay or Nay Roblox page</a>.</p>
    <figure class="sn-figure">
      <img src="{img_path}" alt="In-game Secret Agent runway prompt pill example for submitting verified theme reports" width="{iw}" height="{ih}" loading="lazy">
    </figure>
  </article>"""
    return render_shell(
        pages_cfg=pages_cfg,
        slug="contact",
        title="Contact & Corrections | Slay or Nay AI Fashion Judges Guide",
        description="Report new Slay or Nay AI Fashion Judges codes, verified themes, or scoring updates to the DressmakerGame.com editorial team.",
        canonical="https://dressmakergame.com/slay-or-nay-ai-fashion-judges/contact/",
        og_image="/assets/slay-or-nay/promo/hero-judges-runway.webp",
        data_format="other",
        body_class="slay-or-nay-guide",
        include_hub_css=False,
        include_ads=False,
        extra_ld=[crumb_ld],
        main_html=main_html,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Slay or Nay AI Fashion Judges GAME_HUB pages.")
    parser.add_argument("--as-of", help="Reference ISO date/datetime for code expiry checks.")
    parser.add_argument("--as-of-updated", action="store_true", help="Anchor reference clock to data.updated for CI zero-drift.")
    args = parser.parse_args()

    pages_cfg = json.loads((DATA_DIR / "slay-or-nay-pages.json").read_text(encoding="utf-8"))
    codes_cfg = json.loads((DATA_DIR / "slay-or-nay-codes.json").read_text(encoding="utf-8"))
    themes_cfg = json.loads((DATA_DIR / "slay-or-nay-themes.json").read_text(encoding="utf-8"))
    theme_count = len(themes_cfg["themes"])

    if args.as_of:
        ref_dt = parse_iso(args.as_of)
    elif args.as_of_updated:
        ref_dt = parse_iso(codes_cfg["updated"])
    else:
        ref_dt = dt.datetime.now(dt.timezone.utc)

    outputs = {
        "slay-or-nay-ai-fashion-judges/index.html": build_hub(pages_cfg, codes_cfg, themes_cfg, ref_dt),
        "slay-or-nay-ai-fashion-judges/ai-judges-guide/index.html": build_ai_judges(pages_cfg, theme_count),
        "slay-or-nay-ai-fashion-judges/codes/index.html": build_codes(pages_cfg, codes_cfg, ref_dt, theme_count),
        "slay-or-nay-ai-fashion-judges/themes/index.html": build_themes(pages_cfg, themes_cfg),
        "slay-or-nay-ai-fashion-judges/about/index.html": build_about(pages_cfg),
        "slay-or-nay-ai-fashion-judges/contact/index.html": build_contact(pages_cfg),
    }

    for rel, content in outputs.items():
        out_path = ROOT / rel
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(content.encode("utf-8"))
        print(f"WROTE {rel} ({len(content)} chars)")


if __name__ == "__main__":
    main()
