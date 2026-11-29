import difflib, html, os, sys
from pathlib import Path
import requests
from bs4 import BeautifulSoup

URL = "https://zd-lj.si/zdlj/index.php?option=com_content&view=article&id=954:zdravniki-zdravstvenega-doma-ljubljana-ki-se-opredeljujejo-nove-paciente&Itemid=2870&catid=151&lang=sl"
BOT_TOKEN = os.getenv("TG_BOT_TOKEN", "").strip()
CHAT_ID = os.getenv("TG_CHAT_ID", "").strip()
STATE_FILE = Path("last_state.txt")
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0.0.0 Safari/537.36"}

def fetch_article_text():
    r = requests.get(URL, headers=HEADERS, timeout=30)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    c = soup.find(attrs={"itemprop": "articleBody"}) or soup.find("div", class_="com-content-article__body") or soup.find("div", class_="item-page") or soup.find("main")
    if not c:
        raise ValueError("Article body not found")
    for tag in c(["script", "style", "noscript"]):
        tag.decompose()
    for tr in c.find_all("tr"):
        cells = [" ".join(td.get_text(" ", strip=True).split()) for td in tr.find_all(["th", "td"])]
        cells = [x for x in cells if x]
        if cells:
            tr.replace_with(" | ".join(cells) + "\n")
    return "\n".join(" ".join(l.split()) for l in c.get_text("\n").splitlines() if l.strip())

def send_tg(text):
    r = requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json={"chat_id": CHAT_ID, "text": text[:4090], "parse_mode": "HTML", "disable_web_page_preview": True}, timeout=20)
    if not r.ok:
        raise RuntimeError(f"Telegram error: {r.text}")

def main():
    curr = fetch_article_text()
    prev = STATE_FILE.read_text("utf-8").strip() if STATE_FILE.exists() else ""
    if not prev:
        STATE_FILE.write_text(curr + "\n", "utf-8")
        send_tg(f"✅ <b>Бот мониторинга ZD Ljubljana успешно запущен!</b>\n\nТекущий список врачей сохранен. Я буду проверять страницу каждые 15 минут и сразу напишу при изменениях.\n\n👉 <a href='{URL}'>Открыть страницу ZD Ljubljana</a>")
        return 0
    if curr == prev:
        if os.getenv("FORCE_TEST", "false") == "true":
            send_tg("🛠 <b>Проверка связи:</b> бот работает штатно, изменений на сайте пока нет.")
        return 0
    diff = [l for l in difflib.unified_diff(prev.splitlines(), curr.splitlines(), lineterm="", n=1) if not l.startswith(("---", "+++", "@@"))]
    added = [f"🟢 {html.escape(l[1:].strip())}" for l in diff if l.startswith("+")][:15]
    removed = [f"🔴 {html.escape(l[1:].strip())}" for l in diff if l.startswith("-")][:15]
    parts = ["🔔 <b>Обновился список врачей в ZD Ljubljana!</b>"]
    if added: parts.append("<b>Добавлено / Открыта запись:</b>\n" + "\n".join(added))
    if removed: parts.append("<b>Удалено / Закрыта запись:</b>\n" + "\n".join(removed))
    parts.append(f"👉 <a href='{URL}'>Открыть страницу ZD Ljubljana</a>")
    send_tg("\n\n".join(parts))
    STATE_FILE.write_text(curr + "\n", "utf-8")
    return 0

if __name__ == "__main__":
    sys.exit(main())
