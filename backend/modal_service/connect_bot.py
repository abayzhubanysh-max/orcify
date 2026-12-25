"""Жария Telegram-ботты қосатын терезе: ``python modal_service/connect_bot.py``.

Токенді иесі өзі енгізеді. Ол дискіге жазылмайды және экранға шықпайды: Telegram-да
тексеріліп, Modal-дың құпия қоймасына сақталады, содан кейін шлюз қайта жарияланады.
"""

from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import sys
import threading
import tkinter as tk
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from tkinter import ttk

BACKEND = Path(__file__).resolve().parents[1]
SECRET = "orcify-telegram"
LOCAL_APPS = ("http://127.0.0.1:5174", "http://127.0.0.1:8000")


class Refused(Exception):
    """Терезеде көрсетілетін түсінікті себеп."""


def fetch(url: str, timeout: float) -> dict[str, object]:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as reply:
            return json.load(reply)
    except urllib.error.HTTPError as exc:
        return json.load(exc)


def telegram(token: str, method: str) -> dict[str, object]:
    try:
        reply = fetch(f"https://api.telegram.org/bot{token}/{method}", 15)
    except (OSError, ValueError):
        # Бастапқы қатенің мәтінінде токені бар URL болуы мүмкін, сондықтан ол тасталады.
        raise Refused("Telegram серверіне қосылу мүмкін болмады. Интернетті тексеріп, қайталаңыз.") from None
    if not reply.get("ok"):
        raise Refused("Telegram бұл токенді қабылдамады. BotFather берген токенді толық көшіріңіз.")
    return reply["result"]  # type: ignore[return-value]


def local_bots() -> set[str]:
    """Осы компьютерде жұмыс істеп тұрған боттар: олардың токені екі жерде қатар жұмыс істей алмайды."""
    names = set()
    for base in LOCAL_APPS:
        try:
            names.add(str(fetch(base + "/api/telegram/status", 3).get("bot_username") or "").lower())
        except (OSError, ValueError):
            continue
    return names - {""}


def token_in(text: str) -> str:
    """BotFather хабарламасы тұтас көшірілсе де, ішінен токеннің өзі алынады."""
    found = re.search(r"\d{6,}:[A-Za-z0-9_-]{30,}", text)
    return found.group() if found else text.strip()


def is_paste(keycode: int, keysym: str) -> bool:
    """Қазақша не орысша пернетақтада Tk Ctrl+V-ны танымайды: оны V пернесінің коды бойынша табамыз."""
    return keycode == 86 and keysym.lower() != "v"


def check(token: str) -> str:
    if not token:
        raise Refused("Өріс бос. Токенді BotFather-ден көшіріп, «Токенді қою» батырмасын басыңыз.")
    if not re.fullmatch(r"\d+:[A-Za-z0-9_-]{25,}", token):
        raise Refused("Токен толық емес. Ол 123456789:ABC… түрінде болады.")
    name = str(telegram(token, "getMe")["username"])
    if name.lower() in local_bots():
        raise Refused(f"@{name} — осы компьютердегі жеке ботыңыз. Сайт үшін BotFather-де жаңа бот ашыңыз (/newbot).")
    hook = str(telegram(token, "getWebhookInfo").get("url") or "")
    if hook and not re.search(r"--orcify-site\.[a-z0-9.-]*modal\.run/", hook):
        raise Refused(f"@{name} басқа серверге қосылған. Ол өзгертілмеді, жаңа бот ашыңыз.")
    return name


def publish(token: str) -> None:
    import modal

    modal.Secret.objects.delete(SECRET, allow_missing=True)
    modal.Secret.objects.create(SECRET, {"TELEGRAM_BOT_API_KEY": token})
    done = subprocess.run(
        [sys.executable, "-m", "modal", "deploy", "modal_service/service.py"],
        cwd=BACKEND, env={**os.environ, "PYTHONUTF8": "1"}, capture_output=True, timeout=600,
    )
    if done.returncode:
        raise Refused("Modal-ға жариялау аяқталмады. Осы терезеде қайта басып көріңіз.")
    status = json.loads(modal.Function.from_name("orcify", "bot").remote())
    if not status["connected"]:
        raise Refused(f"Бот шлюзге байланбады ({status['error'] or 'белгісіз себеп'}). Қайта басып көріңіз.")


