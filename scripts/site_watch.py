#!/usr/bin/env python3
"""Notify-only site watch (SOP 05 §2.9.1). Stdlib only.

  python scripts/site_watch.py sentinel    --config config/sentinel.json         [--dry-run]
  python scripts/site_watch.py competitors --config config/competitor-watch.json [--dry-run]

Never edits the site. State lives in GitHub Issues (hidden marker block in the
newest issue per source), so the workflow only needs `issues: write`.
First run for a source records a baseline issue and closes it immediately.
Env: GITHUB_TOKEN, GITHUB_REPOSITORY (owner/repo). Without them, dry-run only.
"""
import argparse, base64, gzip, hashlib, html, json, os, re, sys, time
from datetime import datetime
import urllib.error, urllib.parse, urllib.request, urllib.robotparser
import xml.etree.ElementTree as ET

UA = "site-watch/1.0 (+notify-only; fan site content freshness)"
API = "https://api.github.com"
BODY_LIMIT = 60000
STATE_RE = re.compile(r"<!-- site-watch-state (\S+) -->")


class WatchError(Exception):
    pass


def http_get(url, headers=None, tries=3, timeout=40):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
            if data[:2] == b"\x1f\x8b":
                data = gzip.decompress(data)
            if not data.strip():
                raise WatchError("empty response " + url)
            return data
        except (urllib.error.URLError, TimeoutError, OSError, WatchError) as e:
            last = e
            if isinstance(e, urllib.error.HTTPError) and e.code in (401, 403, 404):
                break
            if i + 1 < tries:
                time.sleep(5 * (i + 1))
    raise WatchError(f"fetch failed {url}: {last}")


# ---------- GitHub Issues as state + notification ----------

