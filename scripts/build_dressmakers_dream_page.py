#!/usr/bin/env python3
"""Deterministic generator for /dressmakers-dream-codes/ on dressmakergame.com.

Stdlib-only. Supports --as-of, --as-of-updated, and --self-test.
"""
from __future__ import annotations

import argparse
import copy
import datetime as dt
import hashlib
import html
import json
import re
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "dressmakers-dream-codes.json"
OUT_PATH = ROOT / "dressmakers-dream-codes" / "index.html"
COPY_JS_PATH = ROOT / "assets" / "dressmakers-dream" / "codes-copy.js"
SITE_NAV_CSS_PATH = ROOT / "assets" / "site-nav.css"

IMG_HUD = ROOT / "assets" / "dressmakers-dream" / "dressmakers-dream-codes-hud.webp"
IMG_SHOP = ROOT / "assets" / "dressmakers-dream" / "dressmakers-dream-fabric-shop.webp"
IMG_BOOK = ROOT / "assets" / "dressmakers-dream" / "dressmakers-dream-commission-book.webp"
IMG_OG = ROOT / "assets" / "dressmakers-dream" / "dressmakers-dream-og.webp"


def lf_hash8(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"Missing static asset: {path}")
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()[:8]


def webp_dimensions(path: Path) -> tuple[int, int]:
    if not path.is_file():
        raise FileNotFoundError(f"Missing image asset: {path}")
    data = path.read_bytes()
    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ValueError(f"Not a valid WebP file: {path}")
    chunk = data[12:16]
    if chunk == b"VP8X":
        w = 1 + int.from_bytes(data[24:27], "little")
        h = 1 + int.from_bytes(data[27:30], "little")
        return w, h
    if chunk == b"VP8 ":
        w = struct.unpack("<H", data[26:28])[0] & 0x3FFF
        h = struct.unpack("<H", data[28:30])[0] & 0x3FFF
        return w, h
    if chunk == b"VP8L":
        bits = struct.unpack("<I", data[21:25])[0]
        w = (bits & 0x3FFF) + 1
        h = ((bits >> 14) & 0x3FFF) + 1
        return w, h
    raise ValueError(f"Unsupported WebP chunk {chunk!r} in {path}")


def parse_utc_instant(value: str) -> dt.datetime:
    s = value.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return dt.datetime.fromisoformat(s).replace(tzinfo=dt.timezone.utc)
    cleaned = s.replace("Z", "+00:00").replace("z", "+00:00")
    parsed = dt.datetime.fromisoformat(cleaned)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def has_time_component(value: str) -> bool:
    s = value.strip()
    return ("T" in s) or ("t" in s) or (" " in s)


def format_display_date(d: dt.date) -> str:
    return f"{d.strftime('%B')} {d.day}, {d.year}"


def filter_codes(data: dict, ref_dt: dt.datetime) -> tuple[list[dict], list[dict]]:
    ref_utc = ref_dt.astimezone(dt.timezone.utc)
    ref_day = ref_utc.date()
    active: list[dict] = []
    expired: list[dict] = list(data.get("expired_codes", []))

    for entry in data.get("codes", []):
        added_raw = entry.get("added")
        if added_raw:
            if has_time_component(added_raw):
                if parse_utc_instant(added_raw) > ref_utc:
                    continue
            else:
                if dt.date.fromisoformat(added_raw.strip()) > ref_day:
                    continue

        if entry.get("status") != "active":
            expired.append(entry)
            continue

        exp = entry.get("expires_at")
        if exp:
            if parse_utc_instant(exp) <= ref_utc:
                expired.append(entry)
                continue

        active.append(entry)

    return active, expired


def safe_json_ld(obj: dict) -> str:
    return json.dumps(obj, indent=2, ensure_ascii=False).replace("<", "\\u003c")


