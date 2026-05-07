# 백엔드 향후 구현 계획

> 본 문서는 현재 백엔드(특히 WebXR/AR 마커 흐름)에 추가로 필요한 작업을 모은 것이다.
> 우선순위는 위에서 아래로. 각 항목은 "왜 필요한지 → 무엇을 추가할지" 형태로 기록한다.

---

## 1. Owner self-service CRUD (운영 진입을 위해 가장 시급)

### 왜
현재 매장 등록과 마커 업로드가 Django admin에서만 가능하다. 사장님이 본인 화면에서 매장을 만들고 마커를 등록할 수 있어야 운영이 가능하다.

### 무엇을
- `POST /api/v1/owner/auth/register` — 사장님 가입 (email/password/nickname → user_type='owner' 강제)
- `POST /api/v1/owner/stores` — 매장 생성 (name, slug 옵션, theme, require_approval, marker_image, marker_real_size_m)
- `PATCH /api/v1/owner/stores/{slug}` — 매장 수정 (마커 교체 포함, multipart)
- `DELETE /api/v1/owner/stores/{slug}` — 매장 비활성화 (실제 삭제 X, `is_active=False`)
- 시리얼라이저: `OwnerStoreWriteSerializer` (slug 자동 생성 / 충돌 시 400)

### 보안
- `IsAuthenticated + IsOwner`
- 모든 mutate 작업은 `owner=request.user`로 강제 (다른 owner 매장 못 건드림)
- slug는 사장님이 지정 가능하되 검증 (`^[a-z0-9][a-z0-9-]*$`, 길이 50, 충돌 시 400)

---

## 2. 매장별 QR 자동 생성 / 배포

### 왜
지금은 사장님이 외부 도구로 QR을 만들어 인쇄해야 한다. 매장 등록 직후 QR을 바로 다운받을 수 있어야 한다.

### 무엇을
- `GET /api/v1/owner/stores/{slug}/qr.png?size=512` — 본인 매장 QR을 png/svg로 발급
  - 인코딩 대상: `{PUBLIC_BASE_URL}/s/{slug}` (env에 PUBLIC_BASE_URL 추가)
- `qrcode` 패키지 추가 (`pip install qrcode[pil]`)
- 어드민 ChangeForm에도 "QR 다운로드" 버튼 표시 (편의)

### 인쇄용 디자인 (옵션)
- 추후: QR + 마커 이미지 + 매장명을 한 PDF로 엮어주는 `GET .../signage.pdf` 엔드포인트

---

## 3. AR Anchor 영속성 강화 (Multi-marker)

### 왜
현재는 매장당 마커 1개만 사용. 매장이 크거나 SLAM 추적이 끊기면 placement가 깨진다. 마커 N개 부착 → 어떤 마커든 시야에 들어오면 origin 복원이 가능해야 안정적이다.

### 무엇을
- 새 모델 `StoreMarker` (또는 Store에 마커 N개 ManyToOne)
  - `store` FK
  - `image` (마커 이미지)
  - `real_size_m`
  - `offset_x/y/z` (이 마커가 매장 "기준 origin"에서 떨어진 좌표 — 모든 메모는 기준 origin 기준 좌표로 저장)
- 시리얼라이저 응답: `place.markers: [{image_url, real_size_m, offset_*}, ...]`
- 클라이언트는 모든 마커를 `trackedImages`에 함께 등록 → 인식된 마커 + offset으로 기준 origin 계산
- 기존 `Store.marker_*` 필드는 호환을 위해 유지 (마커 1개 배열로 노출)

### 마이그레이션 전략
- StoreMarker 추가 후 기존 Store.marker_image 등을 첫 StoreMarker(offset=0)로 데이터 마이그레이션

---

## 4. 메모 좌표/방향 보강 (z 외에 회전도)

### 왜
지금 메모 plane은 항상 카메라를 향하도록(billboard) 표시한다. 사장님이 "이 메모는 천장을 향해 둠" 같은 의도된 방향이 있어도 표현 못 한다.

### 무엇을
- `Record`에 `anchor_qx/qy/qz/qw` (FloatField nullable) — 메모의 quaternion (마커 origin 기준)
- 클라이언트에서 placement 시 카메라 quaternion을 마커 좌표계로 변환해 같이 저장
- billboard와 fixed-orientation 둘 다 토글 가능하게 시리얼라이저에 `orientation_mode` ('BILLBOARD'|'FIXED') 추가

---

## 5. Storage / 인프라