class Issues:
    def __init__(self, dry_run):
        self.repo = os.environ.get("GITHUB_REPOSITORY", "")
        self.token = os.environ.get("GITHUB_TOKEN", "")
        self.dry = dry_run or not (self.repo and self.token)

    def _call(self, method, path, payload=None):
        req = urllib.request.Request(
            API + path, method=method,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={"Authorization": "Bearer " + self.token, "User-Agent": UA,
                     "Accept": "application/vnd.github+json",
                     "X-GitHub-Api-Version": "2022-11-28"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"null")

    def last_state(self, label, key):
        """Newest issue (open or closed) carrying this key's state block."""
        if not (self.repo and self.token):
            return None, None
        q = urllib.parse.quote(f'repo:{self.repo} label:{label} "site-watch-key {key}" in:body')
        res = self._call("GET", f"/search/issues?q={q}&sort=created&order=desc&per_page=5")
        for it in res.get("items", []):
            m = STATE_RE.search(it.get("body") or "")
            if m and f"site-watch-key {key} " in it["body"]:
                return json.loads(base64.b64decode(m.group(1))), it["html_url"]
        return None, None

    def ensure_label(self, label, color):
        if self.dry:
            return
        try:
            self._call("POST", f"/repos/{self.repo}/labels", {"name": label, "color": color})
        except urllib.error.HTTPError as e:
            if e.code != 422:  # 422 = already exists
                raise

    def create(self, title, body, label, key, state, close=False):
        blob = base64.b64encode(json.dumps(state, separators=(",", ":")).encode()).decode()
        tail = f"\n\n<!-- site-watch-key {key} -->\n<!-- site-watch-state {blob} -->\n"
        if len(body) + len(tail) > BODY_LIMIT:
            body = body[: BODY_LIMIT - len(tail) - 40] + "\n\n…（已截断）"
        body += tail
        if len(body) > 65000:
            raise WatchError(f"state for {key} too large for an issue body; narrow include/limit")
        if self.dry:
            print(f"--- DRY-RUN issue{' (closed baseline)' if close else ''}: {title}\n{body[:3000]}\n")
            return "(dry-run)"
        it = self._call("POST", f"/repos/{self.repo}/issues", {"title": title, "body": body, "labels": [label]})
        if close:
            self._call("PATCH", f"/repos/{self.repo}/issues/{it['number']}", {"state": "closed", "state_reason": "completed"})
        return it["html_url"]


def handoff(cfg, kind):
    site = cfg.get("site", "{站点}")
    return (f"\n### 处理方式\n把本 Issue 链接交给 `/{kind} {site}{' 事件' if kind == 'weihu' else ''} 材料:<本Issue链接>`；"
            "处理完在此写结果并关闭。本 Issue 只是通知，自动化不会修改页面。\n")


NOTICES = []  # (title, issue url, plain-text summary) of change Issues opened in this run


def note(title, url, lines):
    NOTICES.append((title, url, lines if isinstance(lines, str) else "\n".join(lines)))


def send_digest(cfg, mode, failures, dry, notify_failures=True):
    """Email one digest per run (SOP 05 §2.9.1: notify by Issue + email). Uses the Gmail secrets
    GMAIL_USERNAME / GMAIL_APP_PASSWORD / PATCH_ALERT_EMAIL; without them it only prints a warning."""
    if not NOTICES and (not failures or not notify_failures):
        return
    site = cfg.get("site", os.environ.get("GITHUB_REPOSITORY", "site"))
    kind = "版本哨兵" if mode == "sentinel" else "同行监控"
    subject = f"[{site}] {kind}：{len(NOTICES)} 条更新" + (f"，{len(failures)} 个来源失败" if failures else "")
    parts = [f"{site} 的{kind}本次发现 {len(NOTICES)} 条更新" + (f"，另有 {len(failures)} 个来源抓取失败。" if failures else "。"), ""]
    for i, (title, url, text) in enumerate(NOTICES, 1):
        parts += [f"{i}. {title}", f"   Issue：{url}", text, ""]
    if failures:
        parts += ["抓取失败的来源（页面未改动，请看运行日志）："] + [f"- {f}" for f in failures] + [""]
    run = os.environ.get("GITHUB_RUN_ID")
    if run:
        parts.append(f"运行记录：{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{os.environ.get('GITHUB_REPOSITORY', '')}/actions/runs/{run}")
    cmd = "/weihu" if mode == "sentinel" else "/buquan"
    parts += ["", f"处理方式：把 Issue 链接交给 `{cmd} {site}{' 事件' if mode == 'sentinel' else ''} 材料:<Issue链接>`。", "此邮件由 GitHub Actions 自动发送。"]
    body = "\n".join(parts) + "\n"
    if dry:
        print(f"--- DRY-RUN email: {subject}\n{body}")
        return
    need = ("GMAIL_USERNAME", "GMAIL_APP_PASSWORD", "PATCH_ALERT_EMAIL")
    if not all(os.environ.get(k, "").strip() for k in need):
        print("::warning::Gmail secrets missing; change Issues were opened but no email was sent")
        return
    import smtplib, ssl
    from email.message import EmailMessage
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, os.environ["GMAIL_USERNAME"].strip(), os.environ["PATCH_ALERT_EMAIL"].strip()
    msg.set_content(body)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=30) as smtp:
        smtp.login(os.environ["GMAIL_USERNAME"].strip(), os.environ["GMAIL_APP_PASSWORD"].replace(" ", ""))
        smtp.send_message(msg)
    print(f"Digest email sent to {msg['To']}.")


# ---------- version sentinel ----------

def get_path(obj, dotted):
    for part in dotted.split("."):
        obj = obj[int(part)] if isinstance(obj, list) else obj[part]
    return obj


def keep_matching(src, rows):
    """Optional `title_match` regex drops sales/soundtrack posts; an empty match set is not a failure."""
    if src.get("title_match"):
        rows = [r for r in rows if re.search(src["title_match"], r["title"], re.I)]
    if not rows:
        return "(none)", {"ids": []}, []
    return rows[0]["id"], {"ids": [r["id"] for r in rows]}, rows


