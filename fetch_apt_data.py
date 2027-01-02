import json
import os
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone, timedelta

# ---------------------------------------------------------
# 서울 전체 25개 구 법정동 코드 (앞 5자리)
# ---------------------------------------------------------
SEOUL_DISTRICTS = [
    ("11110", "서울 종로구", "종로구"),
    ("11140", "서울 중구", "중구"),
    ("11170", "서울 용산구", "용산구"),
    ("11200", "서울 성동구", "성동구"),
    ("11215", "서울 광진구", "광진구"),
    ("11230", "서울 동대문구", "동대문구"),
    ("11260", "서울 중랑구", "중랑구"),
    ("11290", "서울 성북구", "성북구"),
    ("11305", "서울 강북구", "강북구"),
    ("11320", "서울 도봉구", "도봉구"),
    ("11350", "서울 노원구", "노원구"),
    ("11380", "서울 은평구", "은평구"),
    ("11410", "서울 서대문구", "서대문구"),
    ("11440", "서울 마포구", "마포구"),
    ("11470", "서울 양천구", "양천구"),
    ("11500", "서울 강서구", "강서구"),
    ("11530", "서울 구로구", "구로구"),
    ("11545", "서울 금천구", "금천구"),
    ("11560", "서울 영등포구", "영등포구"),
    ("11590", "서울 동작구", "동작구"),
    ("11620", "서울 관악구", "관악구"),
    ("11650", "서울 서초구", "서초구"),
    ("11680", "서울 강남구", "강남구"),
    ("11710", "서울 송파구", "송파구"),
    ("11740", "서울 강동구", "강동구"),
]

# ---------------------------------------------------------
# 경기 남부 핵심 7개 시 (화성·평택·안양·군포·의왕·과천·수원 → 14개 지역)
# ※ 화성시 4개 구(2026-02 개편) 반영
# ---------------------------------------------------------
GYEONGGI_SOUTH_DISTRICTS = [
    ("41111", "경기 수원시 장안구", "수원 장안구"),
    ("41113", "경기 수원시 권선구", "수원 권선구"),
    ("41115", "경기 수원시 팔달구", "수원 팔달구"),
    ("41117", "경기 수원시 영통구", "수원 영통구"),
    ("41171", "경기 안양시 만안구", "안양 만안구"),
    ("41173", "경기 안양시 동안구", "안양 동안구"),
    ("41220", "경기 평택시", "평택시"),
    ("41290", "경기 과천시", "과천시"),
    ("41410", "경기 군포시", "군포시"),
    ("41430", "경기 의왕시", "의왕시"),
    ("41591", "경기 화성시 만세구", "화성 만세구"),
    ("41593", "경기 화성시 효행구", "화성 효행구"),
    ("41595", "경기 화성시 병점구", "화성 병점구"),
    ("41597", "경기 화성시 동탄구", "화성 동탄구"),
]

