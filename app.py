from pathlib import Path
import json
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from analysis.analysis_utils import (
    load_data, annual_species_summary, annual_fire_summary,
    comarca_fire_summary, observation_trend_forecast
)

ROOT = Path(__file__).resolve().parent
st.set_page_config(page_title="Catalonia Eco-Intelligence", page_icon="🌿", layout="wide")

st.title("🌿 Catalonia Eco-Intelligence")
st.caption("Plant observations • Forest fires • Climate and ecosystem-risk context")

plants, fires = load_data()
metadata_path = ROOT / "data" / "processed" / "metadata.json"

if plants is None or fires is None:
    st.warning(
        "No processed data found yet. Run `python analysis/data_pipeline.py` "
        "from the project folder first. See README.md for setup instructions."
    )
    st.stop()

summary = annual_species_summary(plants)
fire_summary = annual_fire_summary(fires)

with st.sidebar:
    st.header("Filters")
    species_options = sorted(plants["registry_name"].dropna().unique().tolist())
    selected_species = st.selectbox("Plant taxon", species_options)
    min_year = int(plants["year"].min())
    max_year = int(plants["year"].max())
    year_range = st.slider(
        "Observation years",
        min_value=min_year,
        max_value=max_year,
        value=(min_year, max_year),
    )

filtered = plants[
    (plants["registry_name"] == selected_species)
    & (plants["year"].between(year_range[0], year_range[1]))
].copy()

c1, c2, c3, c4 = st.columns(4)
c1.metric("GBIF records", f"{len(filtered):,}")
c2.metric("Comarques with records", f"{filtered['comarca'].nunique():,}")
c3.metric("First observation year", str(int(filtered["year"].min())) if len(filtered) else "—")
c4.metric("Last observation year", str(int(filtered["year"].max())) if len(filtered) else "—")

tab1, tab2, tab3, tab4 = st.tabs([
    "Overview", "Plant observations", "Forest fires", "Forecast & recommendations"
])

with tab1:
    st.subheader("What this dashboard measures")
    st.markdown(
        """
        This project combines **GBIF plant occurrence records** with official
        **Catalonia forest-fire records**. GBIF records describe where and when
        a taxon was observed; they do **not** measure the number of individual
        plants or population size.
        """
    )
    left, right = st.columns(2)
    with left:
        st.metric("Plant occurrence records in dataset", f"{len(plants):,}")
        st.metric("Taxa queried", f"{plants['registry_name'].nunique():,}")
    with right:
        st.metric("Forest-fire records", f"{len(fires):,}")
        st.metric("Comarques in plant observations", f"{plants['comarca'].nunique():,}")

    annual = summary[summary["registry_name"] == selected_species]
    if not annual.empty:
        fig = px.line(
            annual, x="year", y="observation_records", markers=True,
            title=f"GBIF observation records by year — {selected_species}",
            labels={"year": "Year", "observation_records": "Number of records"},
        )
        st.plotly_chart(fig, use_container_width=True)
    st.info(
        "Interpretation: a rise in records may reflect more observers, digitisation "
        "or better reporting, not necessarily an increase in plant abundance."
    )

with tab2:
    st.subheader("Plant occurrence records")
    if filtered.empty:
        st.info("No records for this taxon in the selected period.")
    else:
        annual = (
            filtered.groupby("year", as_index=False)
            .agg(records=("gbifID", "nunique"), comarques=("comarca", "nunique"))
        )
        fig = px.line(
            annual, x="year", y=["records", "comarques"], markers=True,
            title="Observation records and comarques represented",
            labels={"value": "Count", "year": "Year", "variable": "Indicator"},
        )
        st.plotly_chart(fig, use_container_width=True)

        comarca_counts = (
            filtered.groupby("comarca", as_index=False)
            .agg(records=("gbifID", "nunique"))
            .sort_values("records", ascending=False)
        )
        fig2 = px.bar(
            comarca_counts.head(20), x="records", y="comarca", orientation="h",
            title="Comarques with the most records",
            labels={"records": "GBIF records", "comarca": "Comarca"},
        )
        st.plotly_chart(fig2, use_container_width=True)

        map_data = filtered.dropna(subset=["decimalLatitude", "decimalLongitude"])
        if not map_data.empty:
            st.map(map_data.rename(columns={
                "decimalLatitude": "lat", "decimalLongitude": "lon"
            })[["lat", "lon"]], size=8)

        with st.expander("View filtered records"):
            st.dataframe(filtered.drop(columns=["geometry"], errors="ignore"), use_container_width=True)

