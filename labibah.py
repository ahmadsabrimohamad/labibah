#!/usr/bin/env python3
"""
Labibah — ejen posting automatik ahmadsabri.org ke Threads dan Instagram.

Setiap kali dijalankan:
  1. Pilih label seterusnya mengikut giliran (Hadis → Akhlak → Kepimpinan →
     Psikologi → Budaya Organisasi → Komunikasi → ulang).
  2. Ambil artikel dari suapan Blogger label itu yang belum pernah diposting.
  3. Jana teks ringkasan + pautan untuk setiap platform, dan kad gambar untuk IG.
  4. Post (atau cetak sahaja jika DRY_RUN=1).

Dua langkah (untuk GitHub Actions, kerana Instagram perlukan URL gambar awam):
  python labibah.py prepare   -> pilih artikel, tulis pending.json + kad gambar
  (workflow commit & push kad gambar)
  python labibah.py publish   -> post ke Threads / Instagram, kemas kini state.json
"""
import html
import json
import os
import random
import re
import sys
import textwrap
import time
import urllib.parse
from datetime import datetime, timezone, timedelta
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent
STATE_FILE = ROOT / "state.json"
PENDING_FILE = ROOT / "pending.json"
CARDS_DIR = ROOT / "cards"

SITE = "https://www.ahmadsabri.org"
LABELS = ["Hadis", "Akhlak", "Kepimpinan", "Psikologi", "Budaya Organisasi", "Komunikasi"]
HASHTAGS = {
    "Hadis": "#Hadis #Sunnah #Islam",
    "Akhlak": "#Akhlak #Adab #Islam",
    "Kepimpinan": "#Kepimpinan #Leadership #Pemimpin",
    "Psikologi": "#Psikologi #KesejahteraanDiri",
    "Budaya Organisasi": "#BudayaOrganisasi #Organisasi #Kerja",
    "Komunikasi": "#Komunikasi #KemahiranInsaniah",
}
CARD_COLOURS = {  # (latar, aksen)
    "Hadis": ("#0F3D3E", "#E2C275"),
    "Akhlak": ("#2E4A3B", "#F2E3BC"),
    "Kepimpinan": ("#1F2A44", "#F4B942"),
    "Psikologi": ("#3B2C4A", "#E8C1F0"),
    "Budaya Organisasi": ("#4A2C2A", "#F0C9A0"),
    "Komunikasi": ("#1E3F5A", "#A8E0FF"),
}

MYT = timezone(timedelta(hours=8))
DRY_RUN = os.getenv("DRY_RUN", "0") == "1"
GRAPH_IG = "https://graph.instagram.com/v23.0"
GRAPH_THREADS = "https://graph.threads.net/v1.0"
UA = {"User-Agent": "Labibah/1.0 (+ahmadsabri.org autoposter)"}


# ---------------------------------------------------------------- state
def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"next_label": 0, "posted": {}, "log": []}


def save_state(state):
    state["log"] = state.get("log", [])[-300:]
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------------------------------------------------------------- feed
def fetch_entries(label):
    """Ambil semua artikel bagi satu label dari suapan JSON Blogger."""
    local = os.getenv("FEED_FILE")  # untuk ujian luar talian
    if local:
        data = json.loads(Path(local).read_text(encoding="utf-8"))
        return [e for e in parse_feed(data) if label in e["labels"]]
    url = f"{SITE}/feeds/posts/default/-/{urllib.parse.quote(label)}"
    out, start = [], 1
    while True:  # Blogger kadang-kadang pulangkan kurang daripada max-results
        r = requests.get(url, params={"alt": "json", "max-results": 150, "start-index": start},
                         headers=UA, timeout=30)
        r.raise_for_status()
        data = r.json()
        raw = data.get("feed", {}).get("entry", [])
        total = int(data.get("feed", {}).get("openSearch$totalResults", {}).get("$t", 0))
        out.extend(parse_feed(data))
        start += len(raw)
        if not raw or start > total:
            return out


def parse_feed(data):
    entries = []
    for e in data.get("feed", {}).get("entry", []):
        link = next((l["href"] for l in e.get("link", []) if l.get("rel") == "alternate"), None)
        if not link:
            continue
        body = e.get("content", e.get("summary", {})).get("$t", "")
        title = html.unescape(e.get("title", {}).get("$t", "")).strip()
        title = re.sub(r"^\[\d{6,8}\]\s*", "", title)  # buang awalan tarikh [12122026]
        entries.append({
            "title": title,
            "image": pick_image(body),
            "url": link,
            "text": html_to_text(body),
            "labels": [c.get("term") for c in e.get("category", [])],
            "published": e.get("published", {}).get("$t", ""),
        })
    return entries