# ---------------------------------------------------------
# 경기도 전체 31개 시·군 (일반구 포함 47개 지역)
# ※ 부천시 3개 구(2024 개편), 화성시 4개 구(2026-02 개편) 반영
# ---------------------------------------------------------
GYEONGGI_DISTRICTS = [
    ("41111", "경기 수원시 장안구", "수원 장안구"),
    ("41113", "경기 수원시 권선구", "수원 권선구"),
    ("41115", "경기 수원시 팔달구", "수원 팔달구"),
    ("41117", "경기 수원시 영통구", "수원 영통구"),
    ("41131", "경기 성남시 수정구", "성남 수정구"),
    ("41133", "경기 성남시 중원구", "성남 중원구"),
    ("41135", "경기 성남시 분당구", "성남 분당구"),
    ("41150", "경기 의정부시", "의정부시"),
    ("41171", "경기 안양시 만안구", "안양 만안구"),
    ("41173", "경기 안양시 동안구", "안양 동안구"),
    ("41192", "경기 부천시 원미구", "부천 원미구"),
    ("41194", "경기 부천시 소사구", "부천 소사구"),
    ("41196", "경기 부천시 오정구", "부천 오정구"),
    ("41210", "경기 광명시", "광명시"),
    ("41220", "경기 평택시", "평택시"),
    ("41250", "경기 동두천시", "동두천시"),
    ("41271", "경기 안산시 상록구", "안산 상록구"),
    ("41273", "경기 안산시 단원구", "안산 단원구"),
    ("41281", "경기 고양시 덕양구", "고양 덕양구"),
    ("41285", "경기 고양시 일산동구", "고양 일산동구"),
    ("41287", "경기 고양시 일산서구", "고양 일산서구"),
    ("41290", "경기 과천시", "과천시"),
    ("41310", "경기 구리시", "구리시"),
    ("41360", "경기 남양주시", "남양주시"),
    ("41370", "경기 오산시", "오산시"),
    ("41390", "경기 시흥시", "시흥시"),
    ("41410", "경기 군포시", "군포시"),
    ("41430", "경기 의왕시", "의왕시"),
    ("41450", "경기 하남시", "하남시"),
    ("41461", "경기 용인시 처인구", "용인 처인구"),
    ("41463", "경기 용인시 기흥구", "용인 기흥구"),
    ("41465", "경기 용인시 수지구", "용인 수지구"),
    ("41480", "경기 파주시", "파주시"),
    ("41500", "경기 이천시", "이천시"),
    ("41550", "경기 안성시", "안성시"),
    ("41570", "경기 김포시", "김포시"),
    ("41591", "경기 화성시 만세구", "화성 만세구"),
    ("41593", "경기 화성시 효행구", "화성 효행구"),
    ("41595", "경기 화성시 병점구", "화성 병점구"),
    ("41597", "경기 화성시 동탄구", "화성 동탄구"),
    ("41610", "경기 광주시", "광주시"),
    ("41630", "경기 양주시", "양주시"),
    ("41650", "경기 포천시", "포천시"),
    ("41670", "경기 여주시", "여주시"),
    ("41800", "경기 연천군", "연천군"),
    ("41820", "경기 가평군", "가평군"),
    ("41830", "경기 양평군", "양평군"),
]

ALL_DISTRICTS = SEOUL_DISTRICTS + GYEONGGI_DISTRICTS

TOTAL_MONTHS = 36          # 전체 보관 기간: 최근 3년(36개월)
REFRESH_MONTHS = 3         # 기존 파일이 있을 때 매일 다시 조회할 최근 개월 수
MAX_WORKERS = 5            # 동시 요청 수

DATA_DIR = "data"
REGIONS_PATH = os.path.join(DATA_DIR, "regions.json")

API_URLS = [
    "https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade",
    "http://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade",
]


def get_target_districts(scope: str):
    s = (scope or "existing").strip().lower()
    if s == "seoul":
        return SEOUL_DISTRICTS, "seoul"
    if s == "gyeonggi_south":
        return GYEONGGI_SOUTH_DISTRICTS, "gyeonggi_south"
    if s == "gyeonggi":
        return GYEONGGI_DISTRICTS, "gyeonggi"
    if s == "all":
        return ALL_DISTRICTS, "all"
    # existing: 이미 data/에 받아 둔 지역만 갱신 (서울 25 + 추가한 경기 남부 등)
    existing_codes = set(load_existing_regions_meta().keys())
    if existing_codes:
        chosen = [d for d in ALL_DISTRICTS if d[0] in existing_codes]
        return chosen, "existing"
    return SEOUL_DISTRICTS, "seoul"


def get_recent_months(count: int):
    kst = timezone(timedelta(hours=9))
    now = datetime.now(kst)
    y, m = now.year, now.month
    result = []
    for _ in range(count):
        result.append(f"{y:04d}{m:02d}")
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    result.reverse()
    return result


def text(el, tag):
    val = el.findtext(tag)
    return val.strip() if val else ""


def request_xml(encoded_key: str, lawd_cd: str, deal_ymd: str, page_no: int, num_of_rows: int):
    last_err = None
    headers = {
        "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/xml,text/xml,*/*;q=0.9",
        "Connection": "close",
    }

    for attempt in range(1, 4):
        base_url = API_URLS[0] if attempt <= 2 else API_URLS[1]
        url = (
            f"{base_url}?serviceKey={encoded_key}"
            f"&LAWD_CD={lawd_cd}"
            f"&DEAL_YMD={deal_ymd}"
            f"&pageNo={page_no}"
            f"&numOfRows={num_of_rows}"
        )
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except Exception as exc:
            last_err = exc
            time.sleep(attempt * 1.5)

    raise RuntimeError(f"요청 실패 ({lawd_cd} {deal_ymd} p{page_no}): {last_err}")


