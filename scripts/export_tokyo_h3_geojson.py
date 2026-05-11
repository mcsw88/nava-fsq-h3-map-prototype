import duckdb
import json
from pathlib import Path
import h3

input_path = r"C:\nava-fsq\output\tokyo_fsq_places.parquet"

output_dir = Path(r"C:\nava-fsq\output")
output_dir.mkdir(parents=True, exist_ok=True)

output_path = output_dir / "tokyo_h3_density.geojson"

# H3 해상도
# 8 = 도시 큰 구역
# 9 = 동네 단위
# 10 = 더 촘촘한 블록 단위
H3_RESOLUTION = 9

con = duckdb.connect()

rows = con.execute(f"""
    SELECT
        latitude,
        longitude,
        CAST(fsq_category_labels AS VARCHAR) AS category_text
    FROM read_parquet('{input_path}')
    WHERE latitude IS NOT NULL
      AND longitude IS NOT NULL
      AND name IS NOT NULL
      AND latitude BETWEEN 35.62 AND 35.73
      AND longitude BETWEEN 139.65 AND 139.78
    ORDER BY hash(fsq_place_id)
    LIMIT 100000
""").fetchall()


def latlng_to_h3(lat, lng, res):
    if hasattr(h3, "latlng_to_cell"):
        return h3.latlng_to_cell(lat, lng, res)
    return h3.geo_to_h3(lat, lng, res)


def h3_boundary(cell):
    if hasattr(h3, "cell_to_boundary"):
        boundary = h3.cell_to_boundary(cell)
    else:
        boundary = h3.h3_to_geo_boundary(cell)

    # h3 boundary는 보통 [lat, lng] 순서
    # GeoJSON은 [lng, lat] 순서
    return [[lng, lat] for lat, lng in boundary]


def classify_category(category_text: str) -> str:
    text = (category_text or "").lower()

    if any(k in text for k in ["cafe", "coffee", "tea house"]):
        return "cafe"
    if any(k in text for k in ["bar", "sake bar", "pub", "nightclub"]):
        return "drink"
    if any(k in text for k in ["dining", "restaurant", "ramen", "noodle", "sushi", "bbq", "bakery", "food"]):
        return "food"
    if any(k in text for k in ["museum", "gallery", "arts", "theater", "music venue", "cinema"]):
        return "culture"
    if any(k in text for k in ["park", "landmarks", "outdoors", "bridge", "garden", "scenic"]):
        return "outdoor"
    if any(k in text for k in ["retail", "store", "shopping", "bookstore", "convenience", "fashion"]):
        return "retail"
    if any(k in text for k in ["transport", "station", "bus stop", "parking", "road", "intersection"]):
        return "transit"
    return "other"


cells = {}

for lat, lng, category_text in rows:
    cell = latlng_to_h3(float(lat), float(lng), H3_RESOLUTION)
    poi_type = classify_category(category_text)

    if cell not in cells:
        cells[cell] = {
            "count": 0,
            "food": 0,
            "cafe": 0,
            "drink": 0,
            "culture": 0,
            "outdoor": 0,
            "retail": 0,
            "transit": 0,
            "other": 0,
        }

    cells[cell]["count"] += 1
    cells[cell][poi_type] += 1


max_count = max([v["count"] for v in cells.values()]) if cells else 1

features = []

for cell, data in cells.items():
    boundary = h3_boundary(cell)

    # polygon 닫기
    if boundary[0] != boundary[-1]:
        boundary.append(boundary[0])

    dominant_type = max(
        ["food", "cafe", "drink", "culture", "outdoor", "retail", "transit", "other"],
        key=lambda key: data[key]
    )

    density_score = round(data["count"] / max_count, 4)

    features.append({
        "type": "Feature",
        "geometry": {
            "type": "Polygon",
            "coordinates": [boundary]
        },
        "properties": {
            "h3_id": cell,
            "count": data["count"],
            "density_score": density_score,
            "dominant_type": dominant_type,
            "food": data["food"],
            "cafe": data["cafe"],
            "drink": data["drink"],
            "culture": data["culture"],
            "outdoor": data["outdoor"],
            "retail": data["retail"],
            "transit": data["transit"],
            "other": data["other"],
        }
    })

geojson = {
    "type": "FeatureCollection",
    "features": features
}

with open(output_path, "w", encoding="utf-8") as f:
    json.dump(geojson, f, ensure_ascii=False)

print(f"Saved: {output_path}")
print(f"H3 cell count: {len(features)}")
print(f"Max POI count in one cell: {max_count}")