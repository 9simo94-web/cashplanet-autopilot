"""Ca$h Planet autopilot.

Every run:
 1. reads the site RSS feed;
 2. for each article not yet handled, asks Gemini (free tier) for carousel slides,
    caption, hashtags and a story;
 3. renders the images in the Ca$h Planet style (render.py);
 4. pushes the images to this public repo (needed: Instagram downloads images from a public URL);
 5. publishes carousel + story with the official Instagram API.

Env vars (GitHub Secrets): GEMINI_API_KEY, IG_TOKEN, IG_USER_ID (optional), GH_PAT (optional, auto-refreshes token)
Flags: FORCE_LATEST=1 publishes the latest article even if already seen. DRY_RUN=1 renders only.
"""
import html
import json
import os
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

import requests

from render import render

FEED = "https://cashplanet.altervista.org/feed/"
HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "state.json")
OUT = os.path.join(HERE, "media")
REPO = os.environ.get("GITHUB_REPOSITORY", "")
BRANCH = os.environ.get("GITHUB_REF_NAME", "main")
IG_HOSTS = ["https://graph.instagram.com/v21.0", "https://graph.facebook.com/v21.0"]
IG = IG_HOSTS[0]
GEMINI_MODELS = [m for m in [os.environ.get("GEMINI_MODEL"), "gemini-flash-latest", "gemini-flash-lite-latest", "gemini-3.5-flash-lite", "gemini-2.5-flash-lite"] if m]
DRY = os.environ.get("DRY_RUN") == "1"


def log(*a):
    print(datetime.now(timezone.utc).strftime("%H:%M:%S"), *a, flush=True)


def load_state():
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return {"seen": [], "initialized": False}


def save_state(s):
    json.dump(s, open(STATE, "w"), indent=1, ensure_ascii=False)


def read_feed():
    r = requests.get(FEED, timeout=30, headers={"User-Agent": "Mozilla/5.0 CashPlanetBot"})
    r.raise_for_status()
    root = ET.fromstring(r.content)
    ns = {"content": "http://purl.org/rss/1.0/modules/content/"}
    items = []
    for it in root.iter("item"):
        body = it.findtext("content:encoded", default="", namespaces=ns) or it.findtext("description", "")
        text = html.unescape(re.sub(r"<[^>]+>", " ", body))
        items.append({
            "guid": it.findtext("guid") or it.findtext("link"),
            "title": it.findtext("title"),
            "link": it.findtext("link"),
            "text": re.sub(r"\s+", " ", text).strip()[:9000],
        })
    return items


PROMPT = """Sei il social media manager di Ca$h Planet, profilo Instagram italiano sul guadagnare online
in modo realistico (sondaggi, microtask, cashback, app, competenze digitali, anti-truffa).
Tono: onesto, pratico, niente promesse facili, niente cifre inventate. Usa il "tu".

Dall'articolo qui sotto crea un JSON con questa struttura esatta:
{
 "slides": [  // da 4 a 5 slide di un carosello
   {"kicker": "max 18 caratteri, es. NUOVA GUIDA", "headline": "max 45 caratteri", "body": "max 110 caratteri", "checks": ["max 32 caratteri", "...", "..."], "cta": "max 30 caratteri"}
 ],
 "caption": "didascalia 400-900 caratteri, con emoji moderate, domanda finale per stimolare commenti, e la frase 'Guida completa: link in bio'",
 "hashtags": ["#...", 18-25 hashtag italiani pertinenti: mix di molto popolari, medi e di nicchia su guadagno online e tema dell'articolo],
 "story": {"kicker": "...", "headline": "...", "body": "...", "checks": ["...","...","..."], "cta": "Nuovo post: vai al profilo"}
}
Regole slide: la prima e' la copertina (kicker NUOVA GUIDA o simile, titolo che incuriosisce), quelle centrali
spiegano i punti chiave (kicker tipo "PUNTO 1"), l'ultima ha kicker "REGOLA CA$H PLANET" e cta "Guida completa: link in bio".
Ogni slide ha esattamente 3 "checks" brevi. Rispetta i limiti di caratteri. Solo JSON, nessun altro testo.

TITOLO: {title}
ARTICOLO: {text}
"""


