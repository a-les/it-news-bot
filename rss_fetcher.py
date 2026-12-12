import re
import requests
import feedparser
from typing import List, Dict, Any
from config import HTTP_PROXY, HTTPS_PROXY
from database import is_news_sent

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
}

PROXIES = {}
if HTTPS_PROXY or HTTP_PROXY:
    p = HTTPS_PROXY or HTTP_PROXY
    PROXIES = {"http": p, "https": p}


def clean_html(raw_html: str) -> str:
    if not raw_html:
        return ""
    clean = re.sub(r"<[^>]+>", " ", raw_html)
    clean = re.sub(r"\s+", " ", clean).strip()
    return clean


def get_session(use_proxy: bool = False) -> requests.Session:
    session = requests.Session()
    if use_proxy and PROXIES:
        session.proxies.update(PROXIES)
    else:
        session.trust_env = False
    return session


def fetch_hn_top(min_points: int = 150) -> List[Dict[str, Any]]:
    """Получает популярные мировые IT-новости из Hacker News."""
    url = f"https://hn.algolia.com/api/v1/search?tags=front_page&numericFilters=points>{min_points}"
    articles = []
    try:
        session = get_session(use_proxy=True)
        resp = session.get(url, headers=HEADERS, timeout=7)
        if resp.status_code == 200:
            hits = resp.json().get("hits", [])
            for h in hits:
                title = h.get("title")
                link = h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}"
                points = h.get("points", 0)
                comments = h.get("num_comments", 0)

                if not title or not link or is_news_sent(link):
                    continue

                summary = f"Популярный пост на Hacker News (Рейтинг: {points} pts, комментариев: {comments}). Первоисточник: {link}"
                articles.append({
                    "title": title,
                    "link": link,
                    "summary": summary,
                    "source": f"Hacker News ({points} pts)",
                    "category": "🌍 Громкое в мире IT"
                })
    except Exception as e:
        print(f"[Curator] Ошибка загрузки Hacker News Top: {e}")
    return articles


def fetch_github_trending() -> List[Dict[str, Any]]:
    """Парсит ежедневный топ репозиториев с GitHub Trending."""
    url = "https://github.com/trending?since=daily"
    articles = []
    try:
        session = get_session(use_proxy=False)
        resp = session.get(url, headers=HEADERS, timeout=8)
        if resp.status_code == 200:
            blocks = resp.text.split('<article class="Box-row">')[1:]
            for b in blocks[:15]:
                m_repo = re.search(r'<h2[^>]*>.*?href="/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)"', b, re.S)
                if not m_repo:
                    continue
                repo = m_repo.group(1)
                link = f"https://github.com/{repo}"
                if is_news_sent(link):
                    continue

                m_desc = re.search(r'<p class="col-9 color-fg-muted my-1 pr-4">(.*?)</p>', b, re.S)
                desc = clean_html(m_desc.group(1)) if m_desc else "Популярный open-source проект в трендах GitHub."
                m_lang = re.search(r'itemprop="programmingLanguage">(.*?)</span>', b)
                lang = m_lang.group(1).strip() if m_lang else "Open Source"

                articles.append({
                    "title": f"GitHub Trending: {repo} ({lang})",
                    "link": link,
                    "summary": f"Open-source репозиторий {repo} на {lang}. Описание: {desc}",
                    "source": "GitHub Trending",
                    "category": "💸 Бесплатный Open-Source"
                })
    except Exception as e:
        print(f"[Curator] Ошибка загрузки GitHub Trending: {e}")
    return articles


def fetch_feed_articles(
    feed_url: str,
    source_name: str,
    category_name: str,
    use_proxy: bool = False,
    limit: int = 8
) -> List[Dict[str, Any]]:
    """Парсит указанную RSS-ленту."""
    articles = []
    try:
        session = get_session(use_proxy=use_proxy)
        resp = session.get(feed_url, headers=HEADERS, timeout=8)
        if resp.status_code == 200:
            parsed = feedparser.parse(resp.text)
            for entry in parsed.entries:
                link = getattr(entry, "link", "").strip()
                title = getattr(entry, "title", "").strip()
                summary = getattr(entry, "summary", "") or getattr(entry, "description", "")

                if not link or not title or is_news_sent(link):
                    continue

                clean_desc = clean_html(summary)[:1500]
                articles.append({
                    "title": title,
                    "link": link,
                    "summary": clean_desc,
                    "source": source_name,
                    "category": category_name
                })
                if len(articles) >= limit:
                    break
    except Exception as e:
        print(f"[Curator] Ошибка загрузки {source_name}: {e}")
    return articles


