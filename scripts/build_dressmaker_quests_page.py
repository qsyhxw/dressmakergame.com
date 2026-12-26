#!/usr/bin/env python3
"""Deterministic generator for dressmakergame.com/quests/ from data/dressmaker-quests.json."""
from __future__ import annotations

import argparse
import copy
import hashlib
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "dressmaker-quests.json"
JS_PATH = ROOT / "assets" / "dressmaker" / "quests-filter.js"
OUT_PATH = ROOT / "quests" / "index.html"

SITE_URL = "https://dressmakergame.com"
PAGE_URL = f"{SITE_URL}/quests/"


def lf_sha8(path: Path) -> str:
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(raw).hexdigest()[:8]


def validate_data(data: dict) -> None:
    story = data.get("story_quests", [])
    pigeon = data.get("pigeon_quests", [])
    gift = data.get("gift_quests", [])
    clients = data.get("clients", [])
    summary = data.get("summary", {})

    if len(clients) != 10:
        raise ValueError(f"Expected 10 clients, got {len(clients)}")
    if len(story) != 54:
        raise ValueError(f"Expected 54 story entries (53 + finale), got {len(story)}")
    if len(pigeon) != 24:
        raise ValueError(f"Expected 24 pigeon quests, got {len(pigeon)}")
    if len(gift) != 10:
        raise ValueError(f"Expected 10 gift quests, got {len(gift)}")

    orders = [item["order"] for item in story]
    if orders != list(range(1, 55)):
        raise ValueError("Story quest orders must be contiguous 1..54")

    if summary.get("story_count") != 53 or summary.get("finale_count") != 1:
        raise ValueError("Summary story/finale counts mismatch")
    if summary.get("pigeon_count") != len(pigeon) or summary.get("gift_count") != len(gift):
        raise ValueError("Summary pigeon/gift counts mismatch")
    if summary.get("total_entries") != len(story) + len(pigeon) + len(gift):
        raise ValueError("Summary total_entries mismatch")

    # Verify per-client story and pigeon counts
    expected_story = {
        "Rose": 5, "Prudence": 7, "Priya": 6, "Marie": 5, "Edith": 5,
        "Fiona": 5, "Alice": 5, "Vivian": 5, "Dorothy": 5, "Adora": 5,
        "Self (Finale)": 1,
    }
    expected_pigeon = {
        "Rose": 2, "Prudence": 2, "Priya": 3, "Marie": 2, "Edith": 3,
        "Fiona": 3, "Alice": 3, "Vivian": 2, "Dorothy": 2, "Adora": 2,
    }
    actual_story: dict[str, int] = {}
    for q in story:
        actual_story[q["client"]] = actual_story.get(q["client"], 0) + 1
    if actual_story != expected_story:
        raise ValueError(f"Per-client story counts mismatch: {actual_story}")

    actual_pigeon: dict[str, int] = {}
    for q in pigeon:
        actual_pigeon[q["client"]] = actual_pigeon.get(q["client"], 0) + 1
    if actual_pigeon != expected_pigeon:
        raise ValueError(f"Per-client pigeon counts mismatch: {actual_pigeon}")

    gift_clients = [q["client"] for q in gift]
    if sorted(gift_clients) != sorted(clients):
        raise ValueError("Gift quests must cover each of the 10 clients once")

    for group_name, group in (("story", story), ("pigeon", pigeon), ("gift", gift)):
        for item in group:
            for req_key in ("name", "client", "requirements", "note"):
                if not str(item.get(req_key, "")).strip():
                    raise ValueError(f"Empty {req_key} in {group_name}: {item}")


def esc(val: object) -> str:
    return html.escape(str(val), quote=True)


def build_faqs() -> list[tuple[str, str]]:
    return [
        (
            "How many quests are in the Dressmaker game?",
            "Dressmaker has 53 sequential main story commissions followed by the open finale (Peerless Dressmaker), plus 24 optional pigeon side quests delivered by Berty, 10 repeatable client gift commissions, and repeatable Mail-Order Commissions added in the December 5, 2026 update.",
        ),
        (
            "Do Dressmaker story quests always appear in the same order?",
            "Yes. The 53 main story commissions arrive one at a time in a fixed sequence from Librarian Workwear (#1) through Both of Us? (#53) and Peerless Dressmaker (Finale) whenever you ring the counter bell after finishing your active campaign dress.",
        ),
        (
            "How do you unlock Pigeon Quests and Gift Quests in Dressmaker?",
            "Pigeon quests unlock automatically after you finish Dorothy's first story commission (#10 Pigeon Adoption), which introduces Berty. Client Gift Dresses unlock automatically after you complete Vivian's second story commission (#17 Art Appreciator), whether that dress succeeds or fails.",
        ),
        (
            "Are any Dressmaker quests or achievements missable?",
            "None of the 53 story commissions are skipped, and all 15 story-event achievements unlock automatically. Only one hidden achievement, Sucker for Punishment, is missable on a single save: choose \"A leech\" during Vivian's Exotic Moth pigeon quest dialogue, or revisit it in New Game Plus.",
        ),
        (
            "Why did my Dressmaker quest or commission disappear?",
            "Almost always your active order moved to another sketchbook page after starting an off-the-rack dress or clicking away. Click the top-left red dress tab in your sketchbook or flip the bottom page corners to return to it, or see our 5-step missing quest fix on the Hints & Tips page.",
        ),
        (
            "Does Dressmaker really have 96 levels or a secret sabotage ending?",
            "No. Community-verified Build 501 data confirms 53 sequential main story commissions plus Peerless Dressmaker and 24 pigeon commissions, not 96 numbered stages. There is also no secret sabotage ending; finishing the campaign keeps your save open and unlocks New Game Plus.",
        ),
    ]