def window() -> None:
    root = tk.Tk()
    root.title("Orcify · Жария Telegram-бот")
    root.configure(bg="white")
    root.resizable(False, False)
    root.option_add("*Font", "{Segoe UI} 11")
    frame = tk.Frame(root, bg="white", padx=28, pady=24)
    frame.pack()

    def label(text: str, **options: object) -> tk.Label:
        item = tk.Label(frame, text=text, bg="white", justify="left", anchor="w", wraplength=500, **options)  # type: ignore[arg-type]
        item.pack(fill="x", pady=5)
        return item

    label("Сайтқа ашық бот қосу", font=("Segoe UI", 17, "bold"), fg="#102b49")
    label("1. @BotFather ашып, /newbot жіберіңіз. Ботқа ат және bot деп аяқталатын мекенжай беріңіз.", fg="#29455f")
    link = label("@BotFather ашу ↗", fg="#0068b5", cursor="hand2")
    link.bind("<Button-1>", lambda _: webbrowser.open("https://t.me/BotFather"))
    label("2. BotFather берген токенді көшіріп, «Токенді қою» батырмасын басыңыз.", fg="#29455f")
    box = ttk.Entry(frame, show="•", width=50, font=("Consolas", 12))
    box.pack(fill="x", pady=8, ipady=5)
    box.focus_set()

    def paste() -> None:
        if str(box["state"]) == "disabled":
            return
        try:
            text = token_in(root.clipboard_get())
        except tk.TclError:  # буферде мәтін жоқ
            text = ""
        box.delete(0, "end")
        box.insert(0, text)

    def keys(event: tk.Event) -> str | None:  # type: ignore[type-arg]
        if not is_paste(event.keycode, event.keysym):
            return None
        paste()
        return "break"

    box.bind("<Control-KeyPress>", keys)
    tk.Button(frame, text="Токенді қою", bg="#e6eefc", fg="#102b49", relief="flat", padx=20, pady=6, cursor="hand2",
              command=paste).pack(anchor="w", pady=(0, 6))
    note = label("Токен тек Telegram мен сіздің Modal аккаунтыңызға жіберіледі, бұл компьютерде сақталмайды.", fg="#405d71")
    events: queue.Queue[tuple[str, str]] = queue.Queue()

    def work(token: str) -> None:
        try:
            name = check(token)
            events.put(("step", f"@{name} табылды. Modal-ға қосылуда, бір минуттай күтіңіз…"))
            publish(token)
            events.put(("done", name))
        except Refused as exc:
            events.put(("error", str(exc)))
        except Exception as exc:  # терезе үнсіз қатып қалмауы керек; мәтіні емес, түрі көрсетіледі
            events.put(("error", f"Күтпеген қате: {type(exc).__name__}. Қайта басып көріңіз."))

    def submit() -> None:
        token = token_in(box.get())
        action.config(state="disabled")
        box.config(state="disabled")
        note.config(text="Telegram-да тексерілуде…", fg="#405d71")
        threading.Thread(target=work, args=(token,), daemon=True).start()
        root.after(150, listen)

    def listen() -> None:
        try:
            kind, text = events.get_nowait()
        except queue.Empty:
            root.after(150, listen)
            return
        if kind == "step":
            note.config(text=text)
            root.after(150, listen)
        elif kind == "error":
            note.config(text=text, fg="#a13726")
            box.config(state="normal")
            action.config(state="normal")
            box.focus_set()
        else:
            print("connected @" + text, flush=True)
            box.config(state="normal")
            box.delete(0, "end")
            box.config(state="disabled")
            note.config(text=f"@{text} қосылды. Telegram-да ашып, тапсырма жазып көріңіз.", fg="#007549")
            action.config(state="normal", text="Ботты ашу", command=lambda: webbrowser.open("https://t.me/" + text))

    action = tk.Button(frame, text="Тексеру және қосу", bg="#005eb8", fg="white", relief="flat", padx=20, pady=9,
                       cursor="hand2", command=submit)
    action.pack(fill="x", pady=(12, 0))
    box.bind("<Return>", lambda _: submit() if str(action["state"]) == "normal" else None)
    root.update_idletasks()
    root.geometry(f"+{max(0, (root.winfo_screenwidth() - root.winfo_width()) // 2)}"
                  f"+{max(0, (root.winfo_screenheight() - root.winfo_height()) // 2)}")
    root.attributes("-topmost", True)
    root.after(1500, lambda: root.attributes("-topmost", False))
    root.mainloop()


if __name__ == "__main__":
    window()
