import streamlit as st
import pandas as pd
import folium
from streamlit_folium import st_folium
from datetime import datetime, timedelta
import requests
import ast

# --------------------------
# Load Data from API
# --------------------------
@st.cache_data
def load_data():
    url = "https://health.data.ny.gov/resource/cnih-y5dw.json"
    five_years_ago = (datetime.now() - timedelta(days=5*365)).strftime("%Y-%m-%dT%H:%M:%S")

    params = {
        "$limit": 50000,
        "$where": f"date >= '{five_years_ago}'"
    }

    response = requests.get(url, params=params)
    data = response.json()
    df = pd.DataFrame(data)

    # Ensure datetime
    if "date" in df.columns:
        df["inspection_date"] = pd.to_datetime(df["date"], errors="coerce")

    # Extract latitude/longitude
    if "location1" in df.columns:
        def parse_location(loc):
            if isinstance(loc, dict):
                return float(loc.get("latitude", float("nan"))), float(loc.get("longitude", float("nan")))
            elif isinstance(loc, str):
                try:
                    loc_dict = ast.literal_eval(loc)
                    return float(loc_dict.get("latitude", float("nan"))), float(loc_dict.get("longitude", float("nan")))
                except:
                    return None, None
            return None, None

        df[["latitude", "longitude"]] = df["location1"].apply(lambda x: pd.Series(parse_location(x)))
    else:
        df["latitude"] = None
        df["longitude"] = None

    return df

df = load_data()

# --------------------------
# Filter only records WITH violations
# --------------------------
df_violations = df[df["violations"].notna()].copy()

# --------------------------
# Sidebar Filters
# --------------------------
st.sidebar.header("Filters")

counties = sorted(df_violations.get("county", pd.Series()).dropna().unique())
selected_county = st.sidebar.selectbox("Select County", ["All"] + counties)

if selected_county != "All":
    zips = sorted(df_violations[df_violations["county"] == selected_county]["zip_code"].dropna().unique())
else:
    zips = sorted(df_violations["zip_code"].dropna().unique())

selected_zip = st.sidebar.selectbox("Select ZIP Code", ["All"] + list(map(str, zips)))

# City filter (multi-select)
if selected_county != "All":
    cities = sorted(df_violations[df_violations["county"] == selected_county]["city"].dropna().unique())
else:
    cities = sorted(df_violations["city"].dropna().unique())

selected_cities = st.sidebar.multiselect("Select City (optional)", cities)

# Apply filters
df_filtered = df_violations.copy()
if selected_county != "All":
    df_filtered = df_filtered[df_filtered["county"] == selected_county]
if selected_zip != "All":
    df_filtered = df_filtered[df_filtered["zip_code"].astype(str) == selected_zip]
if selected_cities:
    df_filtered = df_filtered[df_filtered["city"].isin(selected_cities)]

# --------------------------
# Map (lighter, violations only)
# --------------------------
st.title("📍 NY Facility Health Violations (Last 5 Years)")

if not df_filtered.empty and df_filtered["latitude"].notna().any():
    lat_center = df_filtered["latitude"].dropna().mean()
    lon_center = df_filtered["longitude"].dropna().mean()
    m = folium.Map(location=[lat_center, lon_center], zoom_start=11, tiles="CartoDB positron")

    for _, row in df_filtered.iterrows():
        if pd.notna(row["latitude"]) and pd.notna(row["longitude"]):
            popup_text = f"""
            <b>{row['facility']}</b><br>
            {row['address']}, {row['city']} {row['zip_code']}<br>
            <b>Date:</b> {row['inspection_date'].date() if pd.notna(row['inspection_date']) else 'Unknown'}<br>
            <b>Violations:</b> {row['violations']}
            """
            folium.Marker(
                location=[row["latitude"], row["longitude"]],
                popup=popup_text,
                icon=folium.Icon(color="red", icon="info-sign")
            ).add_to(m)

    st_folium(m, width=800, height=500)
else:
    st.warning("No facilities with violations found for selected filters.")

# --------------------------
# Detailed Violations (Chronological Only)
# --------------------------
st.subheader("🔎 Detailed Violations (Chronological Order)")

if not df_filtered.empty:
    df_sorted = df_filtered.sort_values("inspection_date", ascending=False)

    for _, row in df_sorted.iterrows():
        st.markdown(f"""
        ### {row['facility']}
        - **Date:** {row['inspection_date'].date() if pd.notna(row['inspection_date']) else "Unknown"}
        - **Violations:** {row['violations']}
        """)
else:
    st.info("No violation records to display for current filter selection.")
