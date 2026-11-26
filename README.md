**Live demo:** https://smogshield-tuml.onrender.com/

# SmogShield: GenAI assistant for winter smog

Helps families and communities cut their exposure to smog and their own emissions, with personalised routines,
indoor air hacks and sustainable swaps, and shows the **estimated impact of every choice**.

## How it works
1. **Live data**: city -> Open-Meteo geocoding + air-quality API (PM2.5, PM10, NO2, O3, US AQI). No key needed.
2. **Impact engine** (`engine.py`): deterministic model of daily PM2.5 dose (outdoor/indoor/cooking/commute) that
   ranks actions by % exposure reduction and CO2 saved. Numbers never come from the LLM, so no hallucinated stats.
3. **GenAI layer** (Claude): turns profile + live air + engine numbers into a localised plan (time-of-day routine,
   indoor hacks, swaps, myth-buster) in the user's language, plus a follow-up chat.
4. **Graceful fallback**: with no API key, a rule-based plan is used so the app always works.

## Run locally
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # add ANTHROPIC_API_KEY (optional)
uvicorn app:app --reload    # open http://127.0.0.1:8000
pytest                      # run tests
```
Use the "What-if PM2.5" field (e.g. 180) to demo severe smog on a clean day.

## Methodology (estimates)
Daily dose = PM2.5 x (outdoor hours + indoor hours x infiltration factor) + indoor sources.
Infiltration 0.6 (no purifier) or 0.25 (purifier); N95 ~70% effective in practice; purifier/Corsi-Rosenthal box ~50-70% indoor
reduction; CO2 factors per km: car 0.17, two-wheeler 0.07, bus/metro 0.03 kg. Combined reduction is capped at 85%.
Coefficients are simplified and should be refined with local data. This is not medical advice.

## Structure
`app.py` API + LLM | `engine.py` impact model | `static/index.html` UI | `tests/` unit tests

## Roadmap
Community mode (apartment/school dashboards), WhatsApp bot, PM2.5 forecast-based alerts, hyper-local sensors (CPCB/OpenAQ).
