# 🏒 NHL Ennusteet

**🔴 Live:** [https://s4b3r.github.io/nhl-predictions/](https://s4b3r.github.io/nhl-predictions/)

NHL-tulosten ennustussovellus, joka näyttää tulevat ottelut ja ennustaa tilastollisesti.

## Ominaisuudet / Features

- 📊 **Voittotodennäköisyydet** — logistinen regressio + kotietu
- ⚽ **Yli/alle 5 maalia** — Poisson-jakauma
- 👤 **Pelaajatilastot** koti/vieras-spliteillä
- 🤝 **Keskinäiset ottelut** (H2H)
- ✈️ **Vieraskiertue-tunnistus**
- 🏆 **Sarjataulukko**

## Miten se toimii?

GitHub Actions hakee NHL API:sta datan 30 minuutin välein ja generoi staattiset HTML-sivut `docs/`-kansioon. GitHub Pages julkaisee sivuston automaattisesti.

## Teknologiat

- **Backend:** FastAPI + Python 3.11+
- **Frontend:** HTMX + Jinja2 + Pico CSS
- **Data:** NHL julkinen API (api-web.nhle.com)
- **Ennustus:** Logistinen regressio + Poisson-jakauma
- **Välimuisti:** SQLite
- **Deploy:** GitHub Actions + GitHub Pages

## Lokaali kehitys / Local Development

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

## Staattisen sivuston generointi / Static Site Generation

```bash
python3 scripts/generate_site.py
```

Tämä generoi staattiset HTML-tiedostot `docs/`-kansioon.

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

Katso [/about](https://s4b3r.github.io/nhl-predictions/about.html) -sivu sovelluksessa.
