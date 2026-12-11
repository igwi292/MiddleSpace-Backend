# MiddleSpace — Backend

> 공간과 경험을 잇는 AR 리뷰 플랫폼 **MiddleSpace**의 통합 API 서버

![Django](https://img.shields.io/badge/Django-092E20?style=flat-square&logo=django&logoColor=white)
![Django REST Framework](https://img.shields.io/badge/DRF-ff1709?style=flat-square&logo=django&logoColor=white)
![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![Azure](https://img.shields.io/badge/Azure_App_Service-0078D4?style=flat-square&logo=microsoftazure&logoColor=white)

카페 같은 실제 공간의 이미지 마커를 기준점으로 삼아, 방문객이 원하는 위치에 AR 리뷰(방명록)를 남기고 읽는 플랫폼입니다.
이 저장소는 방문객 앱과 점주 앱이 함께 쓰는 서버로, 매장 · 마커 좌표 · 리뷰 · 관리 상태를 관리하고 생성형 AI로 리뷰를 분석합니다.

- **수상**: IEEE Seoul Section Student Paper Contest 2026 동상 (Bronze Prize) · 강원대 IT대학 졸업작품 경진대회 최우수상
- **출품**: 2026 AI·가상융합(XR) 서비스 개발자 경진대회 — ㈜하이퍼클라우드 지정과제
- **앱 저장소**: [MiddleSpace-UserApp](https://github.com/igwi292/MiddleSpace-UserApp) (점주 앱 + 방문객 AR 앱, Kotlin · ARCore)
- **시연 영상**: https://youtube.com/shorts/avuPiAu2S2c

## 주요 기능

| 기능 | 내용 |
|---|---|
| 마커 기준 AR 좌표 | 서버는 마커 중심을 원점으로 한 제품 좌표 (x, y, z, 미터)만 저장하고, 클라이언트가 렌더링할 때 ARCore 좌표로 변환 → 서버가 AR 엔진에 묶이지 않음 |
| 점주용 콘텐츠 배치 | 매장 평면도 위 AR 앵커(메뉴판 · 쿠폰 · 공지 · NPC) 생성 · 이동 · 삭제 API |
| 리뷰 노출 관리 | 신고 접수 → 검토 → 승인 / 숨김 / 반려 상태 기계, 점주가 1차 노출 제어 |
| 동적 QR 진입 | 매장별 QR 토큰 발급, 스캔 로그는 IP 원문 없이 salted HMAC 해시만 저장 |
| AI 리뷰 분석 | 리뷰 저장 후 응답을 먼저 돌려주고 백그라운드에서 Gemini로 감성 · 키워드 추출, 원본과 분리된 필드에 저장 (`analyze_memories`로 일괄 재분석) |
| 인증 | 이메일 인증 가입, JWT + HttpOnly 리프레시 쿠키, 토큰 로테이션 |

## 팀 · 역할

| 이름 | 역할 |
|---|---|
| 김태희 (팀장) | 프로젝트 총괄, 시스템 아키텍처, 통합 API 서버, 점주용 Android 앱, Azure 배포 |
| 황영철 | ARCore 실시간 AR 렌더링 · 마커 좌표계 정합, 방문객용 Android 앱 |
| 김준희 | LLM 프롬프트 설계, 리뷰 감성 분석 · 키워드 추출 파이프라인 |

이 서버는 WE-Meet 수업 팀 프로젝트 「복붙전권대사」(QR 방문 기록 서비스)의 백엔드에서 출발해 MiddleSpace로 확장했습니다.

## 기술 스택

- **Framework**: Django 5.2 + Django REST Framework, SimpleJWT
- **Database**: SQLite (Azure App Service 영구 스토리지) / MySQL 8.0 (로컬 Docker, 선택)
- **AI**: Google Gemini (환경변수 `GEMINI_API_KEY`, 없으면 분석을 건너뜀)
- **배포**: Azure App Service (gunicorn + WhiteNoise)

## 시연 데이터

```bash
python manage.py seed_demo      # 데모 매장 1개 + AR 앵커 4개 + 승인된 리뷰 5개(AI 분석 포함)
python manage.py booth_demo     # 부스 시연 모드: 콘텐츠를 마커 주변 40cm 안으로 모으고 승인 없이 바로 표시
python manage.py booth_demo --restore   # 원래 카페 배치로 되돌리기
```

## 빠른 시작

### 사전 요구사항

- Python 3.11+
- Docker Desktop

### 원커맨드 세팅

```bash
# 1. 가상환경 생성 및 활성화
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate

# 2. 환경변수 파일 복사 후 필요 시 수정
cp .env.example .env

# 3. 전체 초기 세팅 (패키지 설치 → DB 컨테이너 → 마이그레이션 → 슈퍼유저)
make init
```

### 개별 단계로 세팅

```bash
make install          # pip 패키지 설치
make db-up            # MySQL Docker 시작
make db-wait          # MySQL 준비 대기
make migrate          # 마이그레이션 실행
make createsuperuser  # 슈퍼유저 생성 (email 입력)
make run              # 개발 서버 실행 → http://localhost:8000/admin/
```

### SQLite로 실행 (Docker 없이)

`.env`에서 `DATABASE_URL` 줄을 주석 처리하면 SQLite로 자동 폴백.

```env
# DATABASE_URL=mysql://...  ← 주석 처리
```

## 환경변수 (.env)

`.env.example`을 복사하여 `.env` 생성. DB 인증 정보는 `.env` 한 곳에서 관리하며, Docker Compose · Django · Makefile이 모두 이 파일을 참조한다.

| 변수 | 설명 | 기본값 |
|------|------|--------|
| `DEBUG` | 디버그 모드 | `True` |
| `SECRET_KEY` | Django 시크릿 키 | (필수) |
| `ALLOWED_HOSTS` | 허용 호스트 | `localhost,127.0.0.1` |
| `CORS_ALLOWED_ORIGINS` | CORS 허용 오리진 | `http://localhost:3000` |
| `PUBLIC_BASE_URL` | QR/공유 링크용 사용자 앱 URL | `https://bokbuk.app` |
| `QR_REDIRECT_BASE_URL` | 동적 QR 리다이렉트용 백엔드 URL. 비우면 요청 호스트 사용 | 빈 값 |
| `MYSQL_DATABASE` | DB 이름 | `bokbuk_dev` |
| `MYSQL_USER` | DB 유저 | `bokbuk` |
| `MYSQL_PASSWORD` | DB 비밀번호 | `bokbuk1234` |
| `MYSQL_HOST` | DB 호스트 | `127.0.0.1` |
| `MYSQL_PORT` | DB 포트 | `3306` |
| `DATABASE_URL` | Django DB 연결 URL | (위 변수 조합) |

## Make 명령어

```bash
make help  # 전체 목록
```

| 명령어 | 설명 |
|--------|------|
| `make init` | 최초 세팅 (install → DB → migrate → superuser) |
| `make install` | pip 패키지 설치 |
| `make db-up` | MySQL Docker 시작 |
| `make db-down` | MySQL Docker 중지 |
| `make db-reset` | MySQL 볼륨 포함 완전 초기화 |
| `make db-shell` | MySQL 쉘 접속 |
| `make db-wait` | MySQL 준비 대기 |
| `make migrate` | 마이그레이션 실행 |
| `make makemigrations` | 마이그레이션 파일 생성 |
| `make run` | 개발 서버 실행 |
| `make shell` | Django shell |
| `make createsuperuser` | 슈퍼유저 생성 |

## 프로젝트 구조

```
backend/
├── backend/                # Django 프로젝트 설정
│   ├── settings.py
│   ├── urls.py
│   └── ...
├── common/                 # 공통 추상 모델 (TimeStampedModel)
├── accounts/               # 유저, 사장님 프로필 (email 기반 인증)
├── stores/                 # 매장, 전시 공간
├── records/                # 방문자 기록
├── docker-compose.dev.yml  # 로컬 개발용 MySQL
├── Makefile                # 개발 편의 명령어
├── .env.example            # 환경변수 템플릿
├── requirements.txt
└── manage.py
```

## ERD

```
User (1) ──── (1) OwnerProfile
  │
  │ 1:N
  ▼
Store (1) ──── (N) DisplaySpace
  │                    │
  │ 1:N               │ 0..1:N
  ▼                    ▼
         Record
```

## 관련 저장소

- [MiddleSpace-UserApp](https://github.com/igwi292/MiddleSpace-UserApp) — 점주 앱 + 방문객 AR 앱 (Kotlin · Jetpack Compose · ARCore)
- API 명세: [`API_CONTRACT.md`](API_CONTRACT.md)

---

## 개발 기록: WebXR / AR 마커 메모

매장 내부에 부착된 이미지 마커를 origin으로 잡고, 그 origin 기준 미터 좌표로 메모를
공간에 박는 흐름이 백엔드에 구현되어 있다. 손님 측은 익명, 사장님은 JWT.

### 모델 변경

**Store (`stores/models.py`)** — AR 마커 관련 필드 추가:
- `marker_image` (ImageField) — 매장에 부착할 마커 이미지
- `marker_targets` (FileField) — MindAR용 사전 컴파일된 `.mind` 파일 (옵션, WebXR Image Tracking을 쓰면 불필요)
- `marker_real_size_m` (FloatField, default 0.1) — 마커 실측 가로 길이 (미터). WebXR `widthInMeters`와 좌표 스케일 변환에 사용.

**Record (`records/models.py`)** — AR anchor 좌표 추가:
- `anchor_x`, `anchor_y`, `anchor_z` (FloatField, nullable) — 매장 마커 origin 기준 미터.
- 기존 `latitude/longitude/grid_x/y` (GPS)와 독립. **둘 중 하나만 있어도 메모 표시 가능.**

마이그레이션: `stores/0003_*`, `records/0003_*` (앱별 leaf).

### 시리얼라이저 응답

**`PublicPlaceSerializer`** — `marker` 키 추가:
```json
{
  "place_id": "...", "slug": "...", "name": "...", "status": "ACTIVE",
  "center": {...}|null, "bbox": {...}|null, "grid": {...}|null,
  "marker": {
    "image_url": "https://.../media/stores/markers/xxx.png",
    "targets_url": "https://.../media/stores/markers/xxx.mind",
    "real_size_m": 0.1
  } | null
}
```

**`PublicMemorySerializer`** — `anchor` 키 추가:
```json
{
  "id": "...", "grid_cell": {...}, "point": {...},
  "anchor": { "x": 0.12, "y": 0.0, "z": -0.85 } | null,
  "author_nickname": "...", "content": "...", "sticker_type": "NONE",
  "images": [...], "created_at": "..."
}
```

**`PublicMemoryCreateSerializer`** — GPS 모드 또는 anchor 모드 선택 가능:
- `lat/lng` 또는 `anchor_x/y/z` 중 **하나는 필수**
- 둘 다 보내면 둘 다 저장 (서로 독립)
- bbox 검증은 GPS 모드일 때만 적용

### 엔드포인트 (요약)

손님 (AllowAny):
- `GET /api/v1/public/places/{slug}` — 매장 메타 (`marker` 포함)
- `GET /api/v1/public/places/{slug}/memories?mode=anchor` — anchor 좌표 있는 메모만
- `GET /api/v1/public/places/{slug}/memories` — 기존 GPS 메모 (셀/반경 모드)
- `POST /api/v1/public/places/{slug}/memories` — anchor 또는 GPS 좌표로 메모 작성 (30/min throttle)
- `POST /api/v1/public/uploads` — 1-step 이미지 업로드 (multipart, 30/min throttle)

사장님 (JWT + IsOwner):
- `POST /api/v1/owner/auth/login`, `POST /auth/refresh`, `GET /me`
- `GET /api/v1/owner/stores` — 본인 매장 목록 (pending 메모 수 포함)
- `GET /api/v1/owner/stores/{slug}/memories?status=PENDING`
- `POST /api/v1/owner/memories/{uuid}/{approve|reject|hide}`
- `DELETE /api/v1/owner/memories/{uuid}` — soft delete

### 데이터 흐름 (AR 모드)

```
[손님] QR 스캔 → /s/{slug} 진입
   │ GET /public/places/{slug}              → Place(marker 포함)
   ▼
[손님] AR 모드 진입 → WebXR session start
   │ marker_image 다운로드 → ImageBitmap → trackedImages 등록
   │ navigator.xr.requestSession('immersive-ar', { trackedImages, ... })
   │ 마커 인식 → markerPose를 origin으로 저장
   │ ARCore SLAM이 마커 안 보여도 카메라 위치 추적 이어감
   ▼
[손님] GET /public/places/{slug}/memories?mode=anchor
   │ anchor_x/y/z 미터 좌표를 marker origin 기준으로 3D 공간에 placement
   ▼
[손님] 메모 작성
   │ 카메라 위치 → marker_inverse 곱 → (anchor_x, anchor_y, anchor_z) 미터
   │ POST /public/places/{slug}/memories with anchor_x/y/z
   ▼
[백엔드] Record.objects.create(anchor_x/y/z, ...) → MySQL INSERT
   │ require_approval=True인 매장은 status=pending → 사장님 승인 필요
   │ require_approval=False면 즉시 approved → 다른 손님에게도 즉시 노출
```

### CORS

ngrok 같이 도메인이 자주 바뀌는 환경을 위해 `CORS_ALLOWED_ORIGIN_REGEXES`를 추가했다.
기본값으로 `*.ngrok-free.dev`, `*.ngrok.app`을 허용하며, env로 오버라이드 가능.

```env
CORS_ALLOWED_ORIGIN_REGEXES=^https://[\w-]+\.ngrok-free\.dev$,^https://[\w-]+\.ngrok\.app$
```

### 데모용 마커

`media/stores/markers/card.png` (이미지) + `card.mind` (MindAR 호환 타겟) 동봉.
출처: [hiukim/mind-ar-js — card-example](https://github.com/hiukim/mind-ar-js/tree/master/examples/image-tracking/assets/card-example).
WebXR Image Tracking을 쓰는 경우 `.mind`는 사용하지 않고 `card.png`만 ImageBitmap으로 변환해 쓰면 된다.

### 운영 시 보강 필요

매장 등록/QR 자동 발급/멀티 마커 등 운영 진입 전 추가가 필요한 항목은 별도 문서 참조: [ROADMAP.md](./ROADMAP.md)
