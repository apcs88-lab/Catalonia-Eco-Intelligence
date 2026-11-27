from pathlib import Path
import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"


def load_data():
    plant_path = PROCESSED / "plant_observations_catalonia.csv"
    fire_path = PROCESSED / "forest_fires.csv"
    if not plant_path.exists() or not fire_path.exists():
        return None, None
    plants = pd.read_csv(plant_path)
    fires = pd.read_csv(fire_path)
    plants["year"] = pd.to_numeric(plants["year"], errors="coerce")
    fires["year"] = pd.to_numeric(fires["year"], errors="coerce")
    return plants.dropna(subset=["year"]), fires.dropna(subset=["year"])


def annual_species_summary(plants):
    if plants is None or plants.empty:
        return pd.DataFrame()
    return (
        plants.groupby(["registry_name", "year"], as_index=False)
        .agg(
            observation_records=("gbifID", "nunique"),
            comarques_recorded=("comarca", "nunique"),
            observed_comarques=("comarca", lambda x: ", ".join(sorted(set(x.dropna().astype(str))))),
        )
    )


def annual_fire_summary(fires):
    if fires is None or fires.empty:
        return pd.DataFrame()
    return (
        fires.groupby("year", as_index=False)
        .agg(
            fire_count=("fire_date", "count"),
            burned_forest_ha=("burned_forest_total_ha", "sum"),
            burned_wooded_ha=("burned_wooded_ha", "sum"),
            burned_shrub_ha=("burned_shrub_ha", "sum"),
        )
    )


def comarca_fire_summary(fires):
    return (
        fires.groupby("comarca", as_index=False)
        .agg(
            fire_count=("fire_date", "count"),
            burned_forest_ha=("burned_forest_total_ha", "sum"),
        )
        .sort_values("burned_forest_ha", ascending=False)
    )


def observation_trend_forecast(summary, taxon, horizon=5):
    """
    Exploratory linear projection of the number of comarques with GBIF records.
    It is NOT a biological population forecast.
    """
    from sklearn.linear_model import LinearRegression

    data = summary[summary["registry_name"] == taxon].dropna(
        subset=["year", "comarques_recorded"]
    )
    data = data.groupby("year", as_index=False)["comarques_recorded"].max()
    if len(data) < 5:
        return pd.DataFrame(), "At least five distinct observation years are required."

    X = data[["year"]].astype(float)
    y = data["comarques_recorded"].astype(float)
    model = LinearRegression().fit(X, y)
    years = np.arange(int(data["year"].max()) + 1,
                      int(data["year"].max()) + horizon + 1)
    pred = model.predict(years.reshape(-1, 1))
    residuals = y - model.predict(X)
    sigma = float(residuals.std(ddof=1)) if len(residuals) > 1 else 0.0
    result = pd.DataFrame({
        "year": years,
        "estimate": np.clip(pred, 0, np.nanmax(y)),
        "lower_exploratory": np.clip(pred - 1.96 * sigma, 0, None),
        "upper_exploratory": np.clip(pred + 1.96 * sigma, 0, None),
    })
    note = (
        "This is a simple linear extrapolation of the number of comarques with "
        "GBIF records. It is an observation-footprint scenario, not a forecast "
        "of plant abundance, population size or confirmed future colonisation. "
        "The interval is a rough residual band, not a formal prediction interval."
    )
    return result, note
