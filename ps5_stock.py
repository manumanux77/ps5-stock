"""
Surveillance du stock PS5 (PlayStation Direct, Amazon.fr, Cdiscount).
Alerte sonore + notification Windows + ouverture de la page + push téléphone (optionnel).
Le script NE FAIT AUCUN ACHAT : il vous prévient, vous achetez vous-même en quelques secondes.

Usage :
    python ps5_stock.py            # surveillance continue
    python ps5_stock.py --once     # un seul passage (test)
    python ps5_stock.py --show     # affiche le navigateur (pour diagnostiquer)
"""
import argparse
import random
import subprocess
import sys
import time
import urllib.request
import webbrowser
from datetime import datetime

try:
    import winsound
except ImportError:  # pas Windows
    winsound = None

from playwright.sync_api import sync_playwright

# ======================= CONFIGURATION =======================
# Topic ntfy.sh pour recevoir une notification sur votre téléphone.
# Installez l'app "ntfy", abonnez-vous à ce topic. Choisissez un nom long et secret.
# Laissez "" pour désactiver.
NTFY_TOPIC = ""

# Délai entre deux vérifications (secondes). Évitez de descendre sous 30 s (blocage).
INTERVALLE_MIN, INTERVALLE_MAX = 45, 90

# Ouvrir automatiquement la page dans votre navigateur quand le stock revient
OUVRIR_NAVIGATEUR = True

# Chaque cible : nom, url, mots indiquant le STOCK, mots indiquant la RUPTURE.
# Les textes sont cherchés (sans casse) dans le texte visible de la page.
# Modifiez les URLs pour viser le modèle voulu (Slim, Digital, Pro...).
CIBLES = [
    {
        "nom": "PS Direct PS5 1To",
        "url": "https://direct.playstation.com/fr-fr/buy-consoles/playstation5-console-1-tb",
        "stock": ["ajouter au panier", "ajouter à mon panier"],
        "rupture": ["rupture de stock", "épuisé", "prévenez-moi", "indisponible"],
    },
    {
        "nom": "PS Direct PS5 Digital",
        "url": "https://direct.playstation.com/fr-fr/buy-consoles/playstation5-digital-edition-console-825-gb",
        "stock": ["ajouter au panier", "ajouter à mon panier"],
        "rupture": ["rupture de stock", "épuisé", "prévenez-moi", "indisponible"],
    },
    {
        "nom": "PS Direct PS5 Pro",
        "url": "https://direct.playstation.com/fr-fr/buy-consoles/playstation5-pro-console-2-tb",
        "stock": ["ajouter au panier", "ajouter à mon panier"],
        "rupture": ["rupture de stock", "épuisé", "prévenez-moi", "indisponible"],
    },
    {
        "nom": "Amazon.fr",
        "url": "https://www.amazon.fr/dp/B0CL5KNB9M",  # remplacez par l'URL exacte de votre PS5
        "stock": ["ajouter au panier", "acheter maintenant"],
        "rupture": ["actuellement indisponible", "nous ne savons pas quand"],
    },
    {
        "nom": "Cdiscount",
        "url": "https://www.cdiscount.com/search/10/ps5.html",  # remplacez par la page produit exacte
        "stock": ["ajouter au panier"],
        "rupture": ["produit indisponible", "épuisé", "rupture"],
    },
]
# =============================================================

BLOCAGE = ["accès bloqué", "captcha", "robot", "verify you are human", "access denied", "accès refusé",
           "saisissez les caractères", "enter the characters"]


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def analyser(texte, cible):
    t = texte.lower()
    if any(b in t for b in BLOCAGE) and not any(s in t for s in cible["stock"]):
        return "BLOQUE"
    if any(s in t for s in cible["stock"]) and not any(r in t for r in cible["rupture"]):
        return "STOCK"
    if any(r in t for r in cible["rupture"]):
        return "RUPTURE"
    return "INCONNU"


def alerter(cible):
    titre = f"PS5 DISPONIBLE : {cible['nom']}"
    log(f"*** {titre} -> {cible['url']}")
    if OUVRIR_NAVIGATEUR:
        webbrowser.open(cible["url"])
    if NTFY_TOPIC:
        try:
            req = urllib.request.Request(
                f"https://ntfy.sh/{NTFY_TOPIC}", data=cible["url"].encode(),
                headers={"Title": titre, "Priority": "urgent", "Tags": "video_game", "Click": cible["url"]})
            urllib.request.urlopen(req, timeout=10)
        except Exception as e:
            log(f"ntfy échec : {e}")
    # Notification Windows (bulle)
    ps = ("[reflection.assembly]::loadwithpartialname('System.Windows.Forms')|Out-Null;"
          "$n=New-Object System.Windows.Forms.NotifyIcon;$n.Icon=[System.Drawing.SystemIcons]::Information;"
          f"$n.Visible=$true;$n.ShowBalloonTip(10000,'{titre}','Allez acheter maintenant !',"
          "[System.Windows.Forms.ToolTipIcon]::Info);Start-Sleep 6;$n.Dispose()")
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-Command", ps])
    except Exception:
        pass
    if winsound:
        for _ in range(8):
            winsound.Beep(1200, 400)
            winsound.Beep(800, 400)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--show", action="store_true")
    args = ap.parse_args()

    etat = {c["nom"]: None for c in CIBLES}
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge", headless=not args.show)
        except Exception:
            browser = p.chromium.launch(headless=not args.show)
        ctx = browser.new_context(
            locale="fr-FR", timezone_id="Europe/Paris",
            viewport={"width": 1366, "height": 850},
            user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/126.0 Safari/537.36 Edg/126.0"))
        page = ctx.new_page()
        log("Surveillance démarrée. Ctrl+C pour arrêter.")
        while True:
            for c in CIBLES:
                try:
                    page.goto(c["url"], wait_until="domcontentloaded", timeout=45000)
                    page.wait_for_timeout(4000)  # laisse le JS afficher le bouton
                    texte = page.inner_text("body")
                    res = analyser(texte, c)
                except Exception as e:
                    res = "ERREUR"
                    log(f"{c['nom']} : {str(e)[:100]}")
                if res != etat[c["nom"]]:
                    log(f"{c['nom']:<20} {res}")
                if res == "STOCK" and etat[c["nom"]] != "STOCK":
                    alerter(c)
                etat[c["nom"]] = res
            if args.once:
                break
            time.sleep(random.uniform(INTERVALLE_MIN, INTERVALLE_MAX))
        browser.close()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(0)


