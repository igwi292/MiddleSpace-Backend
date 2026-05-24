# API Contract — 사장님(Owner) API

> Base URL: `/api/v1/owner/`  
> 모든 엔드포인트는 `Authorization: Bearer <access_token>` 헤더 필요 (IsOwner 권한).

---

## Dashboard

### `GET /api/v1/owner/dashboard/`

대시보드 집계 통계를 반환합니다.

**Response `200 OK`**

| 필드 | 타입 | 설명 |
|------|------|------|
| `pending_reports` | `integer` | 내 매장들의 대기 중인 신고(`RecordReport.status = "pending"`) 총합 |

```json
{
  "pending_reports": 3
}
```

---

## Stores

### `GET /api/v1/owner/stores/`

인증된 사장님이 소유한 매장 목록을 반환합니다. 다른 사장님의 매장은 노출되지 않습니다.

**Response `200 OK`** — 배열

| 필드 | 타입 | 설명 |
|------|------|------|
| `place_id` | `string (uuid)` | 매장 고유 ID |
| `slug` | `string` | QR·공유 링크용 슬러그 |
| `name` | `string` | 매장명 |
| `is_active` | `boolean` | 활성 여부 |
| `theme` | `string` | 테마 (`default` / `warm` / `cool` / `vintage` / `modern`) |
| `require_approval` | `boolean` | 메모 등록 시 승인 필요 여부 |
| `pending_count` | `integer` | 대기 중인 메모 수 |
| `created_at` | `string (ISO 8601)` | 생성일시 |

```json
[
  {
    "place_id": "550e8400-e29b-41d4-a716-446655440000",
    "slug": "my-cafe-a1b2c3d4",
    "name": "나의 카페",
    "is_active": true,
    "theme": "warm",
    "require_approval": true,
    "pending_count": 2,
    "created_at": "2026-04-01T09:00:00+09:00"
  }
]
```

---

### `POST /api/v1/owner/stores/`

새 매장을 생성합니다. `owner`는 인증된 사용자로 자동 설정됩니다. `slug`는 매장명+UUID로 자동 생성됩니다.

**Request Body** (`application/json`)

| 필드 | 필수 | 타입 | 설명 |
|------|------|------|------|
| `name` | ✅ | `string` (max 100) | 매장명 |
| `business_number` | | `string` (max 20) | 사업자등록번호 |
| `description` | | `string` | 매장 설명 |
| `location` | | `string` (max 200) | 위치 |
| `theme` | | `string` | 테마 (기본값: `"default"`) |
| `require_approval` | | `boolean` | 메모 승인 필요 여부 (기본값: `true`) |
| `is_active` | | `boolean` | 활성 여부 (기본값: `true`) |

```json
{
  "name": "홍대 카페",
  "business_number": "123-45-67890",
  "description": "홍대 입구 근처 아늑한 카페입니다.",
  "location": "서울시 마포구 와우산로 123",
  "theme": "warm",
  "require_approval": true
}
```

**Response `201 Created`**

| 필드 | 타입 | 설명 |
|------|------|------|
| `place_id` | `string (uuid)` | 매장 고유 ID |
| `slug` | `string` | 자동 생성된 슬러그 |
| `name` | `string` | 매장명 |
| `business_number` | `string` | 사업자등록번호 |
| `description` | `string` | 매장 설명 |
| `location` | `string` | 위치 |
| `theme` | `string` | 테마 |
| `require_approval` | `boolean` | 메모 승인 필요 여부 |
| `is_active` | `boolean` | 활성 여부 |
| `public_url` | `string (URL)` | QR 스캔 후 이동할 공개 페이지 URL |
| `qr_redirect_url` | `string (URL)` | QR 코드가 인코딩하는 리다이렉트 URL |
| `qr_url` | `string (URL)` | QR 이미지 생성 URL (200×200) |
| `qr_scan_count` | `integer` | 누적 QR 스캔 수 |
| `qr_last_scanned_at` | `string (ISO 8601) \| null` | 마지막 QR 스캔 일시 |
| `pending_count` | `integer` | 대기 중인 메모 수 |
| `created_at` | `string (ISO 8601)` | 생성일시 |
| `updated_at` | `string (ISO 8601)` | 수정일시 |

```json
{
  "place_id": "550e8400-e29b-41d4-a716-446655440000",
  "slug": "홍대-카페-a1b2c3d4",
  "name": "홍대 카페",
  "business_number": "123-45-67890",
  "description": "홍대 입구 근처 아늑한 카페입니다.",
  "location": "서울시 마포구 와우산로 123",
  "theme": "warm",
  "require_approval": true,
  "is_active": true,
  "public_url": "https://bokbuk.app/s/홍대-카페-a1b2c3d4",
  "qr_redirect_url": "https://api.bokbuk.app/q/3f2504e0-4f89-11d3-9a0c-0305e82c3301/",
  "qr_url": "https://api.qrserver.com/v1/create-qr-code/?size=200x200&data=...",
  "qr_scan_count": 0,
  "qr_last_scanned_at": null,
  "pending_count": 0,
  "created_at": "2026-05-24T10:00:00+09:00",
  "updated_at": "2026-05-24T10:00:00+09:00"
}
```

**Error Responses**

| 상태 코드 | 조건 |
|-----------|------|
| `400 Bad Request` | `name` 누락 또는 유효성 오류 |
| `401 Unauthorized` | 인증 토큰 없음 |

---

