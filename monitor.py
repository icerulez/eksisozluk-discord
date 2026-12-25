"""Ekşi Sözlük başlığındaki yeni entry'leri Discord webhook'una gönderir.

Kullanım:
  python monitor.py --dry-run   # Discord'a göndermeden son entry'leri gösterir
  python monitor.py             # yeni entry'leri Discord'a gönderir

Ortam değişkenleri:
  DISCORD_WEBHOOK_URL : Discord kanal webhook URL'si (zorunlu, --dry-run hariç)
  TOPIC_ID            : Takip edilecek başlık ID'si (varsayılan: 2593151)
  STATE_FILE          : Durum dosyası (varsayılan: state.json)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from eksiapi import EksiClient

TOPIC_ID_DEFAULT = 2593151
STATE_FILE_DEFAULT = "state.json"
DISCORD_CONTENT_LIMIT = 1900
EMBED_DESCRIPTION_LIMIT = 3900
SLEEP_BETWEEN_MESSAGES = 1.2


def log(message: str) -> None:
    print(message, flush=True)


def load_state(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_state(path: Path, state: dict) -> None:
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parse_created(value: str | None) -> str | None:
    if not value:
        return None
    try:
        # API: 2026-12-25T17:04:24.707 (timezone-naive, Turkey local time)
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            # Discord timestamp için UTC'ye çevir; Türkiye UTC+3.
            dt = dt.replace(tzinfo=timezone.utc) - timedelta(hours=3)
        return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
    except Exception:
        return None


def send_discord(webhook_url: str, payload: dict) -> None:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        webhook_url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "eksisozluk-discord-monitor/1.0"},
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        if response.status not in (200, 204):
            raise RuntimeError(f"Discord HTTP {response.status}")


def split_text(text: str, limit: int) -> list[str]:
    text = text.strip()
    if len(text) <= limit:
        return [text]
    chunks: list[str] = []
    while text:
        if len(text) <= limit:
            chunks.append(text)
            break
        cut = text.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = text.rfind(" ", 0, limit)
        if cut < limit // 2:
            cut = limit
        chunks.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    return chunks


def build_embeds(entry: dict, topic_title: str) -> list[dict]:
    author = (entry.get("Author") or {}).get("Nick") or "bilinmeyen yazar"
    content = (entry.get("Content") or "").strip()
    entry_id = entry.get("Id")
    url = f"https://eksisozluk.com/entry/{entry_id}"
    chunks = split_text(content, EMBED_DESCRIPTION_LIMIT)
    embeds: list[dict] = []

    for index, chunk in enumerate(chunks):
        suffix = f" ({index + 1}/{len(chunks)})" if len(chunks) > 1 else ""
        embed = {
            "description": chunk,
            "color": 0x2E7D32 if index == 0 else 0x555555,
            "footer": {"text": f"{topic_title} · entry #{entry_id}"},
        }
        if index == 0:
            embed["author"] = {"name": author}
            embed["title"] = f"entry #{entry_id}{suffix}"
            embed["url"] = url
            created = parse_created(entry.get("Created"))
            if created:
                embed["timestamp"] = created
        else:
            embed["title"] = f"entry #{entry_id} devam{suffix}"
        embeds.append(embed)
    return embeds


def post_entry(webhook_url: str, entry: dict, topic_title: str) -> None:
    embeds = build_embeds(entry, topic_title)
    for embed in embeds:
        payload = {
            "username": "Ekşi Sözlük",
            "allowed_mentions": {"parse": []},
            "embeds": [embed],
        }
        send_discord(webhook_url, payload)
        time.sleep(SLEEP_BETWEEN_MESSAGES)


def fetch_latest_page(client: EksiClient, topic_id: int) -> tuple[dict, list[dict], int]:
    first = client.topic_entries(topic_id, page=1)
    data = first.get("Data") if isinstance(first, dict) else None
    if not data:
        raise RuntimeError("API yanıtında Data yok")
    page_count = int(data.get("PageCount") or 1)
    latest = client.topic_entries(topic_id, page=page_count)
    latest_data = latest.get("Data") if isinstance(latest, dict) else None
    if not latest_data:
        raise RuntimeError("Son sayfa API yanıtında Data yok")
    entries = latest_data.get("Entries") or []
    entries = sorted(entries, key=lambda e: int(e.get("Id") or 0))
    return latest_data, entries, page_count


def collect_new_entries(client: EksiClient, topic_id: int, page_count: int, latest_entries: list[dict], last_id: int) -> list[dict]:
    """Son sayfadan geriye doğru, last_id'den büyük tüm entry'leri toplar."""
    by_id = {int(e.get("Id") or 0): e for e in latest_entries if int(e.get("Id") or 0) > last_id}
    page = page_count
    # Son sayfadaki en eski entry bile last_id'den büyükse önceki sayfalara bak.
    while page > 1:
        oldest_on_page = min((int(e.get("Id") or 0) for e in latest_entries), default=0)
        if oldest_on_page <= last_id:
            break
        page -= 1
        previous = client.topic_entries(topic_id, page=page)
        prev_data = previous.get("Data") if isinstance(previous, dict) else None
        if not prev_data:
            break
        prev_entries = prev_data.get("Entries") or []
        latest_entries = sorted(prev_entries, key=lambda e: int(e.get("Id") or 0))
        for entry in latest_entries:
            entry_id = int(entry.get("Id") or 0)
            if entry_id > last_id:
                by_id[entry_id] = entry
    return [by_id[key] for key in sorted(by_id)]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true", help="Discord'a göndermeden son entry'leri göster")
    parser.add_argument("--seed", action="store_true", help="Durumu en son entry'ye göre başlat, hiçbir şey gönderme")
    args = parser.parse_args()

    topic_id = int(os.environ.get("TOPIC_ID", TOPIC_ID_DEFAULT))
    state_path = Path(os.environ.get("STATE_FILE", STATE_FILE_DEFAULT))
    webhook_url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    state = load_state(state_path)
    last_id = int(state.get("last_entry_id") or 0)

    with EksiClient.anonymous() as client:
        topic_data, entries, page_count = fetch_latest_page(client, topic_id)
        topic_title = topic_data.get("Title") or f"başlık #{topic_id}"
        if not entries:
            log("Entry bulunamadı.")
            return 0

        max_id = max(int(e.get("Id") or 0) for e in entries)
        log(f"Başlık: {topic_title} | son sayfa: {topic_data.get('PageCount')} | son entry: #{max_id}")

        if args.dry_run:
            for entry in entries[-5:]:
                author = (entry.get("Author") or {}).get("Nick") or "?"
                content = (entry.get("Content") or "").replace("\n", " ")
                log(f"#{entry.get('Id')} | {author} | {content[:140]}")
            return 0

        if args.seed or not last_id:
            state["last_entry_id"] = max_id
            state["topic_id"] = topic_id
            state["topic_title"] = topic_title
            save_state(state_path, state)
            if args.seed:
                log(f"Durum tohumlandı: son entry #{max_id}. Bir şey gönderilmedi.")
                return 0
            if webhook_url:
                send_discord(
                    webhook_url,
                    {
                        "username": "Ekşi Sözlük",
                        "allowed_mentions": {"parse": []},
                        "embeds": [
                            {
                                "title": "Takip başladı",
                                "description": f"**{topic_title}** başlığı takip ediliyor.\nSon entry: #{max_id}\nBundan sonra yeni entry'ler bu kanala düşecek.",
                                "color": 0x2E7D32,
                                "footer": {"text": f"Başlık #{topic_id}"},
                            }
                        ],
                    },
                )
            log(f"İlk çalıştırma: son entry #{max_id} kaydedildi.")
            return 0

        if not webhook_url:
            log("HATA: DISCORD_WEBHOOK_URL tanımlı değil.")
            return 2

        new_entries = collect_new_entries(client, topic_id, page_count, entries, last_id)
        if not new_entries:
            log("Yeni entry yok.")
            return 0

        for entry in new_entries:
            post_entry(webhook_url, entry, topic_title)
            state["last_entry_id"] = int(entry.get("Id") or 0)
            state["topic_id"] = topic_id
            state["topic_title"] = topic_title
            save_state(state_path, state)
            log(f"Gönderildi: #{entry.get('Id')}")

        return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"HATA: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