def prepare_json_request(src):
    """Add cache-busting query/headers for iTunes Lookup (or sources with cache_bust=true)."""
    url = src["url"]
    parsed = urllib.parse.urlsplit(url)
    is_itunes = parsed.hostname == "itunes.apple.com" and parsed.path.rstrip("/") == "/lookup"
    cache_bust = src.get("cache_bust")
    if cache_bust is True or (cache_bust is not False and is_itunes):
        q = [(k, v) for k, v in urllib.parse.parse_qsl(parsed.query, keep_blank_values=True) if k != "_cb"]
        q.append(("_cb", str(int(time.time()))))
        url = urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urllib.parse.urlencode(q), parsed.fragment))
        return url, {"Cache-Control": "no-cache", "Pragma": "no-cache"}
    return url, None


def parse_version_tuple(val):
    """Parse dotted numeric version strings (e.g. '1.14.5') for numeric comparison."""
    if not isinstance(val, str):
        return None
    m = re.fullmatch(r"v?(\d+(?:\.\d+)*)", val.strip(), re.I)
    if not m:
        return None
    return tuple(int(p) for p in m.group(1).split("."))


def parse_iso_timestamp(val):
    """Parse timezone-aware ISO-8601 timestamps (e.g. '2026-12-17T01:03:38Z')."""
    if not isinstance(val, str):
        return None
    s = val.strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else None


def stale_json_regression(src, prev_vals, cur_vals):
    """Detect stale CDN cache rollbacks on monotonic version/release-date fields."""
    if src.get("allow_rollback") or not isinstance(prev_vals, dict) or not isinstance(cur_vals, dict):
        return None
    ver_field = src.get("monotonic_version_field") or (
        "results.0.version" if "results.0.version" in prev_vals and "results.0.version" in cur_vals else None
    )
    if ver_field:
        pv, cv = parse_version_tuple(prev_vals.get(ver_field)), parse_version_tuple(cur_vals.get(ver_field))
        if pv is not None and cv is not None:
            width = max(len(pv), len(cv))
            if cv + (0,) * (width - len(cv)) < pv + (0,) * (width - len(pv)):
                return f"{ver_field} {prev_vals[ver_field]} -> {cur_vals[ver_field]}"
    date_field = src.get("monotonic_date_field") or (
        "results.0.currentVersionReleaseDate"
        if "results.0.currentVersionReleaseDate" in prev_vals and "results.0.currentVersionReleaseDate" in cur_vals
        else None
    )
    if date_field:
        pd, cd = parse_iso_timestamp(prev_vals.get(date_field)), parse_iso_timestamp(cur_vals.get(date_field))
        if pd is not None and cd is not None and cd < pd:
            return f"{date_field} {prev_vals[date_field]} -> {cur_vals[date_field]}"
    return None


