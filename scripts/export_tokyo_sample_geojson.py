import duckdb
import json
import math
from pathlib import Path
import h3

# INPUT: FSQ에서 도쿄권만 추출해둔 Parquet 파일
input_path = r"C:\nava-fsq\output\tokyo_fsq_places.parquet"

# OUTPUT: MapLibre가 읽을 개별 POI GeoJSON
output_dir = Path(r"C:\nava-fsq\output")
output_dir.mkdir(parents=True, exist_ok=True)

output_path = output_dir / "tokyo_poi_sample.geojson"

# IMPORTANT:
# H3 해상도는 export_tokyo_h3_geojson.py의 H3_RESOLUTION과 반드시 같아야 한다.
# 같은 해상도여야 H3 셀과 POI의 h3_id가 정확히 연결된다.
H3_RESOLUTION = 9

# 샘플 개수
# 지금은 성능 테스트 겸 100,000개 기준
LIMIT_COUNT = 100000

con = duckdb.connect()


CATEGORY_KO_MAP = {
    "Dining and Drinking": "음식/음료",
    "Restaurant": "식당",
    "Asian Restaurant": "아시아 음식점",
    "Noodle Restaurant": "면 요리점",
    "Ramen Restaurant": "라멘집",
    "Japanese Restaurant": "일식당",
    "Sushi Restaurant": "스시집",
    "BBQ Joint": "바비큐 식당",
    "Indian Restaurant": "인도 음식점",
    "Cafe, Coffee, and Tea House": "카페/커피/찻집",
    "Coffee Shop": "커피숍",
    "Bar": "바",
    "Sake Bar": "사케바/이자카야",
    "Pub": "펍",
    "Bakery": "베이커리",
    "Retail": "상점",
    "Convenience Store": "편의점",
    "Shopping Mall": "쇼핑몰",
    "Bookstore": "서점",
    "Fashion Retail": "패션 상점",
    "Clothing Store": "의류점",
    "Arts and Entertainment": "문화/엔터테인먼트",
    "Museum": "박물관",
    "Art Gallery": "갤러리",
    "Music Venue": "공연장",
    "Theater": "극장",
    "Landmarks and Outdoors": "랜드마크/야외",
    "Park": "공원",
    "Bridge": "다리",
    "Structure": "구조물",
    "Travel and Transportation": "교통/이동",
    "Transport Hub": "교통 거점",
    "Bus Stop": "버스정류장",
    "Train Station": "기차역",
    "Metro Station": "지하철역",
    "Parking": "주차장",
    "Road": "도로",
    "Intersection": "교차로",
    "Health and Medicine": "의료",
    "Dentist": "치과",
    "Physician": "의사",
    "Doctor's Office": "의원",
    "Pharmacy": "약국",
    "Business and Professional Services": "업무/전문 서비스",
    "Office": "사무실",
    "Real Estate": "부동산",
    "Construction": "건설",
    "Community and Government": "공공/커뮤니티",
    "Government Building": "공공기관",
    "Residential Building": "주거 건물",
    "Lodging": "숙박",
    "Hotel": "호텔",
}

REGION_KO_MAP = {
    "東京都": "도쿄도",
    "東京": "도쿄",
    "神奈川県": "가나가와현",
    "千葉県": "지바현",
    "埼玉県": "사이타마현",
}

LOCALITY_KO_MAP = {
    "大田区": "오타구",
    "渋谷区": "시부야구",
    "新宿区": "신주쿠구",
    "港区": "미나토구",
    "中央区": "주오구",
    "千代田区": "지요다구",
    "台東区": "다이토구",
    "品川区": "시나가와구",
    "目黒区": "메구로구",
    "世田谷区": "세타가야구",
    "杉並区": "스기나미구",
    "中野区": "나카노구",
    "豊島区": "도시마구",
    "文京区": "분쿄구",
    "墨田区": "스미다구",
    "江東区": "고토구",
    "横浜市": "요코하마시",
}


def clean(value):
    if value is None:
        return ""
    if isinstance(value, float) and math.isnan(value):
        return ""
    return str(value)