def build_html(data: dict, ref_dt: dt.datetime) -> str:
    ref_utc = ref_dt.astimezone(dt.timezone.utc)
    ref_day = ref_utc.date()
    updated_iso = data["updated"]
    updated_day = dt.date.fromisoformat(updated_iso)
    review_by_iso = data["review_by"]
    review_by_day = dt.date.fromisoformat(review_by_iso)

    is_replay = ref_day != updated_day
    status_day = ref_day if is_replay else updated_day
    status_display = format_display_date(status_day)
    updated_display = format_display_date(updated_day)
    needs_recheck = ref_day > review_by_day

    active_codes, expired_codes = filter_codes(data, ref_utc)
    active_count = len(active_codes)
    expired_count = len(expired_codes)
    total_crowns = sum(int(c.get("crowns") or 0) for c in active_codes)
    total_crowns_fmt = f"{total_crowns:,}"

    nav_v = lf_hash8(SITE_NAV_CSS_PATH)
    copy_js_v = lf_hash8(COPY_JS_PATH)

    hud_w, hud_h = webp_dimensions(IMG_HUD)
    shop_w, shop_h = webp_dimensions(IMG_SHOP)
    book_w, book_h = webp_dimensions(IMG_BOOK)
    webp_dimensions(IMG_OG)

    roblox_url = data["official_url"]
    group_url = data["group_url"]

    if active_count > 0:
        title_str = "Dressmaker's Dream Codes (Dec 2026) — Roblox"
        desc_str = (
            f"All {active_count} active Dressmaker's Dream codes on Roblox for {total_crowns_fmt} free Crowns, "
            "plus group redeem prerequisites, top-bar menu steps, and Steam game differences."
        )
        lead_summary = (
            f"Redeem all <strong>{active_count} active Dressmaker&#x27;s Dream codes</strong> on Roblox for "
            f"<strong>{total_crowns_fmt} free Crowns</strong> to unlock fabrics and accessories faster in "
            "S&#216;RA &#x2a2f; DD&#x27;s sewing boutique simulator."
        )
        status_pill = (
            f"{active_count} active code{'s' if active_count != 1 else ''} &middot; "
            f"{total_crowns_fmt} free Crowns &middot; updated {html.escape(status_display)}"
        )
    else:
        title_str = "Dressmaker's Dream Codes (Dec 2026) — Roblox"
        desc_str = (
            f"Dressmaker's Dream Roblox code status as of {status_display}: 0 active codes currently listed, "
            "plus redeem prerequisites, top-bar voucher steps, and Steam game differences."
        )
        lead_summary = (
            f"As of <strong>{html.escape(status_display)}</strong>, <strong>0 active Dressmaker&#x27;s Dream codes</strong> "
            "are currently listed on Roblox. Check the expired log and official group link below for the next Crowns drop."
        )
        status_pill = f"0 active codes &middot; updated {html.escape(status_display)}"

    if is_replay:
        byline_extra = f" &middot; Checked {html.escape(updated_display)}"
    else:
        byline_extra = ""

    review_banner = ""
    if needs_recheck:
        review_banner = (
            f'\n      <p class="mt-3 rounded-xl bg-amber-50 border border-amber-200 px-3.5 py-2.5 text-sm text-amber-950">'
            f"Scheduled code verification date ({html.escape(review_by_iso)}) has passed; confirm in-game before relying on older drops."
            "</p>"
        )

    if active_count > 0:
        row_items = []
        for entry in active_codes:
            code = html.escape(entry["code"])
            reward = html.escape(entry["reward"])
            added_str = html.escape(entry.get("added", updated_iso)[:10])
            row_items.append(
                '            <tr data-code-row class="border-t border-black/10 hover:bg-black/[0.02]">\n'
                f'              <td class="py-3 px-3 font-mono font-semibold text-appleText whitespace-nowrap"><code>{code}</code></td>\n'
                f'              <td class="py-3 px-3 text-black/85">{reward}</td>\n'
                f'              <td class="py-3 px-3 text-black/70 whitespace-nowrap hidden sm:table-cell">{added_str}</td>\n'
                f'              <td class="py-3 px-3 text-right whitespace-nowrap"><button type="button" data-copy-code="{code}" class="min-h-[44px] min-w-[76px] px-3 py-1.5 rounded-lg border border-black/15 bg-white text-sm font-medium text-appleText hover:bg-black/5 transition">Copy</button></td>\n'
                "            </tr>"
            )
        table_body = "\n".join(row_items)
    else:
        table_body = (
            '            <tr data-empty-codes="true" class="border-t border-black/10">\n'
            '              <td colspan="4" class="py-5 px-3 text-center text-black/70">No active Dressmaker&#x27;s Dream codes are currently available for this date.</td>\n'
            "            </tr>"
        )

    if expired_count > 0:
        exp_items = "".join(
            f'<li><code>{html.escape(e["code"])}</code> &mdash; {html.escape(e["reward"])}</li>'
            for e in expired_codes
        )
        expired_html = f'<ul class="list-disc pl-5 space-y-1.5 text-black/80">{exp_items}</ul>'
        faq_expired_answer = (
            f"Yes. {expired_count} expired code{'s are' if expired_count != 1 else ' is'} recorded as of {status_display}. "
            "Expired codes no longer grant Crowns and are kept in the expired list above so you do not waste time retrying them."
        )
    else:
        expired_html = (
            f'<p class="text-black/80">No expired codes have been recorded as of {html.escape(status_display)}. '
            f"All {active_count} active code{'s' if active_count != 1 else ''} listed above remain valid with no announced expiration date. "
            "When a code stops granting Crowns after a future patch, it will be moved here.</p>"
        )
        faq_expired_answer = (
            f"No expired codes have been recorded as of {status_display}. "
            f"All {active_count} listed code{'s' if active_count != 1 else ''} remain active with no published expiration date."
        )

    if active_count > 0:
        faq_crowns_answer = (
            f"Redeeming the {active_count} active code{'s' if active_count != 1 else ''} gives {total_crowns_fmt} free Crowns. "
            "Spend Crowns in the in-game Fabrics and Accessories shop to unlock silk, velvet, lace, sequins, sheer bolts, and trims needed for higher-paying client commissions."
        )
    else:
        faq_crowns_answer = (
            "Crowns are the main currency earned from client commissions and promotional codes. "
            "Spend them in the in-game Fabrics and Accessories shop to unlock new bolts of silk, velvet, lace, sequins, and trims."
        )

    faqs = [
        (
            "Why is my Dressmaker's Dream code not working?",
            "Check three requirements first: like the game on Roblox, turn on game notifications, and join the SØRA ⨯ DD Roblox community group. Also finish or skip the opening tutorial, match the exact uppercase spelling with no leading or trailing spaces, and confirm you have not already claimed that code on your account.",
        ),
        (
            "Are any Dressmaker's Dream codes expired?",
            faq_expired_answer,
        ),
        (
            "Do these codes work in the Steam game Dressmaker?",
            "No. Dressmaker's Dream is a separate free-to-play Roblox experience inspired by Dressmaker. The paid Steam game Dressmaker by Cozy Lives and Free Lives has no built-in promo code box; PC players looking for unlimited gold or custom packs use community mods instead.",
        ),
        (
            "What do Crowns from Dressmaker's Dream codes unlock?",
            faq_crowns_answer,
        ),
        (
            "Is there an official Dressmaker's Dream script or code generator?",
            "No. SØRA ⨯ DD only distributes free Crowns through official in-game codes posted on the Roblox experience page and group channels. Third-party script executors and code generators risk Roblox account suspension or credential theft.",
        ),
    ]

    faq_blocks = []
    faq_ld_entities = []
    for idx, (q, a) in enumerate(faqs):
        esc_q = html.escape(q)
        esc_a = html.escape(a)
        open_attr = " open" if idx == 0 else ""
        faq_blocks.append(
            f'          <details class="bg-gray-50 border border-black/5 rounded-xl p-4"{open_attr}>\n'
            f'            <summary class="font-semibold text-base text-appleText cursor-pointer">{esc_q}</summary>\n'
            f'            <p class="mt-2 text-black/80">{esc_a}</p>\n'
            "          </details>"
        )
        faq_ld_entities.append(
            {
                "@type": "Question",
                "name": q,
                "acceptedAnswer": {"@type": "Answer", "text": a},
            }
        )

    breadcrumb_ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": "https://dressmakergame.com/"},
            {
                "@type": "ListItem",
                "position": 2,
                "name": "Games Like Dressmaker",
                "item": "https://dressmakergame.com/games-like-dressmaker",
            },
            {
                "@type": "ListItem",
                "position": 3,
                "name": "Dressmaker's Dream Codes",
                "item": "https://dressmakergame.com/dressmakers-dream-codes/",
            },
        ],
    }

    faq_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": faq_ld_entities,
    }

    esc_title = html.escape(title_str)
    esc_desc = html.escape(desc_str)
    esc_roblox = html.escape(roblox_url, quote=True)
    esc_group = html.escape(group_url, quote=True)

    doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-8830315294299920"
       crossorigin="anonymous"></script>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />

  <title>{esc_title}</title>
  <meta name="description" content="{esc_desc}" />
  <meta name="robots" content="index,follow" />
  <link rel="canonical" href="https://dressmakergame.com/dressmakers-dream-codes/" />
  <link rel="icon" href="/favicon.ico" />
  <link rel="apple-touch-icon" href="/apple-touch-icon.png" />

  <meta property="og:type" content="article" />
  <meta property="og:site_name" content="Dressmaker Game" />
  <meta property="og:title" content="{esc_title}" />
  <meta property="og:description" content="{esc_desc}" />
  <meta property="og:url" content="https://dressmakergame.com/dressmakers-dream-codes/" />
  <meta property="og:image" content="https://dressmakergame.com/assets/dressmakers-dream/dressmakers-dream-og.webp" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="{esc_title}" />
  <meta name="twitter:description" content="{esc_desc}" />
  <meta name="twitter:image" content="https://dressmakergame.com/assets/dressmakers-dream/dressmakers-dream-og.webp" />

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
    .dd-frame {{ display: block; max-width: 100%; width: 100%; height: auto; max-height: min(70vh, 520px); object-fit: contain; margin: 0 auto; }}
    .dd-cta {{ background-color: #005fcc; color: #ffffff; text-decoration: none; }}
    .dd-cta:hover {{ background-color: #004ba3; }}
    .dd-pill {{ color: #1d1d1f; text-decoration: none; }}
    .dd-pill:hover {{ border-color: #005fcc; color: #005fcc; }}
    .dd-card {{ text-decoration: none; }}
  </style>

  <!-- Breadcrumb Schema -->
  <script type="application/ld+json">
{safe_json_ld(breadcrumb_ld)}
  </script>

  <!-- FAQ Schema -->
  <script type="application/ld+json">
{safe_json_ld(faq_ld)}
  </script>

  <!-- Google tag (GA4) -->
  <script async src="https://www.googletagmanager.com/gtag/js?id=G-RVY53PS7NP"></script>
  <script>
    window.dataLayer = window.dataLayer || [];
    function gtag(){{dataLayer.push(arguments);}}
    gtag('js', new Date());
    gtag('config', 'G-RVY53PS7NP');
  </script>

  <link rel="stylesheet" href="/assets/site-nav.css?v={nav_v}">
  <link rel="stylesheet" href="/assets/site-theme-v3.css">
  <script defer src="https://stats.megabonk.org/script.js" data-website-id="70babeba-7de2-44a5-a72a-a0d9ac469573"></script>
</head>

<body data-format="codes" class="bg-appleBg apple-gradient text-appleText antialiased">

  <header class="site-header"><div class="site-header-inner"><a class="site-brand" href="/" aria-label="Dressmaker Game home">Dressmaker</a><nav class="site-nav" aria-label="Primary"><div class="site-nav-wide"><a href="/">Home</a><a href="/how-to-play">Play</a><a href="/customer-guide">Orders</a><a href="/sewing-tips">Sewing</a><a href="/cutting-guide">Cutting</a><a href="/lace-trim-piping-guide/">Trim</a><a href="/controls/">Controls</a><a href="/dressmaker-mods-cheats-guide">Mods</a><a href="/patch-notes">Updates</a><a href="/download/">Download</a></div><details class="site-menu"><summary>Guides &amp; downloads</summary><div class="site-nav-small"><a href="/">Home</a><a href="/how-to-play">Play</a><a href="/customer-guide">Orders</a><a href="/sewing-tips">Sewing</a><a href="/cutting-guide">Cutting</a><a href="/lace-trim-piping-guide/">Trim</a><a href="/controls/">Controls</a><a href="/dressmaker-mods-cheats-guide">Mods</a><a href="/patch-notes">Updates</a><a href="/download/">Download</a><a href="/official-links">Official links</a></div></details></nav></div></header>

  <main id="main" class="mx-auto max-w-4xl px-4 py-8 sm:py-10">

    <nav aria-label="Breadcrumb" class="text-sm mb-4 text-slate-700">
      <a href="/" class="dd-pill hover:underline">Home</a>
      <span class="mx-1.5" aria-hidden="true">/</span>
      <a href="/games-like-dressmaker" class="dd-pill hover:underline">Games Like Dressmaker</a>
      <span class="mx-1.5" aria-hidden="true">/</span>
      <span class="text-appleText font-medium">Dressmaker&#x27;s Dream Codes</span>
    </nav>

    <header class="mb-6">
      <h1 class="text-3xl sm:text-4xl font-bold tracking-tight text-appleText">Dressmaker&#x27;s Dream Codes (Roblox)</h1>
      <p class="mt-2 text-sm text-slate-700">DressmakerGame.com &middot; Updated {html.escape(status_display)}{byline_extra} &middot; Roblox Edition</p>
      <p class="mt-3 text-base text-black/85">{lead_summary}</p>
    </header>

    <section aria-label="Active Dressmaker's Dream codes" class="bg-white border border-black/10 rounded-2xl p-4 sm:p-6 shadow-soft">
      <div class="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-4">
        <p class="text-sm font-semibold text-appleText">{status_pill}</p>
        <a href="{esc_roblox}" target="_blank" rel="noopener noreferrer" class="dd-cta inline-flex items-center justify-center min-h-[44px] px-4 py-2 rounded-xl text-sm font-semibold transition">Play on Roblox</a>
      </div>

      <div class="overflow-x-auto -mx-2 px-2">
        <table id="codes-table" class="w-full text-left border-collapse text-base">
          <thead>
            <tr class="border-b border-black/15 text-sm text-slate-700">
              <th scope="col" class="py-2.5 px-3 font-semibold">Code</th>
              <th scope="col" class="py-2.5 px-3 font-semibold">Reward</th>
              <th scope="col" class="py-2.5 px-3 font-semibold hidden sm:table-cell">Added</th>
              <th scope="col" class="py-2.5 px-3 text-right font-semibold">Copy</th>
            </tr>
          </thead>
          <tbody>
{table_body}
          </tbody>
        </table>
      </div>
      <p class="mt-3 text-xs text-slate-600">Codes are case-sensitive. Looking for the paid Steam game <em>Dressmaker</em> instead? It has no promo code box &mdash; see <a href="/dressmaker-mods-cheats-guide#codes-vs-cheats" class="text-blue-700 underline">Dressmaker Steam Mods &amp; Cheats</a>.</p>{review_banner}
    </section>

    <nav aria-label="On this page" class="mt-6 flex flex-wrap gap-2 text-sm">
      <a href="#how-to-redeem" class="dd-pill min-h-[44px] inline-flex items-center px-3.5 py-2 rounded-full bg-white border border-black/10">How to Redeem</a>
      <a href="#expired-codes" class="dd-pill min-h-[44px] inline-flex items-center px-3.5 py-2 rounded-full bg-white border border-black/10">Expired Codes</a>
      <a href="#where-to-find-codes" class="dd-pill min-h-[44px] inline-flex items-center px-3.5 py-2 rounded-full bg-white border border-black/10">Where New Codes Drop</a>
      <a href="#spend-crowns" class="dd-pill min-h-[44px] inline-flex items-center px-3.5 py-2 rounded-full bg-white border border-black/10">Best Way to Spend Crowns</a>
      <a href="#roblox-vs-steam" class="dd-pill min-h-[44px] inline-flex items-center px-3.5 py-2 rounded-full bg-white border border-black/10">Roblox vs Steam Dressmaker</a>
      <a href="#faq" class="dd-pill min-h-[44px] inline-flex items-center px-3.5 py-2 rounded-full bg-white border border-black/10">FAQ</a>
    </nav>

    <article class="mt-8 space-y-10 text-base leading-relaxed">

      <section id="how-to-redeem" class="bg-white border border-black/10 rounded-2xl p-5 sm:p-6 shadow-soft">
        <h2 class="text-2xl font-bold text-appleText mb-3">How to Redeem Codes in Dressmaker&#x27;s Dream</h2>
        <div class="rounded-xl bg-blue-50 border border-blue-200 p-4 mb-4 text-sm text-slate-900">
          <p class="font-semibold mb-1">Required before redeeming</p>
          <p>Before the code box accepts rewards, <strong>like Dressmaker&#x27;s Dream</strong> on Roblox, <strong>enable game notifications</strong>, and <strong>join the S&#216;RA &#x2a2f; DD community group</strong>. If you just launched for the first time, finish or skip the opening tutorial first.</p>
        </div>
        <ol class="list-decimal pl-5 space-y-2.5 text-black/85">
          <li>Launch <strong>Dressmaker&#x27;s Dream</strong> on Roblox and load into your sewing workshop.</li>
          <li>Click the <strong>golden voucher/ticket icon</strong> on the top bar (immediately right of the <strong>Updates</strong> button, next to your Star and Crowns counters). If your screen layout groups it inside the shop, open the <strong>Premium Shop</strong> and select the <strong>Codes</strong> tab at the bottom of the left menu.</li>
          <li>Use the <strong>Copy</strong> button above and paste the exact uppercase text into the <strong>Enter a code</strong> box.</li>
          <li>Press <strong>Redeem</strong> to add the free Crowns directly to your balance.</li>
        </ol>
        <figure class="mt-5">
          <img src="/assets/dressmakers-dream/dressmakers-dream-codes-hud.webp" width="{hud_w}" height="{hud_h}" loading="eager" decoding="async" alt="Dressmaker's Dream workshop HUD showing the top-bar golden voucher codes icon beside Updates, the Crowns balance counter, and the right-hand sewing checklist" class="dd-frame rounded-xl border border-black/10" />
          <figcaption class="mt-2 text-sm text-slate-600">In-game workshop HUD: click the golden voucher icon beside Updates on the top bar to open the Codes input box.</figcaption>
        </figure>
      </section>

      <section id="expired-codes" class="bg-white border border-black/10 rounded-2xl p-5 sm:p-6 shadow-soft">
        <h2 class="text-2xl font-bold text-appleText mb-3">Expired Codes</h2>
        {expired_html}
      </section>

      <section id="where-to-find-codes" class="bg-white border border-black/10 rounded-2xl p-5 sm:p-6 shadow-soft">
        <h2 class="text-2xl font-bold text-appleText mb-3">Where New Dressmaker&#x27;s Dream Codes Are Posted</h2>
        <p class="text-black/80">Developer <strong>S&#216;RA &#x2a2f; DD</strong> publishes launch and milestone codes directly inside the Roblox experience description and through the official <a href="{esc_group}" target="_blank" rel="noopener noreferrer" class="text-blue-700 underline font-medium">S&#216;RA &#x2a2f; DD Roblox group</a>. New drops typically accompany major updates, visit milestones (the experience passed 6 million visits in December 2026), or seasonal shop expansions.</p>
      </section>

      <section id="spend-crowns" class="bg-white border border-black/10 rounded-2xl p-5 sm:p-6 shadow-soft">
        <h2 class="text-2xl font-bold text-appleText mb-3">Best Way to Spend Your Free Crowns</h2>
        <p class="text-black/80 mb-4">Your workshop stocks over 400 fabrics across Cotton, Silk, Velvet, Wool, Linen, Sequin, Lace, and Sheer categories, plus accessories. Spending early Crowns strategically speeds up client relationship levels and commission payouts:</p>
        <ul class="list-disc pl-5 space-y-2 text-black/85">
          <li><strong>Unlock versatile high-tag bolts first:</strong> Prioritize one Bold/Glam fabric (such as Silk, Velvet, or Sequin) and one Elegant/Romantic trim or Lace bolt so you can satisfy higher-tier commissions without failing style sliders.</li>
          <li><strong>Watch storage space before bulk buying:</strong> Check existing bolts in your rack before ordering duplicates; clearing low-value scraps frees room for specialty colors required by named clients.</li>
          <li><strong>Pair Crowns with accurate cutting and sewing:</strong> High seam accuracy raises your dress Quality score and multiplies client Crowns payouts on every order.</li>
        </ul>
        <figure class="mt-5">
          <img src="/assets/dressmakers-dream/dressmakers-dream-fabric-shop.webp" width="{shop_w}" height="{shop_h}" loading="lazy" decoding="async" alt="Dressmaker's Dream Fabrics and Accessories shop showing Cotton, Silk, Velvet, Wool, Linen, Sequin, Lace, and Sheer categories with Crowns checkout" class="dd-frame rounded-xl border border-black/10" />
          <figcaption class="mt-2 text-sm text-slate-600">Fabrics &amp; Accessories shop where Crowns unlock locked color bolts and specialty materials.</figcaption>
        </figure>
      </section>

      <section id="roblox-vs-steam" class="bg-white border border-black/10 rounded-2xl p-5 sm:p-6 shadow-soft">
        <h2 class="text-2xl font-bold text-appleText mb-3">Dressmaker&#x27;s Dream (Roblox) vs Dressmaker (Steam)</h2>
        <p class="text-black/80 mb-4">Because <em>Dressmaker&#x27;s Dream</em> is officially described as inspired by <em>Dressmaker</em>, players searching for &ldquo;dressmaker codes&rdquo; often mix up the two games. Use the table below to make sure you are in the right version:</p>
        <div class="overflow-x-auto rounded-xl border border-black/10 mb-5">
          <table class="w-full min-w-[540px] text-left text-sm border-collapse">
            <thead>
              <tr class="bg-black/5 border-b border-black/10 text-appleText">
                <th scope="col" class="p-3 font-semibold">Feature</th>
                <th scope="col" class="p-3 font-semibold">Dressmaker&#x27;s Dream (Roblox)</th>
                <th scope="col" class="p-3 font-semibold">Dressmaker (Steam PC / Mac)</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-black/10 text-black/85">
              <tr>
                <td class="p-3 font-semibold">Developer</td>
                <td class="p-3">S&#216;RA &#x2a2f; DD (Roblox Group)</td>
                <td class="p-3">Cozy Lives / Free Lives</td>
              </tr>
              <tr>
                <td class="p-3 font-semibold">Price &amp; Platform</td>
                <td class="p-3">Free on Roblox (PC, Mobile, Console)</td>
                <td class="p-3">Paid on Steam (Windows / macOS); free itch.io Prototype 0.5.5</td>
              </tr>
              <tr>
                <td class="p-3 font-semibold">Promo Codes</td>
                <td class="p-3">Yes &mdash; redeemable for free Crowns via top-bar voucher icon</td>
                <td class="p-3">No built-in code box; see <a href="/dressmaker-mods-cheats-guide#codes-vs-cheats" class="text-blue-700 underline">Mods &amp; Cheats</a></td>
              </tr>
              <tr>
                <td class="p-3 font-semibold">Core Loop</td>
                <td class="p-3">Measure clients, pick from 400+ fabrics, cut, drape, sew, earn Crowns &amp; Stars</td>
                <td class="p-3">Single-player 35h story, 155+ patterns, 600+ fabrics &amp; trims, NG+</td>
              </tr>
            </tbody>
          </table>
        </div>
        <figure>
          <img src="/assets/dressmakers-dream/dressmakers-dream-commission-book.webp" width="{book_w}" height="{book_h}" loading="lazy" decoding="async" alt="Dressmaker's Dream client commission sketchbook displaying Dress Requirements for Quality, Bold, and Glam plus Crowns reward payout" class="dd-frame rounded-xl border border-black/10" />
          <figcaption class="mt-2 text-sm text-slate-600">Client commission sketchbook in Dressmaker&#x27;s Dream showing style sliders (Quality, Glam, Bold) and Crowns payout.</figcaption>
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
        <a href="/dressmaker-mods-cheats-guide" class="dd-card block bg-white border border-black/5 rounded-2xl p-4 shadow-soft hover:shadow-md transition">
          <div class="font-semibold text-blue-700">Steam Dressmaker Mods &amp; Cheats &rarr;</div>
          <p class="text-sm text-slate-600 mt-1">Why Steam Dressmaker has no promo codes plus ModLoader &amp; BepInEx setup.</p>
        </a>
        <a href="/dress-to-impress/codes/" class="dd-card block bg-white border border-black/5 rounded-2xl p-4 shadow-soft hover:shadow-md transition">
          <div class="font-semibold text-blue-700">Dress to Impress Codes &rarr;</div>
          <p class="text-sm text-slate-600 mt-1">Active Roblox DTI item codes, Winter update rewards, and redeem steps.</p>
        </a>
        <a href="/vortella-dress-up/" class="dd-card block bg-white border border-black/5 rounded-2xl p-4 shadow-soft hover:shadow-md transition">
          <div class="font-semibold text-blue-700">Vortella&#x27;s Dress Up Codes &rarr;</div>
          <p class="text-sm text-slate-600 mt-1">Active Poki browser gift codes for wings, props, and makeup.</p>
        </a>
        <a href="/games-like-dressmaker" class="dd-card block bg-white border border-black/5 rounded-2xl p-4 shadow-soft hover:shadow-md transition">
          <div class="font-semibold text-blue-700">Games Like Dressmaker &rarr;</div>
          <p class="text-sm text-slate-600 mt-1">Compare sewing, boutique, and fashion runway games on PC and Roblox.</p>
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
        <p class="sf-note">Not affiliated with Free Lives, itch.io, S&#216;RA &#x2a2f; DD, or Roblox.</p>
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
          <li><a href="/dressmakers-dream-codes/">Dressmaker&#x27;s Dream Codes</a></li>
          <li><a href="/vortella-dress-up/">Vortella&#x27;s Dress Up Codes</a></li>
          <li><a href="/official-links">Official Links</a></li>
        </ul>
      </nav>
      <nav class="sf-col" aria-label="Region guides">
        <p class="sf-h">Region Guides</p>
        <ul>
          <li><a href="/ru/download/">&#1056;&#1091;&#1089;&#1089;&#1082;&#1080;&#1081;</a></li>
          <li><a href="/tr/download/">T&#252;rk&#231;e</a></li>
          <li><a href="/es/download/">Espa&#241;ol</a></li>
          <li><a href="/pt-br/download/">Portugu&#234;s</a></li>
          <li><a href="/ja/download/">&#26085;&#26412;&#35486;</a></li>
        </ul>
      </nav>
    </div>
    <div class="sf-bottom">
      <p>&copy; 2026 DressmakerGame.com</p>
      <p><a href="/about">About</a> <span aria-hidden="true">&middot;</span> <a href="/contact">Contact</a> <span aria-hidden="true">&middot;</span> <a href="/privacy">Privacy</a> <span aria-hidden="true">&middot;</span> <a href="/terms">Terms</a></p>
    </div>
  </div>
</footer>
  <script defer src="/assets/dressmakers-dream/codes-copy.js?v={copy_js_v}"></script>

</body>
</html>
"""
    lines = [ln.rstrip() for ln in doc.splitlines()]
    return "\n".join(lines) + "\n"


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise RuntimeError(f"Self-test failed: {msg}")


def run_self_test() -> None:
    base_data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    ref_updated = parse_utc_instant(base_data["updated"])

    # 1. Normal updated render & section-level count / crowns derivation
    html_ok = build_html(base_data, ref_updated)
    _require("All 2 active Dressmaker&#x27;s Dream codes on Roblox for 1,500 free Crowns" in html_ok, "meta desc count/crowns mismatch")
    _require("2 active codes &middot; 1,500 free Crowns" in html_ok, "status pill mismatch")
    _require("<code>SEAMSGOOD</code>" in html_ok and "<code>RELEASE</code>" in html_ok, "active code rows missing")

    # 2. Mutation test: remove 1 code in memory and confirm counts & Crowns update everywhere
    mut_one = copy.deepcopy(base_data)
    mut_one["codes"] = [c for c in mut_one["codes"] if c["code"] != "SEAMSGOOD"]
    html_one = build_html(mut_one, ref_updated)
    _require("All 1 active Dressmaker&#x27;s Dream codes on Roblox for 500 free Crowns" in html_one, "mutation meta desc failed")
    _require("1 active code &middot; 500 free Crowns" in html_one, "mutation pill failed")
    _require("SEAMSGOOD" not in html_one, "removed code leaked into mutated HTML")

    # 3. Historical replay before SEAMSGOOD added (2026-09-28): no future code leak & decoupled date
    html_replay = build_html(base_data, parse_utc_instant("2026-09-28T12:00:00Z"))
    _require("SEAMSGOOD" not in html_replay, "future code leaked in historical replay")
    _require("<code>RELEASE</code>" in html_replay, "valid historical code missing")
    _require("Updated September 28, 2026 &middot; Checked December 24, 2026" in html_replay, "replay decoupled date missing")

    # 4. Timestamped added (T, t, space separators) and cross-timezone equivalence
    mut_ts = copy.deepcopy(base_data)
    mut_ts["codes"].append({
        "code": "MIDDAY",
        "reward": "250 Crowns",
        "crowns": 250,
        "category": "Event",
        "added": "2026-12-24 12:00:00+00:00",
        "status": "active",
        "expires_at": "2026-12-24T18:00:00Z",
    })
    before_add = build_html(mut_ts, parse_utc_instant("2026-12-24T11:59:59Z"))
    _require("MIDDAY" not in before_add, "same-day timestamped code leaked early")
    at_add_tz = build_html(mut_ts, parse_utc_instant("2026-12-24T20:00:00+08:00"))
    _require("<code>MIDDAY</code>" in at_add_tz, "cross-timezone equivalent instant missed code")
    at_exact_exp = build_html(mut_ts, parse_utc_instant("2026-12-24T18:00:00Z"))
    _require("data-copy-code=\"MIDDAY\"" not in at_exact_exp, "code did not expire at exact expires_at boundary")
    _require("<li><code>MIDDAY</code> &mdash; 250 Crowns</li>" in at_exact_exp, "expired code not moved to expired list")

    # 5. Past review_by warning (does not falsely expire codes)
    html_past_review = build_html(base_data, parse_utc_instant("2027-01-12T00:00:00Z"))
    _require("Scheduled code verification date (2027-01-10) has passed" in html_past_review, "review_by warning missing")
    _require("<code>SEAMSGOOD</code>" in html_past_review, "review_by falsely expired active code")

    # 6. Zero active codes state
    mut_zero = copy.deepcopy(base_data)
    mut_zero["codes"] = []
    html_zero = build_html(mut_zero, ref_updated)
    _require("0 active codes" in html_zero, "zero-active status missing")
    _require("data-empty-codes=\"true\"" in html_zero, "zero-active table row missing")

    print("SELF_TEST_PASS: 6/6 assertions (live, mutation, replay, cross-tz/timestamp, review_by, zero-active)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build /dressmakers-dream-codes/ page.")
    parser.add_argument("--as-of", default=None, help="ISO timestamp for deterministic filtering")
    parser.add_argument("--as-of-updated", action="store_true", help="Filter using data.updated date")
    parser.add_argument("--self-test", action="store_true", help="Run in-memory regression assertions")
    args = parser.parse_args()

    if args.self_test:
        run_self_test()
        return

    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    if args.as_of_updated:
        ref_dt = parse_utc_instant(data["updated"])
    elif args.as_of:
        ref_dt = parse_utc_instant(args.as_of)
    else:
        ref_dt = dt.datetime.now(dt.timezone.utc)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    rendered = build_html(data, ref_dt)
    OUT_PATH.write_bytes(rendered.encode("utf-8"))
    print(f"Wrote {OUT_PATH} ({len(rendered)} bytes, copy_js_v={lf_hash8(COPY_JS_PATH)}, nav_v={lf_hash8(SITE_NAV_CSS_PATH)})")


if __name__ == "__main__":
    main()
