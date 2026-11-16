"""
stores.management.commands.booth_store
──────────────────────────────────────
경진대회 부스용 매장을 하나 더 만든다 (새 카페 코드 + 새 AR 마커).
bokbuk-cafe 와 별개로 동작하므로 두 카페 코드 모두 시연할 수 있다.

사용:
    python manage.py booth_store                         # middlespace / seed/marker_v2.png / 0.2m
    python manage.py booth_store --marker-width 0.15     # 마커를 다른 크기로 띄울 때
    python manage.py booth_store --clear-posts           # 관람객이 쓴 글 정리(소프트 삭제)

콘텐츠는 seed_demo 와 같은 문구를 마커 주변 약 40cm 안에 배치하고,
새 글은 승인 없이 바로 AR에 표시한다.
"""

import os

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from records.models import Record
from stores.management.commands.booth_demo import BOOTH_ANCHORS, BOOTH_RECORDS
from stores.management.commands.seed_demo import (
    ANCHOR_SEEDS,
    RECORD_SEEDS,
    Command as SeedDemoCommand,
)
from stores.models import Store, StoreAnchor


DEFAULT_SLUG = 'middlespace'
DEFAULT_NAME = 'MiddleSpace 카페'
DEFAULT_MARKER = os.path.join('seed', 'marker_v2.png')


class Command(BaseCommand):
    help = '부스 시연용 매장(새 카페 코드 + 새 마커)을 만들거나 동기화한다.'

    def add_arguments(self, parser):
        parser.add_argument('--slug', default=DEFAULT_SLUG, help='카페 코드 (기본 middlespace)')
        parser.add_argument('--name', default=DEFAULT_NAME, help='매장 이름')
        parser.add_argument('--marker', default=DEFAULT_MARKER, help='마커 이미지 경로')
        parser.add_argument('--marker-width', dest='marker_width', type=float, default=0.2,
                            help='마커 실제 가로(m). A4 출력본은 0.2')
        parser.add_argument('--clear-posts', action='store_true',
                            help='시드가 아닌(관람객이 쓴) 글을 소프트 삭제한다.')

    @transaction.atomic
    def handle(self, *args, **options):
        if options['marker_width'] <= 0:
            raise CommandError('--marker-width 는 0보다 커야 합니다.')
        marker_path = options['marker']
        if not os.path.isabs(marker_path):
            marker_path = os.path.join(settings.BASE_DIR, marker_path)
        if not os.path.isfile(marker_path):
            raise CommandError(f'마커 이미지가 없습니다: {marker_path}')

        owner = SeedDemoCommand()._ensure_owner()
        store, created = Store.objects.get_or_create(
            slug=options['slug'],
            defaults={
                'owner': owner,
                'name': options['name'],
                'location': '강원대학교 IT대학 졸업작품 경진대회',
                'description': '공간과 경험을 잇는 AR 리뷰 플랫폼',
                'require_approval': False,
                'is_active': True,
            },
        )
        store.name = options['name']
        store.require_approval = False
        store.is_active = True
        store.marker_real_size_m = options['marker_width']
        # 같은 파일이 이미 붙어 있으면 다시 저장하지 않는다 (media 에 사본이 쌓이지 않게).
        same_marker = False
        if store.marker_image:
            try:
                same_marker = store.marker_image.size == os.path.getsize(marker_path)
            except (FileNotFoundError, OSError):
                same_marker = False
        if not same_marker:
            with open(marker_path, 'rb') as fh:
                store.marker_image.save(os.path.basename(marker_path), File(fh), save=False)
        store.save()

        for seed in ANCHOR_SEEDS:
            x, y, z = BOOTH_ANCHORS[seed['anchor_type']]
            StoreAnchor.objects.update_or_create(
                store=store,
                anchor_type=seed['anchor_type'],
                defaults={
                    'title': seed['title'],
                    'body': seed['body'],
                    'anchor_x': x, 'anchor_y': y, 'anchor_z': z,
                    'is_active': True,
                },
            )

        now = timezone.now()
        seed_pairs = set()
        for seed, (x, y, z) in zip(RECORD_SEEDS, BOOTH_RECORDS):
            seed_pairs.add((seed['nickname'], seed['content']))
            record, _ = Record.objects.get_or_create(
                store=store,
                author_nickname=seed['nickname'],
                content=seed['content'],
            )
            Record.objects.filter(pk=record.pk).update(
                status=Record.Status.APPROVED,
                is_deleted=False,
                deleted_at=None,
                visitor_name=seed['nickname'],
                anchor_x=x, anchor_y=y, anchor_z=z,
                ai_keywords=seed['ai_keywords'],
                ai_sentiment=seed['ai_sentiment'],
                ai_summary=seed['content'],
                ai_analyzed_at=now,
            )

        if options['clear_posts']:
            cleared = 0
            for record in Record.objects.filter(store=store, is_deleted=False):
                if (record.author_nickname, record.content) not in seed_pairs:
                    Record.objects.filter(pk=record.pk).update(is_deleted=True, deleted_at=now)
                    cleared += 1
            self.stdout.write(f'[booth] 관람객 글 {cleared}개 정리')

        self.stdout.write(self.style.SUCCESS(
            f'[booth] 매장 {"생성" if created else "동기화"}: {store.slug} ({store.name})'
        ))
        self.stdout.write(f'  마커          : {store.marker_image.name} ({store.marker_real_size_m} m)')
        self.stdout.write('  새 글         : 승인 없이 바로 AR에 표시')
