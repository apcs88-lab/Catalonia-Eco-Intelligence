"""
Download and prepare public data for Catalonia Eco-Intelligence.

Run:
    python analysis/data_pipeline.py

Sources:
- Forest fires 2011-2024: Generalitat open data (Socrata)
- Comarca boundaries: Generalitat open data (GeoJSON)
- Plant observations: GBIF occurrence API (Spain records, spatially filtered to Catalonia)

Important:
GBIF records are observations, NOT population counts. They are affected by observer effort.
"""
from pathlib import Path
import json
import time
import requests
import pandas as pd
import geopandas as gpd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
RAW.mkdir(parents=True, exist_ok=True)
PROCESSED.mkdir(parents=True, exist_ok=True)

FIRE_URL = (
    "https://analisi.transparenciacatalunya.cat/api/v3/views/"
    "bks7-dkfd/export.csv?accessType=DOWNLOAD"
)
COMARCA_GEOJSON_URL = (
    "https://analisi.transparenciacatalunya.cat/api/v3/views/"
    "aasi-gwnd/query.geojson?accessType=DOWNLOAD"
)
GBIF_API = "https://api.gbif.org/v1"
START_YEAR = 2010
END_YEAR = 2026
MAX_RECORDS_PER_TAXON = 20000
TIMEOUT = 60
HEADERS = {"User-Agent": "CataloniaEcoIntelligenceStudentProject/1.0 (educational)"}


def download_file(url: str, destination: Path) -> None:
    print(f"Downloading: {url}")
    response = requests.get(url, timeout=TIMEOUT, headers=HEADERS)
    response.raise_for_status()
    destination.write_bytes(response.content)
    print(f"Saved: {destination} ({len(response.content):,} bytes)")


def load_comarques() -> gpd.GeoDataFrame:
    path = RAW / "comarques.geojson"
    if not path.exists():
        download_file(COMARCA_GEOJSON_URL, path)

    gdf = gpd.read_file(path)
    if gdf.crs is None:
        # Socrata GeoJSON is normally WGS84; assign only if metadata is absent.
        gdf = gdf.set_crs("EPSG:4326")
    else:
        gdf = gdf.to_crs("EPSG:4326")

    possible_names = [
        "nom_comarca", "comarca", "NOM_COMAR", "NOMCOMAR",
        "nomcomarca", "name", "NAME"
    ]
    name_col = next((c for c in possible_names if c in gdf.columns), None)
    if name_col is None:
        candidates = [c for c in gdf.columns if "comar" in c.lower() or "nom" in c.lower()]
        if candidates:
            name_col = candidates[0]
        else:
            raise ValueError(
                "Cannot identify comarca name field in boundary file. "
                f"Available fields: {list(gdf.columns)}"
            )

    gdf = gdf[[name_col, "geometry"]].rename(columns={name_col: "comarca"})
    gdf["comarca"] = gdf["comarca"].astype(str).str.strip()
    return gdf


def download_fires() -> pd.DataFrame:
    path = RAW / "forest_fires_2011_2024.csv"
    if not path.exists():
        download_file(FIRE_URL, path)

    df = pd.read_csv(path)
    # Socrata field names may be Catalan and are normalized here.
    rename = {
        "DATA INCENDI": "fire_date",
        "data_incendi": "fire_date",
        "COMARCA": "comarca",
        "comarca": "comarca",
        "HAARBRADES": "burned_wooded_ha",
        "haarbrades": "burned_wooded_ha",
        "HANOARBRAD": "burned_shrub_ha",
        "hanoarbrad": "burned_shrub_ha",
        "HANOFOREST": "burned_nonforest_ha",
        "hanoforest": "burned_nonforest_ha",
        "HAFORESTAL": "burned_forest_total_ha",
        "haforestal": "burned_forest_total_ha",
    }
    df = df.rename(columns={c: rename.get(c, c) for c in df.columns})
    required = ["fire_date", "comarca"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Fire dataset missing columns {missing}. Found: {list(df.columns)}")

    df["fire_date"] = pd.to_datetime(df["fire_date"], errors="coerce", dayfirst=True)
    df["year"] = df["fire_date"].dt.year
    for col in ["burned_wooded_ha", "burned_shrub_ha",
                "burned_nonforest_ha", "burned_forest_total_ha"]:
        if col not in df.columns:
            df[col] = 0.0
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)

    df["comarca"] = df["comarca"].astype(str).str.strip()
    df = df.dropna(subset=["year", "comarca"])
    df.to_csv(PROCESSED / "forest_fires.csv", index=False)
    return df


def gbif_match(name: str, rank: str):
    response = requests.get(
        f"{GBIF_API}/species/match",
        params={"name": name, "strict": "true"},
        timeout=TIMEOUT,
        headers=HEADERS,
    )
    response.raise_for_status()
    data = response.json()
    if not data.get("usageKey"):
        raise ValueError(f"GBIF could not resolve taxon: {name}")
    if rank == "SPECIES" and data.get("rank") != "SPECIES":
        raise ValueError(
            f"{name} matched as {data.get('rank')}, not SPECIES. "
            "Check the scientific name before proceeding."
        )
    return data


