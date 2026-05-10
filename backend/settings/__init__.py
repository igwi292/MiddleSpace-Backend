"""
backend.settings
────────────────
DJANGO_ENV 환경 변수로 설정 모듈을 자동 선택한다.

  DJANGO_ENV=production  → backend.settings.prod
  DJANGO_ENV=<anything> 또는 미설정 → backend.settings.dev

DJANGO_SETTINGS_MODULE 을 직접 지정해도 된다:
  export DJANGO_SETTINGS_MODULE=backend.settings.prod
"""

import os

if os.environ.get('DJANGO_ENV') == 'production':
    from .prod import *
else:
    from .dev import *