def snapshot(src):
    """Return (fingerprint, summary dict, items list) for one source."""
    t = src["type"]
    if t == "steam_news":
        url = ("https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid="
               f"{int(src['appid'])}&count={int(src.get('count', 10))}&maxlength=0"
               f"&feeds={src.get('feeds', 'steam_community_announcements')}")
        items = json.loads(http_get(url))["appnews"]["newsitems"]
        items = [i for i in items if int(i.get("appid", src["appid"])) == int(src["appid"])]
        if not items:
            raise WatchError("steam_news returned no items")
        rows = []
        for i in items:
            gid = str(i["gid"])
            title = str(i.get("title") or "").strip()
            date_str = time.strftime("%Y-%m-%d", time.gmtime(i["date"]))
            norm_body = re.sub(r"\s+", " ", str(i.get("contents") or "")).strip()
            rev = hashlib.sha256(f"{title}\n{date_str}\n{norm_body}".encode("utf-8")).hexdigest()[:12]
            rows.append({"id": gid, "title": title, "url": i["url"], "date": date_str, "rev": rev})
        fp_head, summary, kept = keep_matching(src, rows)
        if not kept:
            return fp_head, summary, kept
        top = kept[: int(src.get("rev_window", 5))]
        revs = {r["id"]: r["rev"] for r in top}
        rev_fp = hashlib.sha256(
            json.dumps([[r["id"], r["rev"]] for r in top], separators=(",", ":")).encode("utf-8")
        ).hexdigest()[:12]
        summary["revs"] = revs
        return f"{fp_head}:{rev_fp}", summary, kept
    if t == "json":
        fetch_url, fetch_headers = prepare_json_request(src)
        raw = http_get(fetch_url, headers=fetch_headers) if fetch_headers else http_get(fetch_url)
        data = json.loads(raw)
        vals = {f: get_path(data, f) for f in src["fields"]}
        if any(v in (None, "") for v in vals.values()):
            raise WatchError(f"json field empty: {vals}")
        return json.dumps(vals, sort_keys=True), {"values": vals}, []
    if t == "hoyoverse_cms":
        max_pages = max(1, int(src.get("max_pages", 1)))
        base_url = src["url"]
        items_by_id = {}
        for page_num in range(1, max_pages + 1):
            if page_num == 1:
                page_url = base_url
            elif re.search(r"([?&])iPage=\d+", base_url):
                page_url = re.sub(r"([?&])iPage=\d+", rf"\g<1>iPage={page_num}", base_url, count=1)
            else:
                sep = "&" if "?" in base_url else "?"
                page_url = f"{base_url}{sep}iPage={page_num}"
            payload = json.loads(http_get(page_url))
            if not isinstance(payload, dict) or payload.get("retcode") != 0:
                raise WatchError(f"hoyoverse_cms unexpected retcode: {payload.get('retcode') if isinstance(payload, dict) else type(payload).__name__}")
            page_items = (payload.get("data") or {}).get("list")
            if page_num == 1 and (not isinstance(page_items, list) or not page_items):
                raise WatchError("hoyoverse_cms returned no items")
            if not isinstance(page_items, list) or not page_items:
                break
            added_this_page = 0
            for it in page_items:
                if not isinstance(it, dict):
                    continue
                iid = str(it.get("iInfoId") or "").strip()
                if iid and iid not in items_by_id:
                    items_by_id[iid] = it
                    added_this_page += 1
            total = (payload.get("data") or {}).get("iTotal")
            if added_this_page == 0 or (isinstance(total, int) and len(items_by_id) >= total):
                break
        url_tpl = src.get("url_template", "")
        rows = []
        for iid, it in items_by_id.items():
            title = str(it.get("sTitle") or "").strip()
            start = str(it.get("dtStartTime") or "").strip()
            content = str(it.get("sContent") or "")
            if not iid or not title:
                continue
            sig = hashlib.sha1(f"{title}|{start}|{content}".encode("utf-8")).hexdigest()[:8]
            rows.append({
                "id": iid,
                "title": title,
                "url": url_tpl.format(id=iid) if url_tpl else "",
                "date": start[:10],
                "sig": sig,
                "_sort_time": start,
                "_sort_id": int(iid) if iid.isdigit() else 0,
            })
        if not rows:
            raise WatchError("hoyoverse_cms yielded no valid rows")
        # Sort by publish time desc, then numeric id desc so pinned items cannot mask newer posts.
        rows.sort(key=lambda r: (r["_sort_time"], r["_sort_id"]), reverse=True)
        clean_rows = [{k: v for k, v in r.items() if not k.startswith("_")} for r in rows]
        _, summary, kept = keep_matching(src, clean_rows)
        if not kept:
            return "(none)", summary, kept
        sigs = {r["id"]: r["sig"] for r in kept}
        summary["sigs"] = sigs
        fp_src = json.dumps(sigs, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(fp_src).hexdigest()[:16], summary, kept
    if t == "json_keys":
        data = json.loads(http_get(src["url"]))
        if not isinstance(data, dict):
            raise WatchError("json_keys expected a JSON object")
        pat = re.compile(src["key_regex"])
        matched = []
        for k, v in data.items():
            if pat.search(str(k)) and isinstance(v, str) and v.strip():
                nums = [int(n) for n in re.findall(r"\d+", str(k))]
                matched.append((nums, str(k), v.strip()))
        min_items = int(src.get("min_items", 1))
        if len(matched) < min_items:
            raise WatchError(f"json_keys matched too few items ({len(matched)} < {min_items})")
        if src.get("group_regex"):
            gpat = re.compile(src["group_regex"])
            required_parts = set(src.get("required_group_parts") or [])
            groups = {}
            for _, k, _ in matched:
                m = gpat.match(k)
                if not m or len(m.groups()) < 2:
                    raise WatchError(f"json_keys key {k!r} did not match group_regex")
                part, gid = m.group(1), m.group(2)
                groups.setdefault(gid, set()).add(part)
            incomplete = {gid: sorted(required_parts - parts) for gid, parts in groups.items() if required_parts - parts}
            if incomplete:
                raise WatchError(f"json_keys incomplete grouped entities: {incomplete}")
            min_groups = int(src.get("min_groups", 1))
            if len(groups) < min_groups:
                raise WatchError(f"json_keys matched too few complete groups ({len(groups)} < {min_groups})")
        matched.sort(key=lambda x: (x[0], x[1]))
        vals = {k: v for _, k, v in matched}
        fp = hashlib.sha256(json.dumps(vals, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]
        return fp, {"values": vals}, []
    if t == "rss":
        root = ET.fromstring(http_get(src["url"]))
        rows = []
        for it in root.iter():
            if it.tag.split("}")[-1] not in ("item", "entry"):
                continue
            get = lambda n: next((c for c in it if c.tag.split("}")[-1] == n), None)
            link = get("link")
            href = (link.get("href") or link.text) if link is not None else ""
            gid = get("guid") if get("guid") is not None else get("id")
            title = get("title")
            rows.append({"id": (gid.text if gid is not None else href) or "",
                         "title": (title.text if title is not None else "").strip(), "url": href or ""})
        rows = [r for r in rows if r["id"]][: int(src.get("count", 15))]
        if not rows:
            raise WatchError("rss returned no items")
        return keep_matching(src, rows)
    if t == "page_hash":
        text = http_get(src["url"]).decode("utf-8", "replace")
        if src.get("extract"):
            m = re.search(src["extract"], text, re.S)
            if not m:
                raise WatchError("extract pattern not found (page layout changed?)")
            text = m.group(1) if m.groups() else m.group(0)
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) < int(src.get("min_chars", 200)):
            raise WatchError(f"extracted text too short ({len(text)} chars)")
        readable = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text))).strip()
        return hashlib.sha256(text.encode()).hexdigest()[:16], {"chars": len(text), "head": readable[:600]}, []
    raise WatchError("unknown source type " + t)


