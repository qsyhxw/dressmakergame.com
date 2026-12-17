#!/usr/bin/env python3
"""Deterministic generator for /vortella-dress-up/ on dressmakergame.com."""
import argparse
import datetime as dt
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "vortella-dress-up-codes.json"
OUT_PATH = ROOT / "vortella-dress-up" / "index.html"

FAQS = [
    (
        "Why is a Vortella's Dress Up code not working?",
        "Check spelling and remove extra spaces before or after the word. Use the Copy button above to paste the exact text, and make sure you have not already claimed that reward on your current session.",
    ),
    (
        "Do I need to download an app to play Vortella's Dress Up?",
        "No. Vortella's Dress Up runs directly in desktop and mobile web browsers on Poki with no download required. There is no separate official app download needed.",
    ),
    (
        "Are any Vortella's Dress Up codes expired right now?",
        "No codes have been announced as expired as of December 17, 2026. All 20 listed gift codes remain active across the developer's update videos and Poki player lists.",
    ),
    (
        "Can you play Vortella's Dress Up with friends?",
        "Yes. You join live multiplayer fashion shows against other players, and you can invite friends or open a private server for custom rounds.",
    ),
    (
        "What are the main songs in Vortella's Dress Up?",
        "The official soundtrack includes vocal tracks released on music platforms such as Vortella's Dream, We Never Stay the Same, Dressed to Chill, Salt and Stars, and Rise to the Runway.",
    ),
]


def parse_iso(value: str) -> dt.datetime:
    cleaned = value.replace("Z", "+00:00")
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