def gemini(article):
    key = os.environ["GEMINI_API_KEY"]
    prompt = PROMPT.replace("{title}", article["title"]).replace("{text}", article["text"])
    last = None
    for model in GEMINI_MODELS:
        for attempt in range(2):
            try:
                r = requests.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}",
                    json={"contents": [{"parts": [{"text": prompt}]}],
                          "generationConfig": {"responseMimeType": "application/json", "temperature": 0.8}},
                    timeout=90)
            except requests.RequestException as e:
                last = f"{model}: {e}"
                log("Gemini timeout/errore rete", last)
                time.sleep(10)
                continue
            if r.status_code == 200:
                try:
                    txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                    txt = re.sub(r"^```(json)?|```$", "", txt.strip()).strip()
                    return json.loads(txt)
                except Exception as e:
                    last = f"{model}: risposta non valida {e}"
                    log("Gemini", last)
                    continue
            last = f"{model}: {r.status_code} {r.text[:300]}"
            log("Gemini error", last)
            if r.status_code in (404, 400):
                break
            time.sleep(15 * (attempt + 1))
    raise RuntimeError(f"Gemini non disponibile: {last}")


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:50]


def make_images(article, c):
    folder = os.path.join(OUT, datetime.now(timezone.utc).strftime("%Y%m%d") + "-" + slug(article["title"]))
    os.makedirs(folder, exist_ok=True)
    slides = c["slides"][:10]
    files = []
    for i, s in enumerate(slides):
        p = os.path.join(folder, f"slide{i + 1}.jpg")
        render(s.get("kicker", ""), s.get("headline", ""), s.get("body", ""), s.get("checks", []),
               s.get("cta", "Scorri"), p, dots=(i, len(slides)) if len(slides) > 1 else None)
        files.append(p)
    st = c["story"]
    sp = os.path.join(folder, "story.jpg")
    render(st.get("kicker", ""), st.get("headline", ""), st.get("body", ""), st.get("checks", []),
           st.get("cta", "Nuovo post: vai al profilo"), sp, story=True)
    return files, sp


def git_push(msg):
    subprocess.run(["git", "config", "user.name", "cashplanet-bot"], check=True)
    subprocess.run(["git", "config", "user.email", "bot@users.noreply.github.com"], check=True)
    paths = [p for p in ("media", "state.json") if os.path.exists(os.path.join(HERE, p))]
    subprocess.run(["git", "add", "-A", *paths], cwd=HERE, check=True)
    if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=HERE).returncode == 0:
        return
    subprocess.run(["git", "commit", "-m", msg], cwd=HERE, check=True)
    subprocess.run(["git", "pull", "--rebase", "origin", BRANCH], cwd=HERE, check=True)
    subprocess.run(["git", "push", "origin", f"HEAD:{BRANCH}"], cwd=HERE, check=True)


def public_url(path):
    rel = os.path.relpath(path, subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=HERE, text=True).strip())
    return f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/{rel}"


def ig(method, path, **params):
    params["access_token"] = os.environ["IG_TOKEN"]
    r = requests.request(method, f"{IG}/{path}", params=params, timeout=60)
    if r.status_code >= 400:
        raise RuntimeError(f"Instagram {path}: {r.status_code} {r.text[:500]}")
    return r.json()


def wait_ready(cid):
    for _ in range(30):
        st = ig("GET", cid, fields="status_code").get("status_code")
        if st == "FINISHED":
            return
        if st == "ERROR":
            raise RuntimeError(f"container {cid} in errore")
        time.sleep(5)
    raise RuntimeError(f"container {cid} non pronto")


def wait_url(url):
    for _ in range(24):
        if requests.head(url, timeout=20).status_code == 200:
            return
        time.sleep(5)
    raise RuntimeError(f"immagine non raggiungibile: {url}")


