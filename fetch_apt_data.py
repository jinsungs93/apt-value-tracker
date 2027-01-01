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
DISTRICTS = [
    ("11110", "종로구"),
    ("11140", "중구"),
    ("11170", "용산구"),
    ("11200", "성동구"),
    ("11215", "광진구"),
    ("11230", "동대문구"),
    ("11260", "중랑구"),
    ("11290", "성북구"),
    ("11305", "강북구"),
    ("11320", "도봉구"),
    ("11350", "노원구"),
    ("11380", "은평구"),
    ("11410", "서대문구"),
    ("11440", "마포구"),
    ("11470", "양천구"),
    ("11500", "강서구"),
    ("11530", "구로구"),
    ("11545", "금천구"),
    ("11560", "영등포구"),
    ("11590", "동작구"),
    ("11620", "관악구"),
    ("11650", "서초구"),
    ("11680", "강남구"),
    ("11710", "송파구"),
    ("11740", "강동구"),
]

TOTAL_MONTHS = 36          # 전체 보관 기간: 최근 3년(36개월)
REFRESH_MONTHS = 3         # 기존 파일이 있을 때 매일 다시 조회할 최근 개월 수
MAX_WORKERS = 5            # 동시 요청 수 (너무 높이면 서버가 끊을 수 있어 5개 권장)

DATA_DIR = "data"
REGIONS_PATH = os.path.join(DATA_DIR, "regions.json")

API_URLS = [
    "https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade",
    "http://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade",
]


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

    decoded_key = urllib.parse.unquote(service_key)
    encoded_key = urllib.parse.quote(decoded_key, safe="")

    all_months = get_recent_months(TOTAL_MONTHS)
    keep_set = set(all_months)
    refresh_set = set(all_months[-REFRESH_MONTHS:])

    kst = timezone(timedelta(hours=9))
    updated_at = datetime.now(kst).strftime("%Y-%m-%d %H:%M KST")

    os.makedirs(DATA_DIR, exist_ok=True)
    regions_meta = []
    failed_months = []
    total_all_trades = 0

    for idx, (lawd_cd, gu_name) in enumerate(DISTRICTS, start=1):
        district_label = f"서울 {gu_name}"
        out_path = os.path.join(DATA_DIR, f"{lawd_cd}.json")

        apt_map, cached_months = load_existing_district(out_path, keep_set, refresh_set)
        target_months = [ym for ym in all_months if (ym in refresh_set or ym not in cached_months)]

        print(f"[{idx}/25] {district_label} ({lawd_cd}) — 조회 대상 {len(target_months)}개월 (기존 유지 {len(cached_months)}개월)", flush=True)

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
                        "shortName": gu_name,
                        "updatedAt": updated_at,
                        "apartments": apartments,
                    },
                    f,
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
            regions_meta.append({
                "code": lawd_cd,
                "name": district_label,
                "shortName": gu_name,
                "apartmentCount": len(apartments),
                "tradeCount": trade_count,
            })
            total_all_trades += trade_count
            print(f"  완료: 성공 {ok_count}/실패 {fail_count} · 단지 {len(apartments)}개, 거래 {trade_count}건", flush=True)
        else:
            print(f"  경고: {district_label} 저장할 데이터 없음 (실패 {fail_count})", flush=True)

    if not regions_meta:
        raise RuntimeError(
            "가져온 서울 구 데이터가 0건입니다. "
            f"실패한 월(일부): {', '.join(failed_months[:10]) or '없음'}"
        )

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

    print(f"=== 전체 완료: {len(regions_meta)}개 구, 총 거래 {total_all_trades}건 ===", flush=True)
    if failed_months:
        print(f"일부 건너뛴 월({len(failed_months)}건): {', '.join(failed_months[:15])}", flush=True)


if __name__ == "__main__":
    main()
