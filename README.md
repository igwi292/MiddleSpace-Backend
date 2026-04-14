# 🖥️ 복붙전권대사 - Backend

> 복붙전권대사 프로젝트의 백엔드 API 서버

![Django](https://img.shields.io/badge/Django-092E20?style=flat-square&logo=django&logoColor=white)
![Django REST Framework](https://img.shields.io/badge/DRF-ff1709?style=flat-square&logo=django&logoColor=white)
![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)

## 🛠 기술 스택

- **Framework**: Django 5.2
- **API**: Django REST Framework
- **Database**: SQLite (개발), PostgreSQL (배포)
- **CORS**: django-cors-headers

## 🚀 시작하기

### 가상환경 설정

```bash
python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
```

### 패키지 설치

```bash
pip install -r requirements.txt
```

### 마이그레이션

```bash
python manage.py migrate
```

### 개발 서버 실행

```bash
python manage.py runserver
```

[http://localhost:8000](http://localhost:8000)에서 확인

## 📁 프로젝트 구조

```
backend/
├── backend/      # 프로젝트 설정
│   ├── settings.py
│   ├── urls.py
│   └── ...
├── manage.py
└── requirements.txt
```

## 🔗 관련 레포지토리

- [Frontend](https://github.com/karl21-02/bokbukjeongundaesa-frontend) - 사용자용 앱 (Flutter Web)
- [Mobile](https://github.com/karl21-02/bokbukjeongundaesa-mobile) - 관리자용 앱 (Flutter)