def fetch_month(encoded_key: str, lawd_cd: str, deal_ymd: str):
    all_rows = []
    page_no = 1
    num_of_rows = 1000

    while True:
        raw = request_xml(encoded_key, lawd_cd, deal_ymd, page_no, num_of_rows)
        root = ET.fromstring(raw)
        result_code = text(root, ".//header/resultCode")
        result_msg = text(root, ".//header/resultMsg")

        if result_code not in ("00", "000"):
            raise RuntimeError(f"API 오류 ({lawd_cd} {deal_ymd}): [{result_code}] {result_msg}")

        items = root.findall(".//body/items/item")
        for it in items:
            if text(it, "cdealType") == "O":
                continue

            apt_name = text(it, "aptNm")
            umd_nm = text(it, "umdNm")
            amount_str = text(it, "dealAmount").replace(",", "")
            area_str = text(it, "excluUseAr")
            y = text(it, "dealYear")
            m = text(it, "dealMonth")
            d = text(it, "dealDay")
            floor_str = text(it, "floor")
            build_str = text(it, "buildYear")
            dealing_gbn = text(it, "dealingGbn")

            if not (apt_name and amount_str.isdigit() and y and m and d):
                continue
            try:
                area_label = f"{int(float(area_str))}㎡"
            except ValueError:
                continue

            all_rows.append({
                "apt_name": apt_name,
                "umd_nm": umd_nm,
                "area": area_label,
                "date": f"{int(y):04d}-{int(m):02d}-{int(d):02d}",
                "price": int(amount_str),
                "floor": int(floor_str) if floor_str.lstrip("-").isdigit() else None,
                "built": int(build_str) if build_str.isdigit() else None,
                "dealType": dealing_gbn or "",
            })

        total_str = text(root, ".//body/totalCount")
        total_count = int(total_str) if total_str.isdigit() else len(items)
        if page_no * num_of_rows >= total_count or len(items) == 0:
            break
        page_no += 1

    return deal_ymd, all_rows


