"""Vérification unique pour GitHub Actions : alerte ntfy si une PS5 est en stock."""
import os
import re
import urllib.request
from playwright.sync_api import sync_playwright
from ps5_stock import CIBLES, analyser

TOPIC = os.environ.get("NTFY_TOPIC", "")


def prix(texte):
    # Prix complet PlayStation : "€649,99" (les mensualités Klarna sont "216,66 €")
    m = re.search(r"€\s?(\d[\d\s.]*,\d{2})", texte)
    if m:
        return m.group(1).strip() + " EUR"
    # Repli : prix déduit des mensualités ("3 paiements de 299,99 €")
    m = re.search(r"(\d)\s+paiements?\s+de\s+(\d[\d\s.]*,\d{2})", texte)
    if m:
        v = float(m.group(2).replace(" ", "").replace("\u00a0", "").replace(".", "").replace(",", "."))
        return f"environ {round(v * int(m.group(1)))} EUR"
    return "prix non lu"


def push(cible, p):
    if not TOPIC:
        print("NTFY_TOPIC absent : pas de notification")
        return
    req = urllib.request.Request(
        f"https://ntfy.sh/{TOPIC}", data=f"{cible['nom']} - {p}\nTouchez pour ouvrir la page et acheter.".encode(),
        headers={"Title": f"PS5 DISPO : {cible['nom']}", "Priority": "urgent",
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
            for essai in range(3):
                page.wait_for_timeout(6000)  # laisse la page (et ses redirections JS) se charger
                texte = page.inner_text("body")
                res = analyser(texte, c)
                if res in ("STOCK", "RUPTURE"):
                    break
            p = prix(texte)
        except Exception as e:
            res, p = "ERREUR", ""
            print(c["nom"], str(e)[:100])
        print(f"{c['nom']:<24} {res} {p}", flush=True)
        if res == "STOCK":
            push(c, p)
    b.close()
