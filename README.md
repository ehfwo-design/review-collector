# review-collector

아임웹(iMweb) 구매 리뷰를 수집해 Notion DB에 저장하는 스크립트입니다.

- **수집 기간**: KST 어제 09:00 ~ 오늘 09:00 (리뷰 작성시각 `wtime` 기준)
- **소스**: iMweb 신규 Open API (`https://openapi.imweb.me`, OAuth2 client_credentials)
- **대상**: Notion DB `🍞 콘크리트브레드 고객 리뷰 아카이브`
  (`12c9475c-0528-4cfd-b1c5-512690c9abd8`)

## Notion DB 매핑

| Notion 컬럼 | 타입 | 값 |
|---|---|---|
| 리뷰 제목 | title | 리뷰 제목(없으면 내용 앞부분으로 생성) |
| 상품명 | text | 리뷰의 상품명 |
| 별점 | number | 별점(100점 척도면 5점으로 환산) |
| 리뷰 내용 | text | 리뷰 본문 |
| 작성자 | text | 작성자명 |
| 수집 날짜 | date | 수집 기준일(오늘) |
| 리뷰 상태 | select | `신규` 고정 |
| 수집 기간 | text | `YYYY-MM-DD HH:MM ~ YYYY-MM-DD HH:MM (KST)` |
| 리뷰 원본 링크 | url | (있을 경우) 리뷰 원본 링크 |

## 실행

```bash
pip install -r requirements.txt

export IMWEB_API_KEY=...      # iMweb Open API clientId
export IMWEB_API_SECRET=...   # iMweb Open API clientSecret
export NOTION_TOKEN=ntn_...   # Notion 통합 토큰

python collect_reviews.py            # 수집 + Notion 저장
python collect_reviews.py --dry-run  # 저장 없이 결과만 출력
python collect_reviews.py --debug    # 원본 API 응답 구조 출력
python collect_reviews.py --date 2026-05-31  # 기준일 직접 지정
```

매일 실행하려면 cron 등에서 인자 없이 `python collect_reviews.py` 를 호출하면
실행 시점 기준 "어제 09시 ~ 오늘 09시"를 수집합니다.

## 네트워크 허용 목록(allowlist)

Claude Code on the web 등 샌드박스 환경에서 실행할 경우, 환경의 네트워크 정책에
아래 호스트가 **허용**되어 있어야 합니다.

- `openapi.imweb.me` — iMweb Open API
- `api.notion.com` — Notion API

> 참고: 환경 생성 시 선택한 네트워크 정책에 따라 외부 접근이 제한됩니다.
> https://code.claude.com/docs/en/claude-code-on-the-web

## 알려진 보정 포인트

iMweb 신규 Open API의 **리뷰 엔드포인트 경로**와 **응답 필드명** 일부는 공개 문서로
확정되어 있지 않습니다. 스크립트는 다음과 같이 방어적으로 동작합니다.

- 리뷰 엔드포인트는 `REVIEW_PATH_CANDIDATES` 후보를 순서대로 탐색해 동작하는 것을 사용
- 응답 필드는 `FIELD_CANDIDATES` 의 여러 후보 키를 시도
- 수집 기간은 **클라이언트측에서도** `wtime` 으로 한 번 더 필터링하므로,
  서버측 날짜 파라미터 지원 여부와 무관하게 기간이 정확히 지켜집니다

첫 실행 시 `--debug` 로 실제 응답 구조를 확인하고, 필요하면
`collect_reviews.py` 상단의 `REVIEW_PATH_CANDIDATES` / `FIELD_CANDIDATES` 를
실제 값에 맞춰 고정하세요.
