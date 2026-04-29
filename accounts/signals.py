"""
accounts.signals
────────────────
User 모델의 post_save 시그널.
사장님(owner) 유저 생성 시 OwnerProfile을 자동으로 함께 생성한다.
"""

from django.db.models.signals import post_save
from django.dispatch import receiver

from accounts.models import User, OwnerProfile


@receiver(post_save, sender=User)
def create_owner_profile(sender, instance, created, **kwargs):
    """신규 User가 owner 타입이면 OwnerProfile 자동 생성."""
    if created and instance.user_type == User.UserType.OWNER:
        OwnerProfile.objects.create(user=instance)
