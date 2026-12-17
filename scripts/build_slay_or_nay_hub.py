#!/usr/bin/env python3
"""Deterministic generator for the Slay or Nay AI Fashion Judges GAME_HUB on dressmakergame.com."""
import argparse
import datetime as dt
import hashlib
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
ASSET_DIR = ROOT / "assets" / "slay-or-nay"

GA4_INLINE = """    window.dataLayer = window.dataLayer || [];
    function gtag(){dataLayer.push(arguments);}
    gtag('js', new Date());
    gtag('config', 'G-RVY53PS7NP');"""


def file_ver(rel_path: str) -> str:
    p = ROOT / rel_path.lstrip("/")
    if not p.exists():
        return "20261217"
    return hashlib.sha256(p.read_bytes()).hexdigest()[:8]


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
    body = json.dumps(obj, ensure_ascii=False, indent=2)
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
        '      <p>&copy; 2026 DressmakerGame.com &middot; Slay or Nay Guide Hub</p>\n'
        '      <div class="sn-footer-info">\n'
        f"{info_links}\n"
        '      </div>\n'
        '    </div>\n'
        '  </div>\n'
        '</footer>'
    )


def render_related(current_slug: str) -> str:
    all_items = [
        ("hub", "Slay or Nay Hub Overview", "Return to the main guide hub, judge snapshot, and quick FAQ.", "/slay-or-nay-ai-fashion-judges/"),
        ("ai-judges-guide", "AI Judges & 4-Minute Guide", "Master Vera Voss, Cleo Gloss, and Jett Bravo on the 30-point scale.", "/slay-or-nay-ai-fashion-judges/ai-judges-guide/"),
        ("codes", "Codes & Free Coins Guide", "Check live code status and earn Coins, Ribbons, and Fans faster.", "/slay-or-nay-ai-fashion-judges/codes/"),
        ("themes", "Theme Outfit Formula Database", "Filter 24 theme prompts with catalog search terms and statement pieces.", "/slay-or-nay-ai-fashion-judges/themes/"),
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
    cards_html = []
    for c in pages_cfg["hub_cards"]:
        cards_html.append(
            f'    <a class="sn-task-card" href="{html.escape(c["href"])}">\n'
            f'      <img src="{html.escape(c["icon"])}" alt="" width="48" height="48">\n'
            '      <div>\n'
            f'        <div class="sn-task-title">{html.escape(c["title"])}</div>\n'
            f'        <span class="sn-task-badge">{html.escape(c["badge"])}</span>\n'
            f'        <p class="sn-task-desc">{html.escape(c["desc"])}</p>\n'
            '      </div>\n'
            '    </a>'
        )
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
    main_html = f"""  <section class="sn-hero" aria-label="Game overview">
    <div class="sn-hero-copy">
      <h1>Slay or Nay AI Fashion Judges Guide &amp; Wiki</h1>
      <p class="sn-meta"><span class="sn-pill">Unofficial Fan Guide</span> <span>{html.escape(pages_cfg["status_line"])}</span></p>
      <p class="sn-hero-sub">Score higher with AI judges Vera Voss, Cleo Gloss, and Jett Bravo on the 30-point runway scale, check current code status, and filter {theme_count} outfit formulas in under 4 minutes.</p>
      <div class="sn-hero-actions">
        <a class="sn-btn sn-btn-primary" href="/slay-or-nay-ai-fashion-judges/ai-judges-guide/">AI Judges Scoring Guide</a>
        <a class="sn-btn sn-btn-secondary" href="{html.escape(pages_cfg["roblox_url"])}" target="_blank" rel="noopener noreferrer">Play on Roblox</a>
      </div>
    </div>
    <figure class="sn-hero-media">
      <img src="/assets/slay-or-nay/promo/hero-judges-runway.webp" alt="Slay or Nay AI Fashion Judges runway model posing in front of Vera Voss, Cleo Gloss, and Jett Bravo" width="768" height="432">
    </figure>
  </section>

  <nav class="sn-task-grid" aria-label="Quick guide entries">
{chr(10).join(cards_html)}
  </nav>

  <section class="sn-preview-box" aria-labelledby="preview-heading">
    <div class="sn-preview-top">
      <h2 id="preview-heading" style="margin:0;border:none;padding:0;">Live Game Snapshot &amp; AI Judge Scoring Preview</h2>
      <span class="sn-pill">{len(active_codes)} Active Codes &middot; {verified_theme_count} Verified Themes</span>
    </div>
    <div class="sn-grid-3">
      <article class="sn-card">
        <div class="sn-card-head">
          <img src="/assets/slay-or-nay/icons/judge-vera.webp" alt="" width="48" height="48">
          <div>
            <span class="sn-badge sn-badge-vera">0.0 &ndash; 10.0 pts</span>
            <h3>Vera Voss</h3>
          </div>
        </div>
        <p><strong>Theme accuracy.</strong> Bow badge judge. Prioritizes garments, hair, and props that clearly match the round prompt.</p>
      </article>
      <article class="sn-card">
        <div class="sn-card-head">
          <img src="/assets/slay-or-nay/icons/judge-cleo.webp" alt="" width="48" height="48">
          <div>
            <span class="sn-badge sn-badge-cleo">0.0 &ndash; 10.0 pts</span>
            <h3>Cleo Gloss</h3>
          </div>
        </div>
        <p><strong>Color coordination.</strong> Flower badge judge. Rewards cohesive 2&ndash;3 color palettes across hair, outfit, and footwear.</p>
      </article>
      <article class="sn-card">
        <div class="sn-card-head">
          <img src="/assets/slay-or-nay/icons/judge-jett.webp" alt="" width="48" height="48">
          <div>
            <span class="sn-badge sn-badge-jett">0.0 &ndash; 10.0 pts</span>
            <h3>Jett Bravo</h3>
          </div>
        </div>
        <p><strong>Bold statement piece.</strong> Star badge judge. Looks for one unmistakable focal item such as wings, a hat, cape, or prop.</p>
      </article>
    </div>
    <p style="margin:0;font-size:0.92rem;color:var(--sn-muted);">Combined AI panel maximum is <strong>30.0 points</strong>, alongside a separate <strong>1&ndash;5 star Players vote</strong> for the audience favorite award. Read the full breakdown in the <a href="/slay-or-nay-ai-fashion-judges/ai-judges-guide/">AI Judges Scoring Guide</a> or check the <a href="/slay-or-nay-ai-fashion-judges/codes/">Codes &amp; Free Coins page</a>.</p>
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
        <p>Learn the 30-point judge panel, 4-minute closet split, and common Nay mistakes in <a href="/slay-or-nay-ai-fashion-judges/ai-judges-guide/">AI Judges &amp; 4-Minute Guide</a>.</p>
      </article>
      <article class="sn-card">
        <h3>Theme Styling Reference</h3>
        <p>Search {theme_count} runway formulas ({verified_theme_count} official/in-game verified plus {theme_count - verified_theme_count} common runway archetypes) in the <a href="/slay-or-nay-ai-fashion-judges/themes/">Theme Outfit Database</a>.</p>
      </article>
      <article class="sn-card">
        <h3>Codes, Coins &amp; Unlocks</h3>
        <p>Verify code status ({len(active_codes)} active as of {html.escape(pages_cfg["updated_display"])}) and unlock walks, poses, faces, and Looks Book slots on <a href="/slay-or-nay-ai-fashion-judges/codes/">Codes &amp; Free Coins</a>.</p>
      </article>
    </div>
  </section>

  <section class="sn-prose" aria-labelledby="about-game-heading">
    <h2 id="about-game-heading">About Slay or Nay AI Fashion Judges</h2>
    <p>Created by <strong>Pop Studio Games</strong> on Roblox (launched October 22, 2026), Slay or Nay puts up to 6 models in a 4-minute styling round across 100+ rotating themes. Instead of relying solely on human votes, your runway look is rated by three specialized AI judges&mdash;Vera Voss, Cleo Gloss, and Jett Bravo&mdash;while spectators cast 1-to-5 star votes for the audience favorite.</p>
    <p>Winning podium spots and crowd votes earns Coins, Ribbons, and Fans to unlock custom walks, poses, faces, and body presets, save outfits in your Looks Book, or buy the Roblox catalog items you wore after the show.</p>
  </section>

{faq_html}"""

    return render_shell(
        pages_cfg=pages_cfg,
        slug="hub",
        title="Slay or Nay AI Fashion Judges Guide & Wiki (Roblox)",
        description="Unofficial Slay or Nay AI Fashion Judges guide: 30-point judge rubric (Vera Voss, Cleo Gloss, Jett Bravo), 24 theme formulas, and Dec 2026 codes.",
        canonical="https://dressmakergame.com/slay-or-nay-ai-fashion-judges/",
        og_image="/assets/slay-or-nay/promo/hero-judges-runway.webp",
        data_format="hub",
        body_class="slay-or-nay-hub",
        include_hub_css=True,
        include_ads=True,
        extra_ld=[faq_ld],
        main_html=main_html,
    )


def build_ai_judges(pages_cfg: dict) -> str:
    crumb_html, crumb_ld = render_breadcrumbs(
        "https://dressmakergame.com/slay-or-nay-ai-fashion-judges/ai-judges-guide/",
        [
            ("Slay or Nay Hub", "/slay-or-nay-ai-fashion-judges/"),
            ("AI Judges Guide", None),
        ],
    )
    faqs = [
        {
            "q": "What is the maximum AI judge score in Slay or Nay?",
            "a": "Each of the three AI judges (Vera Voss, Cleo Gloss, and Jett Bravo) scores your outfit from 0.0 to 10.0 with one decimal place, making 30.0 the maximum combined AI score."
        },
        {
            "q": "Why did Jett Bravo give my outfit a low score even when I matched the theme?",
            "a": "Jett Bravo specifically rewards one bold statement piece. If your outfit looks neat and on-theme but lacks a clear focal accessory (such as wings, a dramatic hat, cape, or handheld prop), Vera and Cleo may score 7–8+ while Jett drops to 4–5."
        },
        {
            "q": "Do player star votes affect the AI judge podium?",
            "a": "Player ratings use a separate 1-to-5 star bar (shown as Players Star on the scoreboard) to decide the audience favorite award. Strong crowd votes add extra Ribbons and Fans alongside the AI podium."
        },
        {
            "q": "How do I save a high-scoring outfit for later rounds?",
            "a": "Open your Looks Book after styling a strong look and save the complete combination. When a similar theme returns, load the base outfit and adjust colors or accessories within seconds."
        },
    ]
    faq_html, faq_ld = render_faq_section(faqs)
    main_html = f"""{crumb_html}
  <h1>Slay or Nay AI Fashion Judges: Scoring Rubric &amp; 4-Minute Guide</h1>
  <p class="sn-meta">DressmakerGame.com &middot; Updated {html.escape(pages_cfg["updated_display"])} &middot; Roblox</p>

  <div class="sn-answer-box">
    <p><strong>First 4 minutes to score 22&ndash;26+/30 every round:</strong></p>
    <ol>
      <li><strong>0:00&ndash;0:30:</strong> Read the theme pill at the top and type 1&ndash;2 literal keywords into the Roblox catalog search bar for <strong>Vera Voss</strong>.</li>
      <li><strong>0:30&ndash;1:30:</strong> Lock in your base silhouette (dress or top + bottoms) and hair before touching small accessories.</li>
      <li><strong>1:30&ndash;2:30:</strong> Pick a tight 2&ndash;3 color palette across shoes, hair, and clothes so <strong>Cleo Gloss</strong> scores 7.5+.</li>
      <li><strong>2:30&ndash;3:15:</strong> Add exactly one unmistakable focal piece (hat, wings, cape, briefcase, or oversized bow) for <strong>Jett Bravo</strong>.</li>
      <li><strong>3:15&ndash;3:45:</strong> Equip a matching runway walk and pose, then check your silhouette from front and back.</li>
      <li><strong>3:45&ndash;4:00:</strong> Save winning outfits to your <strong>Looks Book</strong> and use <strong>Vote Next</strong> during the show to steer the next prompt.</li>
    </ol>
  </div>

  <figure class="sn-figure">
    <img src="/assets/slay-or-nay/frames/judges-panel-score-30.webp" alt="In-game Slay or Nay AI judge desk displaying Vera Voss 6.9, Cleo Gloss 7.4, Jett Bravo 8.5, 22.8 out of 30 lead card, and Players 3.0 star rating" width="960" height="540">
    <figcaption>In-game scoring desk: Vera Voss (6.9), Cleo Gloss (7.4), and Jett Bravo (8.5) combine for 22.8 / 30, while the audience star vote tracks separately at Players 3.0.</figcaption>
  </figure>

  <nav class="sn-toc" aria-label="On this page">
    <a href="#judge-rubric">30-Point Judge Rubric</a>
    <a href="#four-minute-plan">4-Minute Closet Split</a>
    <a href="#audience-votes">Audience 5-Star Vote</a>
    <a href="#nay-mistakes">Common Nay Mistakes</a>
    <a href="#faq">FAQ</a>
  </nav>

  <section id="judge-rubric">
    <h2>30-Point AI Judge Rubric: Vera Voss, Cleo Gloss &amp; Jett Bravo</h2>
    <p class="sn-prose">Each runway show pits up to 6 models against the same three AI judges. Every judge outputs a decimal score from <strong>0.0 to 10.0</strong>, summing to a <strong>30.0-point total</strong> on the live leader card. Imbalanced outfits get punished hard because one 4.5 score drags down two 7.5+ scores.</p>
    <div class="sn-table-wrap">
      <table class="sn-table">
        <thead>
          <tr>
            <th>AI Judge</th>
            <th>Badge &amp; Scale</th>
            <th>What They Score</th>
            <th>Fastest Way to Hit 8.0+</th>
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
            <td>Search the exact theme keyword in the catalog (e.g., <em>pirate</em>, <em>mermaid</em>, <em>suit</em>, <em>leotard</em>) instead of wearing a generic pretty dress.</td>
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
            <td>Limit yourself to 2 main colors plus 1 neutral (white, black, silver, or gold). Match shoes and hair accessories back to your primary color.</td>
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
      <img src="/assets/slay-or-nay/frames/judges-badges-pie-ui.webp" alt="Updated Slay or Nay judge desk showing Vera Voss bow badge 8.9, Cleo Gloss flower badge 8.1, Jett Bravo star badge 7.5, and Pie a Judge button" width="480" height="270" loading="lazy">
      <figcaption>Updated judge desk UI displaying each judge's signature badge (bow, flower, star), 24.5 / 30 running total, and the Pie a Judge / Vote Next buttons.</figcaption>
    </figure>
  </section>

  <section id="four-minute-plan">
    <h2>4-Minute Closet Time Split</h2>
    <p class="sn-prose">The catalog contains thousands of real Roblox items, so browsing by scrolling almost always leaves you with mismatched shoes or no statement piece. Follow this fixed timer split:</p>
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
            <td>Pick matching shoes, socks/legwear, and face makeup that echo your main outfit palette.</td>
          </tr>
          <tr>
            <td><strong>2:00 &rarr; 1:00</strong></td>
            <td>Jett Bravo</td>
            <td>Equip one bold statement accessory (headpiece, wings, coat, or handheld prop) that stays inside your palette.</td>
          </tr>
          <tr>
            <td><strong>1:00 &rarr; 0:00</strong></td>
            <td>Audience &amp; Polish</td>
            <td>Select a runway walk and pose, remove clipping layers, and save the outfit to your Looks Book if it feels cohesive.</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p class="sn-prose">Need fast catalog keywords for specific prompts? Keep the <a href="/slay-or-nay-ai-fashion-judges/themes/">Theme Outfit Formula Database</a> open in a second tab during intermission.</p>
  </section>

  <section id="audience-votes">
    <h2>Audience 5-Star Voting &amp; Runway Presence</h2>
    <p class="sn-prose">While the AI panel determines the main 30-point score, spectators rate every model on a <strong>1-to-5 star bar</strong> during the walk. Winning the audience favorite crown grants extra Ribbons and Fans, which push your nameplate rank from <strong>New Face</strong> up to <strong>Rising Star</strong> and higher tiers.</p>
    <figure class="sn-figure">
      <img src="/assets/slay-or-nay/frames/runway-audience-stars.webp" alt="In-game Gymnastics theme runway walk with the 1-to-5 star audience rating bar in the lower right corner" width="480" height="270" loading="lazy">
      <figcaption>During each model's walk, spectators cast 1-to-5 star ratings while the Vote Next button lets players choose the upcoming theme.</figcaption>
    </figure>
    <ul class="sn-prose">
      <li><strong>Clean silhouette beats clutter:</strong> Other players judge your look in 3 seconds on mobile and desktop screens. A crisp silhouette reads better than five overlapping capes.</li>
      <li><strong>Match your walk and pose:</strong> Unlocking new walks and poses with Coins and Ribbons makes your runway turn memorable. See the <a href="/slay-or-nay-ai-fashion-judges/codes/">Codes &amp; Free Coins Guide</a> for unlock priorities.</li>
    </ul>
  </section>

  <section id="nay-mistakes" class="sn-prose">
    <h2>Common Mistakes That Trigger a Low Score</h2>
    <ul>
      <li><strong>Ignoring Jett's statement piece:</strong> Wearing a neat basic outfit without one focal accessory regularly scores 7+ from Vera and Cleo but drops to 4.5 from Jett.</li>
      <li><strong>Clashing neon accents on muted themes:</strong> Bright pink or neon green hair on a <em>Fall</em> or <em>Desert</em> prompt pulls Cleo Gloss's color coordination score down.</li>
      <li><strong>Running out of time on footwear:</strong> Default shoes break palette cohesion. Grab shoes immediately after your main outfit instead of leaving them for the final 15 seconds.</li>
      <li><strong>Missing the closet window:</strong> Up to 6 models fit per show. Walk into a closet early during intermission so you do not sit out a full round.</li>
    </ul>
    <p>Ready to test your 4-minute split? Launch the official <a href="{html.escape(pages_cfg["roblox_url"])}" target="_blank" rel="noopener noreferrer">Slay or Nay Roblox experience</a> and keep your Looks Book updated after every 22+/30 run.</p>
  </section>

{faq_html}
{render_related("ai-judges-guide")}"""

    return render_shell(
        pages_cfg=pages_cfg,
        slug="ai-judges-guide",
        title="Slay or Nay AI Judges Guide: 30-Point Rubric & Tips",
        description="How to score higher with Vera Voss, Cleo Gloss, and Jett Bravo in Slay or Nay on Roblox: 30-point rubric, 4-minute closet split, and crowd tips.",
        canonical="https://dressmakergame.com/slay-or-nay-ai-fashion-judges/ai-judges-guide/",
        og_image="/assets/slay-or-nay/frames/judges-panel-score-30.webp",
        data_format="beginner",
        body_class="slay-or-nay-guide",
        include_hub_css=False,
        include_ads=True,
        extra_ld=[crumb_ld, faq_ld],
        main_html=main_html,
    )


def build_codes(pages_cfg: dict, codes_cfg: dict, ref_dt: dt.datetime) -> str:
    crumb_html, crumb_ld = render_breadcrumbs(
        "https://dressmakergame.com/slay-or-nay-ai-fashion-judges/codes/",
        [
            ("Slay or Nay Hub", "/slay-or-nay-ai-fashion-judges/"),
            ("Codes & Free Coins", None),
        ],
    )
    active = [c for c in codes_cfg["active_codes"] if is_active_as_of(c, ref_dt)]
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
    else:
        codes_tbody = (
            "        <tr>\n"
            "          <td><strong>No active codes</strong></td>\n"
            "          <td>Pop Studio Games has not added a promo code system yet</td>\n"
            f"          <td>Checked {html.escape(codes_cfg['updated_display'])}</td>\n"
            "          <td>N/A</td>\n"
            "        </tr>"
        )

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
    <p><strong>{len(active)} active codes &middot; updated {html.escape(codes_cfg["updated_display"])}.</strong> Pop Studio Games has not implemented a text code redemption box in Slay or Nay AI Fashion Judges yet. All Coins, Ribbons, walks, poses, and face/body unlocks are earned directly on the runway.</p>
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
    <a href="#free-currency-methods">How to Earn Coins &amp; Ribbons</a>
    <a href="#unlock-priority">Best Unlocks First</a>
    <a href="#fake-codes-scripts">Avoid Fake Codes &amp; Scripts</a>
    <a href="#faq">FAQ</a>
  </nav>

  <section id="where-codes-appear" class="sn-prose">
    <h2>How to Check for Official Codes</h2>
    <p>When Pop Studio Games rolls out milestone rewards or a code box in a future patch, new codes will be announced on the official <a href="{html.escape(codes_cfg["official_url"])}" target="_blank" rel="noopener noreferrer">Slay or Nay Roblox experience page</a> and the Pop Studio Games group description.</p>
    <ol>
      <li>Open the official Roblox page and check the top of the description for update notes or milestone tags.</li>
      <li>Join the <strong>Pop Studio Games</strong> Roblox group so you see update announcements as soon as they post.</li>
      <li>Bookmark this page&mdash;we track the official API update timestamp (latest update: <strong>{html.escape(codes_cfg["updated_display"])}</strong>) and will populate the copyable table above the moment a code menu goes live.</li>
    </ol>
    <figure class="sn-figure">
      <img src="/assets/slay-or-nay/frames/runway-secret-agent.webp" alt="In-game Secret Agent runway showing model nameplate with New Face rank and 0 Fans alongside the Vote Next button" width="480" height="270" loading="lazy">
      <figcaption>Every model starts at New Face (0 Fans) and builds Coins, Ribbons, and Fans directly through 4-minute runway shows.</figcaption>
    </figure>
  </section>

  <section id="free-currency-methods">
    <h2>Fastest Legitimate Ways to Earn Coins, Ribbons &amp; Fans</h2>
    <p class="sn-prose">Because there are no promo codes right now, your progression speed depends on placing on the AI podium and earning audience stars consistently.</p>
    <div class="sn-table-wrap">
      <table class="sn-table">
        <thead>
          <tr>
            <th>Method</th>
            <th>Rewards</th>
            <th>How to Maximize</th>
          </tr>
        </thead>
        <tbody>
{method_rows}
        </tbody>
      </table>
    </div>
    <figure class="sn-figure">
      <img src="/assets/slay-or-nay/frames/runway-fall-rising-star.webp" alt="In-game Fall runway showing a Rising Star ranked player with 1,680 Fans on the bottom-left nameplate" width="480" height="270" loading="lazy">
      <figcaption>Consistent podium placements and audience votes raise your Fan count and upgrade your nameplate rank (such as Rising Star at 1,680 Fans).</figcaption>
    </figure>
  </section>

  <section id="unlock-priority">
    <h2>What to Unlock First With Coins &amp; Ribbons</h2>
    <div class="sn-table-wrap">
      <table class="sn-table">
        <thead>
          <tr>
            <th>Unlock Category</th>
            <th>Cost Type</th>
            <th>Priority</th>
            <th>Why It Matters</th>
          </tr>
        </thead>
        <tbody>
{unlock_rows}
        </tbody>
      </table>
    </div>
    <p class="sn-prose">Pair your new walks and poses with the 3-judge checklist from our <a href="/slay-or-nay-ai-fashion-judges/ai-judges-guide/">AI Judges Scoring Guide</a> and the <a href="/slay-or-nay-ai-fashion-judges/themes/">Theme Outfit Database</a> to hit the podium faster.</p>
  </section>

  <section id="fake-codes-scripts" class="sn-prose">
    <h2>Avoid Fake Code Lists &amp; Exploit Scripts</h2>
    <ul>
      <li><strong>Mixed-up game names:</strong> Codes for <em>Dress to Impress</em>, <em>Slay the Runway</em>, or anime <em>Slayer</em> games are completely unrelated and will not redeem in Slay or Nay.</li>
      <li><strong>No Roblox scripts:</strong> Any site offering a "Slay or Nay auto-win script" or "infinite coins Pastebin" violates Roblox Terms of Service and puts your account at immediate ban or theft risk.</li>
      <li><strong>Post-show catalog purchases are optional:</strong> Buying the Roblox catalog pieces you wore after a show spends real Robux to add them to your global Roblox avatar&mdash;it is not required to unlock in-game rounds or podium rewards.</li>
    </ul>
  </section>

{faq_html}
{render_related("codes")}"""

    return render_shell(
        pages_cfg=pages_cfg,
        slug="codes",
        title="Slay or Nay Codes (Dec 2026) & Free Coins Guide",
        description="Are there working Slay or Nay AI Fashion Judges codes? Checked December 17, 2026: 0 active codes. See how to earn free Coins, Ribbons, and Fans safely.",
        canonical="https://dressmakergame.com/slay-or-nay-ai-fashion-judges/codes/",
        og_image="/assets/slay-or-nay/frames/runway-secret-agent.webp",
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
    categories = sorted({t["category"] for t in themes})
    cat_options = "\n".join(
        f'          <option value="{html.escape(c)}">{html.escape(c)}</option>' for c in categories
    )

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
            "a": "Pop Studio Games lists over 100 rotating themes in the official experience description. This database tracks 10 official/in-game verified prompts plus 14 common runway archetypes so you can match Vera, Cleo, and Jett quickly."
        },
        {
            "q": "What is the difference between Verified and Runway Archetype entries in this table?",
            "a": "Verified Official and Verified In-Game rows were directly observed in the Roblox game description or live runway gameplay tags. Runway Archetype rows cover recurring fashion briefs built around the same 3-judge scoring formula."
        },
        {
            "q": "How should I use the Vera catalog keywords during the 4-minute timer?",
            "a": "Type one short noun from the Vera column (such as corset, trench, beret, or leotard) into the in-game catalog search bar to pull matching pieces immediately without scrolling through unrelated tabs."
        },
    ]
    faq_html, faq_ld = render_faq_section(faqs)
    filter_v = file_ver("assets/slay-or-nay/themes-filter.js")

    main_html = f"""{crumb_html}
  <h1>Slay or Nay Theme Outfit Database ({total} Styling Formulas)</h1>
  <p class="sn-meta">DressmakerGame.com &middot; Updated {html.escape(themes_cfg["updated_display"])} &middot; {verified_count} Verified + {total - verified_count} Runway Archetypes</p>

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
        <option value="archetype">Runway Archetypes ({total - verified_count})</option>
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
      <img src="/assets/slay-or-nay/frames/runway-neon-theme.webp" alt="In-game Neon theme runway outfit combining black and glowing pink cyber pieces with a bold bow prop" width="480" height="270" loading="lazy">
      <figcaption>In-game Neon theme example: black base + glowing pink palette (Cleo) with neon cyber graphics (Vera) and a glowing bow statement piece (Jett).</figcaption>
    </figure>
    <p>For the exact 30-point scoring breakdown and 4-minute timer split, read our <a href="/slay-or-nay-ai-fashion-judges/ai-judges-guide/">AI Judges Scoring Guide</a>.</p>
  </section>

{faq_html}
{render_related("themes")}"""

    return render_shell(
        pages_cfg=pages_cfg,
        slug="themes",
        title="Slay or Nay Themes List & Outfit Formulas (24 Prompts)",
        description="Searchable Slay or Nay AI Fashion Judges theme database with Vera Voss catalog keywords, Cleo Gloss color palettes, and Jett Bravo statement pieces.",
        canonical="https://dressmakergame.com/slay-or-nay-ai-fashion-judges/themes/",
        og_image="/assets/slay-or-nay/frames/runway-neon-theme.webp",
        data_format="database",
        body_class="slay-or-nay-guide",
        include_hub_css=False,
        include_ads=True,
        extra_ld=[crumb_ld, faq_ld],
        main_html=main_html,
        extra_scripts=[f'<script defer src="/assets/slay-or-nay/themes-filter.js?v={filter_v}"></script>'],
    )


def build_about(pages_cfg: dict) -> str:
    main_html = f"""  <article class="sn-prose">
    <h1>About This Slay or Nay AI Fashion Judges Guide</h1>
    <p class="sn-meta">DressmakerGame.com &middot; Updated {html.escape(pages_cfg["updated_display"])}</p>
    <p>This guide hub is an independent, unofficial fan resource hosted on DressmakerGame.com for players of <strong>Slay or Nay AI Fashion Judges</strong> on Roblox. We are not affiliated with, endorsed by, or sponsored by <strong>Pop Studio Games</strong> or <strong>Roblox Corporation</strong>.</p>
    <h2>What This Hub Covers</h2>
    <ul>
      <li><strong>AI Judges &amp; 4-Minute Guide:</strong> Scoring breakdown for Vera Voss, Cleo Gloss, and Jett Bravo on the 30-point scale plus audience 5-star voting.</li>
      <li><strong>Theme Outfit Database:</strong> Searchable styling formulas separating official/in-game verified prompts from general runway archetypes.</li>
      <li><strong>Codes &amp; Free Coins:</strong> Transparent code availability tracking alongside safe in-game progression methods for Coins, Ribbons, and Fans.</li>
    </ul>
    <h2>How Information Is Maintained</h2>
    <p>Game metadata, update timestamps, and feature availability are checked against the official Roblox experience listing (Root Place <code>91422368408587</code>, Universe <code>10772471673</code>) and verified in-game runway footage. Current pages reflect the experience status as of <strong>{html.escape(pages_cfg["updated_display"])}</strong>.</p>
    <figure class="sn-figure">
      <img src="/assets/slay-or-nay/frames/judges-panel-score-30.webp" alt="In-game Slay or Nay judge scoring desk used to verify the 30-point rubric" width="960" height="540" loading="lazy">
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
        extra_ld=[],
        main_html=main_html,
    )


def build_contact(pages_cfg: dict) -> str:
    email = pages_cfg["contact_email"]
    main_html = f"""  <article class="sn-prose">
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
      <img src="/assets/slay-or-nay/frames/runway-secret-agent.webp" alt="In-game Secret Agent runway prompt pill example for submitting verified theme reports" width="480" height="270" loading="lazy">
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
        extra_ld=[],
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

    if args.as_of:
        ref_dt = parse_iso(args.as_of)
    elif args.as_of_updated:
        ref_dt = parse_iso(codes_cfg["updated"])
    else:
        ref_dt = dt.datetime.now(dt.timezone.utc)

    outputs = {
        "slay-or-nay-ai-fashion-judges/index.html": build_hub(pages_cfg, codes_cfg, themes_cfg, ref_dt),
        "slay-or-nay-ai-fashion-judges/ai-judges-guide/index.html": build_ai_judges(pages_cfg),
        "slay-or-nay-ai-fashion-judges/codes/index.html": build_codes(pages_cfg, codes_cfg, ref_dt),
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
