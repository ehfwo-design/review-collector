#!/usr/bin/env python3
"""아임웹(iMweb) 구매 리뷰 수집 → Notion 저장 스크립트.

수집 기간: KST 어제 09:00 ~ 오늘 09:00 (리뷰 작성시각 wtime 기준)
- iMweb 신규 Open API (https://openapi.imweb.me, OAuth2 client_credentials) 사용
- Notion REST API 로 대상 DB 에 페이지 생성

환경변수
--------
  IMWEB_API_KEY      : iMweb Open API clientId
  IMWEB_API_SECRET   : iMweb Open API clientSecret
  NOTION_TOKEN       : Notion 내부 통합(integration) 토큰 (ntn_...)
  NOTION_DB_ID       : (선택) 대상 DB ID. 미설정 시 아래 기본값 사용.

네트워크 허용 목록(allowlist)에 반드시 포함되어야 하는 호스트
  - openapi.imweb.me   (iMweb Open API)
  - api.notion.com     (Notion API)

사용 예
------
  python collect_reviews.py                 # 어제 09시~오늘 09시(KST) 수집 후 Notion 저장
  python collect_reviews.py --dry-run       # Notion 저장 없이 수집 결과만 출력
  python collect_reviews.py --debug         # 원본 API 응답 구조를 함께 출력
  python collect_reviews.py --date 2026-05-31   # 기준일(오늘)을 직접 지정
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import requests

# ---------------------------------------------------------------------------
# 설정
# ---------------------------------------------------------------------------
KST = timezone(timedelta(hours=9))

IMWEB_BASE_URL = os.environ.get("IMWEB_BASE_URL", "https://openapi.imweb.me")
NOTION_BASE_URL = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"

# 비밀이 아닌 값은 기본값으로 둔다. (DB ID 는 비밀이 아님)
DEFAULT_NOTION_DB_ID = "12c9475c-0528-4cfd-b1c5-512690c9abd8"

# iMweb 신규 Open API 의 일부 경로/응답 필드명은 공개 문서로 확정되어 있지 않다.
# 아래 후보들을 순서대로 시도하고, 실제 응답에서 동작하는 것을 사용한다.
TOKEN_PATH = "/oauth2/token"
REVIEW_PATH_CANDIDATES = [
    "/community/reviews",
    "/shopping/reviews",
    "/reviews",
]

# 리뷰 객체에서 값을 뽑을 때 시도할 후보 키들 (snake/camel 혼용 방어)
FIELD_CANDIDATES = {
    "title": ["title", "subject", "reviewTitle"],
    "product": ["prodName", "product_name", "productName", "prod_name", "goodsName"],
    "rating": ["score", "rating", "star", "point", "grade"],
    "content": ["content", "contents", "body", "review", "memo", "text"],
    "author": ["wname", "writer", "author", "memberName", "name", "userName", "nickname"],
    "wtime": ["wtime", "writeTime", "createdAt", "created_at", "regDate", "reg_date", "date"],
    "url": ["url", "reviewUrl", "link", "permalink"],
    "product_no": ["prodNo", "prod_no", "productNo", "goodsNo"],
    "review_no": ["reviewNo", "review_no", "no", "idx", "id"],
}

# Notion 별점은 number 타입. iMweb 별점이 0~100(점수)인 경우 5점 척도로 환산한다.
RATING_MAX_GUESS = 5


# ---------------------------------------------------------------------------
# 유틸
# ---------------------------------------------------------------------------
def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def pick(obj: dict, kind: str):
    """FIELD_CANDIDATES 에 정의된 후보 키 중 첫 번째로 존재하는 값을 반환."""
    for key in FIELD_CANDIDATES[kind]:
        if isinstance(obj, dict) and key in obj and obj[key] not in (None, ""):
            return obj[key]
    return None


def to_kst_datetime(value) -> datetime | None:
    """wtime 값을 KST datetime 으로 변환. (unix 초/밀리초 또는 ISO 문자열 지원)"""
    if value is None:
        return None
    # 숫자(unix timestamp)
    if isinstance(value, (int, float)) or (isinstance(value, str) and value.isdigit()):
        ts = int(value)
        if ts > 10_000_000_000:  # 밀리초로 판단
            ts //= 1000
        return datetime.fromtimestamp(ts, tz=KST)
    # ISO 8601 문자열
    if isinstance(value, str):
        text = value.strip().replace("Z", "+00:00")
        for parser in (
            lambda s: datetime.fromisoformat(s),
            lambda s: datetime.strptime(s, "%Y-%m-%d %H:%M:%S"),
            lambda s: datetime.strptime(s, "%Y-%m-%d"),
        ):
            try:
                dt = parser(text)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=KST)
                return dt.astimezone(KST)
            except ValueError:
                continue
    return None


def normalize_rating(value) -> float | None:
    if value is None:
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    # 100점 척도 → 5점 척도 환산
    if num > 10:
        num = round(num / 20, 1)
    return num


def compute_window(base_date: datetime) -> tuple[datetime, datetime]:
    """기준일 09:00(오늘) 과 그 전날 09:00(어제) 을 반환."""
    today_9 = base_date.replace(hour=9, minute=0, second=0, microsecond=0)
    start = today_9 - timedelta(days=1)
    return start, today_9


# ---------------------------------------------------------------------------
# iMweb
# ---------------------------------------------------------------------------
def imweb_get_token(session: requests.Session, key: str, secret: str, debug: bool) -> str:
    url = IMWEB_BASE_URL + TOKEN_PATH
    payloads = [
        ("form", {"grantType": "client_credentials", "clientId": key, "clientSecret": secret}),
        ("json", {"grantType": "client_credentials", "clientId": key, "clientSecret": secret}),
    ]
    last_err = None
    for mode, body in payloads:
        try:
            if mode == "form":
                resp = session.post(url, data=body, timeout=30)
            else:
                resp = session.post(url, json=body, timeout=30)
        except requests.RequestException as exc:
            last_err = str(exc)
            continue
        if debug:
            log(f"[debug] token({mode}) HTTP {resp.status_code}: {resp.text[:500]}")
        if resp.status_code >= 400:
            last_err = f"HTTP {resp.status_code}: {resp.text[:300]}"
            continue
        data = resp.json()
        token = _extract_token(data)
        if token:
            return token
        last_err = f"토큰 필드를 찾지 못함: {json.dumps(data)[:300]}"
    raise RuntimeError(f"iMweb 액세스 토큰 발급 실패: {last_err}")


def _extract_token(data: dict) -> str | None:
    for container in (data, data.get("data") if isinstance(data, dict) else None):
        if not isinstance(container, dict):
            continue
        for k in ("accessToken", "access_token", "token"):
            if container.get(k):
                return container[k]
    return None


def _extract_list(data) -> list:
    """다양한 응답 래핑에서 리뷰 리스트를 추출."""
    if isinstance(data, list):
        return data
    if not isinstance(data, dict):
        return []
    for container in (data, data.get("data")):
        if isinstance(container, list):
            return container
        if isinstance(container, dict):
            for k in ("list", "items", "reviews", "results", "data"):
                if isinstance(container.get(k), list):
                    return container[k]
    return []


def _extract_next_cursor(data) -> str | None:
    if not isinstance(data, dict):
        return None
    for container in (data, data.get("data")):
        if not isinstance(container, dict):
            continue
        page = container.get("pageInfo") or container.get("page") or container
        if isinstance(page, dict):
            for k in ("nextCursor", "next_cursor", "cursor", "next"):
                if page.get(k):
                    return page[k]
            if page.get("hasNext") is False or page.get("has_next") is False:
                return None
    return None


def imweb_fetch_reviews(session: requests.Session, token: str, start: datetime,
                        end: datetime, debug: bool, max_pages: int = 50) -> list[dict]:
    """수집 기간 내 리뷰를 작성시각 기준으로 필터링하여 반환."""
    session.headers.update({"Authorization": f"Bearer {token}"})

    # 동작하는 리뷰 엔드포인트 탐색
    review_path = None
    for path in REVIEW_PATH_CANDIDATES:
        url = IMWEB_BASE_URL + path
        try:
            resp = session.get(url, params={"limit": 1}, timeout=30)
        except requests.RequestException:
            continue
        if debug:
            log(f"[debug] probe {path} -> HTTP {resp.status_code}: {resp.text[:300]}")
        if resp.status_code < 400:
            review_path = path
            break
    if review_path is None:
        raise RuntimeError(
            "사용 가능한 리뷰 엔드포인트를 찾지 못했습니다. "
            "REVIEW_PATH_CANDIDATES 를 실제 문서에 맞게 조정하세요."
        )
    log(f"리뷰 엔드포인트: {review_path}")

    start_ts, end_ts = int(start.timestamp()), int(end.timestamp())
    collected: list[dict] = []
    cursor = None
    for page in range(max_pages):
        params = {
            "limit": 100,
            # 서버측 필터(지원 시) — 지원하지 않아도 클라이언트측에서 다시 거른다.
            "order": "desc",
            "wtimeStart": start_ts,
            "wtimeEnd": end_ts,
        }
        if cursor:
            params["cursor"] = cursor
        resp = session.get(IMWEB_BASE_URL + review_path, params=params, timeout=30)
        if resp.status_code >= 400:
            raise RuntimeError(f"리뷰 조회 실패 HTTP {resp.status_code}: {resp.text[:300]}")
        data = resp.json()
        if debug and page == 0:
            log(f"[debug] reviews page0 raw: {json.dumps(data, ensure_ascii=False)[:800]}")
        items = _extract_list(data)
        if not items:
            break

        page_min_ts = None
        for item in items:
            wt = to_kst_datetime(pick(item, "wtime"))
            if wt is None:
                # 시각을 못 읽으면 보수적으로 포함 (수동 확인 가능하도록)
                collected.append(item)
                continue
            ts = int(wt.timestamp())
            page_min_ts = ts if page_min_ts is None else min(page_min_ts, ts)
            if start_ts <= ts < end_ts:
                collected.append(item)

        cursor = _extract_next_cursor(data)
        # 최신순 정렬이라면, 페이지 최소 시각이 시작점보다 과거면 더 볼 필요 없음
        if page_min_ts is not None and page_min_ts < start_ts:
            break
        if not cursor:
            break

    return collected


# ---------------------------------------------------------------------------
# Notion
# ---------------------------------------------------------------------------
def _rich_text(value: str) -> list[dict]:
    text = (value or "").strip()
    # Notion 단일 text 블록은 2000자 제한 → 분할
    chunks = [text[i:i + 1900] for i in range(0, len(text), 1900)] or [""]
    return [{"type": "text", "text": {"content": c}} for c in chunks]


def build_notion_properties(review: dict, period_label: str, collect_date: str) -> dict:
    product = pick(review, "product") or (
        f"상품번호 {pick(review, 'product_no')}" if pick(review, "product_no") else "(상품명 없음)"
    )
    author = pick(review, "author") or "(작성자 미상)"
    content = str(pick(review, "content") or "")
    rating = normalize_rating(pick(review, "rating"))
    url = pick(review, "url")

    title = pick(review, "title")
    if not title:
        snippet = content.replace("\n", " ").strip()[:30]
        title = snippet or f"{product} - {author} 리뷰"

    props: dict = {
        "리뷰 제목": {"title": [{"type": "text", "text": {"content": title[:200]}}]},
        "상품명": {"rich_text": _rich_text(str(product))},
        "리뷰 내용": {"rich_text": _rich_text(content)},
        "작성자": {"rich_text": _rich_text(str(author))},
        "수집 날짜": {"date": {"start": collect_date}},
        "리뷰 상태": {"select": {"name": "신규"}},
        "수집 기간": {"rich_text": _rich_text(period_label)},
    }
    if rating is not None:
        props["별점"] = {"number": rating}
    if url:
        props["리뷰 원본 링크"] = {"url": str(url)}
    return props


def notion_create_page(session: requests.Session, token: str, db_id: str,
                       properties: dict, debug: bool) -> bool:
    resp = session.post(
        f"{NOTION_BASE_URL}/pages",
        headers={
            "Authorization": f"Bearer {token}",
            "Notion-Version": NOTION_VERSION,
            "Content-Type": "application/json",
        },
        data=json.dumps({"parent": {"database_id": db_id}, "properties": properties}),
        timeout=30,
    )
    if resp.status_code >= 400:
        log(f"  ! Notion 저장 실패 HTTP {resp.status_code}: {resp.text[:300]}")
        return False
    if debug:
        log(f"  [debug] Notion page 생성: {resp.json().get('id')}")
    return True


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main() -> int:
    parser = argparse.ArgumentParser(description="아임웹 리뷰 → Notion 수집기")
    parser.add_argument("--dry-run", action="store_true", help="Notion 저장 없이 결과만 출력")
    parser.add_argument("--debug", action="store_true", help="원본 API 응답 구조 출력")
    parser.add_argument("--date", help="기준일(오늘) YYYY-MM-DD. 기본: 현재 KST 날짜")
    args = parser.parse_args()

    key = os.environ.get("IMWEB_API_KEY")
    secret = os.environ.get("IMWEB_API_SECRET")
    notion_token = os.environ.get("NOTION_TOKEN")
    db_id = os.environ.get("NOTION_DB_ID", DEFAULT_NOTION_DB_ID)

    if not key or not secret:
        log("환경변수 IMWEB_API_KEY / IMWEB_API_SECRET 가 필요합니다.")
        return 2
    if not args.dry_run and not notion_token:
        log("환경변수 NOTION_TOKEN 이 필요합니다. (--dry-run 으로 저장 없이 테스트 가능)")
        return 2

    base = (
        datetime.strptime(args.date, "%Y-%m-%d").replace(tzinfo=KST)
        if args.date else datetime.now(KST)
    )
    start, end = compute_window(base)
    period_label = (
        f"{start.strftime('%Y-%m-%d %H:%M')} ~ {end.strftime('%Y-%m-%d %H:%M')} (KST)"
    )
    collect_date = end.strftime("%Y-%m-%d")
    log(f"수집 기간: {period_label}")

    session = requests.Session()
    token = imweb_get_token(session, key, secret, args.debug)
    log("iMweb 액세스 토큰 발급 완료")

    reviews = imweb_fetch_reviews(session, token, start, end, args.debug)
    log(f"수집된 리뷰: {len(reviews)}건")

    if args.dry_run:
        for r in reviews:
            props = build_notion_properties(r, period_label, collect_date)
            print(json.dumps(props, ensure_ascii=False, indent=2))
        return 0

    saved = 0
    notion_session = requests.Session()
    for r in reviews:
        props = build_notion_properties(r, period_label, collect_date)
        if notion_create_page(notion_session, notion_token, db_id, props, args.debug):
            saved += 1
    log(f"Notion 저장 완료: {saved}/{len(reviews)}건")
    return 0 if saved == len(reviews) else 1


if __name__ == "__main__":
    raise SystemExit(main())