def run_sentinel(cfg, issues):
    label = cfg.get("label", "auto-sentinel")
    issues.ensure_label(label, "d93f0b")
    failures = []
    for src in cfg["sources"]:
        key = f"sentinel:{src['id']}"
        try:
            fp, summary, rows = snapshot(src)
            prev, prev_url = issues.last_state(label, key)
            state = {"fp": fp, "summary": summary, "at": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime())}
            if prev is None:
                url = issues.create(f"[哨兵基线] {src['id']} 已记录", f"首次记录基线：`{fp}`，之后有变化才会通知。",
                                    label, key, state, close=True)
                print(f"{src['id']}: baseline {url}")
                continue
            if prev.get("fp") == fp:
                print(f"{src['id']}: unchanged")
                continue
            if "values" in summary:
                reg = stale_json_regression(src, prev.get("summary", {}).get("values"), summary["values"])
                if reg:
                    print(f"::warning::{src['id']}: stale cache rollback ({reg}); retaining baseline and retrying next run")
                    continue
            # Smoothly upgrade legacy steam_news single-GID baseline without noisy false alarm
            if (src["type"] == "steam_news" and rows
                    and "revs" not in prev.get("summary", {})
                    and prev.get("fp") == rows[0]["id"]):
                url = issues.create(
                    f"[哨兵基线升级] {src['id']} 已启用正文修订指纹",
                    f"旧基线仅记录最新 GID（`{prev.get('fp')}`），最新公告未变，已静默升级为含正文摘要的新指纹：`{fp}`。",
                    label, key, state, close=True,
                )
                print(f"{src['id']}: upgraded steam_news baseline quietly -> {url}")
                continue
            body = [f"**来源**：{src.get('name', src['id'])}（{src['type']}）  ", f"**检测时间**：{state['at']}  ",
                    f"**上次记录**：{prev.get('at')} {prev_url or ''}", "", "### 变化"]
            if rows:
                old_ids = set(prev.get("summary", {}).get("ids", []))
                old_revs = prev.get("summary", {}).get("revs", {})
                old_sigs = prev.get("summary", {}).get("sigs", {})
                new_rows = [r for r in rows if r["id"] not in old_ids]
                rev_rows = [
                    r for r in rows[: int(src.get("rev_window", 5))]
                    if r["id"] in old_revs and r.get("rev") and old_revs[r["id"]] != r.get("rev")
                ]
                edited_rows = [
                    r for r in rows
                    if r["id"] in old_ids and old_sigs and r.get("sig") and old_sigs.get(r["id"]) != r.get("sig")
                ]
                if new_rows:
                    body += [f"- [新增] {r.get('date', '')} [{r['title']}]({r['url']})" for r in new_rows]
                if rev_rows:
                    body += [f"- [修订] {r.get('date', '')} [{r['title']}]({r['url']})（标题/时间/正文有变化）" for r in rev_rows]
                if edited_rows:
                    body += [f"- [内容修订] {r.get('date', '')} [{r['title']}]({r['url']})" for r in edited_rows]
                if not new_rows and not rev_rows and not edited_rows:
                    body += [f"- {r.get('date', '')} [{r['title']}]({r['url']})" for r in rows[:1]]
            elif "values" in summary:
                ov = prev.get("summary", {}).get("values", {})
                body += [f"- `{k}`: `{ov.get(k)}` → `{v}`" for k, v in summary["values"].items() if ov.get(k) != v]
                body += [f"- `{k}`: `{ov[k]}` → `(removed)`" for k in ov if k not in summary["values"]]
            else:
                body.append(f"- 页面内容指纹 `{prev['fp']}` → `{fp}`（{summary['chars']} 字符）。开头：{summary['head'][:600]}")
            if src.get("note"):
                body += ["", f"> {src['note']}"]
            body += ["", "### 可能受影响的页面"]
            body += [f"- {p}" for p in src.get("affected", [])] or ["- （配置未列出，处理时从生成源依赖查找）"]
            body += ["", "### 建议处理分类（处理时勾选）", "- [ ] 数值直接修改（生成源/data 中的字段）",
                     "- [ ] 需要人工判断（推荐、Tier、路线、机制解释）", "- [ ] 可能需要新建页面（进 01 题库评估）",
                     "- [ ] 无需改动（说明原因）", handoff(cfg, "weihu")]
            title_hint = rows[0]["title"][:60] if rows else fp
            url = issues.create(f"[哨兵] {src['id']} 有更新：{title_hint}", "\n".join(body), label, key, state)
            changes = body[body.index("### 变化") + 1: body.index("### 可能受影响的页面") - 1]
            note(f"{src.get('name', src['id'])} 有更新", url,
                 "\n".join(f"   {x}" for x in changes if x.strip() and not x.startswith(">")) + "\n   可能受影响：" + ("；".join(src.get("affected", [])) or "见 Issue"))
            print(f"{src['id']}: CHANGED -> {url}")
        except Exception as e:  # one bad source must not hide others
            failures.append(f"{src['id']}: {e}")
            print(f"{src['id']}: FAILED {e}", file=sys.stderr)
    return failures


