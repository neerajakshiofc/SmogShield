import json, os
import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from engine import Profile, build_impact, advisory, aqi_category

load_dotenv()
MODEL = os.getenv("MODEL", "claude-sonnet-5-5")
app = FastAPI(title="SmogShield")

SYSTEM = """You are SmogShield, a practical air-pollution coach for families in cities with winter smog.
You receive a household profile, live air data and PRE-COMPUTED impact numbers.
Rules: use ONLY the numbers provided; never invent statistics. Be specific to the person's city,
commute, budget and family members (children, elders, asthma). Prefer low-cost, locally available
options (prices in INR). Mention that numbers are estimates. Not medical advice.
Reply in the requested language. Return ONLY JSON:
{"headline": str, "daily_routine": [{"time": str, "tip": str, "why": str}],
 "indoor_hacks": [{"tip": str, "why": str}], "sustainable_swaps": [{"tip": str, "why": str}],
 "myth_buster": str}"""


class PlanReq(BaseModel):
    city: str
    members: list[str] = []
    commute: str = "two-wheeler"
    commute_km: float = 8
    cooking: str = "gas"
    heating: str = "none"
    has_purifier: bool = False
    budget: str = "low"
    language: str = "English"
    simulate_pm25: float | None = None  # for demos / what-if


class ChatReq(BaseModel):
    message: str
    context: dict = {}
    history: list = []


def _client():
    if not os.getenv("ANTHROPIC_API_KEY"):
        return None
    import anthropic
    return anthropic.Anthropic()


def us_aqi_from_pm25(pm: float) -> int:
    t = [(12, 0, 50, 0), (35.4, 51, 100, 12.1), (55.4, 101, 150, 35.5), (150.4, 151, 200, 55.5),
         (250.4, 201, 300, 150.5), (500, 301, 500, 250.5)]
    for hi, a_lo, a_hi, c_lo in t:
        if pm <= hi:
            return round((a_hi - a_lo) / (hi - c_lo) * (pm - c_lo) + a_lo)
    return 500


async def get_air(city: str, sim: float | None):
    async with httpx.AsyncClient(timeout=10) as h:
        g = (await h.get("https://geocoding-api.open-meteo.com/v1/search",
                         params={"name": city, "count": 1})).json()
        if not g.get("results"):
            raise HTTPException(404, f"Couldn't find city '{city}'")
        r = g["results"][0]
        a = (await h.get("https://air-quality-api.open-meteo.com/v1/air-quality",
                         params={"latitude": r["latitude"], "longitude": r["longitude"],
                                 "current": "us_aqi,pm2_5,pm10,nitrogen_dioxide,ozone"})).json()["current"]
    air = {"place": f'{r["name"]}, {r.get("admin1", "")}', "us_aqi": a["us_aqi"], "pm2_5": a["pm2_5"],
           "pm10": a["pm10"], "no2": a["nitrogen_dioxide"], "o3": a["ozone"], "simulated": False}
    if sim:
        air.update(pm2_5=sim, us_aqi=us_aqi_from_pm25(sim), simulated=True)
    return air


def fallback_plan(p, air, impact):
    sens = set(p.members or []) & {"child", "elder", "pregnant", "asthma"}
    by = lambda c: [a for a in impact["actions"] if a["category"] == c]
    return {
        "headline": f'AQI {air["us_aqi"]} in {air["place"]}: {impact["category"]["label"]}.'
                    + (" Extra care for your sensitive family members." if sens else ""),
        "daily_routine": [
            {"time": "Morning", "tip": "Delay walks/school-run exposure; keep windows shut until midday.", "why": "Inversions trap pollution near the ground at dawn."},
            {"time": "12-3 pm", "tip": "Do errands, play and ventilation now.", "why": "Midday is typically the cleanest window."},
            {"time": "Evening", "tip": "Stay in, run the purifier/box fan, mask up if you must go out.", "why": "Traffic and cold air push PM2.5 up after sunset."}],
        "indoor_hacks": [{"tip": a["title"] + ": " + a["how"], "why": a["note"] or "Reduces your indoor dose."} for a in by("indoor")],
        "sustainable_swaps": [{"tip": a["title"] + ": " + a["how"], "why": "Cuts the emissions that create smog."} for a in by("sustainable")],
        "myth_buster": "Houseplants and cloth masks do very little against PM2.5; filters and N95s do."}


def llm_plan(p, air, impact):
    c = _client()
    if not c:
        return None
    try:
        msg = c.messages.create(model=MODEL, max_tokens=1800, system=SYSTEM, messages=[{
            "role": "user", "content": json.dumps({"profile": p.__dict__, "air": air, "impact": impact})}])
        txt = msg.content[0].text.strip().removeprefix("```json").removesuffix("```").strip()
        return json.loads(txt)
    except Exception as e:
        print("LLM failed, using fallback:", e)
        return None


@app.post("/api/plan")
async def plan(req: PlanReq):
    data = req.model_dump()
    data.pop("simulate_pm25")
    p = Profile(**data)
    p.members = p.members or ["adult"]
    air = await get_air(p.city, req.simulate_pm25)
    impact = build_impact(p, air)
    llm = llm_plan(p, air, impact)
    return {"air": air, "impact": impact, "advisory": advisory(air, p.members),
            "plan": llm or fallback_plan(p, air, impact), "source": "claude" if llm else "rule-engine"}


@app.post("/api/chat")
def chat(req: ChatReq):
    c = _client()
    if not c:
        return {"reply": "Add ANTHROPIC_API_KEY to enable follow-up chat. Meanwhile, see your plan above."}
    sys = SYSTEM.split("Return ONLY JSON")[0] + "Answer follow-ups in under 120 words. Context: " + json.dumps(req.context)
    msgs = req.history[-6:] + [{"role": "user", "content": req.message}]
    r = c.messages.create(model=MODEL, max_tokens=400, system=sys, messages=msgs)
    return {"reply": r.content[0].text}


app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
def index():
    return FileResponse("static/index.html")