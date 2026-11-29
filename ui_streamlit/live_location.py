from __future__ import annotations

import logging
import os
from datetime import datetime
from typing import Optional

import streamlit as st

from backend.air_data import (
    fetch_live_google_aq,
    fetch_live_open_meteo,
    reverse_geocode_location,
    search_locations,
)
from backend.models import CityPreset, HourlyForecastPoint
from .browser_widgets import render_gps_locator_button
from .styles import QUICK_LIVE_CITIES

logger = logging.getLogger(__name__)


def get_secret_or_env(key_name: str) -> str:
    """Resolve optional API credentials from environment variables or Streamlit secrets."""
    env_val = os.environ.get(key_name, "").strip()
    if env_val:
        return env_val
    try:
        return str(st.secrets.get(key_name, "")).strip()
    except (AttributeError, KeyError, FileNotFoundError):
        return ""


@st.cache_data(ttl=600, show_spinner=False)
def cached_live_air_data(
    lat: float,
    lon: float,
    google_key: str = "",
) -> tuple[Optional[list[dict]], str]:
    """Fetch and cache 24h live air quality for 10 minutes per coordinate."""
    if google_key:
        g_pts = fetch_live_google_aq(lat, lon, google_key)
        if g_pts:
            return [p.model_dump() for p in g_pts], "Live Google AQ 24h"
    om_pts = fetch_live_open_meteo(lat, lon)
    if om_pts:
        return [p.model_dump() for p in om_pts], "Live Open-Meteo 24h"
    return None, "Unavailable"


@st.cache_data(ttl=3600, show_spinner=False)
def cached_reverse_geocode(lat: float, lon: float) -> dict:
    """Cache reverse-geocoded locality names for 1 hour."""
    return reverse_geocode_location(lat, lon)


@st.cache_data(ttl=1800, show_spinner=False)
def cached_search_locations(query: str) -> list[dict]:
    """Cache city autocomplete lookups for 30 minutes."""
    return search_locations(query)


def apply_live_location(lat: float, lon: float, display_name: str, source_tag: str = "") -> bool:
    """Load live 24h air data for coordinates into Streamlit session state."""
    g_key = st.session_state.get("google_aq_key", "") or get_secret_or_env("GOOGLE_MAPS_AQ_KEY")
    raw_pts, src_label = cached_live_air_data(round(lat, 3), round(lon, 3), g_key)
    if not raw_pts:
        return False
    st.session_state.live_hourly = [HourlyForecastPoint(**p) for p in raw_pts]
    st.session_state.custom_city_name = display_name
    st.session_state.active_lat = lat
    st.session_state.active_lon = lon
    st.session_state.live_source = f"{src_label}{source_tag}"
    st.session_state.last_synced = datetime.now().strftime("%I:%M %p")
    return True


def handle_url_query_params() -> None:
    """Process incoming ?lat=...&lon=... and ?voice_q=... query parameters."""
    qp = st.query_params
    if "voice_q" in qp:
        vq = str(qp["voice_q"]).strip()
        if vq and st.session_state.handled_voice_q != vq:
            st.session_state.handled_voice_q = vq
            st.session_state.pending_coach_q = vq

    if "lat" in qp and "lon" in qp:
        try:
            q_lat = max(-90.0, min(90.0, float(qp["lat"])))
            q_lon = max(-180.0, min(180.0, float(qp["lon"])))
            q_src = str(qp.get("locsrc", "gps"))
            qp_sig = f"{q_lat:.4f},{q_lon:.4f},{q_src}"
            if st.session_state.handled_qp_key != qp_sig:
                st.session_state.handled_qp_key = qp_sig
                geo = cached_reverse_geocode(round(q_lat, 3), round(q_lon, 3))
                tag = " · Browser GPS" if q_src == "gps" else " · Browser Location"
                apply_live_location(q_lat, q_lon, geo["displayName"], tag)
        except (ValueError, TypeError) as exc:
            logger.warning("Ignoring invalid lat/lon query params: %s", exc)


def render_live_location_bar(
    *,
    active_lat: float,
    active_lon: float,
    active_location_name: str,
    city_map: dict[str, CityPreset],
) -> None:
    """Render main-page GPS button, global city search, and quick live metro buttons."""
    with st.container(border=True):
        loc_top_l, loc_top_r = st.columns([1.4, 2.2])
        with loc_top_l:
            st.markdown("**Live Location & Real-Time AQI**")
            render_gps_locator_button()
        with loc_top_r:
            search_col, btn_col = st.columns([2.4, 1.2])
            with search_col:
                city_query = st.text_input(
                    "Search any city worldwide",
                    placeholder="Search any city (e.g. Gurugram, Pune, Jaipur, Tokyo)...",
                    label_visibility="collapsed",
                )
            with btn_col:
                if st.button("🔄 Refresh Live AQI", width="stretch"):
                    if apply_live_location(active_lat, active_lon, active_location_name, " · Refreshed"):
                        st.rerun()
                    else:
                        st.warning("Live API unavailable right now; keeping current forecast.")

            if city_query.strip() and len(city_query.strip()) >= 2:
                matches = cached_search_locations(city_query.strip())
                if matches:
                    m_cols = st.columns([3, 1.3])
                    chosen_idx = m_cols[0].selectbox(
                        "Matching cities",
                        options=list(range(len(matches))),
                        format_func=lambda i: (
                            f"{matches[i]['displayName']} ({matches[i]['lat']:.2f}°, {matches[i]['lon']:.2f}°)"
                        ),
                        label_visibility="collapsed",
                    )
                    if m_cols[1].button("Load City Live", type="primary", width="stretch"):
                        loc = matches[chosen_idx]
                        if apply_live_location(loc["lat"], loc["lon"], loc["displayName"]):
                            st.rerun()
                        else:
                            st.warning("Could not fetch Open-Meteo data for that city.")

        row1_cols = st.columns(4)
        row2_cols = st.columns(4)
        all_chip_cols = row1_cols + row2_cols
        for idx, city_item in enumerate(QUICK_LIVE_CITIES):
            if all_chip_cols[idx].button(city_item["label"], key=f"qlive-{idx}", width="stretch"):
                if apply_live_location(city_item["lat"], city_item["lon"], city_item["name"]):
                    st.rerun()
                else:
                    st.warning(f"Could not reach Open-Meteo for {city_item['name']}.")
        if all_chip_cols[7].button("⚠️ Severe >250", key="q-severe", width="stretch"):
            st.query_params.clear()
            st.session_state.city_id = "severe"
            st.session_state.live_hourly = None
            st.session_state.custom_city_name = None
            st.session_state.active_lat = city_map["severe"].lat
            st.session_state.active_lon = city_map["severe"].lon
            st.session_state.live_source = "Edge Case Preset (>250 µg/m³)"
            st.session_state.last_synced = None
            st.rerun()