def load_existing_regions_meta():
    """기존 regions.json의 지역 메타정보를 읽어 보존합니다."""
    if not os.path.exists(REGIONS_PATH):
        return {}
    try:
        with open(REGIONS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {r["code"]: r for r in data.get("regions", []) if r.get("code")}
    except Exception:
        return {}


def load_existing_district(out_path: str, keep_months: set, refresh_set: set):
    apt_map = {}
    if not os.path.exists(out_path):
        return apt_map, set()

    try:
        with open(out_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return apt_map, set()

    existing_months = set()
    for apt in data.get("apartments", []):
        kept_sizes = {}
        for sz, rows in apt.get("sizes", {}).items():
            kept = []
            for r in rows:
                ym = r["date"][:7].replace("-", "")
                if ym in keep_months and ym not in refresh_set:
                    kept.append(r)
                    existing_months.add(ym)
            if kept:
                kept_sizes[sz] = kept
        if kept_sizes:
            copy_apt = dict(apt)
            copy_apt["sizes"] = kept_sizes
            apt_map[apt["id"]] = copy_apt

    return apt_map, existing_months


def main():
    service_key = os.environ.get("DATA_GO_KR_API_KEY", "").strip()
    if not service_key:
        raise RuntimeError(
            "DATA_GO_KR_API_KEY 환경변수가 비어 있습니다. "
            "GitHub 저장소 Settings → Secrets and variables → Actions에 등록해 주세요."
        )

    target_districts, scope_name = get_target_districts(os.environ.get("TARGET_SCOPE", "existing"))

    decoded_key = urllib.parse.unquote(service_key)
    encoded_key = urllib.parse.quote(decoded_key, safe="")

    all_months = get_recent_months(TOTAL_MONTHS)
    keep_set = set(all_months)
    refresh_set = set(all_months[-REFRESH_MONTHS:])

    kst = timezone(timedelta(hours=9))
    updated_at = datetime.now(kst).strftime("%Y-%m-%d %H:%M KST")

    os.makedirs(DATA_DIR, exist_ok=True)

    # 기존 regions.json 보존 (예: gyeonggi만 실행해도 서울 25개 구 메타 그대로 유지!)
    regions_by_code = load_existing_regions_meta()

    print(f"=== 실행 범위: {scope_name} ({len(target_districts)}개 지역) / 기존 등록 지역: {len(regions_by_code)}개 ===", flush=True)

    failed_months = []
    updated_count = 0

    for idx, (lawd_cd, district_label, short_label) in enumerate(target_districts, start=1):
        out_path = os.path.join(DATA_DIR, f"{lawd_cd}.json")

        apt_map, cached_months = load_existing_district(out_path, keep_set, refresh_set)
        target_months = [ym for ym in all_months if (ym in refresh_set or ym not in cached_months)]

        print(
            f"[{idx}/{len(target_districts)}] {district_label} ({lawd_cd}) — "
            f"조회 대상 {len(target_months)}개월 (기존 유지 {len(cached_months)}개월)",
            flush=True,
        )

        ok_count = 0
        fail_count = 0
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            futures = {pool.submit(fetch_month, encoded_key, lawd_cd, ym): ym for ym in target_months}
            for fut in as_completed(futures):
                ym = futures[fut]
                try:
                    _, rows = fut.result()
                    ok_count += 1
                    for r in rows:
                        apt_id = f"{lawd_cd}-{r['umd_nm']}-{r['apt_name']}".replace(" ", "_")
                        if apt_id not in apt_map:
                            nm = r["apt_name"]
                            apt_map[apt_id] = {
                                "id": apt_id,
                                "name": nm,
                                "shortName": nm if len(nm) <= 10 else nm[:10] + "…",
                                "district": f"{district_label} {r['umd_nm']}".strip(),
                                "regionCode": lawd_cd,
                                "built": r["built"],
                                "households": None,
                                "sizes": {},
                            }
                        apt_map[apt_id]["sizes"].setdefault(r["area"], []).append({
                            "date": r["date"],
                            "price": r["price"],
                            "floor": r["floor"],
                            "dealType": r["dealType"],
                        })
                except Exception as exc:
                    fail_count += 1
                    failed_months.append(f"{lawd_cd}-{ym}")
                    print(f"  건너뜀 ({ym}): {exc}", flush=True)

        apartments = []
        trade_count = 0
        for apt in apt_map.values():
            sorted_sizes = {}
            for sz in sorted(apt["sizes"].keys(), key=lambda s: int(s.replace("㎡", ""))):
                rows = sorted(apt["sizes"][sz], key=lambda r: (r["date"], r["floor"] or 0))
                sorted_sizes[sz] = rows
                trade_count += len(rows)
            apt["sizes"] = sorted_sizes
            apt["_total"] = sum(len(v) for v in sorted_sizes.values())
            apartments.append(apt)

        apartments.sort(key=lambda a: a["_total"], reverse=True)
        for apt in apartments:
            apt.pop("_total", None)

        if apartments:
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "code": lawd_cd,
                        "name": district_label,
                        "shortName": short_label,
                        "updatedAt": updated_at,
                        "apartments": apartments,
                    },
                    f,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
            regions_by_code[lawd_cd] = {
                "code": lawd_cd,
                "name": district_label,
                "shortName": short_label,
                "apartmentCount": len(apartments),
                "tradeCount": trade_count,
            }
            updated_count += 1
            print(f"  완료: 성공 {ok_count}/실패 {fail_count} · 단지 {len(apartments)}개, 거래 {trade_count}건", flush=True)
        else:
            print(f"  경고: {district_label} 저장할 데이터 없음 (실패 {fail_count})", flush=True)

    # 서울 → 경기 공식 순서대로 정렬해서 regions.json 저장
    ordered_codes = [c for c, _, _ in ALL_DISTRICTS]
    regions_meta = [regions_by_code[c] for c in ordered_codes if c in regions_by_code]
    for code, meta in sorted(regions_by_code.items()):
        if code not in ordered_codes:
            regions_meta.append(meta)

    if not regions_meta:
        raise RuntimeError(
            "저장할 지역 데이터가 0건입니다. "
            f"실패한 월(일부): {', '.join(failed_months[:10]) or '없음'}"
        )

    total_all_trades = sum(r.get("tradeCount", 0) for r in regions_meta)
    with open(REGIONS_PATH, "w", encoding="utf-8") as f:
        json.dump(
            {
                "source": "국토교통부 아파트 매매 실거래가 자료 (data.go.kr)",
                "updatedAt": updated_at,
                "months": all_months,
                "regions": regions_meta,
            },
            f,
            ensure_ascii=False,
            separators=(",", ":"),
        )

    print(
        f"=== 전체 완료: 이번 갱신 {updated_count}개 / 총 등록 {len(regions_meta)}개 지역, 누적 거래 {total_all_trades}건 ===",
        flush=True,
    )
    if failed_months:
        print(f"일부 건너뛴 월({len(failed_months)}건): {', '.join(failed_months[:15])}", flush=True)


if __name__ == "__main__":
    main()
