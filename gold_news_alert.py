import html
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

FEED_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
TZ_TH = timezone(timedelta(hours=7))


def fetch_usd_red_news(retries: int = 2):
    """Fetch USD High-Impact (Red Folder) events for this week in Thailand time."""
    last_err = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(
                FEED_URL,
                headers={"User-Agent": "Mozilla/5.0 (compatible; GoldNewsBot/1.0)"},
            )
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            break
        except Exception as exc:
            last_err = exc
            if attempt < retries:
                time.sleep(3)
            else:
                raise RuntimeError(f"Failed to fetch calendar feed: {last_err}") from last_err

    events = []
    for item in data:
        if item.get("country") == "USD" and item.get("impact") == "High":
            dt_th = datetime.fromisoformat(item["date"]).astimezone(TZ_TH)
            events.append({
                "title": item.get("title", "USD High Impact"),
                "time_th": dt_th,
                "forecast": item.get("forecast") or "-",
                "previous": item.get("previous") or "-",
            })
    return sorted(events, key=lambda x: x["time_th"])


def send_telegram(message: str):
    """Send an HTML-formatted message to Telegram using environment secrets."""
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = urllib.parse.urlencode({
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "HTML",
    }).encode("utf-8")

    req = urllib.request.Request(url, data=payload, method="POST")
    with urllib.request.urlopen(req, timeout=15) as resp:
        if resp.status != 200:
            raise RuntimeError(f"Telegram API error: HTTP {resp.status}")


def format_morning_message(events, now_th):
    today_events = [e for e in events if e["time_th"].date() == now_th.date()]
    date_str = now_th.strftime("%d/%m/%Y")

    if not today_events:
        return (
            f"🟢 <b>สรุปข่าวทองคำ ({date_str})</b>\n"
            f"วันนี้ไม่มีข่าวกล่องแดง USD ค่ะ เทรดตามระบบได้ตามปกติ"
        )

    lines = [f"🔴 <b>ข่าวกล่องแดง USD วันนี้ ({date_str})</b>\n"]
    for e in today_events:
        t_str = e["time_th"].strftime("%H:%M")
        no_start = (e["time_th"] - timedelta(minutes=30)).strftime("%H:%M")
        no_end = (e["time_th"] + timedelta(minutes=30)).strftime("%H:%M")
        title = html.escape(e["title"])
        lines.append(
            f"⏰ <b>{t_str} น.</b> — {title}\n"
            f"   • คาดการณ์: {html.escape(e['forecast'])} | ก่อนหน้า: {html.escape(e['previous'])}\n"
            f"   • ⛔ งดเข้าไม้: <b>{no_start}–{no_end} น.</b>\n"
        )
    return "\n".join(lines)


def format_pre_news_message(events, now_th):
    upcoming = []
    for e in events:
        mins_left = (e["time_th"] - now_th).total_seconds() / 60
        if 30 <= mins_left < 45:
            upcoming.append((e, int(round(mins_left))))

    if not upcoming:
        return None

    lines = ["⚠️ <b>เตือนก่อนข่าวกล่องแดง USD (งดเข้าไม้!)</b>\n"]
    for e, mins_left in upcoming:
        t_str = e["time_th"].strftime("%H:%M")
        title = html.escape(e["title"])
        lines.append(
            f"🔴 <b>{title}</b>\n"
            f"   • ออกเวลา: <b>{t_str} น.</b> (อีก ~{mins_left} นาที)\n"
            f"   • คาดการณ์: {html.escape(e['forecast'])} | ก่อนหน้า: {html.escape(e['previous'])}\n"
        )
    lines.append("💡 <i>แนะนำ: หลีกเลี่ยงการเปิดไม้ใหม่ หรือเช็ก SL/BE ไม้ที่ถืออยู่ค่ะ</i>")
    return "\n".join(lines)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "morning"
    now_th = datetime.now(TZ_TH)

    if mode == "test":
        send_telegram(
            f"✅ <b>ทดสอบการเชื่อมต่อสำเร็จ</b>\n"
            f"บอทแจ้งเตือนข่าวกล่องแดงทองคำพร้อมใช้งานแล้วค่ะ ({now_th.strftime('%d/%m/%Y %H:%M')} น.)"
        )
        print("Test message sent.")
        return

    events = fetch_usd_red_news()

    if mode == "morning":
        msg = format_morning_message(events, now_th)
        send_telegram(msg)
        print("Morning summary sent.")
    elif mode == "pre_news":
        msg = format_pre_news_message(events, now_th)
        if msg:
            send_telegram(msg)
            print("Pre-news alert sent.")
        else:
            print("No USD high-impact news in the next 30-45 minutes.")
    else:
        raise ValueError(f"Unknown mode: {mode}. Use 'morning', 'pre_news', or 'test'.")


if __name__ == "__main__":
    main()