# ---------- competitor watch ----------

def sitemap_urls(url, limit, depth=0, include_re=None, stats=None, raw_limit=25000):
    if stats is None:
        stats = {"raw": 0, "matched": 0, "truncated": False}
    root = ET.fromstring(http_get(url))
    tag = root.tag.split("}")[-1]
    out = {}
    for node in root:
        loc = next((c.text.strip() for c in node if c.tag.split("}")[-1] == "loc" and c.text), None)
        mod = next((c.text.strip() for c in node if c.tag.split("}")[-1] == "lastmod" and c.text), "")
        if not loc:
            continue
        if tag == "sitemapindex":
            if depth < 2 and len(out) < limit and stats["raw"] < raw_limit:
                sub = sitemap_urls(loc, limit - len(out), depth + 1, include_re=include_re, stats=stats, raw_limit=raw_limit)
                out.update(sub)
        else:
            stats["raw"] += 1
            if include_re is None or include_re.search(loc):
                out[loc] = mod
                stats["matched"] += 1
        if len(out) >= limit or stats["raw"] >= raw_limit:
            stats["truncated"] = True
            break
    return out


def allowed(url):
    p = urllib.parse.urlsplit(url)
    rp = urllib.robotparser.RobotFileParser()
    try:
        rp.parse(http_get(f"{p.scheme}://{p.netloc}/robots.txt", tries=1, timeout=15).decode("utf-8", "replace").splitlines())
    except WatchError:
        return True  # no robots.txt
    return rp.can_fetch(UA, url) and rp.can_fetch("*", url)


