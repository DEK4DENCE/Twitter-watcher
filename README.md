# Twitter watcher

Desktopový nástroj (Python + Tkinter) pro sledování X/Twitter účtů a přeposílání nových tweetů na Discord.

## Funkce
- GUI (`gui.py`) – zadání účtů (single/multiple), webhooku, intervalu, tlačítka **Run/Stop**
- Scraper (Nitter RSS → HTML → proxy fallback), ukládání do SQLite
- Odeslání na Discord (zkrácený text + čas v UTC + odkaz na tweet)
- Spouštěcí skript `run_twitter_watcher.bat` (žádná konzole)

## Rychlý start (Windows)
1. Stáhni repozitář a otevři složku projektu.
2. Zkopíruj `.env.example` → `.env` a vyplň `DISCORD_WEBHOOK_URL`.
3. Dvojklik na `run_twitter_watcher.bat`.
4. V **Settings** vlož webhook a ulož. V **Scan** zadej účty a klikni **Run the scan**.

## Ruční spuštění (alternativa)
```bash
python -m venv venv
venv\Scripts\pip install -r requirements.txt
venv\Scripts\python gui.py