def pick_image(body):
    """Poster artikel (p00-/p01-) jika ada, kemudian kad kecil (kad-), dalam saiz 1200 JPEG."""
    srcs = re.findall(r'<img[^>]+src="(https://blogger\.googleusercontent\.com/[^"]+)"', body)
    def norm(u):
        return re.sub(r"/(s|w)\d+[^/]*/", "/s1200/", u)
    for key in ("/p0", "/kad-"):
        for u in srcs:
            if key in u and re.search(r"\.(jpe?g|png)$", u, re.I):
                return norm(u)
    return None


def html_to_text(raw):
    raw = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</h\d>|</li>", "\n", raw)
    raw = re.sub(r"<[^>]+>", " ", raw)
    raw = html.unescape(raw)
    raw = re.sub(r"[ \t ]+", " ", raw)
    return re.sub(r"\n\s*\n+", "\n", raw).strip()


# ---------------------------------------------------------------- content
def sentences(text):
    parts = re.split(r"(?<=[.!?؟])\s+", text.replace("\n", " "))
    return [p.strip() for p in parts if len(p.strip()) > 25]


def summary(text, limit):
    """Ambil ayat-ayat awal artikel sehingga had aksara."""
    out = ""
    for s in sentences(text):
        cand = (out + " " + s).strip()
        if len(cand) > limit:
            break
        out = cand
    if not out:  # tiada ayat pendek — potong dengan elok
        out = textwrap.shorten(text.replace("\n", " "), width=limit, placeholder="…")
    return out


def build_posts(article, label):
    title, url, text = article["title"], article["url"], article["text"]
    tags = HASHTAGS.get(label, "")

    # Threads: had 500 aksara
    head = f"📌 {title}\n\n"
    tail = f"\n\nBaca penuh: {url}\n{tags}"
    threads = head + summary(text, 500 - len(head) - len(tail) - 5) + tail

    # Instagram: kapsyen sehingga 2200; pautan tidak boleh diklik
    ig = (f"📌 {title}\n\n{summary(text, 1200)}\n\n"
          f"🔗 Baca artikel penuh di ahmadsabri.org (pautan di bio)\n{url}\n\n{tags} #AhmadSabri")
    return {"threads": threads, "instagram": ig[:2200]}


# ---------------------------------------------------------------- image card
def find_font(bold=True):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf" if bold else
        "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
    ]
    return next((c for c in candidates if Path(c).exists()), None)


def make_card(article, label, path):
    from PIL import Image, ImageDraw, ImageFont

    W, H = 1080, 1350
    bg, accent = CARD_COLOURS.get(label, ("#222222", "#FFD27F"))
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    fb, fr = find_font(True), find_font(False)
    font = lambda f, s: ImageFont.truetype(f, s) if f else ImageFont.load_default()

    # label pill
    lab_f = font(fb, 38)
    lw = d.textlength(label.upper(), font=lab_f)
    d.rounded_rectangle((90, 110, 90 + lw + 60, 180), radius=35, outline=accent, width=3)
    d.text((120, 122), label.upper(), font=lab_f, fill=accent)

    # tajuk
    size = 84
    while size > 44:
        tf = font(fb, size)
        lines = wrap_px(d, article["title"], tf, W - 180)
        if len(lines) * size * 1.25 < 560:
            break
        size -= 4
    y = 280
    for ln in lines:
        d.text((90, y), ln, font=tf, fill="#FFFFFF")
        y += int(size * 1.25)

    # petikan ringkas
    d.line((90, y + 40, 260, y + 40), fill=accent, width=6)
    qf = font(fr, 40)
    snippet = summary(article["text"], 260)
    y += 90
    for ln in wrap_px(d, snippet, qf, W - 180)[:8]:
        d.text((90, y), ln, font=qf, fill="#E8E8E8")
        y += 56

    d.text((90, H - 130), "ahmadsabri.org", font=font(fb, 44), fill=accent)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, "PNG")