### `GET /api/v1/owner/stores/{slug}/`

특정 매장의 상세 정보를 반환합니다. 본인 소유 매장만 조회 가능합니다.

**Path Parameter**

| 파라미터 | 설명 |
|----------|------|
| `slug` | 매장 슬러그 |

**Response `200 OK`** — POST 응답과 동일한 스키마

**Error Responses**

| 상태 코드 | 조건 |
|-----------|------|
| `401 Unauthorized` | 인증 토큰 없음 |
| `404 Not Found` | 존재하지 않거나 타인 소유 매장 |

---

### `PATCH /api/v1/owner/stores/{slug}/`

매장 정보를 부분 수정합니다. 본인 소유 매장만 수정 가능합니다. PUT은 지원하지 않습니다.

**Path Parameter**

| 파라미터 | 설명 |
|----------|------|
| `slug` | 매장 슬러그 |

**Request Body** (`application/json`) — 모든 필드 선택적

| 필드 | 타입 | 설명 |
|------|------|------|
| `name` | `string` (max 100) | 매장명 |
| `business_number` | `string` (max 20) | 사업자등록번호 |
| `description` | `string` | 매장 설명 |
| `location` | `string` (max 200) | 위치 |
| `theme` | `string` | 테마 |
| `require_approval` | `boolean` | 메모 승인 필요 여부 |
| `is_active` | `boolean` | 활성 여부 |

```json
{
  "description": "새로 리뉴얼한 카페입니다.",
  "theme": "modern",
  "is_active": false
}
```

**Response `200 OK`** — POST 응답과 동일한 스키마 (수정된 값 반영)

**Error Responses**

| 상태 코드 | 조건 |
|-----------|------|
| `400 Bad Request` | 유효성 오류 (예: `name`을 빈 문자열로 설정) |
| `401 Unauthorized` | 인증 토큰 없음 |
| `404 Not Found` | 존재하지 않거나 타인 소유 매장 |
| `405 Method Not Allowed` | PUT 요청 시 |

---

## Memories (통합 조회)

### `GET /api/v1/owner/memories/`

사장님이 소유한 **모든 매장의 메모**를 한 번에 조회합니다. 매장별 조회(`/stores/{slug}/memories/`)와 달리 전체 매장을 대상으로 합니다.

**Query Parameters**

| 파라미터 | 타입 | 설명 |
|----------|------|------|
| `status` | `string` | 상태 필터 (`PENDING` / `APPROVED` / `REJECTED` / `HIDDEN`, 대소문자 무관). 미입력 시 전체 반환. |

**Response `200 OK`**

```json
{
  "items": [
    {
      "id": "3f2504e0-4f89-11d3-9a0c-0305e82c3301",
      "grid_cell": {"grid_x": 8, "grid_y": 11},
      "point": {"lat": 37.5562, "lng": 126.923},
      "anchor": null,
      "author_nickname": "지나가는 손님",
      "content": "오늘 날씨가 너무 좋아요!",
      "status": "PENDING",
      "sticker_type": "HEART",
      "images": [],
      "report_count": 2,
      "is_deleted": false,
      "created_at": "2026-05-24T10:00:00+09:00",
      "updated_at": "2026-05-24T10:00:00+09:00"
    }
  ]
}
```

| 필드 | 타입 | 설명 |
|------|------|------|
| `items` | `array` | 메모 목록 (최대 1,000건, 최신순) |
| `items[].id` | `string (uuid)` | 메모 고유 ID |
| `items[].status` | `string` | 상태 (`PENDING` / `APPROVED` / `REJECTED` / `HIDDEN`) |
| `items[].report_count` | `integer` | 해당 메모의 총 신고 수 |
| `items[].is_deleted` | `boolean` | 소프트 삭제 여부 |
| `items[].updated_at` | `string (ISO 8601)` | 마지막 수정일시 |

**Error Responses**

| 상태 코드 | 조건 |
|-----------|------|
| `401 Unauthorized` | 인증 토큰 없음 |
| `403 Forbidden` | owner 권한 없음 |

---

## Memory Actions — 신고 자동 처리 정책

사장님이 메모에 액션을 취하면 해당 메모에 연결된 **`pending` 상태의 신고가 자동 처리**됩니다. 이미 처리된 신고(`resolved` / `dismissed`)는 변경되지 않습니다. 메모 상태 변경과 신고 처리는 하나의 DB 트랜잭션으로 묶입니다.

| 액션 | 엔드포인트 | 신고 자동 처리 |
|------|-----------|--------------|
| approve | `POST /memories/{uuid}/approve/` | `pending` → `dismissed` |
| reject  | `POST /memories/{uuid}/reject/`  | `pending` → `dismissed` |
| hide    | `POST /memories/{uuid}/hide/`    | `pending` → `resolved` |
| delete  | `DELETE /memories/{uuid}/`       | `pending` → `resolved` |

---

## 참고

- **slug**는 `POST` 생성 시 자동 부여되며 이후 변경 불가 (read-only).
- **QR 코드**는 매장 생성 시 자동 발급됩니다. `qr_url`을 img 태그에 직접 사용할 수 있습니다.
- **`pending_reports`** (dashboard)와 **`pending_count`** (store list)는 서로 다릅니다.
  - `pending_reports`: 방문자가 제출한 신고(`RecordReport`) 중 미처리 건수.
  - `pending_count`: 사장님 승인 대기 중인 메모(`Record`) 수.
