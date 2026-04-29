# 복붙전권대사 - Backend

> 복붙전권대사 프로젝트의 백엔드 API 서버

![Django](https://img.shields.io/badge/Django-092E20?style=flat-square&logo=django&logoColor=white)
![Django REST Framework](https://img.shields.io/badge/DRF-ff1709?style=flat-square&logo=django&logoColor=white)
![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-4479A1?style=flat-square&logo=mysql&logoColor=white)

## 기술 스택

- **Framework**: Django 5.2 + Django REST Framework
- **Database**: MySQL 8.0 (Docker) / SQLite (폴백)
- **CORS**: django-cors-headers
- **Image**: Pillow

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

## 관련 레포지토리

- [Frontend](https://github.com/karl21-02/bokbukjeongundaesa-frontend) - 사용자용 앱 (Flutter Web)
- [Mobile](https://github.com/karl21-02/bokbukjeongundaesa-mobile) - 관리자용 앱 (Flutter)