with tab3:
    st.subheader("Forest fires in Catalonia")
    fire_filtered = fires[fires["year"].between(year_range[0], year_range[1])]
    annual_fire = annual_fire_summary(fire_filtered)
    if not annual_fire.empty:
        fig = px.bar(
            annual_fire, x="year", y="burned_forest_ha",
            title="Forest area burned by year",
            labels={"year": "Year", "burned_forest_ha": "Burned forest (ha)"},
        )
        st.plotly_chart(fig, use_container_width=True)

        by_comarca = comarca_fire_summary(fire_filtered).head(15)
        fig2 = px.bar(
            by_comarca, x="burned_forest_ha", y="comarca", orientation="h",
            title="Comarques with largest recorded burned forest area",
            labels={"burned_forest_ha": "Burned forest (ha)", "comarca": "Comarca"},
        )
        st.plotly_chart(fig2, use_container_width=True)
    st.caption(
        "Fire records are available for 2011–2024 in the source dataset. "
        "The year filter is shared with the plant-observation panel."
    )

with tab4:
    st.subheader("Exploratory observation-footprint projection")
    forecast, note = observation_trend_forecast(summary, selected_species, horizon=5)
    st.warning(note)
    annual = summary[summary["registry_name"] == selected_species]
    if not annual.empty:
        historical = annual.groupby("year", as_index=False)["comarques_recorded"].max()
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=historical["year"], y=historical["comarques_recorded"],
            mode="lines+markers", name="Historical GBIF footprint"
        ))
        if not forecast.empty:
            fig.add_trace(go.Scatter(
                x=forecast["year"], y=forecast["estimate"],
                mode="lines+markers", name="Linear scenario"
            ))
            fig.add_trace(go.Scatter(
                x=list(forecast["year"]) + list(forecast["year"][::-1]),
                y=list(forecast["upper_exploratory"]) + list(forecast["lower_exploratory"][::-1]),
                fill="toself", mode="lines", line={"width": 0},
                name="Exploratory residual band"
            ))
        fig.update_layout(
            title="Number of comarques represented in GBIF records",
            xaxis_title="Year", yaxis_title="Comarques with records"
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Not enough annual data to draw a trend.")

    st.markdown("### Screening recommendations")
    st.markdown(
        """
        - **Monitor:** taxa with records in several comarques or an expanding
          observation footprint should be reviewed by local ecologists.
        - **Verify status:** consult EXOCAT and the Spanish/EU invasive-species
          catalogues before classifying a taxon as invasive.
        - **Restore:** prioritise locally native species and habitat-specific
          restoration plans, not generic planting lists.
        - **Do not infer removal decisions from this dashboard:** field surveys,
          ecological impact assessment and official protocols are required.
        """
    )

    st.markdown("### Scientific and official sources")
    st.markdown(
        """
        - [GBIF occurrence data](https://www.gbif.org/)
        - [EXOCAT invasive alien species database](https://exocatdb.creaf.cat/base_dades/)
        - [Catalonia forest-fire open data, 2011–2024](https://analisi.transparenciacatalunya.cat/d/bks7-dkfd)
        - [Comarca administrative boundaries](https://analisi.transparenciacatalunya.cat/d/aasi-gwnd)
        - [Catalan Forest Laboratory — DEBOSCAT, Meteoland, CatDrought](https://laboratoriforestal.creaf.cat/en/)
        - [geoSABINA plant ecology database paper (2026)](https://www.nature.com/articles/s41597-026-06757-8)
        """
    )

if metadata_path.exists():
    with st.expander("Data provenance and limitations"):
        meta = json.loads(metadata_path.read_text(encoding="utf-8"))
        st.json(meta)
