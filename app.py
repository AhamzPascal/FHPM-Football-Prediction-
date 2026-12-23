import os
from datetime import date, timedelta
import requests
import pandas as pd
import streamlit as st

st.set_page_config(page_title="FHPM Football Predictor", page_icon="⚽", layout="wide")

API_KEY = os.getenv("API_FOOTBALL_KEY", "")
BASE_URL = "https://v3.football.api-sports.io"

def api_get(endpoint, params=None):
    if not API_KEY:
        raise RuntimeError("API_FOOTBALL_KEY is not set. Add your API key as an environment variable.")
    response = requests.get(
        f"{BASE_URL}/{endpoint}",
        headers={"x-apisports-key": API_KEY},
        params=params or {},
        timeout=25
    )
    response.raise_for_status()
    payload = response.json()
    if payload.get("errors"):
        raise RuntimeError(str(payload["errors"]))
    return payload.get("response", [])

def poisson_prob(lam, k):
    import math
    return math.exp(-lam) * (lam ** k) / math.factorial(k)

def poisson_match_probs(home_xg, away_xg, max_goals=8):
    home_probs = [poisson_prob(home_xg, k) for k in range(max_goals + 1)]
    away_probs = [poisson_prob(away_xg, k) for k in range(max_goals + 1)]
    home_win = draw = away_win = over15 = over25 = over35 = btts = 0.0
    scores = []
    for h, ph in enumerate(home_probs):
        for a, pa in enumerate(away_probs):
            p = ph * pa
            scores.append((h, a, p))
            if h > a: home_win += p
            elif h == a: draw += p
            else: away_win += p
            if h + a >= 2: over15 += p
            if h + a >= 3: over25 += p
            if h + a >= 4: over35 += p
            if h >= 1 and a >= 1: btts += p
    scores.sort(key=lambda x: x[2], reverse=True)
    return {
        "Home win": home_win, "Draw": draw, "Away win": away_win,
        "Over 1.5": over15, "Over 2.5": over25, "Over 3.5": over35,
        "BTTS Yes": btts, "BTTS No": 1-btts,
        "Top scores": scores[:5]
    }

def get_team_stats(team_id, season, venue=None):
    params = {"team": team_id, "season": season}
    if venue:
        params["venue"] = venue
    return api_get("teams/statistics", params)

st.title("⚽ FHPM — Football Hybrid Prediction Model")
st.caption("Automated fixture lookup • Team statistics • Probability-based predictions")
st.info("Starter build: connect your API-Football key to retrieve live provider data. Predictions are estimates, not guarantees.")

with st.sidebar:
    st.header("Data settings")
    st.markdown("Set your API key as the environment variable `API_FOOTBALL_KEY`.")
    st.caption("Do not paste private API keys into a public repository.")
    season = st.number_input("Season start year", min_value=2015, max_value=date.today().year, value=date.today().year)
    st.divider()
    st.header("Fixture search")
    from_date = st.date_input("From date", value=date.today())
    to_date = st.date_input("To date", value=date.today() + timedelta(days=7))
    league_id = st.text_input("League ID (optional)", placeholder="e.g. 39 for Premier League")

tab1, tab2, tab3 = st.tabs(["Fixtures", "Team data", "Manual xG probability test"])

with tab1:
    st.subheader("Upcoming fixtures")
    if st.button("Load fixtures", type="primary"):
        try:
            params = {
                "from": from_date.strftime("%Y-%m-%d"),
                "to": to_date.strftime("%Y-%m-%d"),
    "season": int(season)
}

           if league_id.strip():
                params["league"] = int(league_id)
            fixtures = api_get("fixtures", params)
            rows = []
            for item in fixtures:
                rows.append({
                    "Date": item["fixture"]["date"],
                    "League": item["league"]["name"],
                    "Home": item["teams"]["home"]["name"],
                    "Away": item["teams"]["away"]["name"],
                    "Fixture ID": item["fixture"]["id"],
                    "Status": item["fixture"]["status"]["short"]
                })
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
            if not rows:
                st.warning("No fixtures returned for these filters.")
        except Exception as e:
            st.error(f"Could not load fixtures: {e}")

with tab2:
    st.subheader("Retrieve team statistics")
    col1, col2 = st.columns(2)
    with col1:
        team_id = st.number_input("Team ID", min_value=1, value=42)
        venue = st.selectbox("Venue filter", ["All", "Home", "Away"])
    with col2:
        stats_season = st.number_input("Stats season", min_value=2015, max_value=date.today().year, value=int(season))
    if st.button("Load team stats"):
        try:
            result = get_team_stats(int(team_id), int(stats_season), None if venue == "All" else venue.lower())
            st.json(result[0] if result else {})
        except Exception as e:
            st.error(f"Could not load team statistics: {e}")

with tab3:
    st.subheader("Poisson probability calculator")
    c1, c2 = st.columns(2)
    with c1:
        home_xg = st.number_input("Home expected goals (λ)", min_value=0.05, max_value=6.0, value=1.55, step=0.05)
    with c2:
        away_xg = st.number_input("Away expected goals (λ)", min_value=0.05, max_value=6.0, value=1.10, step=0.05)
    if st.button("Calculate probabilities"):
        result = poisson_match_probs(home_xg, away_xg)
        metrics = {k: f"{v:.1%}" for k, v in result.items() if isinstance(v, float)}
        st.subheader("Outcome probabilities")
        st.dataframe(pd.DataFrame([metrics]), use_container_width=True, hide_index=True)
        st.subheader("Most likely scorelines")
        st.dataframe(pd.DataFrame([
            {"Score": f"{h}-{a}", "Probability": f"{p:.1%}"} for h, a, p in result["Top scores"]
        ]), use_container_width=True, hide_index=True)

st.divider()
st.caption("FHPM is a decision-support/statistical tool. Football outcomes remain uncertain; probabilities are not guarantees.")