def render_rows(data: dict) -> str:
    rows: list[str] = []

    for q in data["story_quests"]:
        is_finale = q["order"] == 54
        order_label = "Finale" if is_finale else f"#{q['order']}"
        gold_label = "Open" if q["budget"] == 0 else f"{q['budget']:,}"
        spoiler_attr = "true" if q.get("spoiler") else "false"
        badge = '<span class="inline-block rounded-md bg-blue-100 px-2 py-0.5 text-xs font-semibold text-blue-900">Story</span>'
        if q.get("spoiler"):
            badge += ' <span class="inline-block rounded-md bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-900">Late-Game</span>'
        rows.append(
            f'              <tr data-quest-row data-type="story" data-client="{esc(q["client"])}" data-spoiler="{spoiler_attr}">'
            f'<td class="p-3 font-semibold text-slate-900 whitespace-nowrap">{esc(order_label)}</td>'
            f'<td class="p-3 font-semibold text-slate-900">{esc(q["name"])}<span class="block text-xs font-normal text-slate-600">{esc(q["arc"])}</span></td>'
            f'<td class="p-3 whitespace-nowrap">{esc(q["client"])}<span class="block text-xs text-slate-600">{esc(q["client_seq"])}</span></td>'
            f'<td class="p-3">{badge}</td>'
            f'<td class="p-3 whitespace-nowrap">{esc(gold_label)}</td>'
            f'<td class="p-3">{esc(q["requirements"])}<span class="block mt-1 text-xs text-slate-700">{esc(q["note"])}</span></td>'
            f"</tr>"
        )

    for idx, q in enumerate(data["pigeon_quests"], start=1):
        badge = '<span class="inline-block rounded-md bg-emerald-100 px-2 py-0.5 text-xs font-semibold text-emerald-900">Pigeon</span>'
        rows.append(
            f'              <tr data-quest-row data-type="pigeon" data-client="{esc(q["client"])}" data-spoiler="false">'
            f'<td class="p-3 font-semibold text-slate-900 whitespace-nowrap">P{idx:02d}</td>'
            f'<td class="p-3 font-semibold text-slate-900">{esc(q["name"])}<span class="block text-xs font-normal text-slate-600">Earliest: {esc(q["earliest"])}</span></td>'
            f'<td class="p-3 whitespace-nowrap">{esc(q["client"])}</td>'
            f'<td class="p-3">{badge}</td>'
            f'<td class="p-3 whitespace-nowrap">{q["budget"]:,}</td>'
            f'<td class="p-3">{esc(q["requirements"])}<span class="block mt-1 text-xs text-slate-700">{esc(q["note"])}</span></td>'
            f"</tr>"
        )

    for idx, q in enumerate(data["gift_quests"], start=1):
        badge = '<span class="inline-block rounded-md bg-purple-100 px-2 py-0.5 text-xs font-semibold text-purple-900">Gift</span>'
        rows.append(
            f'              <tr data-quest-row data-type="gift" data-client="{esc(q["client"])}" data-spoiler="false">'
            f'<td class="p-3 font-semibold text-slate-900 whitespace-nowrap">G{idx:02d}</td>'
            f'<td class="p-3 font-semibold text-slate-900">{esc(q["name"])}<span class="block text-xs font-normal text-slate-600">Repeatable after #17</span></td>'
            f'<td class="p-3 whitespace-nowrap">{esc(q["client"])}</td>'
            f'<td class="p-3">{badge}</td>'
            f'<td class="p-3 whitespace-nowrap">Stars</td>'
            f'<td class="p-3">{esc(q["requirements"])}<span class="block mt-1 text-xs text-slate-700">{esc(q["note"])}</span></td>'
            f"</tr>"
        )

    rows.append(
        '              <tr id="quest-empty-row" hidden><td colspan="6" class="p-6 text-center text-sm text-slate-700">No matching quests found. Clear the search box or reset the Type and Client filters.</td></tr>'
    )
    return "\n".join(rows)