def normalize_category_text(value: str) -> str:
    value = clean(value).strip()

    if not value or value == "<NA>":
        return ""

    value = value.strip("[]")
    value = value.replace("'", "").replace('"', "")
    return value.strip()


def translate_category_path(category_text: str) -> str:
    category_text = normalize_category_text(category_text)

    if not category_text:
        return ""

    # 여러 카테고리 경로가 섞여 있을 수 있으므로 1차 테스트에서는 첫 번째 경로 우선
    first_path = category_text.split(",")[0].strip()

    parts = [p.strip() for p in first_path.split(">")]
    translated = [CATEGORY_KO_MAP.get(part, part) for part in parts if part]

    return " > ".join(translated)


def get_last_category_ko(category_text: str) -> str:
    ko_path = translate_category_path(category_text)

    if not ko_path:
        return ""

    return ko_path.split(">")[-1].strip()


def translate_region(value: str) -> str:
    value = clean(value).strip()
    return REGION_KO_MAP.get(value, value)


def translate_locality(value: str) -> str:
    value = clean(value).strip()
    return LOCALITY_KO_MAP.get(value, value)


def latlng_to_h3(lat: float, lng: float, res: int) -> str:
    """
    같은 이름 주의:
    - 여기서 만든 h3_id는 POI 하나하나의 h3_id다.
    - tokyo_h3_density.geojson 안의 h3_id와 같은 값이어야 한다.
    - 그래야 '선택한 H3 셀 안의 POI만 강조'가 가능하다.
    """
    if hasattr(h3, "latlng_to_cell"):
        return h3.latlng_to_cell(lat, lng, res)

    return h3.geo_to_h3(lat, lng, res)


def classify_nava_type(category_text: str):
    """
    FSQ 카테고리를 Nava 내부 타입으로 변환.
    이 값은 HTML의 nava_type 필터와 색상 분기에 사용된다.
    """
    text = normalize_category_text(category_text).lower()

    if not text:
        return "unknown", "미분류 장소"

    if any(k in text for k in ["cafe", "coffee", "tea house"]):
        return "cafe", "휴식/카페 후보"

    if any(k in text for k in ["bar", "sake bar", "pub", "nightclub"]):
        return "drink", "저녁/술집 후보"

    if any(k in text for k in [
        "dining and drinking",
        "restaurant",
        "ramen",
        "noodle",
        "sushi",
        "bbq",
        "bakery",
        "food",
    ]):
        return "food", "식사 후보"

    if any(k in text for k in [
        "museum",
        "gallery",
        "arts and entertainment",
        "theater",
        "music venue",
        "cinema",
    ]):
        return "culture", "문화 방문 후보"

    if any(k in text for k in [
        "landmarks and outdoors",
        "park",
        "bridge",
        "trail",
        "scenic",
        "garden",
        "structure",
    ]):
        return "outdoor", "산책/야외 후보"

    if any(k in text for k in [
        "retail",
        "store",
        "shopping",
        "bookstore",
        "convenience",
        "fashion",
        "clothing",
    ]):
        return "retail", "상점/쇼핑 후보"

    if any(k in text for k in [
        "travel and transportation",
        "transport hub",
        "bus stop",
        "station",
        "parking",
        "road",
        "intersection",
        "airport",
    ]):
        return "transit", "이동/교통 지점"

    if any(k in text for k in [
        "health",
        "medicine",
        "dentist",
        "doctor",
        "physician",
        "pharmacy",
    ]):
        return "health", "의료/생활 시설"

    if any(k in text for k in [
        "business and professional services",
        "office",
        "real estate",
        "construction",
        "metals",
        "recycling",
    ]):
        return "business", "업무/서비스 시설"

    if any(k in text for k in [
        "community and government",
        "government",
        "residential",
        "school",
        "fire station",
        "police",
    ]):
        return "utility", "생활/공공 시설"

    if any(k in text for k in [
        "lodging",
        "hotel",
        "hostel",
        "guest house",
    ]):
        return "lodging", "숙박 후보"

    return "unknown", "미분류 장소"


