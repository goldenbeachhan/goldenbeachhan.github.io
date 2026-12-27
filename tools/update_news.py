"""블로그·유튜브 새 글을 읽어 index.html의 '남천동 소식'을 갱신한다.

실행: python tools/update_news.py
- 블로그: 최신 글 6개 (매물 소개 글은 거래가 끝나도 남을 수 있어 뺀다)
- 유튜브: 최신 일반 영상 2개 (쇼츠 제외)
- 한쪽을 읽지 못하면 그쪽은 지금 내용을 그대로 둔다
"""
import html
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path

BLOG_ID = "hanmiq"
CHANNEL_ID = "UCSZF8xc4u2kHqgeO39x6TWg"
POSTS, VIDEOS = 6, 2
SKIP_CATEGORY = "매물"  # 이 말이 들어간 블로그 카테고리는 뺀다

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "index.html"
IMAGES = ROOT / "images"


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def clean(title):
    """앞의 이모지와 앞뒤의 [태그]를 떼어 낸다."""
    t = re.sub(r"\s+", " ", title).strip()
    t = re.sub(r"^[^\w\[(\"'“‘]+", "", t)
    short = re.sub(r"^\[[^\]]*\]\s*|\s*\[[^\]]*\]$", "", t).strip()
    return short or t


def blog_items():
    items = []
    for it in ET.fromstring(fetch(f"https://rss.blog.naver.com/{BLOG_ID}.xml")).iter("item"):
        if SKIP_CATEGORY in (it.findtext("category") or ""):
            continue
        no = re.search(r"/(\d+)", it.findtext("link") or "")
        title = clean(it.findtext("title") or "")
        if not no or not title:
            continue
        d = parsedate_to_datetime(it.findtext("pubDate"))
        items.append((d, no.group(1), title))
    if not items:
        raise ValueError("블로그 글이 하나도 없습니다")
    items.sort(reverse=True)
    return "\n".join(
        f'    <a href="https://blog.naver.com/{BLOG_ID}/{no}" target="_blank" rel="noopener">'
        f"<time>{d.year}.{d.month}.{d.day}</time>{html.escape(t)}</a>"
        for d, no, t in items[:POSTS]
    )


def video_items():
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
    # UULF로 시작하는 목록에는 쇼츠를 뺀 일반 영상만 들어 있다
    feed = fetch(f"https://www.youtube.com/feeds/videos.xml?playlist_id=UULF{CHANNEL_ID[2:]}")
    out = []
    for e in ET.fromstring(feed).findall("a:entry", ns)[:VIDEOS]:
        vid = e.findtext("yt:videoId", "", ns)
        title = clean(e.findtext("a:title", "", ns))
        if not re.fullmatch(r"[\w-]{11}", vid) or not title:
            raise ValueError("영상 정보가 이상합니다")
        img = IMAGES / f"video-{vid}.jpg"
        # 표지만 바꾼 경우도 따라가도록 매번 다시 받는다
        for size in ("maxresdefault", "hqdefault"):
            try:
                data = fetch(f"https://i.ytimg.com/vi/{vid}/{size}.jpg")
            except OSError:
                continue
            if not img.exists() or img.read_bytes() != data:
                img.write_bytes(data)
            break
        if not img.exists():
            raise ValueError("영상 표지를 받지 못했습니다")
        out.append(
            f'   <a href="https://www.youtube.com/watch?v={vid}" target="_blank" rel="noopener">'
            f'<img src="images/{img.name}" alt="" loading="lazy">{html.escape(title)}</a>'
        )
    if not out:
        raise ValueError("영상이 하나도 없습니다")
    return "\n".join(out)


def put(page, name, body):
    pat = re.compile(rf"(<!--{name}-->).*?([ ]*<!--/{name}-->)", re.S)
    if len(pat.findall(page)) != 1:
        sys.exit(f"index.html에서 <!--{name}--> 표시를 찾지 못했습니다")
    return pat.sub(lambda m: f"{m[1]}\n{body}\n{m[2]}", page)


def main():
    old = page = PAGE.read_bytes().decode("utf-8").replace("\r\n", "\n")
    for name, label, read in (("posts", "블로그", blog_items), ("videos", "유튜브", video_items)):
        try:
            body = read()
        except Exception as e:  # 한쪽이 막혀도 홈페이지는 그대로 열려야 한다
            print(f"::warning::{label}를 읽지 못해 지금 내용을 그대로 둡니다: {e}")
            continue
        page = put(page, name, body)
        print(f"{label} 읽기 완료")
    if page == old:
        print("바뀐 내용이 없습니다")
        return
    PAGE.write_bytes(page.encode("utf-8"))
    for f in IMAGES.glob("video-*.jpg"):
        if f.name not in page:
            f.unlink()
    print("index.html을 새 글로 갱신했습니다")


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