def render_pigeon_summary(data: dict) -> str:
    by_client: dict[str, list[dict]] = {}
    for q in data["pigeon_quests"]:
        by_client.setdefault(q["client"], []).append(q)
    cards: list[str] = []
    for client in data["clients"]:
        items = by_client[client]
        lis = "\n".join(
            f'                <li><strong>{esc(it["name"])}</strong> ({esc(it["earliest"])}, {it["budget"]:,}g) &mdash; {esc(it["requirements"])}.</li>'
            for it in items
        )
        cards.append(
            f'            <div class="rounded-xl border border-slate-200 bg-slate-50 p-4">\n'
            f'              <h3 class="text-base font-bold text-slate-900 mb-2">{esc(client)} ({len(items)} Pigeon Quests)</h3>\n'
            f'              <ul class="list-disc pl-5 space-y-1.5 text-sm text-slate-800">\n{lis}\n              </ul>\n'
            f'            </div>'
        )
    return "\n".join(cards)


def render_html(data: dict, js_ver: str) -> str:
    updated = data["updated"]
    data_ver = data["data_version"]
    faqs = build_faqs()

    faq_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "inLanguage": "en-US",
        "mainEntity": [
            {
                "@type": "Question",
                "name": q,
                "acceptedAnswer": {"@type": "Answer", "text": a},
            }
            for q, a in faqs
        ],
    }
    faq_ld_json = json.dumps(faq_ld, ensure_ascii=False, indent=2).replace("\n", "\n  ")

    faq_html = "\n".join(
        f'            <details{" open" if idx == 0 else ""} class="rounded-xl border border-slate-200 p-4">\n'
        f'              <summary class="cursor-pointer font-semibold text-slate-900">{esc(q)}</summary>\n'
        f'              <p class="mt-2 text-sm text-slate-800">{esc(a)}</p>\n'
        f"            </details>"
        for idx, (q, a) in enumerate(faqs)
    )

    client_options = "\n".join(
        f'                <option value="{esc(c)}">{esc(c)}</option>'
        for c in data["clients"] + ["Self (Finale)"]
    )

    table_rows = render_rows(data)
    pigeon_cards = render_pigeon_summary(data)

    # Note: Keep the GA4 and Tailwind inline script blocks byte-identical to levels-and-commissions/index.html
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=ca-pub-8830315294299920"
       crossorigin="anonymous"></script>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
  <title>Dressmaker Quest List: All 53 Story &amp; 24 Pigeon Quests</title>
  <meta name="description" content="Complete Dressmaker quest list in order: all 53 story commissions, 24 pigeon side quests, 10 gift orders, budgets, tag requirements, and unlock rules." />
  <meta name="robots" content="index,follow" />
  <link rel="canonical" href="{PAGE_URL}" />

  <link rel="icon" href="/favicon.ico" />
  <link rel="apple-touch-icon" href="/apple-touch-icon.png" />

  <meta property="og:type" content="article" />
  <meta property="og:site_name" content="Dressmaker Game" />
  <meta property="og:title" content="Dressmaker Quest List: All 53 Story &amp; 24 Pigeon Quests" />
  <meta property="og:description" content="Complete Dressmaker quest list in order: all 53 story commissions, 24 pigeon side quests, 10 gift orders, budgets, tag requirements, and unlock rules." />
  <meta property="og:url" content="{PAGE_URL}" />
  <meta property="og:image" content="https://dressmakergame.com/images/official/dressmaker-drafting-sketchbook.webp" />

  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="Dressmaker Quest List: All 53 Story &amp; 24 Pigeon Quests" />
  <meta name="twitter:description" content="Filter all 53 Dressmaker story commissions in order, 24 pigeon quests, and 10 client gift orders with budgets and tag requirements." />
  <meta name="twitter:image" content="https://dressmakergame.com/images/official/dressmaker-drafting-sketchbook.webp" />

  <script src="https://cdn.tailwindcss.com"></script>
  <script>
    tailwind.config = {{
      theme: {{ extend: {{ colors: {{ appleBg: "#f5f5f7", appleText: "#1d1d1f", appleBlue: "#007aff", appleCard: "#ffffff" }}, boxShadow: {{ soft: "0 2px 10px rgba(0,0,0,0.06)" }} }} }}
    }}
  </script>
  <style>
    .apple-gradient {{ background: radial-gradient(1200px 600px at 20% -10%, rgba(0,122,255,0.08), transparent 60%), radial-gradient(1000px 500px at 100% 0%, rgba(88,86,214,0.08), transparent 60%); }}
    [id] {{ scroll-margin-top: 80px; }}
    html {{ scroll-behavior: smooth; }}
    .dm-link {{ color: #005fcc; text-decoration: none; }}
    .dm-link:hover {{ text-decoration: underline; }}
    .dm-inline-link {{ color: #005fcc; text-decoration: underline; }}
    .dm-btn-primary {{ background-color: #005fcc; color: #ffffff; text-decoration: none; }}
    .dm-btn-primary:hover {{ background-color: #004ba3; }}
    .dm-btn-secondary {{ background-color: #ffffff; color: #005fcc; border: 1px solid #cbd5e1; text-decoration: none; }}
    .dm-btn-secondary:hover {{ background-color: #f1f5f9; }}
    .dm-card-link {{ color: #1d1d1f; text-decoration: none; }}
    .dm-card-link:hover {{ border-color: #005fcc; }}
    .dm-shot {{ display: block; width: 100%; height: auto; max-height: min(70vh, 520px); object-fit: contain; background-color: #0f172a; }}
    .filter-field {{ min-width: 0; }}
    .filter-field input, .filter-field select {{ width: 100%; min-width: 0; max-width: 100%; border: 1px solid #94a3b8; }}
  </style>

  <script type="application/ld+json">
  {{
    "@context": "https://schema.org",
    "@type": "WebPage",
    "@id": "{PAGE_URL}#webpage",
    "url": "{PAGE_URL}",
    "name": "Dressmaker Quest List: All 53 Story & 24 Pigeon Quests",
    "description": "Complete Dressmaker quest list in order: all 53 story commissions, 24 pigeon side quests, 10 gift orders, budgets, tag requirements, and unlock rules.",
    "inLanguage": "en-US",
    "datePublished": "{updated}",
    "dateModified": "{updated}",
    "isPartOf": {{ "@type": "WebSite", "@id": "{SITE_URL}/#website", "name": "Dressmaker Game", "url": "{SITE_URL}/" }}
  }}
  </script>

  <script type="application/ld+json">
  {{
    "@context": "https://schema.org",
    "@type": "BreadcrumbList",
    "itemListElement": [
      {{ "@type": "ListItem", "position": 1, "name": "Home", "item": "{SITE_URL}/" }},
      {{ "@type": "ListItem", "position": 2, "name": "Levels & Commissions", "item": "{SITE_URL}/levels-and-commissions/" }},
      {{ "@type": "ListItem", "position": 3, "name": "Quest List", "item": "{PAGE_URL}" }}
    ]
  }}
  </script>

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

  <link rel="stylesheet" href="/assets/site-nav.css?v=53cba73d">
  <link rel="stylesheet" href="/assets/site-theme-v3.css">
  <script defer src="https://stats.megabonk.org/script.js" data-website-id="70babeba-7de2-44a5-a72a-a0d9ac469573"></script>
</head>
<body data-format="entry" class="bg-appleBg apple-gradient text-appleText antialiased">
  <a href="#main" class="sr-only focus:not-sr-only focus:fixed focus:top-4 focus:left-4 bg-white px-3 py-2 rounded shadow-soft">Skip to content</a>

  <header class="site-header"><div class="site-header-inner"><a class="site-brand" href="/" aria-label="Dressmaker Game home">Dressmaker</a><nav class="site-nav" aria-label="Primary"><div class="site-nav-wide"><a href="/">Home</a><a href="/how-to-play">Play</a><a href="/customer-guide">Orders</a><a href="/sewing-tips">Sewing</a><a href="/cutting-guide">Cutting</a><a href="/lace-trim-piping-guide/">Trim</a><a href="/controls/">Controls</a><a href="/dressmaker-mods-cheats-guide">Mods</a><a href="/patch-notes">Updates</a><a href="/download/">Download</a></div><details class="site-menu"><summary>Guides &amp; downloads</summary><div class="site-nav-small"><a href="/">Home</a><a href="/how-to-play">Play</a><a href="/customer-guide">Orders</a><a href="/sewing-tips">Sewing</a><a href="/cutting-guide">Cutting</a><a href="/lace-trim-piping-guide/">Trim</a><a href="/controls/">Controls</a><a href="/dressmaker-mods-cheats-guide">Mods</a><a href="/patch-notes">Updates</a><a href="/download/">Download</a><a href="/official-links">Official links</a></div></details></nav></div></header>

  <main id="main" class="mx-auto max-w-5xl px-4 py-6 sm:py-8">
    <nav class="text-sm mb-3 text-slate-700" aria-label="Breadcrumb">
      <a href="/" class="dm-link">Home</a>
      <span class="mx-2" aria-hidden="true">/</span>
      <a href="/levels-and-commissions/" class="dm-link">Levels &amp; Commissions</a>
      <span class="mx-2" aria-hidden="true">/</span>
      <span class="text-slate-900 font-medium">Quest List</span>
    </nav>

    <article>
      <header class="mb-5">
        <h1 class="text-2xl sm:text-4xl font-extrabold tracking-tight text-slate-900">Dressmaker Quest List &amp; Questline: All 53 Story &amp; 24 Pigeon Quests</h1>
        <p class="mt-1.5 text-sm text-slate-700">DressmakerGame.com &middot; Updated {esc(updated)} &middot; {esc(data_ver)}</p>
        <p class="mt-2.5 text-sm sm:text-base leading-relaxed text-slate-800">
          The Steam edition of Dressmaker features <strong>53 sequential story quests (commissions)</strong> leading into the <strong>Peerless Dressmaker</strong> finale, plus <strong>24 optional pigeon side quests</strong> via Berty, <strong>10 client gift quests</strong>, and repeatable Mail-Order Commissions. Use the searchable table below to check any quest's order, budget, and exact tag requirements.
        </p>
      </header>

      <!-- First-screen quest overview table before first H2 -->
      <div class="bg-white rounded-2xl shadow-soft border border-slate-200 p-4 sm:p-5 mb-6">
        <p class="text-sm sm:text-base font-bold text-slate-900 mb-3">Quick Summary: All Quest Types in Dressmaker (Community-Verified Build 501)</p>
        <div class="overflow-x-auto rounded-xl border border-slate-200">
          <table class="w-full min-w-[600px] text-left text-sm">
            <thead class="bg-slate-100 text-slate-900">
              <tr>
                <th class="p-3 font-semibold">Quest Type</th>
                <th class="p-3 font-semibold">Total</th>
                <th class="p-3 font-semibold">Unlock Trigger</th>
                <th class="p-3 font-semibold">Key Notes</th>
              </tr>
            </thead>
            <tbody class="divide-y divide-slate-200 text-slate-800">
              <tr>
                <td class="p-3 font-semibold text-slate-900">Main Story Quests</td>
                <td class="p-3">53 + Finale</td>
                <td class="p-3">Fixed order; ring the bell after each active dress</td>
                <td class="p-3">Spans 15 story event arcs from <em>Librarian Workwear</em> (#1) to <em>Peerless Dressmaker</em>.</td>
              </tr>
              <tr>
                <td class="p-3 font-semibold text-slate-900">Pigeon Side Quests</td>
                <td class="p-3">24</td>
                <td class="p-3">Finish #10 <em>Pigeon Adoption</em> (Dorothy)</td>
                <td class="p-3">Delivered by Berty; includes <em>Exotic Moth</em> (missable choice) &amp; <em>Not Haughty</em> (70% Max).</td>
              </tr>
              <tr>
                <td class="p-3 font-semibold text-slate-900">Client Gift Quests</td>
                <td class="p-3">10</td>
                <td class="p-3">Finish #17 <em>Art Appreciator</em> (Vivian)</td>
                <td class="p-3">Repeatable Quality 80+ gifts to raise 1&ndash;5 friendship stars and unlock 155+ patterns.</td>
              </tr>
              <tr>
                <td class="p-3 font-semibold text-slate-900">Mail-Order Quests</td>
                <td class="p-3">Repeatable</td>
                <td class="p-3">Counter envelopes (December 5, 2026 update)</td>
                <td class="p-3">Hold 1 active mail order at a time; Sheer, Shimmering &amp; Patterned targets cap at 50.</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="mt-4 flex flex-wrap gap-2.5 text-sm">
          <a href="#quest-database" class="dm-btn-primary inline-flex items-center px-4 py-2 rounded-xl font-semibold">Search All 88 Quests</a>
          <a href="#quest-database" data-quest-preset="pigeon" class="dm-btn-secondary inline-flex items-center px-4 py-2 rounded-xl font-semibold">Filter 24 Pigeon Quests</a>
          <a href="/hints-and-tips/#quest-disappeared" class="dm-btn-secondary inline-flex items-center px-4 py-2 rounded-xl font-semibold">Quest Disappeared Fix</a>
          <a href="/levels-and-commissions/" class="dm-btn-secondary inline-flex items-center px-4 py-2 rounded-xl font-semibold">Levels &amp; Shop Ranks</a>
        </div>
      </div>

      <div class="space-y-8">
        <section id="quest-database" class="bg-white rounded-2xl shadow-soft border border-slate-200 p-5 sm:p-6">
          <h2 class="text-xl sm:text-2xl font-bold text-slate-900 mb-2">1. Complete Dressmaker Questline &amp; Filterable Quest List (All 88)</h2>
          <p class="text-sm text-slate-700 mb-4">
            Data: community-verified Build 501 / v0.7.0 progression export cross-checked with walkthroughs ({esc(updated)}). Story quests #1&ndash;#53 appear in strict campaign order; late-game twists (#46&ndash;#54) are tagged <strong>Late-Game</strong> and can be hidden with the toggle below.
          </p>

          <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 mb-3">
            <div class="filter-field">
              <label for="quest-search" class="block text-xs font-semibold text-slate-700 mb-1">Search quest, tag, or arc</label>
              <input id="quest-search" type="search" placeholder="e.g. Funeral, Lace Trim, Gothic..." class="rounded-xl px-3 py-2 text-sm text-slate-900 bg-white" />
            </div>
            <div class="filter-field">
              <label for="quest-type" class="block text-xs font-semibold text-slate-700 mb-1">Quest Type</label>
              <select id="quest-type" class="rounded-xl px-3 py-2 text-sm text-slate-900 bg-white">
                <option value="all">All Quests (88)</option>
                <option value="story">Main Story &amp; Finale (54)</option>
                <option value="pigeon">Pigeon Side Quests (24)</option>
                <option value="gift">Client Gift Quests (10)</option>
              </select>
            </div>
            <div class="filter-field">
              <label for="quest-client" class="block text-xs font-semibold text-slate-700 mb-1">Client</label>
              <select id="quest-client" class="rounded-xl px-3 py-2 text-sm text-slate-900 bg-white">
                <option value="all">All Clients (10 + Finale)</option>
{client_options}
              </select>
            </div>
            <div class="filter-field flex flex-col justify-end">
              <button id="quest-reset" type="button" class="dm-btn-secondary w-full rounded-xl px-3 py-2 text-sm font-semibold">Reset Filters</button>
            </div>
          </div>

          <div class="flex flex-wrap items-center justify-between gap-2 mb-3 text-sm">
            <p id="quest-count" aria-live="polite" class="font-semibold text-slate-800">Showing 88 of 88 quests</p>
            <label class="inline-flex items-center gap-2 text-slate-800 cursor-pointer">
              <input id="quest-hide-spoilers" type="checkbox" class="h-4 w-4 rounded border-slate-400" />
              <span>Hide late-game spoilers (#46&ndash;#54)</span>
            </label>
          </div>

          <div class="overflow-x-auto rounded-xl border border-slate-200">
            <table id="quest-table" class="w-full min-w-[740px] text-left text-sm">
              <thead class="bg-slate-100 text-slate-900">
                <tr>
                  <th class="p-3 font-semibold">Order</th>
                  <th class="p-3 font-semibold">Quest Name &amp; Arc</th>
                  <th class="p-3 font-semibold">Client</th>
                  <th class="p-3 font-semibold">Type</th>
                  <th class="p-3 font-semibold">Gold</th>
                  <th class="p-3 font-semibold">Requirements &amp; Key Notes</th>
                </tr>
              </thead>
              <tbody class="divide-y divide-slate-200 text-slate-800">
{table_rows}
              </tbody>
            </table>
          </div>
          <p class="mt-3 text-xs text-slate-700">
            Need exact Bust / Waist / Hips cm values for any client above? Open the <a href="/customer-guide#character-directory" class="dm-inline-link">Official 10-Character Measurements Table</a>.
          </p>
        </section>

        <figure class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-soft">
          <img src="/images/official/dressmaker-drafting-sketchbook.webp" width="1600" height="900" loading="lazy" decoding="async" alt="Dressmaker sketchbook interface displaying active commission requirements, fabric choices, and dress silhouette" class="dm-shot" />
          <figcaption class="px-4 py-3 text-xs sm:text-sm text-slate-700">Your sketchbook holds every active story commission, pigeon request, and off-the-rack design. Use the top-left red dress tab if an order goes out of view.</figcaption>
        </figure>

        <section id="pigeon-quests" class="bg-white rounded-2xl shadow-soft border border-slate-200 p-5 sm:p-6">
          <h2 class="text-xl sm:text-2xl font-bold text-slate-900 mb-3">2. All 24 Pigeon Side Quests &amp; Berty Delivery Rules</h2>
          <p class="text-sm sm:text-base leading-relaxed text-slate-800 mb-3">
            Completing all 24 pigeon commissions awards the <em>Birds of a Feather, Frock Together</em> Steam achievement. Keep these four community-verified Berty rules in mind so no side quest stalls:
          </p>
          <ul class="list-disc pl-5 space-y-1.5 text-sm sm:text-base text-slate-800 mb-5">
            <li><strong>Unlock condition:</strong> Berty arrives automatically after #10 <em>Pigeon Adoption</em> (Dorothy), even if the dress fails.</li>
            <li><strong>One open quest per client:</strong> Berty delivers one pigeon request per patron in a fixed order and <strong>skips any client who already has an unfinished commission open</strong> in your sketchbook.</li>
            <li><strong>No repeats:</strong> Once a pigeon quest is completed, the game never offers it again.</li>
            <li><strong>Two critical side orders:</strong> Pick <strong>"A leech"</strong> during Vivian's <em>Exotic Moth</em> dialogue for the game's only missable achievement (<em>Sucker for Punishment</em>), and keep Quality <strong>at or below 70%</strong> on Prudence's <em>Not Haughty</em> brief.</li>
          </ul>
          <div class="grid md:grid-cols-2 gap-4">
{pigeon_cards}
          </div>
        </section>

        <figure class="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-soft">
          <img src="/images/official/dressmaker-customer-prudence.webp" width="1600" height="900" loading="lazy" decoding="async" alt="Prudence Mortimer presenting a commission request across the Dressmaker boutique counter" class="dm-shot" />
          <figcaption class="px-4 py-3 text-xs sm:text-sm text-slate-700">Story quests progress in fixed order whenever you finish the current campaign dress and ring the counter bell.</figcaption>
        </figure>

        <section id="key-unlocks" class="bg-white rounded-2xl shadow-soft border border-slate-200 p-5 sm:p-6">
          <h2 class="text-xl sm:text-2xl font-bold text-slate-900 mb-3">3. Key Questline Milestones &amp; Unlock Order</h2>
          <ol class="list-decimal pl-5 space-y-2.5 text-sm sm:text-base text-slate-800">
            <li><strong>After #3 (<em>Fierce Funeral</em>):</strong> Unlocks <a href="/off-the-rack-guide/" class="dm-inline-link">Off-the-Rack dressmaking</a> so you can craft and sell custom window dresses for extra gold and Shop Prestige.</li>
            <li><strong>After #10 (<em>Pigeon Adoption</em>):</strong> Unlocks Berty the carrier pigeon, opening all 24 optional pigeon quests without blocking the main counter bell.</li>
            <li><strong>After #17 (<em>Art Appreciator</em>):</strong> Unlocks the <strong>Gift Dress</strong> feature for all 10 patrons (regardless of pass or fail), letting you farm 1&ndash;5 friendship stars and unlock 155+ sketchbook pattern pieces.</li>
            <li><strong>Mid-campaign (Vivian's <em>Exotic Moth</em> pigeon quest):</strong> Watch the animal-comparison dialogue and pick <strong>"A leech"</strong> for <em>Sucker for Punishment</em>. Back up your save via <code>Ctrl+Shift+C</code> &rarr; Pause Menu &rarr; Export Save if you want insurance.</li>
            <li><strong>After #53 (<em>Both of Us?</em>) &amp; Finale (<em>Peerless Dressmaker</em>):</strong> Wraps up Twillford's campaign without locking your save, keeping Off-the-Rack, Gifts, Mail-Order Commissions, and <strong>New Game Plus</strong> available.</li>
          </ol>
          <p class="mt-4 text-sm text-slate-700">
            Missing an active order or stuck because the counter bell does nothing? Follow our <a href="/hints-and-tips/#quest-disappeared" class="dm-inline-link">5-step Quest Disappeared &amp; Bell Softlock Fix</a>.
          </p>
        </section>

        <section id="gift-quests" class="bg-white rounded-2xl shadow-soft border border-slate-200 p-5 sm:p-6">
          <h2 class="text-xl sm:text-2xl font-bold text-slate-900 mb-3">4. Client Gift Quests &amp; Friendship Star Unlocks</h2>
          <p class="text-sm sm:text-base leading-relaxed text-slate-800 mb-3">
            Once #17 <em>Art Appreciator</em> finishes, you can hand any of the 10 recurring clients a custom gift dress as often as you like. Gift commissions do not pay gold, but passing with <strong>Quality &ge; 80%</strong> and their preferred style/fabric/colour tags increases friendship stars, reveals hidden personal style hints in the Friendships tab, and unlocks new dress components (such as Edith's Coat Dress at Star 1 and Priya's 48-panel Ruffle Skirt at Star 3).
          </p>
          <p class="text-sm text-slate-700">
            <strong>Fiona Gift Quirk (Community-Verified):</strong> Fiona's gift card displays <code>Other: at least 1</code>, which no dress can technically check off. Ignore that line—as long as your dress hits <strong>Quality 80%+</strong> and her other tags (Cute, Workwear, Patterned, Pink), the gift still succeeds. For official store news, visit the <a href="https://store.steampowered.com/app/4019220/Dressmaker/" target="_blank" rel="noopener noreferrer" class="dm-inline-link">official Steam store page</a>.
          </p>
        </section>

        <section id="faq" class="bg-white rounded-2xl shadow-soft border border-slate-200 p-5 sm:p-6">
          <h2 class="text-xl sm:text-2xl font-bold text-slate-900 mb-4">Frequently Asked Questions</h2>
          <div class="space-y-3">
{faq_html}
          </div>
        </section>

        <section aria-label="Related Guides" class="bg-white rounded-2xl shadow-soft border border-slate-200 p-5 sm:p-6">
          <h2 class="text-xl font-bold text-slate-900 mb-4">Related Dressmaker Guides</h2>
          <div class="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
            <a href="/levels-and-commissions/" class="dm-card-link block rounded-xl border border-slate-200 p-4">
              <p class="font-bold text-slate-900">Levels &amp; Shop Ranks</p>
              <p class="mt-1 text-sm text-slate-700">15 story event arcs, Shop Ranks 0&ndash;50, and New Game Plus rules.</p>
            </a>
            <a href="/hints-and-tips/#quest-disappeared" class="dm-card-link block rounded-xl border border-slate-200 p-4">
              <p class="font-bold text-slate-900">Quest Disappeared Fix</p>
              <p class="mt-1 text-sm text-slate-700">Find lost sketchbook orders, fix bell softlocks, and recover panels.</p>
            </a>
            <a href="/customer-guide" class="dm-card-link block rounded-xl border border-slate-200 p-4">
              <p class="font-bold text-slate-900">Customer Guide</p>
              <p class="mt-1 text-sm text-slate-700">Official 10-client cm measurements, style preferences, and traps.</p>
            </a>
            <a href="/achievements/" class="dm-card-link block rounded-xl border border-slate-200 p-4">
              <p class="font-bold text-slate-900">All 32 Achievements</p>
              <p class="mt-1 text-sm text-slate-700">Every public &amp; hidden Steam milestone plus missable guide.</p>
            </a>
          </div>
        </section>
      </div>
    </article>
  </main>

  <footer class="site-footer border-t">
  <div class="sf-wrap">
    <div class="sf-grid">
      <div class="sf-brand">
        <p class="sf-name">Dressmaker</p>
        <p class="sf-desc">An unofficial fan guide to Dressmaker: how to play, sewing, cutting, controls and the Steam release.</p>
        <p class="sf-note">Not affiliated with Cozy Lives, Free Lives, or itch.io.</p>
      </div>
      <nav class="sf-col" aria-label="Guides">
        <p class="sf-h">Guides</p>
        <ul>
          <li><a href="/how-to-play">How to Play</a></li>
          <li><a href="/quests/">Quest List</a></li>
          <li><a href="/levels-and-commissions/">Levels &amp; Commissions</a></li>
          <li><a href="/hints-and-tips/">Hints &amp; Tips</a></li>
          <li><a href="/customer-guide">Customer Preferences</a></li>
          <li><a href="/sewing-tips">Sewing</a></li>
          <li><a href="/cutting-guide">Cutting</a></li>
          <li><a href="/lace-trim-piping-guide/">Lace &amp; Trim</a></li>
          <li><a href="/controls/">Controls</a></li>
          <li><a href="/patch-notes">Patch Notes</a></li>
        </ul>
      </nav>
      <nav class="sf-col" aria-label="More">
        <p class="sf-h">More</p>
        <ul>
          <li><a href="/download/">Download</a></li>
          <li><a href="/steam-release-date">Steam Release Date</a></li>
          <li><a href="/system-requirements/">System Requirements</a></li>
          <li><a href="/achievements/">Achievements</a></li>
          <li><a href="/troubleshooting">Troubleshooting</a></li>
          <li><a href="/dressmaker-mods-cheats-guide">Mods &amp; Cheats</a></li>
          <li><a href="/games-like-dressmaker">Games Like Dressmaker</a></li>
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
          <li><a href="/ja/download/">日本語</a></li>
          <li><a href="/ja/guide/">日本語攻略</a></li>
        </ul>
      </nav>
    </div>
    <div class="sf-bottom">
      <p>&copy; 2026 DressmakerGame.com</p>
      <p><a href="/about">About</a> <span aria-hidden="true">&middot;</span> <a href="/contact">Contact</a> <span aria-hidden="true">&middot;</span> <a href="/privacy">Privacy</a> <span aria-hidden="true">&middot;</span> <a href="/terms">Terms</a></p>
    </div>
  </div>
</footer>
  <script defer src="/assets/dressmaker/quests-filter.js?v={js_ver}"></script>
</body>
</html>
"""


def run_self_test() -> None:
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    validate_data(data)

    # Negative mutation test: dropping 1 story quest must raise ValueError
    broken = copy.deepcopy(data)
    broken["story_quests"].pop()
    try:
        validate_data(broken)
    except ValueError:
        pass
    else:
        raise AssertionError("Negative mutation test failed: missing story quest not caught")

    # Negative mutation test: dropping 1 pigeon quest must raise ValueError
    broken2 = copy.deepcopy(data)
    broken2["pigeon_quests"].pop()
    try:
        validate_data(broken2)
    except ValueError:
        pass
    else:
        raise AssertionError("Negative mutation test failed: missing pigeon quest not caught")

    js_ver = lf_sha8(JS_PATH)
    rendered = render_html(data, js_ver)
    assert f'/assets/dressmaker/quests-filter.js?v={js_ver}' in rendered, "Missing versioned JS ref"
    assert rendered.count('data-quest-row') == 88, f"Expected 88 rows, found {rendered.count('data-quest-row')}"
    assert '<td></td>' not in rendered, "Empty table cell detected"
    assert 'Peerless Dressmaker' in rendered and 'Exotic Moth' in rendered and 'Not Haughty' in rendered
    assert 'id="faq"' in rendered and '"@type": "FAQPage"' in rendered
    # Verify no forbidden placeholder phrases
    for bad in ("not tested by this site", "community reports describe", "decision framework"):
        assert bad not in rendered.lower(), f"Forbidden phrase found: {bad}"
    print(f"SELF_TEST_PASS: 88 quests validated (53 story + 1 finale + 24 pigeon + 10 gift), js_ver={js_ver}, 2/2 negative mutations caught.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build dressmakergame.com/quests/index.html")
    parser.add_argument("--self-test", action="store_true", help="Run data and render self-tests")
    args = parser.parse_args()

    if args.self_test:
        run_self_test()
        return

    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    validate_data(data)
    js_ver = lf_sha8(JS_PATH)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    content = render_html(data, js_ver).replace("\r\n", "\n")
    OUT_PATH.write_bytes(content.encode("utf-8"))
    sha = hashlib.sha256(OUT_PATH.read_bytes()).hexdigest()
    print(f"BUILT {OUT_PATH.relative_to(ROOT)} (88 quests, js_ver={js_ver}, sha256={sha[:16]}...)")


if __name__ == "__main__":
    main()
