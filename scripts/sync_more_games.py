#!/usr/bin/env python3
"""Render root #more-games section on dressmakergame.com from data/more-games.json.

Stdlib-only. Preserves original line endings and enforces internal-only card links
with a capped homepage slot budget (default 8; overflow reserved for /games/).
"""
from __future__ import annotations

import json
import re
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data" / "more-games.json"
INDEX_PATH = ROOT / "index.html"
START_MARKER = "<!-- MORE GAMES SECTION -->"
END_MARKER = "<!-- END MORE GAMES SECTION -->"


def select_home_games(cfg: dict) -> list[dict]:
    games = cfg["games"]
    max_cards = int(cfg.get("home_max_cards", 8))
    featured = [g for g in games if g.get("home_featured")]
    feat_ids = {g["id"] for g in featured}
    slots = max(0, max_cards - len(featured))
    incubator = [g for g in games if g["id"] not in feat_ids][-slots:] if slots else []
    return (featured + list(reversed(incubator)))[:max_cards]


def render_section(cfg: dict) -> str:
    all_games = cfg["games"]
    selected = select_home_games(cfg)
    cards = []
    for g in selected:
        href = g["url"]
        if not href.startswith("/") or href.startswith("//"):
            raise ValueError(f"More games card must use internal path: {href}")
        img_path = ROOT / g["image"].lstrip("/")
        if not img_path.is_file():
            raise FileNotFoundError(f"Missing More games image: {g['image']}")
        cards.append(
            "        <a href=\"{href}\" class=\"group flex flex-col overflow-hidden rounded-2xl bg-white border border-black/5 shadow-soft hover:shadow-md hover:border-appleBlue/30 transition\">\n"
            "          <img src=\"{img}\" alt=\"{alt}\" width=\"{w}\" height=\"{h}\" loading=\"lazy\" decoding=\"async\" class=\"w-full aspect-video object-cover bg-black/5\" />\n"
            "          <div class=\"flex flex-1 flex-col p-4\">\n"
            "            <h3 class=\"font-semibold text-base text-appleText group-hover:text-appleBlue transition\">{name}</h3>\n"
            "            <p class=\"mt-1.5 text-sm text-black/70 leading-relaxed flex-1\">{summary}</p>\n"
            "            <span class=\"mt-3 inline-flex items-center text-sm font-medium text-appleBlue\">{action} &rarr;</span>\n"
            "          </div>\n"
            "        </a>".format(
                href=escape(href, quote=True),
                img=escape(g["image"], quote=True),
                alt=escape(g["alt"], quote=True),
                w=int(g["width"]),
                h=int(g["height"]),
                name=escape(g["name"]),
                summary=escape(g["summary"]),
                action=escape(g.get("action", "Open guide")),
            )
        )
    all_link = (
        f'\n        <a href="/games/" class="text-sm font-medium text-appleBlue hover:underline">View all {len(all_games)} games &rarr;</a>'
        if len(all_games) > len(selected)
        else ""
    )
    cards_html = "\n".join(cards)
    return (
        f"    {START_MARKER}\n"
        '    <section id="more-games" class="mx-auto max-w-6xl px-4 py-12 border-t border-black/5">\n'
        '      <div class="flex flex-wrap items-baseline justify-between gap-2 mb-6">\n'
        '        <div>\n'
        '          <h2 class="text-2xl sm:text-3xl font-bold tracking-tight">More Games</h2>\n'
        '          <p class="mt-1 text-sm text-black/70">Related fashion and dress-up guide hubs hosted on DressmakerGame.com.</p>\n'
        "        </div>"
        f"{all_link}\n"
        "      </div>\n"
        '      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">\n'
        f"{cards_html}\n"
        "      </div>\n"
        "    </section>\n"
        f"    {END_MARKER}"
    )


def main() -> None:
    cfg = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    section = render_section(cfg)
    raw = INDEX_PATH.read_bytes()
    eol = "\r\n" if b"\r\n" in raw else "\n"
    text = raw.decode("utf-8").replace("\r\n", "\n")

    pat = re.compile(rf"[ \t]*{re.escape(START_MARKER)}[\s\S]*?{re.escape(END_MARKER)}")
    if pat.search(text):
        updated, count = pat.subn(lambda _: section, text, count=1)
        if count != 1:
            raise RuntimeError("Failed to replace existing MORE GAMES SECTION")
    else:
        anchor = "  </main>"
        if anchor not in text:
            raise RuntimeError("Missing </main> anchor in index.html")
        updated = text.replace(anchor, f"\n{section}\n{anchor}", 1)

    if updated != text:
        INDEX_PATH.write_bytes(updated.replace("\n", eol).encode("utf-8"))
    print(f"Synced #more-games on index.html ({len(select_home_games(cfg))}/{len(cfg['games'])} cards).")


if __name__ == "__main__":
    main()
