"""রেফারেন্স সাইটগুলো থেকে শুধু সরকারি চাকরির চলমান সার্কুলার সংগ্রহ।"""
import json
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
MAX_PAGES = 100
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


GOV_WORDS = re.compile(r"মন্ত্রণালয়|অধিদপ্তর|পরিদপ্তর|অধিদফতর|কমিশন|কর্পোরেশন|কর্তৃপক্ষ|জেলা প্রশাসক|সিভিল সার্জন|কর অঞ্চল|সচিবালয়|বোর্ড|বাহিনী|পুলিশ|বাংলাদেশ ব্যাংক|বিশ্ববিদ্যালয়|ইনস্টিটিউট|ministry|department|directorate|commission|authority|office|bank|army|navy|police", re.I)


def make(name, listing, url, title, text, apply_url, deadline=None, trusted=False):
    """একটি চলমান সরকারি সার্কুলার, নাহলে None।"""
    title = title.split("|")[0].strip()
    deadline = deadline or find_deadline(text)
    if not title or not deadline or deadline <= datetime.now(BD) or PRIVATE.search(title):
        return None
    if not (trusted or apply_url or GOV_WORDS.search(title)):
        return None
    digits = text.translate(str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789"))
    posts = re.search(r"শূন্যপদ\s*:\s*([\d,]+)", digits)
    return {
        "id": "ref-" + url.rstrip("/").rsplit("/", 1)[-1][:80],
        "title": title, "title_bn": title, "organization": title, "organization_bn": title,
        "category": "Government", "grade": "", "vacancy": posts.group(1) if posts else "",
        "deadline": deadline.isoformat(), "status": "Live",
        "apply_url": apply_url, "details_url": url, "source_name": name, "source_url": listing,
    }


def gov_link(html):
    return next((u for u in re.findall(r'href=["\'](https?://[^"\']+)', html) if GOV_LINK.match(u) and "/wp-" not in u), "")


def from_cards(name, listing):
    """তালিকার পাতা থেকেই (govtjobs.bd ও biddabari ধরনের)।"""
    html = get(listing)
    for block in re.split(r"(?i)(?=<h3)", html)[1:]:
        m = re.search(r'(?is)^<h3[^>]*>.*?<a[^>]+href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', block)
        if m:
            block = block[:4000]
            yield make(name, listing, urljoin(listing, m.group(1)), text_of(m.group(2)), text_of(block),
                       gov_link(block), trusted="govtjobs" in listing)
    pages = [html]
    if "biddabari" in listing:
        for n in (2, 3, 4):
            try:
                pages.append(get(f"{listing}?page={n}"))
            except Exception:
                break
    for page in pages:
        for href, inner in re.findall(r'(?is)<a[^>]+href=["\']([^"\']*/job-circular-details/[^"\']+)["\'][^>]*>(.*?)</a>', page):
            text = text_of(inner)
            yield make(name, listing, urljoin(listing, href), text.split("Deadline")[0], text, "")


def from_wordpress(name, listing):
    """WordPress সাইটের শেষ ১০০টি পোস্ট।"""
    root = "{0.scheme}://{0.netloc}".format(urlparse(listing))
    posts = json.loads(get(root + "/wp-json/wp/v2/posts?per_page=100&_fields=link,title,content"))
    for p in posts:
        body = p["content"]["rendered"]
        yield make(name, listing, p["link"], text_of(p["title"]["rendered"]), text_of(body),
                   gov_link(body), trusted="govtjobs" in listing)


def from_pages(name, listing):
    for url in circular_links(listing):
        try:
            html = get(url)
        except Exception as e:
            print(f"WARNING: {url}: {e}")
            continue
        h1 = re.search(r"(?is)<h1[^>]*>(.*?)</h1>", html)
        if h1:
            yield make(name, listing, url, text_of(h1.group(1)), text_of(html), gov_link(html),
                       trusted="govtjobs" in listing)


def extra_records(existing):
    """আগে থেকে থাকা সার্কুলার আবার যোগ হয় না।"""
    def keys(job):
        yield str(job.get("details_url") or job.get("id")).rstrip("/")
        host = urlparse(job.get("apply_url") or "").netloc
        if host.endswith(".teletalk.com.bd"):
            yield host + str(job.get("deadline"))[:10]

    seen = {k for j in existing for k in keys(j)}
    records = []
    for name, listing in SOURCES:
        for method in (from_cards, from_wordpress, from_pages):
            if method is from_wordpress and "biddabari" in listing:
                continue
            found = added = 0
            try:
                for job in method(name, listing):
                    if not job:
                        continue
                    found += 1
                    k = list(keys(job))
                    if not seen.intersection(k):
                        seen.update(k)
                        records.append(job)
                        added += 1
                print(f"{name} [{method.__name__}]: {found} live, {added} new")
            except Exception as e:
                print(f"WARNING: {name} [{method.__name__}]: {e}")
    return records
