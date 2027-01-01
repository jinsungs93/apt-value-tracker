import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

# ---------------------------------------------------------
# 설정 영역 (필요하면 자유롭게 수정하세요)
# ---------------------------------------------------------
# 법정동 코드 앞 5자리: https://www.code.go.kr 에서 확인 가능
DISTRICTS = [
    ("11200", "서울 성동구"),
    # ("11680", "서울 강남구"),
    # ("11650", "서울 서초구"),
    # ("11710", "서울 송파구"),
    # ("11170", "서울 용산구"),
    # ("11440", "서울 마포구"),
    # ("11215", "서울 광진구"),
    # ("11140", "서울 중구"),
]

# 최근 몇 개월치를 불러올지 (처음 테스트할 땐 12개월 추천)
MONTHS = 12

# 결과 파일 저장 경로
OUTPUT_PATH = os.path.join("data", "apt_data.json")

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

    for attempt in range(1, 5):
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
            with urllib.request.urlopen(req, timeout=45) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except Exception as exc:
            last_err = exc
            wait = attempt * 2
            print(f"  재시도 {attempt}/4 ({lawd_cd} {deal_ymd} p{page_no}): {exc} -> {wait}초 대기")
            time.sleep(wait)

    raise RuntimeError(f"요청 실패 ({lawd_cd} {deal_ymd} p{page_no}): {last_err}")


def fetch_month(service_key: str, lawd_cd: str, deal_ymd: str):
    # Encoding/Decoding 어떤 키를 Secrets에 넣어도 정상 동작하도록 처리
    decoded_key = urllib.parse.unquote(service_key)
    encoded_key = urllib.parse.quote(decoded_key, safe="")

    all_items = []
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
        all_items.extend(items)

        total_str = text(root, ".//body/totalCount")
        total_count = int(total_str) if total_str.isdigit() else len(items)
        if page_no * num_of_rows >= total_count or len(items) == 0:
            break
        page_no += 1
        time.sleep(0.5)

    return all_items


def normalize_area(area_str: str):
    try:
        val = float(area_str)
    except ValueError:
        return None
    bucket = int(val)
    return f"{bucket}㎡"


def main():
    service_key = os.environ.get("DATA_GO_KR_API_KEY", "").strip()
    if not service_key:
        raise RuntimeError(
            "DATA_GO_KR_API_KEY 환경변수가 비어 있습니다. "
            "GitHub 저장소 Settings → Secrets and variables → Actions에 등록해 주세요."
        )

    months = get_recent_months(MONTHS)
    apt_map = {}
    failed_months = []

    for lawd_cd, district_name in DISTRICTS:
        for ym in months:
            print(f"조회 중: {district_name} ({lawd_cd}) {ym} ...")
            try:
                items = fetch_month(service_key, lawd_cd, ym)
                print(f"  수신: {len(items)}건")
            except Exception as exc:
                print(f"  건너뜀: {exc}")
                failed_months.append(f"{lawd_cd}-{ym}")
                continue

            for it in items:
                # 해제(취소)된 거래 제외
                if text(it, "cdealType") == "O":
                    continue

                apt_name = text(it, "aptNm")
                umd_nm = text(it, "umdNm")
                amount_str = text(it, "dealAmount").replace(",", "")
                area_label = normalize_area(text(it, "excluUseAr"))
                y = text(it, "dealYear")
                m = text(it, "dealMonth")
                d = text(it, "dealDay")
                floor_str = text(it, "floor")
                build_str = text(it, "buildYear")
                dealing_gbn = text(it, "dealingGbn")

                if not (apt_name and amount_str.isdigit() and area_label and y and m and d):
                    continue

                price = int(amount_str)
                date_iso = f"{int(y):04d}-{int(m):02d}-{int(d):02d}"
                floor = int(floor_str) if floor_str.lstrip("-").isdigit() else None
                built = int(build_str) if build_str.isdigit() else None

                apt_id = f"{lawd_cd}-{umd_nm}-{apt_name}".replace(" ", "_")
                if apt_id not in apt_map:
                    short_name = apt_name if len(apt_name) <= 10 else apt_name[:10] + "…"
                    apt_map[apt_id] = {
                        "id": apt_id,
                        "name": apt_name,
                        "shortName": short_name,
                        "district": f"{district_name} {umd_nm}".strip(),
                        "built": built,
                        "households": None,
                        "sizes": {},
                    }

                sizes = apt_map[apt_id]["sizes"]
                sizes.setdefault(area_label, []).append({
                    "date": date_iso,
                    "price": price,
                    "floor": floor,
                    "dealType": dealing_gbn or "",
                })

            time.sleep(0.7)

    if not apt_map:
        raise RuntimeError(
            "가져온 거래 데이터가 0건입니다. "
            f"실패한 월: {', '.join(failed_months) or '없음'}"
        )

    apartments = []
    for apt in apt_map.values():
        sorted_sizes = {}
        for sz in sorted(apt["sizes"].keys(), key=lambda s: int(s.replace("㎡", ""))):
            rows = sorted(apt["sizes"][sz], key=lambda r: (r["date"], r["floor"] or 0))
            sorted_sizes[sz] = rows
        apt["sizes"] = sorted_sizes
        apt["_totalTrades"] = sum(len(v) for v in sorted_sizes.values())
        apartments.append(apt)

    # 거래 건수가 많은 단지 순으로 정렬
    apartments.sort(key=lambda a: a["_totalTrades"], reverse=True)
    for apt in apartments:
        apt.pop("_totalTrades", None)

    kst = timezone(timedelta(hours=9))
    output = {
        "source": "국토교통부 아파트 매매 실거래가 자료 (data.go.kr)",
        "updatedAt": datetime.now(kst).strftime("%Y-%m-%d %H:%M KST"),
        "districts": [name for _, name in DISTRICTS],
        "months": months,
        "apartments": apartments,
    }

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, separators=(",", ":"))

    total_trades = sum(len(v) for a in apartments for v in a["sizes"].values())
    print(f"완료: 단지 {len(apartments)}개, 거래 {total_trades}건 -> {OUTPUT_PATH}")
    if failed_months:
        print(f"일부 건너뛴 월: {', '.join(failed_months)}")


if __name__ == "__main__":
    main()
