"""Deterministic impact engine. Numbers shown to users come from here, never from the LLM.
All coefficients are rough, literature-informed ESTIMATES (see README > Methodology)."""
from dataclasses import dataclass, asdict

CO2_KG_PER_KM = {"car": 0.17, "two-wheeler": 0.07, "bus": 0.03, "metro": 0.03,
                 "walk": 0.0, "cycle": 0.0, "wfh": 0.0}


def aqi_category(aqi: float) -> dict:
    bands = [(50, "Good", "green"), (100, "Moderate", "yellow"),
             (150, "Unhealthy for sensitive groups", "orange"),
             (200, "Unhealthy", "red"), (300, "Very unhealthy", "purple"),
             (10**9, "Hazardous", "maroon")]
    for limit, label, color in bands:
        if aqi <= limit:
            return {"label": label, "color": color}


@dataclass
class Profile:
    city: str = ""
    members: list = None        # child, elder, pregnant, asthma, adult
    commute: str = "two-wheeler"
    commute_km: float = 8       # one way
    cooking: str = "gas"        # gas | induction | biomass
    heating: str = "none"       # none | electric | biomass
    has_purifier: bool = False
    budget: str = "low"         # low | medium | high
    language: str = "English"


def commute_hours(p: Profile) -> float:
    return 0.0 if p.commute == "wfh" else (2 * p.commute_km) / 20.0


def build_impact(p: Profile, air: dict) -> dict:
    pm, aqi = air["pm2_5"], air["us_aqi"]
    out_h = 1.5 + commute_hours(p)
    in_h = 24 - out_h
    infil = 0.25 if p.has_purifier else 0.6          # indoor/outdoor PM ratio
    src = 80 if p.cooking == "biomass" else 0         # indoor source, ug/m3*h
    base = pm * out_h + pm * infil * in_h + src       # daily dose, ug/m3*h
    acts = []

    def add(id, title, cat, how, saved, co2=0.0, cost="Free", note=""):
        pct = round(min(100 * saved / base, 60), 1) if base else 0
        acts.append(dict(id=id, title=title, category=cat, how=how, saved_pct=pct,
                         co2_kg_day=round(co2, 2), cost=cost, note=note))

    if aqi > 100:
        add("mask", "Wear a well-fitted N95/FFP2 outdoors", "routine",
            "Fit it snugly (no beard gaps); skip cloth/surgical masks on smoggy days.",
            pm * out_h * 0.7, cost="Rs 40-100 per mask",
            note="Good fit blocks ~90%+ of fine particles; real-world fit ~70% effective.")
        add("timing", "Move outdoor time to midday", "routine",
            "Smog is worst at dawn/evening (temperature inversion). Walk, play, shop 12-3 pm.",
            pm * 0.3 * 1.0, note="Midday PM2.5 is often ~30% lower than early-morning peaks.")
    if not p.has_purifier:
        diy = p.budget == "low"
        add("purifier", "Build a Corsi-Rosenthal box" if diy else "Run a HEPA purifier in the bedroom",
            "indoor",
            "Box fan + 4 MERV-13 filters taped into a cube (~Rs 2,000). Run it where you sleep."
            if diy else "Pick CADR suited to room size; run 8+ h/day with doors closed.",
            pm * in_h * 0.3, cost="~Rs 2,000" if diy else "Rs 8,000+",
            note="Cuts indoor PM2.5 by roughly 50-70% in the room it serves.")
        if aqi > 100:
            add("seal", "Seal gaps and ventilate only at midday", "indoor",
                "Weatherstrip doors/windows, wet-mop floors, air out 10 min at the cleanest hour.",
                pm * in_h * 0.1, cost="Rs 200-500")
    if p.cooking == "biomass":
        add("cooking", "Switch from biomass to LPG/induction", "sustainable",
            "Biomass smoke is a major indoor source; apply for subsidised LPG (PMUY) if eligible.",
            src * 0.9, cost="Subsidy-dependent")
    elif p.cooking == "gas":
        add("hood", "Use chimney/exhaust while cooking", "indoor",
            "Run the hood or open a kitchen window during and 15 min after cooking.",
            15, cost="Free")
    if p.heating == "biomass":
        add("heating", "Replace burning wood/waste with layers + electric warmer", "sustainable",
            "Never burn leaves/plastic. Thermal wear, a hot-water bottle or a low-watt heater.",
            60, cost="Rs 300-1,500")
    if p.commute in ("car", "two-wheeler") and p.commute_km >= 3:
        co2 = p.commute_km * 2 * (CO2_KG_PER_KM[p.commute] - CO2_KG_PER_KM["metro"])
        saved = pm * commute_hours(p) * 0.5 if p.commute == "two-wheeler" else 0
        add("transit", "Take bus/metro or carpool", "sustainable",
            "Public transit or a 3-person carpool cuts emissions per head. Wear your mask at the stop.",
            saved, co2=co2, cost="Saves fuel",
            note="Enclosed transit exposes you to less roadside PM than a two-wheeler.")

    acts.sort(key=lambda a: a["saved_pct"], reverse=True)
    combined = round(min(sum(a["saved_pct"] for a in acts), 85), 1)
    co2_year = round(sum(a["co2_kg_day"] for a in acts) * 300, 0)
    return dict(baseline_dose=round(base, 1), outdoor_hours=round(out_h, 1),
                actions=acts, combined_reduction_pct=combined, co2_kg_year=co2_year,
                category=aqi_category(aqi))


def advisory(air: dict, members: list) -> str:
    aqi = air["us_aqi"]
    sensitive = bool(set(members or []) & {"child", "elder", "pregnant", "asthma"})
    if aqi > 300:
        return "Hazardous air: stay indoors, run a purifier, avoid all exertion. Seek medical care for breathing trouble."
    if aqi > 200:
        return "Very unhealthy: keep outdoor time minimal and mask up. Keep children and elders indoors."
    if aqi > 150:
        return "Unhealthy: limit outdoor activity" + (" - especially for your sensitive family members." if sensitive else ".")
    if aqi > 100:
        return "Sensitive groups should cut back on outdoor exertion." if sensitive else "Consider lighter outdoor activity."
    return "Air is acceptable today. Keep good habits so you're ready when it worsens."