def fetch_morning_candidates() -> Dict[str, List[Dict[str, Any]]]:
    """
    Утренний выпуск (5 лёгких и интересных новостей под кофе):
    1. ai_fun: Эксперименты и необычные тесты ИИ
    2. ai_news: Новости и новые фичи нейросетей
    3. tech: Гаджеты, ОС (Android/iOS) и сервисы
    4. world: Громкие события в IT
    5. cases: Интересные IT-истории и кейсы
    """
    candidates = {
        "ai_fun": [],
        "ai_news": [],
        "tech": [],
        "world": [],
        "cases": []
    }

    candidates["ai_fun"].extend(fetch_feed_articles(
        "https://arstechnica.com/ai/feed/",
        "Ars Technica AI",
        "🧪 Эксперименты и ИИ",
        use_proxy=True,
        limit=6
    ))
    candidates["ai_fun"].extend(fetch_feed_articles(
        "https://tproger.ru/feed/",
        "Tproger",
        "🧪 ИИ и Кейсы",
        use_proxy=False,
        limit=5
    ))

    candidates["ai_news"].extend(fetch_feed_articles(
        "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
        "The Verge AI",
        "🤖 Новости нейросетей",
        use_proxy=True,
        limit=5
    ))
    candidates["ai_news"].extend(fetch_feed_articles(
        "https://habr.com/ru/rss/hub/artificial_intelligence/top/daily/?fl=ru",
        "Хабр ИИ",
        "🤖 Новости нейросетей",
        use_proxy=False,
        limit=5
    ))

    candidates["tech"].extend(fetch_feed_articles(
        "https://www.ixbt.com/export/news.rss",
        "iXBT.com",
        "📱 Гаджеты, ОС и Сервисы",
        use_proxy=False,
        limit=8
    ))
    candidates["tech"].extend(fetch_feed_articles(
        "https://habr.com/ru/rss/news/top/daily/?fl=ru",
        "Хабр Новости",
        "📱 Технологии и Сервисы",
        use_proxy=False,
        limit=6
    ))

    candidates["world"].extend(fetch_hn_top(min_points=150)[:6])
    candidates["world"].extend(fetch_feed_articles(
        "https://habr.com/ru/rss/news/top/daily/?fl=ru",
        "Хабр Новости",
        "🌍 Громкое в мире IT",
        use_proxy=False,
        limit=5
    ))

    candidates["cases"].extend(fetch_feed_articles(
        "https://tproger.ru/feed/",
        "Tproger",
        "⚡ Интересное в IT",
        use_proxy=False,
        limit=6
    ))
    candidates["cases"].extend(fetch_feed_articles(
        "https://habr.com/ru/rss/articles/top/daily/?fl=ru",
        "Хабр Лучшее",
        "⚡ Интересное в IT",
        use_proxy=False,
        limit=5
    ))

    return candidates


def fetch_evening_candidates() -> Dict[str, List[Dict[str, Any]]]:
    """
    Вечерний выпуск (4 практичных материала от «препода-практика»):
    1. ai_practice: Новые фичи в нейронках, скиллы, агенты, промптинг
    2. free_tools: Бесплатные/дешёвые инструменты и Open-Source
    3. vpn_sec: Практичный VPN, сети и кибербезопасность
    4. dev_skills: Скиллы, разработка и развитие в IT
    """
    candidates = {
        "ai_practice": [],
        "free_tools": [],
        "vpn_sec": [],
        "dev_skills": []
    }

    candidates["ai_practice"].extend(fetch_feed_articles(
        "https://simonwillison.net/atom/everything/",
        "Simon Willison AI",
        "🧠 Нейронки и Агенты на практике",
        use_proxy=True,
        limit=6
    ))
    candidates["ai_practice"].extend(fetch_feed_articles(
        "https://dev.to/feed/tag/ai",
        "Dev.to AI",
        "🧠 Практика ИИ и Скиллы",
        use_proxy=False,
        limit=6
    ))
    candidates["ai_practice"].extend(fetch_feed_articles(
        "https://habr.com/ru/rss/hub/artificial_intelligence/top/daily/?fl=ru",
        "Хабр ИИ",
        "🧠 Нейронки на практике",
        use_proxy=False,
        limit=5
    ))

    candidates["free_tools"].extend(fetch_github_trending()[:7])
    candidates["free_tools"].extend(fetch_feed_articles(
        "https://dev.to/feed/tag/opensource",
        "Dev.to Open Source",
        "💸 Бесплатные тулзы и Open-Source",
        use_proxy=False,
        limit=5
    ))
    candidates["free_tools"].extend(fetch_feed_articles(
        "https://habr.com/ru/rss/hub/programming/top/daily/?fl=ru",
        "Хабр Разработка",
        "💸 Инструменты и Разработка",
        use_proxy=False,
        limit=5
    ))

    candidates["vpn_sec"].extend(fetch_feed_articles(
        "https://habr.com/ru/rss/hub/network_technologies/top/daily/?fl=ru",
        "Хабр Сети и VPN",
        "🌐 Практика VPN и Сетей",
        use_proxy=False,
        limit=5
    ))
    candidates["vpn_sec"].extend(fetch_feed_articles(
        "https://feeds.feedburner.com/TheHackersNews",
        "The Hacker News",
        "🛡️ Кибербезопасность",
        use_proxy=True,
        limit=4
    ))
    candidates["vpn_sec"].extend(fetch_feed_articles(
        "https://www.bleepingcomputer.com/feed/",
        "BleepingComputer",
        "🛡️ Безопасность и Кейсы",
        use_proxy=True,
        limit=4
    ))

    candidates["dev_skills"].extend(fetch_feed_articles(
        "https://tproger.ru/feed/",
        "Tproger",
        "🚀 Развитие и Практика в IT",
        use_proxy=False,
        limit=6
    ))
    candidates["dev_skills"].extend(fetch_feed_articles(
        "https://habr.com/ru/rss/articles/top/daily/?fl=ru",
        "Хабр Лучшее",
        "🚀 Опыт и Инженерия",
        use_proxy=False,
        limit=5
    ))
    candidates["dev_skills"].extend(fetch_feed_articles(
        "https://habr.com/ru/rss/hub/devops/top/daily/?fl=ru",
        "Хабр DevOps",
        "🚀 Инфраструктура и Автоматизация",
        use_proxy=False,
        limit=4
    ))

    return candidates


def fetch_curated_digest_candidates(mode: str = "evening") -> Dict[str, List[Dict[str, Any]]]:
    """Возвращает кандидатов в зависимости от режима ('morning' или 'evening')."""
    if mode == "morning":
        return fetch_morning_candidates()
    return fetch_evening_candidates()