def wrap_px(d, text, f, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if d.textlength(test, font=f) <= width:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


# ---------------------------------------------------------------- platforms
def post_threads(text, url):
    token = os.environ["THREADS_ACCESS_TOKEN"]
    uid = os.getenv("THREADS_USER_ID", "me")
    r = requests.post(f"{GRAPH_THREADS}/{uid}/threads", data={
        "media_type": "TEXT", "text": text, "link_attachment": url, "access_token": token}, timeout=60)
    r.raise_for_status()
    cid = r.json()["id"]
    time.sleep(5)
    r = requests.post(f"{GRAPH_THREADS}/{uid}/threads_publish",
                      data={"creation_id": cid, "access_token": token}, timeout=60)
    r.raise_for_status()
    return r.json().get("id")


def post_instagram(caption, image_url):
    token = os.environ["IG_ACCESS_TOKEN"]
    uid = os.getenv("IG_USER_ID", "me")
    r = requests.post(f"{GRAPH_IG}/{uid}/media", data={
        "image_url": image_url, "caption": caption, "access_token": token}, timeout=60)
    if r.status_code >= 400:
        raise RuntimeError(f"IG media {r.status_code}: {r.text[:300]}")
    cid = r.json()["id"]
    for _ in range(20):  # tunggu bekas siap
        s = requests.get(f"{GRAPH_IG}/{cid}", params={"fields": "status_code",
                                                      "access_token": token}, timeout=30).json()
        if s.get("status_code") == "FINISHED":
            break
        if s.get("status_code") == "ERROR":
            raise RuntimeError(f"IG container error: {s}")
        time.sleep(6)
    r = requests.post(f"{GRAPH_IG}/{uid}/media_publish",
                      data={"creation_id": cid, "access_token": token}, timeout=60)
    if r.status_code >= 400:
        raise RuntimeError(f"IG publish {r.status_code}: {r.text[:300]}")
    return r.json().get("id")


def enabled(name):
    need = {"threads": ["THREADS_ACCESS_TOKEN"],
            "instagram": ["IG_ACCESS_TOKEN"]}[name]
    return all(os.getenv(k) for k in need) and os.getenv(f"DISABLE_{name.upper()}", "0") != "1"


# ---------------------------------------------------------------- steps
def prepare():
    state = load_state()
    for attempt in range(len(LABELS)):
        idx = (state["next_label"] + attempt) % len(LABELS)
        label = LABELS[idx]
        entries = fetch_entries(label)
        if not entries:
            print(f"[!] Tiada artikel untuk label {label}, langkau.")
            continue
        done_label = set(state["posted"].get(label, []))
        done_all = {u for v in state["posted"].values() for u in v}  # artikel berbilang label
        fresh = [e for e in entries if e["url"] not in done_all]
        if not fresh:
            fresh = [e for e in entries if e["url"] not in done_label]
        if not fresh:  # semua sudah diposting — mula pusingan baharu
            state["posted"][label] = []
            fresh = entries
        article = random.choice(fresh)
        break
    else:
        sys.exit("Tiada artikel ditemui untuk mana-mana label.")

    stamp = datetime.now(MYT).strftime("%Y%m%d-%H%M")
    card = CARDS_DIR / f"{stamp}.png"
    make_card(article, label, card)
    pending = {"label": label, "label_index": idx,
               "article": {k: article[k] for k in ("title", "url", "image")},
               "posts": build_posts(article, label), "card": str(card.relative_to(ROOT))}
    PENDING_FILE.write_text(json.dumps(pending, ensure_ascii=False, indent=2), encoding="utf-8")
    save_state(state)
    print(f"[✓] Disediakan: [{label}] {article['title']}\n    {article['url']}")
    for k, v in pending["posts"].items():
        print(f"\n----- {k.upper()} ({len(v)} aksara) -----\n{v}")


def publish():
    pending = json.loads(PENDING_FILE.read_text(encoding="utf-8"))
    state = load_state()
    posts, url = pending["posts"], pending["article"]["url"]
    repo = os.getenv("GITHUB_REPOSITORY", "")
    branch = os.getenv("GITHUB_REF_NAME", "main")
    image_url = pending["article"].get("image") or \
        f"https://raw.githubusercontent.com/{repo}/{branch}/{pending['card']}"

    results = {}
    jobs = {"threads": lambda: post_threads(posts["threads"], url),
            "instagram": lambda: post_instagram(posts["instagram"], image_url)}
    for name, fn in jobs.items():
        if DRY_RUN:
            results[name] = "dry-run"
            continue
        if not enabled(name):
            results[name] = "skipped (tiada token)"
            continue
        try:
            results[name] = f"ok:{fn()}"
        except Exception as e:  # satu platform gagal tidak menghalang yang lain
            results[name] = f"error:{e}"
    for k, v in results.items():
        print(f"{k:10s} {v}")

    if DRY_RUN:
        return
    label = pending["label"]
    state["posted"].setdefault(label, []).append(url)
    state["next_label"] = (pending["label_index"] + 1) % len(LABELS)
    state["log"].append({"time": datetime.now(MYT).isoformat(timespec="minutes"), "label": label,
                         "title": pending["article"]["title"], "url": url, "results": results})
    save_state(state)
    PENDING_FILE.unlink()
    if all(v.startswith("error") for v in results.values() if not v.startswith("skipped")) \
            and any(v.startswith("error") for v in results.values()):
        sys.exit("Semua platform gagal — semak log.")


if __name__ == "__main__":
    step = sys.argv[1] if len(sys.argv) > 1 else "prepare"
    {"prepare": prepare, "publish": publish}[step]()