def build_subtitle_ko(category_text: str, nava_role_ko: str) -> str:
    last_category = get_last_category_ko(category_text)

    if last_category:
        return last_category

    return nava_role_ko


rows = con.execute(f"""
    SELECT
        fsq_place_id,
        name,
        latitude,
        longitude,
        address,
        locality,
        region,
        postcode,
        country,
        date_created,
        date_refreshed,
        date_closed,
        tel,
        website,
        email,
        facebook_id,
        instagram,
        twitter,
        CAST(fsq_category_ids AS VARCHAR) AS category_ids,
        CAST(fsq_category_labels AS VARCHAR) AS category_text,
        CAST(unresolved_flags AS VARCHAR) AS unresolved_flags
    FROM read_parquet('{input_path}')
    WHERE latitude IS NOT NULL
      AND longitude IS NOT NULL
      AND name IS NOT NULL
      AND latitude BETWEEN 35.62 AND 35.73
      AND longitude BETWEEN 139.65 AND 139.78
    ORDER BY hash(fsq_place_id)
    LIMIT {LIMIT_COUNT}
""").fetchall()

features = []

for row in rows:
    (
        fsq_place_id,
        name,
        latitude,
        longitude,
        address,
        locality,
        region,
        postcode,
        country,
        date_created,
        date_refreshed,
        date_closed,
        tel,
        website,
        email,
        facebook_id,
        instagram,
        twitter,
        category_ids,
        category_text,
        unresolved_flags,
    ) = row

    lat = float(latitude)
    lng = float(longitude)

    # POINT-H3 연결 핵심
    # 이 h3_id가 있어야 HTML에서 선택된 H3 셀 안의 POI만 강조 가능.
    h3_id = latlng_to_h3(lat, lng, H3_RESOLUTION)

    category_original = normalize_category_text(category_text)
    category_ko = translate_category_path(category_text)
    nava_type, nava_role_ko = classify_nava_type(category_text)
    subtitle_ko = build_subtitle_ko(category_text, nava_role_ko)
    region_ko = translate_region(region)
    locality_ko = translate_locality(locality)

    features.append({
        "type": "Feature",
        "geometry": {
            "type": "Point",
            # GeoJSON 좌표 순서: [경도, 위도]
            "coordinates": [lng, lat],
        },
        "properties": {
            # 같은 이름 주의:
            # POI의 h3_id. H3 셀 GeoJSON의 h3_id와 비교하는 연결키.
            "h3_id": clean(h3_id),

            "fsq_place_id": clean(fsq_place_id),
            "name_original": clean(name),
            "name_ko": "",
            "subtitle_ko": clean(subtitle_ko),
            "nava_type": clean(nava_type),
            "nava_role_ko": clean(nava_role_ko),
            "address_original": clean(address),
            "locality_original": clean(locality),
            "region_original": clean(region),
            "locality_ko": clean(locality_ko),
            "region_ko": clean(region_ko),
            "postcode": clean(postcode),
            "country": clean(country),
            "date_created": clean(str(date_created) if date_created else ""),
            "date_refreshed": clean(str(date_refreshed) if date_refreshed else ""),
            "date_closed": clean(str(date_closed) if date_closed else ""),
            "tel": clean(tel),
            "website": clean(website),
            "email": clean(email),
            "facebook_id": clean(facebook_id),
            "instagram": clean(instagram),
            "twitter": clean(twitter),
            "category_ids": clean(category_ids),
            "category_original": clean(category_original),
            "category_ko": clean(category_ko),
            "unresolved_flags": clean(unresolved_flags),
        },
    })

geojson = {
    "type": "FeatureCollection",
    "features": features,
}

with open(output_path, "w", encoding="utf-8") as f:
    json.dump(geojson, f, ensure_ascii=False)

print(f"Saved: {output_path}")
print(f"Feature count: {len(features)}")
print(f"H3 resolution: {H3_RESOLUTION}")