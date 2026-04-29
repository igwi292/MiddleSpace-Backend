"""
common.models
─────────────
프로젝트 전역에서 재사용하는 추상(abstract) 모델 모음.
"""

from django.db import models


class TimeStampedModel(models.Model):
    """
    생성·수정 시각을 자동 기록하는 추상 모델.
    다른 모델이 이 클래스를 상속하면 created_at / updated_at 이 자동 추가된다.
    """
    created_at = models.DateTimeField(auto_now_add=True)  # 레코드 최초 생성 시각
    updated_at = models.DateTimeField(auto_now=True)       # 레코드 마지막 수정 시각

    class Meta:
        abstract = True
