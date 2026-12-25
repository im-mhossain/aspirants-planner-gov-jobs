"""রেফারেন্স সাইটগুলো থেকে শুধু সরকারি চাকরির চলমান সার্কুলার সংগ্রহ।"""
import re
from datetime import datetime, timedelta, timezone
from html import unescape
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

BD = timezone(timedelta(hours=6))
SOURCES = [
    ("GovtJobs BD", "https://govtjobs.bd/"),
    ("Teletalk Job", "https://teletalkjob.com/"),
    ("Biddabari", "https://biddabari.com/job-circular"),
]
MAX_PAGES = 30
PRIVATE = re.compile(r"ngo|এনজিও|বেসরকারি|private|ব্যাংক (পিএলসি|লিমিটেড)|bank (plc|limited)|গ্রুপ|group", re.I)
GOV_LINK = re.compile(r"^https?://([\w-]+\.)*(teletalk\.com\.bd|gov\.bd|mil\.bd|bb\.org\.bd)(/|$)", re.I)
SKIP_LINK = re.compile(r"/(category|tag|author|page|privacy|about|contact|wp-)", re.I)
MONTHS = {m: i for i, names in enumerate([
    ("jan", "জানুয়ারি"), ("feb", "ফেব্রুয়ারি"), ("mar", "মার্চ"), ("apr", "এপ্রিল"),
    ("may", "মে"), ("jun", "জুন"), ("jul", "জুলাই"), ("aug", "আগস্ট"),
    ("sep", "সেপ্টেম্বর"), ("oct", "অক্টোবর"), ("nov", "নভেম্বর"), ("dec", "ডিসেম্বর")], 1) for m in names}
DATE = r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9}|[\u0980-\u09ff]{2,12})[\s,]+(\d{4})"
DEADLINE = re.compile(r"(?:শেষ\s*(?:তারিখ|সময়)|আবেদনের শেষ|deadline|last date)[^0-9]{0,60}?" + DATE, re.I)


def get(url):
    req = Request(url, headers={"User-Agent": "Mozilla/5.0 (job feed; personal use)"})
    with urlopen(req, timeout=30) as r:
        return r.read().decode(r.headers.get_content_charset() or "utf-8", "replace")


def text_of(html):
    html = re.sub(r"(?is)<(script|style|nav|header|footer|aside)\b.*?</\1>", " ", html)
    text = unescape(re.sub(r"<[^>]+>", " ", html))
    return " ".join(text.replace("\u09af\u09bc", "\u09df").split())


def find_deadline(text):
    m = DEADLINE.search(text.translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")))
    if not m:
        return None
    day, word, year = m.groups()
    word = word.replace("\u09af\u09bc", "\u09df")
    month = MONTHS.get(word[:3].lower()) if word.isascii() else next(
        (n for k, n in MONTHS.items() if not k.isascii() and word.startswith(k.replace("\u09af\u09bc", "\u09df"))), None)
    try:
        return datetime(int(year), month, int(day), 23, 59, tzinfo=BD)
    except (TypeError, ValueError):
        return None


def circular_links(listing_url):
    host = urlparse(listing_url).netloc.replace("www.", "")
    found = []
    for href in re.findall(r'<a[^>]+href=["\']([^"\'#?]+)', get(listing_url)):
        url = urljoin(listing_url, href)
        path = urlparse(url).path
        if urlparse(url).netloc.replace("www.", "") != host or SKIP_LINK.search(path):
            continue
        if re.search(r"job|circular|niyog|-20\d\d", path, re.I) and url.rstrip("/") != listing_url.rstrip("/") and url not in found:
            found.append(url)
    return found[:MAX_PAGES]


def parse_page(name, listing, url):
    html = get(url)
    h1 = re.search(r"(?is)<h1[^>]*>(.*?)</h1>", html)
    title = text_of(h1.group(1)).split("|")[0].strip() if h1 else ""
    deadline = find_deadline(text_of(html))
    apply_url = next((u for u in re.findall(r'href=["\'](https?://[^"\']+)', html) if GOV_LINK.match(u)), "")
    # সরকারি আবেদন লিংক না থাকলে বাদ
    if not title or not apply_url or PRIVATE.search(title):
        return None
    if not deadline or deadline <= datetime.now(BD):
        return None
    return {
        "id": "ref-" + url.rstrip("/").rsplit("/", 1)[-1][:80],
        "title": title, "title_bn": title, "organization": title, "organization_bn": title,
        "category": "Government", "grade": "", "deadline": deadline.isoformat(), "status": "Live",
        "apply_url": apply_url, "details_url": url, "source_name": name, "source_url": listing,
    }


def extra_records(existing):
    """existing-এ থাকা (একই আবেদন সাইট + একই শেষ তারিখ) সার্কুলার আবার যোগ হয় না।"""
    def key(job):
        return (urlparse(job.get("apply_url") or "").netloc, str(job.get("deadline"))[:10])

    seen = {key(j) for j in existing}
    records = []
    for name, listing in SOURCES:
        count = 0
        try:
            for url in circular_links(listing):
                try:
                    job = parse_page(name, listing, url)
                except Exception as e:
                    print(f"WARNING: {url}: {e}")
                    continue
                if job and key(job) not in seen:
                    seen.add(key(job))
                    records.append(job)
                    count += 1
            print(f"{name}: {count} new")
        except Exception as e:
            print(f"WARNING: {name} unavailable: {e}")
    return records
