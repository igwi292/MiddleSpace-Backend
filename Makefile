# ─────────────────────────────────────────────
# 복붙전권대사 Backend — 개발 편의 명령어 모음
# ─────────────────────────────────────────────

# .env 로드
ifneq (,$(wildcard ./.env))
    include .env
    export
endif

.PHONY: help init env install db-up db-down db-reset db-wait db-shell migrate makemigrations run shell createsuperuser

help: ## 사용 가능한 명령어 목록
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | sort | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

# ── 초기 세팅 ──────────────────────────────

init: env install db-up db-wait migrate createsuperuser ## 최초 세팅 (env → install → DB → migrate → superuser)

env: ## .env 파일 생성 (.env.example 복사, 이미 있으면 스킵)
	@if [ ! -f .env ]; then \
		cp .env.example .env; \
		echo ".env 파일 생성 완료 (.env.example 복사)"; \
	else \
		echo ".env 파일 이미 존재 — 스킵"; \
	fi

install: ## pip 패키지 설치
	pip install -r requirements.txt

# ── Docker DB ──────────────────────────────

db-up: ## MySQL Docker 컨테이너 시작
	docker compose -f docker-compose.dev.yml up -d

db-down: ## MySQL Docker 컨테이너 중지
	docker compose -f docker-compose.dev.yml down

db-reset: ## MySQL Docker 볼륨 포함 완전 초기화
	docker compose -f docker-compose.dev.yml down -v
	docker compose -f docker-compose.dev.yml up -d

db-wait: ## MySQL 준비될 때까지 대기
	@echo "MySQL 준비 대기 중..."
	@until docker exec bokbuk_mysql mysqladmin ping -h localhost -u $(MYSQL_USER) -p$(MYSQL_PASSWORD) --silent 2>/dev/null; do \
		sleep 1; \
	done
	@echo "MySQL 준비 완료!"

db-shell: ## MySQL 쉘 접속
	docker exec -it bokbuk_mysql mysql -u $(MYSQL_USER) -p$(MYSQL_PASSWORD) $(MYSQL_DATABASE)

# ── Django ─────────────────────────────────

migrate: ## 마이그레이션 실행
	python manage.py migrate

makemigrations: ## 마이그레이션 파일 생성
	python manage.py makemigrations

run: ## 개발 서버 실행
	python manage.py runserver

shell: ## Django shell 실행
	python manage.py shell

createsuperuser: ## 슈퍼유저 생성
	python manage.py createsuperuser
