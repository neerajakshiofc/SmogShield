import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from engine import Profile, build_impact, aqi_category


def test_smog_gives_actions_sorted():
    p = Profile(members=["child"], commute="two-wheeler", commute_km=10, cooking="biomass")
    r = build_impact(p, {"pm2_5": 120, "us_aqi": 190})
    pcts = [a["saved_pct"] for a in r["actions"]]
    assert pcts == sorted(pcts, reverse=True) and r["combined_reduction_pct"] <= 85
    assert any(a["id"] == "transit" and a["co2_kg_day"] > 0 for a in r["actions"])


def test_clean_air_skips_mask():
    r = build_impact(Profile(), {"pm2_5": 8, "us_aqi": 35})
    assert not any(a["id"] == "mask" for a in r["actions"])


def test_category():
    assert aqi_category(320)["label"] == "Hazardous"