def h4(s):
    return hashlib.sha1(s.encode()).digest()[:4]


def pack(urls):
    return base64.b64encode(b"".join(h4(u) + h4(u + "|" + m) for u, m in sorted(urls.items()))).decode()


def unpack(blob):
    raw = base64.b64decode(blob or "")
    return {raw[i:i + 4]: raw[i + 4:i + 8] for i in range(0, len(raw), 8)}


def slug_tokens(url):
    path = urllib.parse.urlsplit(url).path.strip("/").split("/")
    return {t for t in re.split(r"[-_/.]+", path[-1] if path else "") if len(t) > 2}


def is_bulk_lastmod_refresh(added_count, updated_count, total_count, ratio=0.25, min_count=50):
    """Treat large zero-addition lastmod waves (e.g. full-site rebuilds) as noise."""
    if added_count > 0 or updated_count <= 0 or total_count <= 0:
        return False
    return updated_count >= int(min_count) and (updated_count / total_count) >= float(ratio)


def run_competitors(cfg, issues):
    label = cfg.get("label", "competitor-watch")
    issues.ensure_label(label, "5319e7")
    limit = int(cfg.get("max_urls_per_site", 4000))
    default_bulk_ratio = float(cfg.get("bulk_lastmod_ratio", 0.25))
    default_bulk_min = int(cfg.get("bulk_lastmod_min_count", 50))
    own = {}
    if cfg.get("own_sitemap"):
        own = sitemap_urls(cfg["own_sitemap"], 20000)
        own_prefix = cfg.get("own_url_prefix", "")
        if own_prefix:
            own = {u: m for u, m in own.items() if urllib.parse.urlsplit(u).path.startswith(own_prefix)}
    failures = []
    for comp in cfg["competitors"]:
        if comp.get("enabled", True) is False:
            print(f"{comp['name']}: skipped (disabled)")
            continue
        key = f"competitor:{comp['name']}"
        try:
            if not allowed(comp["sitemap"]):
                raise WatchError("robots.txt disallows the sitemap; remove this competitor")
            inc_re = re.compile(comp["include"]) if comp.get("include") else None
            scan_stats = {"raw": 0, "matched": 0, "truncated": False}
            try:
                urls = sitemap_urls(comp["sitemap"], limit, include_re=inc_re, stats=scan_stats)
            except TypeError:
                # Backward-compatible fallback for unit test mocks with 2-arg signature
                urls = sitemap_urls(comp["sitemap"], limit)
                if inc_re:
                    urls = {u: m for u, m in urls.items() if inc_re.search(u)}
            if scan_stats.get("truncated"):
                print(f"{comp['name']}: WARNING sitemap truncated (raw={scan_stats['raw']}, matched={len(urls)}, limit={limit})")
            if not urls:
                raise WatchError("sitemap yielded 0 URLs after filtering")
            prev, prev_url = issues.last_state(label, key)
            state = {"n": len(urls), "packed": pack(urls), "at": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime())}
            if prev is None:
                url = issues.create(f"[同行基线] {comp['name']} 已记录 {len(urls)} 个 URL",
                                    "首次记录基线，之后每周对比新增/更新 URL。", label, key, state, close=True)
                print(f"{comp['name']}: baseline {url}")
                continue
            old = unpack(prev.get("packed"))
            if prev.get("n") and len(urls) < prev["n"] * 0.5:
                raise WatchError(f"URL count dropped {prev['n']} -> {len(urls)}; treating as fetch problem")
            added = [u for u in urls if h4(u) not in old]
            updated = [u for u in urls if h4(u) in old and old[h4(u)] != h4(u + "|" + urls[u])]
            if not added and not updated:
                print(f"{comp['name']}: unchanged")
                continue
            bulk_ratio = float(comp.get("bulk_lastmod_ratio", default_bulk_ratio))
            bulk_min = int(comp.get("bulk_lastmod_min_count", default_bulk_min))
            if is_bulk_lastmod_refresh(len(added), len(updated), len(urls), bulk_ratio, bulk_min):
                pct = len(updated) * 100.0 / len(urls)
                quiet_body = (f"检测到批量 lastmod 刷新（新增 0，lastmod 变动 {len(updated)}/{len(urls)}，"
                              f"约 {pct:.1f}%），判定为全站/模板重构建噪音，已静默刷新基线且不发送告警。"
                              f"\n\n上次记录：{prev.get('at')}（{prev_url or ''}）")
                url = issues.create(
                    f"[同行基线刷新] {comp['name']}：批量 lastmod 变动 {len(updated)}/{len(urls)}（新增 0，已忽略）",
                    quiet_body, label, key, state, close=True)
                print(f"{comp['name']}: bulk lastmod refresh ({len(updated)}/{len(urls)}), baseline updated quietly -> {url}")
                continue
            own_tok = [(u, slug_tokens(u)) for u in own]

            def cover(u):
                tok = slug_tokens(u)
                best = max(own_tok, key=lambda x: len(tok & x[1]), default=(None, set()))
                return f"相近：{best[0]}" if best[0] and len(tok & best[1]) >= max(1, len(tok) // 2) else "**未找到相近URL**"

            body = [f"**同行**：{comp['name']}  ", f"**对比**：{prev.get('at')} → {state['at']}（{prev_url or ''}）", "",
                    f"### 新增 URL（{len(added)}）"]
            body += [f"- {u} — {cover(u)}" for u in sorted(added)[:150]]
            body += ["", f"### lastmod 有变化（{len(updated)}，只列前 50）"]
            body += [f"- {u}" for u in sorted(updated)[:50]]
            body += ["", "> 同行有页面不等于玩家有需求；只作为选题线索，按 01 题库与第 3 步评估，不复制内容。",
                     handoff(cfg, "buquan")]
            url = issues.create(f"[同行] {comp['name']}：新增 {len(added)} / 更新 {len(updated)}",
                                "\n".join(body), label, key, state)
            note(f"同行 {comp['name']}：新增 {len(added)} / 更新 {len(updated)}", url,
                 "\n".join(f"   - {u}" for u in sorted(added)[:10]) + ("\n   …" if len(added) > 10 else ""))
            print(f"{comp['name']}: CHANGED -> {url}")
        except Exception as e:
            failures.append(f"{comp['name']}: {e}")
            print(f"{comp['name']}: FAILED {e}", file=sys.stderr)
    return failures


def should_fail_run(cfg, mode, failures):
    if not failures:
        return False
    if mode == "competitors" and cfg.get("allow_partial_failure"):
        enabled = [c for c in cfg.get("competitors", []) if c.get("enabled", True) is not False]
        return len(failures) * 2 > max(1, len(enabled))
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["sentinel", "competitors"])
    ap.add_argument("--config", required=True)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    with open(a.config, encoding="utf-8") as f:
        cfg = json.load(f)
    issues = Issues(a.dry_run)
    failures = (run_sentinel if a.mode == "sentinel" else run_competitors)(cfg, issues)
    fail_run = should_fail_run(cfg, a.mode, failures)
    notify_failures = fail_run or bool(cfg.get("notify_partial_failures"))
    try:
        send_digest(cfg, a.mode, failures, a.dry_run, notify_failures=notify_failures)
    except Exception as e:  # email trouble must not hide the Issues already opened
        print(f"::warning::digest email failed: {e}", file=sys.stderr)
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(("Failures:\n- " + "\n- ".join(failures)) if failures else "All sources checked.\n")
    sys.exit(1 if fail_run else 0)


if __name__ == "__main__":
    main()
