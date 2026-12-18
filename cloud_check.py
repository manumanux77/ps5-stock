"""Vérification unique pour GitHub Actions : alerte ntfy si une PS5 est en stock."""
import os
import urllib.request
from playwright.sync_api import sync_playwright
from ps5_stock import CIBLES, analyser

TOPIC = os.environ.get("NTFY_TOPIC", "")


def push(cible):
    if not TOPIC:
        print("NTFY_TOPIC absent : pas de notification")
        return
    req = urllib.request.Request(
        f"https://ntfy.sh/{TOPIC}", data=cible["url"].encode(),
        headers={"Title": f"PS5 DISPONIBLE : {cible['nom']}", "Priority": "urgent",
                 "Tags": "video_game", "Click": cible["url"]})
    urllib.request.urlopen(req, timeout=10)


with sync_playwright() as p:
    b = p.chromium.launch(headless=True)
    ctx = b.new_context(
        locale="fr-FR", timezone_id="Europe/Paris", viewport={"width": 1366, "height": 850},
        user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"))
    page = ctx.new_page()
    for c in CIBLES:
        try:
            page.goto(c["url"], wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(4000)
            res = analyser(page.inner_text("body"), c)
        except Exception as e:
            res = "ERREUR"
            print(c["nom"], str(e)[:100])
        print(f"{c['nom']:<24} {res}", flush=True)
        if res == "STOCK":
            push(c)
    b.close()
