import difflib, html, os, sys
from pathlib import Path
import requests
from bs4 import BeautifulSoup

URL = "https://zd-lj.si/zdlj/index.php?option=com_content&view=article&id=954:zdravniki-zdravstvenega-doma-ljubljana-ki-se-opredeljujejo-nove-paciente&Itemid=2870&catid=151&lang=sl"
BOT_TOKEN = os.getenv("TG_BOT_TOKEN", "").strip()
CHAT_ID = os.getenv("TG_CHAT_ID", "").strip()
STATE_FILE = Path("last_state.txt")

TARGET_SECTIONS = (
    "zdravstveno varstvo odraslih",
    "zdravstveno varstvo šolskih otrok in mladine",
)

ALL_KNOWN_SECTIONS = (
    "zdravstveno varstvo odraslih",
    "zdravstveno varstvo predšolskih otrok",
    "zdravstveno varstvo šolskih otrok in mladine",
    "zdravstveno varstvo žensk",
    "zobozdravstveno varstvo odraslih",
    "zobozdravstveno varstvo otrok in mladine",
    "družinska medicina",
    "splošna medicina",
    "pediatrija",
    "ginekologija",
    "zobozdravstvo",
)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "sl-SI,sl;q=0.9,en-US;q=0.8,en;q=0.7",
}

def _match_section(line: str):
    low = " ".join(line.lower().split())
    if len(low) > 90:
        return None
    for sec in TARGET_SECTIONS:
        if low == sec or low.startswith((sec + " ", sec + ":", sec + " –", sec + " -")):
            return sec
    for sec in ALL_KNOWN_SECTIONS:
        if low == sec or low.startswith((sec + " ", sec + ":", sec + " –", sec + " -")):
            return sec
    return None

def fetch_article_text() -> str:
    r = requests.get(URL, headers=HEADERS, timeout=30)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    c = (
        soup.find(attrs={"itemprop": "articleBody"})
        or soup.find("div", class_="com-content-article__body")
        or soup.find("div", class_="item-page")
        or soup.find("main")
    )
    if not c:
        raise ValueError("Article body not found")
    for tag in c(["script", "style", "noscript"]):
        tag.decompose()
    for tr in c.find_all("tr"):
        cells = [" ".join(td.get_text(" ", strip=True).split()) for td in tr.find_all(["th", "td"])]
        cells = [x for x in cells if x]
        if cells:
            tr.replace_with(" | ".join(cells) + "\n")
    raw_lines = [" ".join(l.split()) for l in c.get_text("\n").splitlines() if l.strip()]
    filtered = []
    active = None
    for line in raw_lines:
        matched = _match_section(line)
        if matched is not None:
            if matched in TARGET_SECTIONS:
                if active != matched:
                    filtered.append(f"=== {line.upper()} ===")
                    active = matched
            else:
                active = None
            continue
        if active is not None:
            filtered.append(f"[{active}] {line}")
    if not filtered:
        raise ValueError("Target sections not found on page")
    return "\n".join(filtered)

def send_tg(text: str):
    r = requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
        json={"chat_id": CHAT_ID, "text": text[:4090], "parse_mode": "HTML", "disable_web_page_preview": True},
        timeout=20,
    )
    if not r.ok:
        raise RuntimeError(f"Telegram error: {r.text}")

def main() -> int:
    curr = fetch_article_text()
    prev = STATE_FILE.read_text("utf-8").strip() if STATE_FILE.exists() else ""
    if not prev:
        STATE_FILE.write_text(curr + "\n", "utf-8")
        send_tg(
            "✅ <b>Фильтр ZD Ljubljana обновлен и запущен!</b>\n\n"
            "Слежу за разделами:\n"
            "• <i>ZDRAVSTVENO VARSTVO ODRASLIH</i>\n"
            "• <i>ZDRAVSTVENO VARSTVO ŠOLSKIH OTROK IN MLADINE</i>\n\n"
            f"👉 <a href='{URL}'>Открыть страницу ZD Ljubljana</a>"
        )
        return 0
    if curr == prev:
        if os.getenv("FORCE_TEST", "false") == "true":
            send_tg("🛠 <b>Проверка связи:</b> фильтр работает, изменений в выбранных разделах пока нет.")
        return 0
    diff = [l for l in difflib.unified_diff(prev.splitlines(), curr.splitlines(), lineterm="", n=0) if not l.startswith(("---", "+++", "@@"))]
    added = [f"🟢 {html.escape(l[1:].strip())}" for l in diff if l.startswith("+") and not l[1:].strip().startswith("===")][:15]
    removed = [f"🔴 {html.escape(l[1:].strip())}" for l in diff if l.startswith("-") and not l[1:].strip().startswith("===")][:15]
    if not added and not removed:
        STATE_FILE.write_text(curr + "\n", "utf-8")
        return 0
    parts = ["🔔 <b>Обновление по врачам в ZD Ljubljana!</b>"]
    if added:
        parts.append("<b>Добавлено / Открыта запись:</b>\n" + "\n".join(added))
    if removed:
        parts.append("<b>Удалено / Закрыта запись:</b>\n" + "\n".join(removed))
    parts.append(f"👉 <a href='{URL}'>Открыть страницу ZD Ljubljana</a>")
    send_tg("\n\n".join(parts))
    STATE_FILE.write_text(curr + "\n", "utf-8")
    return 0

if __name__ == "__main__":
    sys.exit(main())