def pick_host(uid):
    """Token from Instagram login works on graph.instagram.com, a Facebook/Unified one on graph.facebook.com."""
    global IG
    for h in IG_HOSTS:
        IG = h
        try:
            ig("GET", uid, fields="id,username")
            log("API host:", h)
            return
        except Exception as e:
            log("Host non valido", h, str(e)[:200])
    raise RuntimeError("Token Instagram non valido su nessun host")


def publish(files, story, caption):
    uid = os.environ.get("IG_USER_ID") or "me"
    pick_host(uid)
    if uid == "me":
        uid = ig("GET", "me", fields="user_id")["user_id"]
    urls = [public_url(f) for f in files]
    for u in urls + [public_url(story)]:
        wait_url(u)
    if len(urls) == 1:
        cid = ig("POST", f"{uid}/media", image_url=urls[0], caption=caption)["id"]
    else:
        kids = [ig("POST", f"{uid}/media", image_url=u, is_carousel_item="true")["id"] for u in urls]
        for k in kids:
            wait_ready(k)
        cid = ig("POST", f"{uid}/media", media_type="CAROUSEL", children=",".join(kids), caption=caption)["id"]
    wait_ready(cid)
    post = ig("POST", f"{uid}/media_publish", creation_id=cid)["id"]
    log("Post pubblicato", post)
    sid = ig("POST", f"{uid}/media", media_type="STORIES", image_url=public_url(story))["id"]
    wait_ready(sid)
    log("Storia pubblicata", ig("POST", f"{uid}/media_publish", creation_id=sid)["id"])


def refresh_token(state):
    """Long-lived tokens last 60 days: refresh every ~20 days and save it back as a GitHub secret."""
    last = state.get("token_refreshed", 0)
    if time.time() - last < 20 * 86400 or not os.environ.get("GH_PAT"):
        return
    try:
        r = requests.get("https://graph.instagram.com/refresh_access_token",
                         params={"grant_type": "ig_refresh_token", "access_token": os.environ["IG_TOKEN"]}, timeout=30)
        r.raise_for_status()
        new = r.json()["access_token"]
        subprocess.run(["gh", "secret", "set", "IG_TOKEN", "--repo", REPO, "--body", new], check=True,
                       env={**os.environ, "GH_TOKEN": os.environ["GH_PAT"]})
        os.environ["IG_TOKEN"] = new
        state["token_refreshed"] = time.time()
        log("Token Instagram rinnovato")
    except Exception as e:  # never block publishing for this
        log("Rinnovo token non riuscito:", e)


def main():
    state = load_state()
    items = read_feed()
    if not items:
        log("Feed vuoto")
        return
    force = os.environ.get("FORCE_LATEST") == "1"
    if not state["initialized"] and not force:
        state["seen"] = [i["guid"] for i in items]
        state["initialized"] = True
        save_state(state)
        if not DRY:
            git_push("Inizializzazione: articoli esistenti memorizzati")
        log(f"Primo avvio: {len(items)} articoli esistenti memorizzati, si parte dal prossimo.")
        return
    todo = [items[0]] if force else [i for i in reversed(items) if i["guid"] not in state["seen"]]
    if not todo:
        log("Nessun nuovo articolo")
    if not DRY and todo:
        refresh_token(state)
    for art in todo[-1:]:  # at most one per run, the newest
        log("Nuovo articolo:", art["title"])
        c = gemini(art)
        files, story = make_images(art, c)
        tags = " ".join(h if h.startswith("#") else "#" + h for h in c.get("hashtags", [])[:25])
        caption = (c["caption"].strip() + "\n.\n.\n" + tags)[:2150]
        open(os.path.join(os.path.dirname(story), "caption.txt"), "w").write(caption)
        if DRY:
            log("DRY_RUN: immagini in", os.path.dirname(story))
            continue
        save_state(state)
        git_push(f"Contenuti per: {art['title'][:60]}")
        publish(files, story, caption)
        state["seen"] = list(dict.fromkeys(state["seen"] + [i["guid"] for i in todo]))
        state["initialized"] = True
        save_state(state)
        git_push("Pubblicato su Instagram")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log("ERRORE:", e)
        sys.exit(1)