### S3 전환
- `USE_S3=true` env 토글이 이미 코드에 있음 (`STORAGES = { 'default': S3Storage }`).
- 추가 env: `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_STORAGE_BUCKET_NAME`, `AWS_S3_REGION_NAME`, `AWS_S3_CUSTOM_DOMAIN`(선택, CDN)
- 마이그레이션 시 기존 `media/` 파일을 S3로 일괄 업로드하는 management command (`python manage.py migrate_media_to_s3`)

### Presigned upload
- 현재 `POST /public/uploads`는 백엔드를 통한 1-step. 트래픽 커지면 백엔드 부하.
- 응답에 `upload_url/method/headers`를 추가해 클라이언트가 PUT 직접 S3로 가는 방식으로 확장 (인터페이스 호환 유지).

### CDN / HTTPS
- 운영: 도메인 + ALB/CloudFront, ACM 인증서.
- DEBUG=False 시 정적 파일은 nginx/CloudFront로 위임 (Django의 `static()` 라우팅 비활성).

---

## 6. 인증 / 계정 강화

### 추가 필요
- 비밀번호 재설정 (이메일 토큰)
- 이메일 인증 (가입 시 verification)
- 로그아웃 (refresh token blacklist) — `simplejwt`의 `BLACKLIST_AFTER_ROTATION` 활성화 + `token_blacklist` 앱 추가
- 사장님 vs 손님(customer) 구분 외에 추후 admin 역할 분리

### 변경 범위
- `accounts.serializers`에 `RegisterSerializer`, `PasswordResetRequestSerializer`, `PasswordResetConfirmSerializer`
- `accounts.views`에 대응 view 추가
- 이메일은 dev에서 콘솔 backend, 운영에서 SES/SendGrid

---

## 7. 메모 컨텐츠 보강

### 추가 필드 후보
- `Record.expires_at` — 일정 기간 후 자동 hidden (이벤트 기간 메모 등)
- `Record.reactions` — 좋아요/리액션 수 (별도 `RecordReaction` 모델)
- `Record.reply_to` (Self FK) — 답글 트리

### 신고 / 모더레이션
- `RecordReport` 모델 — 손님이 부적절한 메모 신고
- 사장님 대시보드에서 신고 누적 메모 우선 노출
- 자동 hide 임계치 설정

---

## 8. 분석 / 운영 대시보드

### 필요한 것
- 매장별 메모 수 / 일자별 추이
- AR 진입 횟수 (간단한 page view 카운터)
- 인기 셀/마커 origin 근처 placement heatmap

### 무엇을
- 새 앱 `analytics` — `ARSessionEvent`, `MemoryView` 같은 이벤트 모델
- `POST /public/events` — 클라이언트 이벤트 수집 (rate-limited)
- 사장님 대시보드용 집계 엔드포인트

---

## 9. 테스트 보강

### 현재
- `accounts/tests.py`, `common/tests.py`, `records/tests.py`, `stores/tests.py` 일부 존재.

### 추가
- AR anchor 모드 통합 테스트 (POST anchor → GET ?mode=anchor → 응답 shape 검증)
- multi-tenant 격리 테스트 (다른 owner 매장 접근 시 404)
- throttle 테스트
- 마커 업로드 시 파일 검증 (확장자/사이즈)

---

## 10. 운영 환경 / 배포

### 배포 후보
- Backend: AWS ECS Fargate 또는 GCP Cloud Run
- DB: AWS RDS MySQL 8.0 (Multi-AZ)
- Media: S3 + CloudFront
- Secrets: AWS Secrets Manager / Parameter Store

### 운영 settings 분리
- `backend/settings_prod.py` — DEBUG=False, ALLOWED_HOSTS 명시, SECURE_SSL_REDIRECT, SECURE_HSTS_*, CSRF_TRUSTED_ORIGINS
- 환경별 settings 모듈 split (`base.py`, `dev.py`, `prod.py`)

### 모니터링
- Sentry (에러), Prometheus + Grafana (메트릭), 또는 CloudWatch

---

## 작업 우선순위 요약

| 단계 | 항목 | 완료 시 효과 |
|---|---|---|
| 1 | Owner self-service CRUD (#1) | 사장님이 직접 매장/마커 등록 가능 → 데모 졸업 |
| 2 | QR 자동 생성 (#2) | 매장 등록 직후 인쇄 가능한 QR 다운로드 |
| 3 | Multi-marker (#3) | 큰 매장에서도 안정적 AR 추적 |
| 4 | S3 + 비밀번호 재설정 (#5, #6 일부) | 운영 데이터 손실 방지, 사용자 self-service |
| 5 | 분석 + 신고 (#7, #8) | 운영자가 매장 상태를 알고 대응 가능 |
| 6 | 배포 + 운영 settings (#10) | 실제 서비스 가동 |