def build_html(data: dict, ref_dt: dt.datetime) -> str:
    active_codes = [c for c in data["codes"] if is_active_as_of(c, ref_dt)]
    expired_codes = list(data.get("expired_codes", [])) + [
        c for c in data["codes"] if not is_active_as_of(c, ref_dt)
    ]
    active_count = len(active_codes)
    updated_iso = data["updated"]
    updated_display = data["updated_display"]
    poki_url = data["official_url"]

    categories = []
    for item in active_codes:
        cat = item["category"]
        if cat not in categories:
            categories.append(cat)

    filter_btns = [
        '          <button type="button" data-category-filter="all" aria-pressed="true" class="min-h-[44px] px-3.5 py-2 rounded-full text-sm font-medium border border-black/15 bg-appleText text-white transition">All (' + str(active_count) + ")</button>"
    ]
    for cat in categories:
        cat_count = sum(1 for c in active_codes if c["category"] == cat)
        esc_cat = html.escape(cat)
        filter_btns.append(
            f'          <button type="button" data-category-filter="{esc_cat}" aria-pressed="false" class="min-h-[44px] px-3.5 py-2 rounded-full text-sm font-medium border border-black/15 bg-white text-appleText hover:border-black/30 transition">{esc_cat} ({cat_count})</button>'
        )

    rows_html = []
    for item in active_codes:
        code = html.escape(item["code"])
        reward = html.escape(item["reward"])
        cat = html.escape(item["category"])
        theme_fit = html.escape(item.get("theme_fit", ""))
        rows_html.append(
            f'            <tr data-code-row data-category="{cat}" data-theme-fit="{theme_fit}" class="border-t border-black/10 hover:bg-black/[0.02]">\n'
            f'              <td class="py-3 px-3 font-mono font-semibold text-appleText whitespace-nowrap"><code>{code}</code></td>\n'
            f'              <td class="py-3 px-3 text-black/85">{reward}</td>\n'
            f'              <td class="py-3 px-3 text-black/70 whitespace-nowrap hidden sm:table-cell">{cat}</td>\n'
            f'              <td class="py-3 px-3 text-right whitespace-nowrap"><button type="button" data-copy-code="{code}" data-label="Copy" class="min-h-[44px] min-w-[76px] px-3 py-1.5 rounded-lg border border-black/15 bg-white text-sm font-medium text-appleText hover:bg-black/5 transition">Copy</button></td>\n'
            f"            </tr>"
        )

    expired_section = (
        '        <p class="text-black/80">No expired codes have been recorded as of '
        + html.escape(updated_display)
        + ". All "
        + str(active_count)
        + " promotional codes released alongside seasonal and milestone updates remain listed as active. If a code stops working after a future patch, it will be moved here.</p>"
    )
    if expired_codes:
        exp_items = "".join(
            f'<li><code>{html.escape(e["code"])}</code> &mdash; {html.escape(e["reward"])}</li>'
            for e in expired_codes
        )
        expired_section = f'<ul class="list-disc pl-5 space-y-1 text-black/80">{exp_items}</ul>'

    faq_blocks = []
    faq_ld_entities = []
    for q, a in FAQS:
        esc_q = html.escape(q)
        esc_a = html.escape(a)
        faq_blocks.append(
            f'          <details class="bg-gray-50 border border-black/5 rounded-xl p-4" open>\n'
            f'            <summary class="font-semibold text-base text-appleText cursor-pointer">{esc_q}</summary>\n'
            f'            <p class="mt-2 text-black/80">{esc_a}</p>\n'
            f"          </details>"
        )
        faq_ld_entities.append(
            {
                "@type": "Question",
                "name": q,
                "acceptedAnswer": {"@type": "Answer", "text": a},
            }
        )

    faq_ld_json = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": faq_ld_entities,
        },
        ensure_ascii=False,
        indent=2,
    )

    breadcrumb_ld_json = json.dumps(
        {
            "@context": "https://schema.org",
            "@type": "BreadcrumbList",
            "itemListElement": [
                {
                    "@type": "ListItem",
                    "position": 1,
                    "name": "Home",
                    "item": "https://dressmakergame.com/",
                },
                {
                    "@type": "ListItem",
                    "position": 2,
                    "name": "Games Like Dressmaker",
                    "item": "https://dressmakergame.com/games-like-dressmaker",
                },
                {
                    "@type": "ListItem",
                    "position": 3,
                    "name": "Vortella's Dress Up Codes",
                    "item": "https://dressmakergame.com/vortella-dress-up/",
                },
            ],
        },
        ensure_ascii=False,
        indent=2,
    )

    title_text = "Vortella's Dress Up Codes (2026) & Poki Guide"
    desc_text = (
        f"All {active_count} active Vortella's Dress Up codes for free wings, props, and makeup, "
        "plus how to redeem on Poki and play free in browser."
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-8830315294299920"
       crossorigin="anonymous"></script>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />

  <title>{html.escape(title_text)}</title>
  <meta name="description" content="{html.escape(desc_text)}" />
  <meta name="robots" content="index,follow" />
  <link rel="canonical" href="https://dressmakergame.com/vortella-dress-up/" />
  <link rel="icon" href="/favicon.ico" />
  <link rel="apple-touch-icon" href="/apple-touch-icon.png" />

  <meta property="og:type" content="article" />
  <meta property="og:site_name" content="Dressmaker Game" />
  <meta property="og:title" content="{html.escape(title_text)}" />
  <meta property="og:description" content="{html.escape(desc_text)}" />
  <meta property="og:url" content="https://dressmakergame.com/vortella-dress-up/" />
  <meta property="og:image" content="https://dressmakergame.com/assets/vortella-dress-up/vortella-og.webp" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{html.escape(title_text)}" />
  <meta name="twitter:description" content="{html.escape(desc_text)}" />
  <meta name="twitter:image" content="https://dressmakergame.com/assets/vortella-dress-up/vortella-og.webp" />

  <!-- Tailwind CSS & Config -->
  <script src="https://cdn.tailwindcss.com"></script>
  <script>
    tailwind.config = {{
      theme: {{ extend: {{ colors: {{ appleBg: "#f5f5f7", appleText: "#1d1d1f", appleBlue: "#007aff", appleCard: "#ffffff", }}, boxShadow: {{ soft: "0 2px 10px rgba(0,0,0,0.06)" }} }} }}
    }}
  </script>

  <style>
    .apple-gradient {{ background: radial-gradient(1200px 600px at 20% -10%, rgba(0,122,255,0.08), transparent 60%), radial-gradient(1000px 500px at 100% 0%, rgba(88,86,214,0.08), transparent 60%); }}
    [id] {{ scroll-margin-top: 80px; }}
    html {{ scroll-behavior: smooth; }}
    .vdu-frame {{ max-width: 480px; width: 100%; height: auto; max-height: min(70vh, 360px); object-fit: contain; }}
  </style>

  <!-- Breadcrumb Schema -->
  <script type="application/ld+json">
{breadcrumb_ld_json}
  </script>

  <!-- FAQ Schema -->
  <script type="application/ld+json">
{faq_ld_json}
  </script>

  <!-- Google tag (GA4) -->
  <script async src="https://www.googletagmanager.com/gtag/js?id=G-RVY53PS7NP"></script>
  <script>
    window.dataLayer = window.dataLayer || [];
    function gtag(){{dataLayer.push(arguments);}}
    gtag('js', new Date());
    gtag('config', 'G-RVY53PS7NP');
  </script>

  <link rel="stylesheet" href="/assets/site-nav.css?v=20261015">
  <link rel="stylesheet" href="/assets/site-theme-v3.css">
  <script defer src="https://stats.megabonk.org/script.js" data-website-id="70babeba-7de2-44a5-a72a-a0d9ac469573"></script>
</head>

<body data-format="codes" class="bg-appleBg apple-gradient text-appleText antialiased">

  <header class="site-header"><div class="site-header-inner"><a class="site-brand" href="/" aria-label="Dressmaker Game home">Dressmaker</a><nav class="site-nav" aria-label="Primary"><div class="site-nav-wide"><a href="/">Home</a><a href="/how-to-play">Play</a><a href="/customer-guide">Orders</a><a href="/sewing-tips">Sewing</a><a href="/cutting-guide">Cutting</a><a href="/lace-trim-piping-guide/">Trim</a><a href="/controls/">Controls</a><a href="/dressmaker-mods-cheats-guide">Mods</a><a href="/patch-notes">Updates</a><a href="/download/">Download</a></div><details class="site-menu"><summary>Guides &amp; downloads</summary><div class="site-nav-small"><a href="/">Home</a><a href="/how-to-play">Play</a><a href="/customer-guide">Orders</a><a href="/sewing-tips">Sewing</a><a href="/cutting-guide">Cutting</a><a href="/lace-trim-piping-guide/">Trim</a><a href="/controls/">Controls</a><a href="/dressmaker-mods-cheats-guide">Mods</a><a href="/patch-notes">Updates</a><a href="/download/">Download</a><a href="/official-links">Official links</a></div></details></nav></div></header>

  <main id="main" class="mx-auto max-w-4xl px-4 py-8 sm:py-10">

    <nav aria-label="Breadcrumb" class="text-sm mb-4 text-black/60">
      <a href="/" class="hover:text-appleBlue">Home</a>
      <span class="mx-1.5" aria-hidden="true">/</span>
      <a href="/games-like-dressmaker" class="hover:text-appleBlue">Games Like Dressmaker</a>
      <span class="mx-1.5" aria-hidden="true">/</span>
      <span class="text-appleText font-medium">Vortella's Dress Up Codes</span>
    </nav>

    <header class="mb-6">
      <h1 class="text-3xl sm:text-4xl font-bold tracking-tight text-appleText">Vortella's Dress Up Codes &amp; Poki Guide</h1>
      <p class="mt-2 text-sm text-black/65">Dressmaker Game &middot; Updated {html.escape(updated_display)} &middot; Poki Browser Edition</p>
      <p class="mt-3 text-base text-black/85">All <strong>{active_count} active Vortella's Dress Up codes</strong> unlock free accessories, handheld props, handbags, and makeup items in Devortel's multiplayer fashion show game on Poki.</p>
    </header>

    <section aria-label="Active Vortella's Dress Up codes" class="bg-white border border-black/10 rounded-2xl p-4 sm:p-6 shadow-soft">
      <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-4">
        <p class="text-sm font-semibold text-appleText">{active_count} active codes &middot; updated {html.escape(updated_display)}</p>
        <a href="{html.escape(poki_url)}" target="_blank" rel="noopener noreferrer" class="inline-flex items-center justify-center min-h-[44px] px-4 py-2 rounded-xl bg-appleBlue text-white text-sm font-semibold hover:opacity-95 transition">Play on Poki</a>
      </div>

      <div class="space-y-3 mb-4">
        <div class="flex flex-wrap gap-2" role="group" aria-label="Filter codes by reward category">
{chr(10).join(filter_btns)}
        </div>
        <div class="flex flex-col sm:flex-row sm:items-center gap-3">
          <label for="codes-search" class="sr-only">Filter codes or rewards</label>
          <input id="codes-search" type="search" placeholder="Search code, item, or theme (e.g. wings, guitar, fairy)..." class="w-full sm:max-w-md min-h-[44px] px-3.5 py-2 rounded-xl border border-black/15 text-base text-appleText focus:outline-none focus:border-appleBlue" />
          <p id="codes-count" aria-live="polite" class="text-sm text-black/65">Showing {active_count} of {active_count} active codes</p>
        </div>
      </div>

      <div class="overflow-x-auto -mx-2 px-2">
        <table id="codes-table" class="w-full text-left border-collapse text-base">
          <thead>
            <tr class="border-b border-black/15 text-sm text-black/65">
              <th scope="col" class="py-2.5 px-3 font-semibold">Code</th>
              <th scope="col" class="py-2.5 px-3 font-semibold">Reward</th>
              <th scope="col" class="py-2.5 px-3 font-semibold hidden sm:table-cell">Category</th>
              <th scope="col" class="py-2.5 px-3 text-right font-semibold">Copy</th>
            </tr>
          </thead>
          <tbody>
{chr(10).join(rows_html)}
            <tr id="codes-empty-row" hidden>
              <td colspan="4" class="py-6 px-3 text-center text-black/65">
                No matching codes found.
                <button id="codes-reset" type="button" class="ml-2 underline text-appleBlue font-medium">Reset filters</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="mt-3 text-xs text-black/55">Data: developer update videos &amp; Poki code lists as of {html.escape(updated_iso)}. Codes are listed active with no announced expiration dates.</p>
    </section>

    <nav aria-label="On this page" class="mt-6 flex flex-wrap gap-2 text-sm">
      <a href="#how-to-redeem" class="min-h-[44px] inline-flex items-center px-3.5 py-2 rounded-full bg-white border border-black/10 text-appleText hover:border-appleBlue">How to Redeem</a>
      <a href="#expired-codes" class="min-h-[44px] inline-flex items-center px-3.5 py-2 rounded-full bg-white border border-black/10 text-appleText hover:border-appleBlue">Expired Codes</a>
      <a href="#where-to-find-codes" class="min-h-[44px] inline-flex items-center px-3.5 py-2 rounded-full bg-white border border-black/10 text-appleText hover:border-appleBlue">Where New Codes Appear</a>
      <a href="#play-on-poki" class="min-h-[44px] inline-flex items-center px-3.5 py-2 rounded-full bg-white border border-black/10 text-appleText hover:border-appleBlue">Play on Poki &amp; Controls</a>
      <a href="#faq" class="min-h-[44px] inline-flex items-center px-3.5 py-2 rounded-full bg-white border border-black/10 text-appleText hover:border-appleBlue">FAQ</a>
    </nav>

    <article class="mt-8 space-y-10 text-base leading-relaxed">

      <section id="how-to-redeem" class="bg-white border border-black/10 rounded-2xl p-5 sm:p-6 shadow-soft">
        <h2 class="text-2xl font-bold text-appleText mb-4">How to Redeem Codes in Vortella's Dress Up</h2>
        <p class="text-black/80 mb-4">You can claim free items either from the screen menu or inside the dressing lobby:</p>
        <ol class="list-decimal pl-5 space-y-2.5 text-black/85">
          <li>Open <strong>Vortella's Dress Up</strong> in your desktop or mobile browser on Poki.</li>
          <li>Select the <strong>three-line menu icon</strong> on the right-hand sidebar (fourth round button down, below the zoom icons).</li>
          <li>Choose the green <strong>Gift Codes</strong> (or <strong>Codes</strong>) button.</li>
          <li>Paste a code from the table above into the text field and press <strong>Redeem</strong>.</li>
        </ol>
        <p class="mt-4 text-black/80"><strong>Lobby alternative:</strong> If you prefer walking around the room, head to the handbag section and interact with the <strong>Gift Box</strong> to open the same code prompt.</p>
        <figure class="mt-5">
          <img src="/assets/vortella-dress-up/vortella-code-menu-metal.webp" width="480" height="270" alt="In-game view of Vortella's Dress Up showing the METAL electric guitar reward and the right-side menu icon used to open Gift Codes" class="vdu-frame rounded-xl border border-black/10" />
          <figcaption class="mt-2 text-sm text-black/60">Right-side HUD showing the three-line menu button used to open Gift Codes, alongside the METAL electric guitar reward.</figcaption>
        </figure>
      </section>

      <section id="expired-codes" class="bg-white border border-black/10 rounded-2xl p-5 sm:p-6 shadow-soft">
        <h2 class="text-2xl font-bold text-appleText mb-3">Expired Codes</h2>
{expired_section}
      </section>

      <section id="where-to-find-codes" class="bg-white border border-black/10 rounded-2xl p-5 sm:p-6 shadow-soft">
        <h2 class="text-2xl font-bold text-appleText mb-3">Where New Codes Are Posted</h2>
        <p class="text-black/80">Devortel releases new codes alongside seasonal updates and themed drops (such as holiday items, summer props, and the Mermaid update). According to the game's official Poki listing, new codes appear in the update videos embedded directly on the <a href="{html.escape(poki_url)}" target="_blank" rel="noopener noreferrer" class="text-appleBlue underline font-medium">Poki Vortella's Dress Up page</a>. Holiday words like "Halloween" or "Christmas" are usually not literal codes; instead, themed items arrive under short keywords like <code>SNOW</code> or <code>LUCKY</code>.</p>
      </section>

      <section id="play-on-poki" class="bg-white border border-black/10 rounded-2xl p-5 sm:p-6 shadow-soft">
        <h2 class="text-2xl font-bold text-appleText mb-4">Play on Poki, Controls &amp; Fashion Show Tips</h2>
        <div class="grid sm:grid-cols-2 gap-4 mb-5">
          <div class="bg-gray-50 rounded-xl p-4 border border-black/5">
            <h3 class="font-semibold text-appleText mb-2">Platform &amp; Controls</h3>
            <ul class="list-disc pl-5 space-y-1.5 text-sm text-black/80">
              <li><strong>Platform:</strong> Free HTML5 browser game exclusively on Poki (Windows, macOS, Chrome OS, Android, and iOS browsers).</li>
              <li><strong>Movement:</strong> Click and drag with the mouse, or press <strong>W, A, S, D</strong>.</li>
              <li><strong>Styling:</strong> Click garments, hair, makeup, and accessories to equip and layer them.</li>
              <li><strong>Multiplayer:</strong> Public runway rounds plus private servers for friends.</li>
            </ul>
          </div>
          <div class="bg-gray-50 rounded-xl p-4 border border-black/5">
            <h3 class="font-semibold text-appleText mb-2">Quick Runway Tips</h3>
            <ul class="list-disc pl-5 space-y-1.5 text-sm text-black/80">
              <li>Lock your base dress or top-and-bottom silhouette before spending time on small props.</li>
              <li>Keep outfits to 2&ndash;3 coordinated colors matched to the round prompt.</li>
              <li>Pair code props like <code>VORTELLA</code> (wings) or <code>METAL</code> (guitar) only when they fit the theme.</li>
            </ul>
          </div>
        </div>
        <figure>
          <img src="/assets/vortella-dress-up/vortella-bunny-plushy-reward.webp" width="480" height="270" loading="lazy" alt="Vortella's Dress Up avatar holding the BUNNY plushy code reward with the right-hand camera and menu sidebar visible" class="vdu-frame rounded-xl border border-black/10" />
          <figcaption class="mt-2 text-sm text-black/60">Equipped BUNNY plushy reward in-game with the zoom, menu, and backpack controls along the right edge.</figcaption>
        </figure>
      </section>

      <section id="faq" class="bg-white border border-black/10 rounded-2xl p-5 sm:p-6 shadow-soft">
        <h2 class="text-2xl font-bold text-appleText mb-4">Frequently Asked Questions</h2>
        <div class="space-y-3">
{chr(10).join(faq_blocks)}
        </div>
      </section>

    </article>

    <section aria-label="Related guides on DressmakerGame.com" class="mt-10 pt-8 border-t border-black/10">
      <h2 class="text-xl font-bold text-appleText mb-4">More Fashion &amp; Dress-Making Guides</h2>
      <div class="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <a href="/games-like-dressmaker" class="block bg-white border border-black/5 rounded-2xl p-4 shadow-soft hover:shadow-md transition">
          <div class="font-medium text-appleBlue">Games Like Dressmaker &rarr;</div>
          <p class="text-sm text-black/60 mt-1">Compare sewing, boutique, and fashion design games.</p>
        </a>
        <a href="/play-online" class="block bg-white border border-black/5 rounded-2xl p-4 shadow-soft hover:shadow-md transition">
          <div class="font-medium text-appleBlue">Play Dressmaker Online &rarr;</div>
          <p class="text-sm text-black/60 mt-1">Check browser vs desktop availability for Dressmaker.</p>
        </a>
        <a href="/how-to-play" class="block bg-white border border-black/5 rounded-2xl p-4 shadow-soft hover:shadow-md transition">
          <div class="font-medium text-appleBlue">Dressmaker How to Play &rarr;</div>
          <p class="text-sm text-black/60 mt-1">Beginner workflow from pattern cutting to finished dress.</p>
        </a>
        <a href="/off-the-rack-guide/" class="block bg-white border border-black/5 rounded-2xl p-4 shadow-soft hover:shadow-md transition">
          <div class="font-medium text-appleBlue">Off-the-Rack Design &rarr;</div>
          <p class="text-sm text-black/60 mt-1">Free-design styling and boutique sales in Dressmaker.</p>
        </a>
      </div>
    </section>

  </main>

  <footer class="site-footer border-t">
  <div class="sf-wrap">
    <div class="sf-grid">
      <div class="sf-brand">
        <p class="sf-name">Dressmaker</p>
        <p class="sf-desc">An unofficial fan guide to Dressmaker: how to play, sewing, cutting, controls and the Steam release.</p>
        <p class="sf-note">Not affiliated with Free Lives, itch.io, Devortel, or Poki.</p>
      </div>
      <nav class="sf-col" aria-label="Guides">
        <p class="sf-h">Guides</p>
        <ul>
          <li><a href="/how-to-play">How to Play</a></li>
          <li><a href="/customer-guide">Customer Preferences</a></li>
          <li><a href="/sewing-tips">Sewing</a></li>
          <li><a href="/cutting-guide">Cutting</a></li>
          <li><a href="/lace-trim-piping-guide/">Lace &amp; Trim</a></li>
          <li><a href="/controls/">Controls</a></li>
          <li><a href="/dressmaker-mods-cheats-guide">Mods &amp; Cheats</a></li>
          <li><a href="/patch-notes">Patch Notes</a></li>
          <li><a href="/download/">Download</a></li>
        </ul>
      </nav>
      <nav class="sf-col" aria-label="More">
        <p class="sf-h">More</p>
        <ul>
          <li><a href="/steam-release-date">Steam Release Date</a></li>
          <li><a href="/system-requirements/">System Requirements</a></li>
          <li><a href="/achievements/">Achievements</a></li>
          <li><a href="/troubleshooting">Troubleshooting</a></li>
          <li><a href="/demo">Demo</a></li>
          <li><a href="/games-like-dressmaker">Games Like Dressmaker</a></li>
          <li><a href="/vortella-dress-up/">Vortella's Dress Up Codes</a></li>
          <li><a href="/official-links">Official Links</a></li>
        </ul>
      </nav>
      <nav class="sf-col" aria-label="Region guides">
        <p class="sf-h">Region Guides</p>
        <ul>
          <li><a href="/ru/download/">Русский</a></li>
          <li><a href="/tr/download/">Türkçe</a></li>
          <li><a href="/es/download/">Español</a></li>
          <li><a href="/pt-br/download/">Português</a></li>
        </ul>
      </nav>
    </div>
    <div class="sf-bottom">
      <p>&copy; 2026 DressmakerGame.com</p>
      <p><a href="/privacy">Privacy</a> <span aria-hidden="true">&middot;</span> <a href="/terms">Terms</a></p>
    </div>
  </div>
</footer>

  <script defer src="/assets/vortella-codes.js?v=20261217"></script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Build /vortella-dress-up/ page.")
    parser.add_argument("--as-of", help="ISO timestamp for active-code filtering.")
    parser.add_argument(
        "--as-of-updated",
        action="store_true",
        help="Anchor filtering clock to data.updated for deterministic CI runs.",
    )
    args = parser.parse_args()

    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    if args.as_of:
        ref_dt = parse_iso(args.as_of)
    elif args.as_of_updated:
        ref_dt = parse_iso(data["updated"] + "T00:00:00+00:00")
    else:
        ref_dt = dt.datetime.now(dt.timezone.utc)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(build_html(data, ref_dt), encoding="utf-8", newline="\n")
    print(f"Built {OUT_PATH} ({len(data['codes'])} total codes)")


if __name__ == "__main__":
    main()
