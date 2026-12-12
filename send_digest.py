import os
import sys
import time
import zoneinfo
from datetime import datetime
import requests
from config import TELEGRAM_BOT_TOKEN
from database import init_db, mark_news_sent
from rss_fetcher import fetch_curated_digest_candidates
from ai_mentor import AIMentor

# Чат пользователя и токен
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "1057904544")
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", TELEGRAM_BOT_TOKEN or "9155029014:AAETCDEMtlkKdMc0QSENk71KnWF_1Z6J2wc")


def resolve_digest_mode() -> str:
    """Определяет режим дайджеста: morning (утро) или evening (вечер)."""
    if "--morning" in sys.argv:
        return "morning"
    if "--evening" in sys.argv:
        return "evening"

    env_mode = os.getenv("DIGEST_MODE", "auto").strip().lower()
    if env_mode in ("morning", "evening"):
        return env_mode

    tz = zoneinfo.ZoneInfo("Etc/GMT-6")
    current_hour = datetime.now(tz).hour
    return "morning" if current_hour < 13 else "evening"


def send_telegram_message(text: str) -> bool:
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": CHAT_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True
    }
    try:
        r = requests.post(url, json=payload, timeout=10)
        return r.status_code == 200 and r.json().get("ok", False)
    except Exception as e:
        print(f"[Send] Ошибка отправки в Telegram: {e}")
        return False


def run_digest(mode: str = None):
    init_db()
    mentor = AIMentor()
    mode = mode or resolve_digest_mode()

    if mode == "morning":
        pillars = [
            ("ai_fun", "🧪 Эксперименты и фишки ИИ"),
            ("ai_news", "🤖 Новости нейросетей"),
            ("tech", "📱 Гаджеты, ОС и сервисы"),
            ("world", "🌍 Громкое в мире IT"),
            ("cases", "⚡ Интересное и кейсы")
        ]
        target_count = 5
        header_label = "🌅 Утренний лёгкий дайджест"
    else:
        pillars = [
            ("ai_practice", "🧠 Нейронки и скиллы на практике"),
            ("free_tools", "💸 Бесплатные тулзы и Open-Source"),
            ("vpn_sec", "🛡️ Практический VPN и безопасность"),
            ("dev_skills", "🚀 Развитие и практика в IT")
        ]
        target_count = 4
        header_label = "🌆 Вечерний практический дайджест"

    print(f"[Digest] Режим: {mode}. Сбор кандидатов...")
    candidates = fetch_curated_digest_candidates(mode=mode)

    sent_count = 0
    seen_in_run = set()
    remaining_pool = []

    for pillar_key, pillar_label in pillars:
        articles = candidates.get(pillar_key, [])
        found_for_pillar = False
        for idx, art in enumerate(articles[:5]):
            if art["link"] in seen_in_run:
                continue
            seen_in_run.add(art["link"])

            print(f"[Digest] Обработка ({pillar_label}): {art['title']}")
            card_text = mentor.process_article(art, mode=mode)
            if card_text:
                if send_telegram_message(card_text):
                    mark_news_sent(art["link"], art["title"])
                    sent_count += 1
                    found_for_pillar = True
                    time.sleep(1)
                    break
            else:
                mark_news_sent(art["link"], art["title"])

        if not found_for_pillar and len(articles) > 5:
            remaining_pool.extend(articles[5:])

    # Добираем до целевого количества из резервного пула, если в каких-то рубриках всё отфильтровалось
    if sent_count < target_count:
        for art in remaining_pool:
            if sent_count >= target_count:
                break
            if art["link"] in seen_in_run:
                continue
            seen_in_run.add(art["link"])

            card_text = mentor.process_article(art, mode=mode)
            if card_text:
                if send_telegram_message(card_text):
                    mark_news_sent(art["link"], art["title"])
                    sent_count += 1
                    time.sleep(1)
            else:
                mark_news_sent(art["link"], art["title"])

    print(f"[Digest] Завершено ({mode}). Отправлено {sent_count}/{target_count} тем.")
    if sent_count > 0:
        if mode == "morning":
            footer = (
                f"☕ <b>{header_label} ({sent_count}/{target_count})!</b>\n"
                "Лёгкая подборка под кофе, чтобы быть в теме. Хорошего дня!"
            )
        else:
            footer = (
                f"🛠️ <b>{header_label} ({sent_count}/{target_count})!</b>\n"
                "Сохраняй полезные тулзы и тестируй готовые промпты на практике!"
            )
        send_telegram_message(footer)


if __name__ == "__main__":
    run_digest()