def fetch_gbif_taxon(name: str, rank: str) -> pd.DataFrame:
    match = gbif_match(name, rank)
    taxon_key = match["usageKey"]
    print(f"GBIF taxon: {name} -> key {taxon_key} ({match.get('rank')})")

    records = []
    offset = 0
    page_size = 300
    max_records = MAX_RECORDS_PER_TAXON

    while offset < max_records:
        params = {
            "taxonKey": taxon_key,
            "country": "ES",
            "hasCoordinate": "true",
            "year": f"{START_YEAR},{END_YEAR}",
            "limit": page_size,
            "offset": offset,
        }
        response = requests.get(
            f"{GBIF_API}/occurrence/search",
            params=params,
            timeout=TIMEOUT,
            headers=HEADERS,
        )
        response.raise_for_status()
        payload = response.json()
        batch = payload.get("results", [])
        if not batch:
            break

        for item in batch:
            records.append({
                "gbifID": item.get("gbifID"),
                "scientificName": item.get("scientificName"),
                "taxonKey": taxon_key,
                "query_taxon": name,
                "year": item.get("year"),
                "eventDate": item.get("eventDate"),
                "decimalLongitude": item.get("decimalLongitude"),
                "decimalLatitude": item.get("decimalLatitude"),
                "basisOfRecord": item.get("basisOfRecord"),
                "datasetName": item.get("datasetName"),
                "institutionCode": item.get("institutionCode"),
                "recordedBy": item.get("recordedBy"),
                "coordinateUncertaintyInMeters": item.get("coordinateUncertaintyInMeters"),
                "license": item.get("license"),
            })

        offset += len(batch)
        if len(batch) < page_size or offset >= payload.get("count", 0):
            break
        time.sleep(0.15)

    df = pd.DataFrame(records)
    if df.empty:
        return df

    df["year"] = pd.to_numeric(df["year"], errors="coerce")
    df["decimalLongitude"] = pd.to_numeric(df["decimalLongitude"], errors="coerce")
    df["decimalLatitude"] = pd.to_numeric(df["decimalLatitude"], errors="coerce")
    df = df.dropna(subset=["year", "decimalLongitude", "decimalLatitude"])
    return df


def main():
    registry_path = ROOT / "species_registry.csv"
    registry = pd.read_csv(registry_path)
    comarques = load_comarques()

    fires = download_fires()
    print(f"Fire records: {len(fires):,}")

    all_records = []
    for row in registry.itertuples(index=False):
        try:
            data = fetch_gbif_taxon(row.scientific_name, row.query_rank)
            if not data.empty:
                data["registry_name"] = row.scientific_name
                all_records.append(data)
            print(f"  Retrieved {len(data):,} records for {row.scientific_name}")
        except Exception as exc:
            print(f"WARNING: skipped {row.scientific_name}: {exc}")

    if not all_records:
        raise RuntimeError(
            "No GBIF records were retrieved. Check internet access, taxon names, "
            "or GBIF availability."
        )

    occurrences = pd.concat(all_records, ignore_index=True).drop_duplicates(subset=["gbifID"])
    points = gpd.GeoDataFrame(
        occurrences,
        geometry=gpd.points_from_xy(
            occurrences["decimalLongitude"], occurrences["decimalLatitude"]
        ),
        crs="EPSG:4326",
    )

    # Keep only observations that fall inside Catalonia's official comarca polygons.
    joined = gpd.sjoin(points, comarques, how="inner", predicate="within")
    joined = joined.drop(columns=["geometry", "index_right"], errors="ignore")
    joined["year"] = joined["year"].astype(int)
    joined.to_csv(PROCESSED / "plant_observations_catalonia.csv", index=False)

    metadata = {
        "generated_utc": pd.Timestamp.utcnow().isoformat(),
        "period": [START_YEAR, END_YEAR],
        "gbif_records_downloaded_before_spatial_filter": int(len(occurrences)),
        "gbif_records_inside_catalonia": int(len(joined)),
        "fire_records": int(len(fires)),
        "taxa_requested": registry["scientific_name"].tolist(),
        "sources": {
            "GBIF": "https://www.gbif.org/",
            "EXOCAT": "https://exocatdb.creaf.cat/base_dades/",
            "fires": "https://analisi.transparenciacatalunya.cat/d/bks7-dkfd",
            "comarca_boundaries": "https://analisi.transparenciacatalunya.cat/d/aasi-gwnd",
        },
        "limitations": [
            "GBIF occurrence records are observations, not abundance or population census data.",
            "Observation effort varies by place, year, observer and dataset.",
            "Genus-level queries (Opuntia, Carpobrotus) must not be interpreted as a single species.",
            "A point falling in a comarca polygon does not establish population size.",
            "The fire dataset covers 2011-2024; do not silently extrapolate it as observed data.",
        ],
    }
    (PROCESSED / "metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("\nPipeline completed.")
    print(f"Plant observations in Catalonia: {len(joined):,}")
    print(f"Files saved in: {PROCESSED}")


if __name__ == "__main__":
    main()
