"""PoE2 news notifier: posts new GGG announcements, patch notes, hotfixes and new poe2db
patch pages to Discord through a webhook. Runs once and exits, so GitHub Actions can run it
on a schedule: no server, no bot account.

Environment:
  DISCORD_WEBHOOK_URL   one or more webhook URLs, comma separated (required)
  DISCORD_ROLE_ID       role to @mention on new posts (optional)
  GEMINI_API_KEY        free Google AI Studio key: adds a Thai summary to patch notes (optional)
  GEMINI_MODEL          default gemini-flash-lite-latest

Usage:
  python notify.py            check and post anything new
  python notify.py --test     post a test message (check the webhook works)
  python notify.py --dry-run  print what would be posted, post nothing, save nothing
"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

STATE_FILE = Path(__file__).with_name("state.json")
USER_AGENT = "poe2-news-notifier/1.0 (+https://github.com)"
STEAM_URL = ("https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/"
             "?appid=2694490&count=10&maxlength=600&feeds=steam_community_announcements")
FORUM = "https://www.pathofexile.com"
PATCH_FORUM_URL = FORUM + "/forum/view-forum/2212"   # PoE2 patch notes board
POE2DB_URL = "https://poe2db.tw/us/"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
PATCH_RE = re.compile(r"\b(patch|hotfix)\b|\b\d+\.\d+\.\d+[a-z]?\b", re.IGNORECASE)
HEARTBEAT_DAYS = 30  # GitHub turns off schedules after 60 days without a commit

SUMMARY_PROMPT = """สรุป patch notes ของ Path of Exile 2 ด้านล่างเป็นภาษาไทย ให้อ่านจบได้ในไม่เกิน 1 นาที:
- ขึ้นต้นด้วยประโยคเดียวว่า patch นี้เกี่ยวกับอะไร
- ตามด้วยหัวข้อสำคัญเป็น bullet (•) ไม่เกิน 10 ข้อ เรียงจากสิ่งที่กระทบผู้เล่นมากที่สุด
- ชื่อสกิล ไอเทม และศัพท์เกม ให้คงเป็นภาษาอังกฤษตามในเกม
- ห้ามแต่งข้อมูลที่ไม่มีใน patch notes ไม่ต้องมีหัวเรื่องหรือคำลงท้าย
- ยาวไม่เกิน 1500 ตัวอักษร"""


# ---------------------------------------------------------------- http helpers
def http_get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", "replace")


def http_post_json(url: str, payload: dict, headers: dict | None = None) -> tuple[int, str]:
    data = json.dumps(payload).encode()
    h = {"Content-Type": "application/json", "User-Agent": USER_AGENT, **(headers or {})}
    req = urllib.request.Request(url, data=data, headers=h, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def strip_html(fragment: str) -> str:
    t = re.sub(r"<style.*?</style>|<script.*?</script>", "", fragment, flags=re.S)
    t = re.sub(r"<li[^>]*>", "• ", t)
    t = re.sub(r"<br\s*/?>|</li>|</p>|</h\d>|</div>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", "", t))
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\n\s*\n+", "\n", t).strip()


# ---------------------------------------------------------------- sources
def steam_news() -> list[dict]:
    """GGG announcements on Steam. Patch posts are skipped: the forum source has them."""
    data = json.loads(http_get(STEAM_URL))
    items = []
    for n in data.get("appnews", {}).get("newsitems", []):
        if PATCH_RE.search(n.get("title", "")):
            continue
        text = re.sub(r"\{STEAM_CLAN_IMAGE\}\S*|\[/?[a-zA-Z0-9*]+(=[^\]]*)?\]", "", n.get("contents", ""))
        text = re.sub(r"\s+", " ", strip_html(text)).strip()
        items.append({
            "id": f"steam:{n['gid']}", "source": "ประกาศจาก GGG", "title": n["title"],
            "url": n.get("url", ""), "text": text[:400] + ("…" if len(text) > 400 else ""),
            "order": n.get("date", 0), "patch": False,
        })
    return items


def forum_patches() -> list[dict]:
    page = http_get(PATCH_FORUM_URL)
    items = []
    for path, tid, title in re.findall(
            r'<div class="title">\s*<a href="(/forum/view-thread/(\d+))"[^>]*>(.*?)</a>', page, re.S)[:15]:
        title = html.unescape(re.sub(r"<[^>]+>", "", title)).strip()
        if re.search(r"\brestart\b", title, re.IGNORECASE):
            continue  # server restart notices
        items.append({
            "id": f"forum:{tid}", "source": "Patch Notes จาก GGG", "title": title,
            "url": FORUM + path, "text": "", "order": int(tid), "patch": True,
        })
    return items


def forum_post_text(url: str) -> str:
    page = http_get(url)
    start = page.find("forumPostListTable")
    m = re.search(r'<div class="content">(.*?)</tr>', page[start:], re.S) if start != -1 else None
    if not m:
        return ""
    first = re.split(r'<div class="signature">|<td class="post_info">', m.group(1))[0]
    return strip_html(first)


def poe2db_versions() -> list[dict]:
    """poe2db adds a Version_x page when a new patch is datamined, often before patch notes."""
    page = http_get(POE2DB_URL)
    items = []
    for version in dict.fromkeys(re.findall(r'href="/us/Version_([0-9][0-9A-Za-z.]*)"', page)):
        items.append({
            "id": f"poe2db:{version}", "source": "poe2db (ข้อมูลที่ขุดจากไฟล์เกม)",
            "title": f"poe2db: ข้อมูล Version {version}",
            "url": f"https://poe2db.tw/us/Version_{version}",
            "text": "poe2db มีหน้าข้อมูลของเวอร์ชันนี้แล้ว (ของที่เปลี่ยน, สกิล, ไอเทมใหม่)",
            "order": 0, "patch": False,
        })
    return items


SOURCES = {"steam": steam_news, "forum": forum_patches, "poe2db": poe2db_versions}


# ---------------------------------------------------------------- AI summary
def thai_summary(title: str, text: str) -> str | None:
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if not key or len(text) < 50:
        return None
    model = os.getenv("GEMINI_MODEL", "").strip() or "gemini-flash-lite-latest"
    body = {
        "systemInstruction": {"parts": [{"text": SUMMARY_PROMPT}]},
        "contents": [{"role": "user", "parts": [{"text": f"หัวข้อ: {title}\n\n{text[:60000]}"}]}],
        "generationConfig": {"maxOutputTokens": 2000, "temperature": 0.2},
    }
    status, resp = http_post_json(GEMINI_URL.format(model=model), body, {"x-goog-api-key": key})
    if status != 200:
        print(f"  Gemini error {status}: {resp[:200]}")
        return None
    try:
        parts = json.loads(resp)["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in parts).strip() or None
    except (KeyError, IndexError, ValueError):
        return None


# ---------------------------------------------------------------- discord
def webhooks() -> list[str]:
    urls = [u.strip() for u in os.getenv("DISCORD_WEBHOOK_URL", "").split(",") if u.strip()]
    if not urls:
        sys.exit("DISCORD_WEBHOOK_URL ยังไม่ได้ตั้งค่า")
    return urls


def build_message(item: dict, summary: str | None) -> dict:
    if summary:
        desc = f"**สรุปภาษาไทย (AI อาจคลาดเคลื่อน เช็คฉบับเต็มที่ลิงก์)**\n{summary}"
    else:
        desc = item["text"] or "อ่านฉบับเต็มได้ที่ลิงก์ด้านบน"
    embed = {
        "title": ("🛠️ " if item["patch"] else "📢 ") + item["title"][:240],
        "url": item["url"],
        "description": desc[:4000],
        "color": 0xE67E22 if item["patch"] else (0x9B59B6 if item["id"].startswith("poe2db") else 0x3498DB),
        "author": {"name": f"Path of Exile 2 · {item['source']}"},
        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    role = os.getenv("DISCORD_ROLE_ID", "").strip()
    msg: dict = {"embeds": [embed], "allowed_mentions": {"parse": []}}
    if role.isdigit():
        msg["content"] = f"<@&{role}>"
        msg["allowed_mentions"] = {"roles": [role]}
    return msg


def post(msg: dict) -> bool:
    ok = True
    for url in webhooks():
        for _ in range(3):
            status, resp = http_post_json(url, msg)
            if status == 429:  # Discord rate limit: wait and retry
                time.sleep(float(json.loads(resp or "{}").get("retry_after", 2)) + 0.5)
                continue
            if status >= 300:
                print(f"  ส่งเข้า Discord ไม่ได้ ({status}): {resp[:200]}")
                ok = False
            break
        time.sleep(1)
    return ok


# ---------------------------------------------------------------- main
def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"seen": {}, "heartbeat": ""}


def save_state(state: dict) -> None:
    for source in state["seen"]:
        state["seen"][source] = state["seen"][source][-200:]  # keep the file small
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main() -> int:
    args = set(sys.argv[1:])
    if "--test" in args:
        ok = post({"embeds": [{
            "title": "✅ ตัวแจ้งเตือน PoE2 เชื่อมต่อสำเร็จ",
            "description": "จะแจ้งข่าว GGG, patch notes, hotfix และเวอร์ชันใหม่จาก poe2db ในห้องนี้",
            "color": 0x2ECC71}], "allowed_mentions": {"parse": []}})
        return 0 if ok else 1

    dry = "--dry-run" in args
    state = load_state()
    new_items = []
    for name, fetch in SOURCES.items():
        try:
            items = fetch()
        except Exception as e:  # one source failing must not block the others
            print(f"อ่าน {name} ไม่ได้: {e}")
            continue
        seen = state["seen"].setdefault(name, [])
        if not seen:
            # First run for this source: remember what exists, don't flood the channel.
            seen.extend(i["id"] for i in items)
            print(f"{name}: บันทึกของเดิม {len(items)} รายการ (ไม่แจ้งย้อนหลัง)")
            continue
        fresh = [i for i in items if i["id"] not in seen]
        print(f"{name}: ใหม่ {len(fresh)} รายการ")
        new_items.extend(fresh)

    new_items.sort(key=lambda i: i["order"])
    for item in new_items:
        print("ใหม่:", item["title"])
        summary = None
        if item["patch"]:
            try:
                summary = thai_summary(item["title"], forum_post_text(item["url"]))
            except Exception as e:
                print(f"  สรุปไม่ได้: {e}")
        msg = build_message(item, summary)
        if dry:
            print(json.dumps(msg, ensure_ascii=False, indent=1)[:800])
            continue
        if post(msg):
            state["seen"][item["id"].split(":")[0]].append(item["id"])

    today = dt.date.today()
    last = dt.date.fromisoformat(state["heartbeat"]) if state.get("heartbeat") else None
    if last is None or (today - last).days >= HEARTBEAT_DAYS:
        state["heartbeat"] = today.isoformat()
    if not dry:
        save_state(state)
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
