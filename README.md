# Ca$h Planet autopilot

Ogni ora GitHub Actions controlla il feed di cashplanet.altervista.org.
Quando esce un nuovo articolo: Gemini (gratis) scrive carosello, didascalia e hashtag,
lo script disegna le immagini nello stile del profilo e le pubblica su @cash__planet
(carosello + storia) con l'API ufficiale di Instagram.

Secrets (Settings > Secrets and variables > Actions):
- GEMINI_API_KEY: chiave da aistudio.google.com/apikey
- IG_TOKEN: token Instagram (Meta app, "API con accesso Instagram")
- GH_PAT (facoltativo): rinnova da solo il token ogni 20 giorni

Test: Actions > Ca$h Planet autopilot > Run workflow (spunta "dry_run" per solo anteprima).
