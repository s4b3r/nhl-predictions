# 🏒 NHL Ennusteet

NHL-tulosten ennustussovellus, joka näyttää tulevat ottelut ja ennustaa tilastollisesti:
- **Voittotodennäköisyys** kummallekin joukkueelle
- **Yli/alle 5 maalia** -todennäköisyys

## Teknologiat

- **Backend:** FastAPI + Python 3.11+
- **Frontend:** HTMX + Jinja2 + Pico CSS
- **Data:** NHL julkinen API (api-web.nhle.com)
- **Ennustus:** Logistinen regressio + Poisson-jakauma
- **Välimuisti:** SQLite

## Asennus

```bash
# Kloonaa ja siirry projektiin
cd nhl-predictions

# Luo virtuaaliympäristö
python -m venv .venv
source .venv/bin/activate

# Asenna riippuvuudet
pip install -r requirements.txt

# Kopioi asetukset
cp .env.example .env

# Käynnistä
uvicorn app.main:app --reload
```

Avaa selaimessa: http://localhost:8000

## Testit

```bash
pytest tests/ -v
```

## API

JSON-rajapinta saatavilla:
- `GET /api/v1/games?d=2026-02-27` — Päivän ennusteet
- `GET /api/v1/standings` — Sarjataulukko
- `GET /health` — Terveystarkistus

## Miten ennusteet toimivat?

Katso [/about](http://localhost:8000/about) -sivu sovelluksessa.
