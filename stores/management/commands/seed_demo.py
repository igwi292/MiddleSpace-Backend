"""
stores.management.commands.seed_demo
────────────────────────────────────
시연 데모용 시드 데이터 생성 명령.
매장 1개 + AR 앵커 4개 + 승인된 방명록 5개(AI 분석 결과 포함)를 채운다.

사용:
    python manage.py seed_demo            # 없으면 만들고 있으면 값 동기화
    python manage.py seed_demo --reset    # 기존 데모 매장을 지우고 새로 만든다
    python manage.py seed_demo --marker path/to/marker.png --marker-width 0.2
        # 위 매장에 AR 마커 이미지와 실측 가로(m)를 채운다.
"""

import os
from collections import Counter

from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from records.models import Record
from stores.models import Store, StoreAnchor


DEMO_OWNER_EMAIL = 'test3@naver.com'
DEMO_OWNER_PASSWORD = 'test1234'
DEMO_STORE_SLUG = 'bokbuk-cafe'
DEMO_STORE_NAME = '복북 카페'


ANCHOR_SEEDS = [
    {
        'anchor_type': StoreAnchor.AnchorType.MENU,
        'title': '시그니처 메뉴',
        'body': '아인슈페너 6,000원\n바닐라라떼 5,500원',
        'anchor_x': -1.5, 'anchor_y': 1.2, 'anchor_z': -2.0,
    },
    {
        'anchor_type': StoreAnchor.AnchorType.COUPON,
        'title': '첫 방문 쿠폰',
        'body': '음료 1잔 20% 할인',
        'anchor_x': 1.8, 'anchor_y': 1.5, 'anchor_z': -1.2,
    },
    {
        'anchor_type': StoreAnchor.AnchorType.NOTICE,
        'title': '영업 안내',
        'body': '매일 09:00-22:00\n라스트오더 21:30',
        'anchor_x': 0.0, 'anchor_y': 2.0, 'anchor_z': -3.5,
    },
    {
        'anchor_type': StoreAnchor.AnchorType.NPC,
        'title': '복북이',
        'body': '어서오세요! 오늘의 추천은 아인슈페너예요.',
        'anchor_x': 2.5, 'anchor_y': 0.0, 'anchor_z': 1.0,
    },
]


RECORD_SEEDS = [
    {
        'content': '조용해서 노트북 작업하기 좋아요',
        'nickname': '지민',
        'ai_keywords': ['조용한대화', '작업하기좋은'],
        'ai_sentiment': 'positive',
        'anchor_x': -2.5, 'anchor_y': 0.5, 'anchor_z': -2.5,
    },
    {
        'content': '아인슈페너가 진짜 맛있어요',
        'nickname': '현우',
        'ai_keywords': ['커피맛집', '아인슈페너'],
        'ai_sentiment': 'positive',
        'anchor_x': 0.5, 'anchor_y': 0.8, 'anchor_z': -2.8,
    },
    {
        'content': '창가 자리가 사진 명소예요',
        'nickname': '서연',
        'ai_keywords': ['사진명소', '분위기좋은'],
        'ai_sentiment': 'positive',
        'anchor_x': 2.5, 'anchor_y': 0.5, 'anchor_z': -1.0,
    },
    {
        'content': '디저트 종류가 많아서 좋았어요',
        'nickname': '민준',
        'ai_keywords': ['디저트맛집', '조용한대화'],
        'ai_sentiment': 'positive',
        'anchor_x': -1.5, 'anchor_y': 1.5, 'anchor_z': 1.8,
    },
    {
        'content': '주말엔 사람이 좀 많네요',
        'nickname': '수아',
        'ai_keywords': ['주말혼잡'],
        'ai_sentiment': 'neutral',
        'anchor_x': 1.8, 'anchor_y': 1.2, 'anchor_z': 2.5,
    },
]


class Command(BaseCommand):
    help = '시연용 시드 데이터를 생성한다 (매장 1 + 앵커 4 + 승인된 방명록 5).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--reset',
            action='store_true',
            help='기존 데모 매장을 지우고 새로 만든다.',
        )
        parser.add_argument(
            '--marker',
            dest='marker',
            default=None,
            help='AR 마커 이미지 파일 경로. 지정 시 매장의 marker_image 에 첨부한다.',
        )
        parser.add_argument(
            '--marker-width',
            dest='marker_width',
            type=float,
            default=None,
            help='AR 마커 실측 가로(m). 지정 시 매장의 marker_real_size_m 에 저장한다.',
        )

    @transaction.atomic
    def handle(self, *args, **options):
        owner = self._ensure_owner()

        if options['reset']:
            deleted, _ = Store.objects.filter(
                owner=owner, slug=DEMO_STORE_SLUG,
            ).delete()
            self.stdout.write(f'[reset] 기존 데모 데이터 삭제 ({deleted} row).')

        store = self._ensure_store(owner)
        self._ensure_anchors(store)
        self._ensure_records(store)
        self._attach_marker(store, options.get('marker'), options.get('marker_width'))

        anchor_count = store.anchors.count()
        record_count = Record.objects.filter(store=store).count()

        self._print_summary(store, anchor_count, record_count)
        self._print_vibe_preview(store)

    def _ensure_owner(self) -> User:
        owner, created = User.objects.get_or_create(
            email=DEMO_OWNER_EMAIL,
            defaults={
                'user_type': User.UserType.OWNER,
                'is_active': True,
                'email_verified': True,
            },
        )
        dirty = False
        if created or not owner.check_password(DEMO_OWNER_PASSWORD):
            owner.set_password(DEMO_OWNER_PASSWORD)
            dirty = True
        if owner.user_type != User.UserType.OWNER:
            owner.user_type = User.UserType.OWNER
            dirty = True
        if not owner.is_active:
            owner.is_active = True
            dirty = True
        if not owner.email_verified:
            owner.email_verified = True
            dirty = True
        if dirty:
            owner.save()
        return owner

    def _ensure_store(self, owner: User) -> Store:
        store, _ = Store.objects.get_or_create(
            slug=DEMO_STORE_SLUG,
            defaults={
                'owner': owner,
                'name': DEMO_STORE_NAME,
                'location': '서울 강남구',
                'description': '조용하고 아늑한 스페셜티 카페',
                'require_approval': True,
                'is_active': True,
            },
        )
        return store

    def _ensure_anchors(self, store: Store) -> None:
        for seed in ANCHOR_SEEDS:
            StoreAnchor.objects.update_or_create(
                store=store,
                anchor_type=seed['anchor_type'],
                defaults={
                    'title': seed['title'],
                    'body': seed['body'],
                    'anchor_x': seed['anchor_x'],
                    'anchor_y': seed['anchor_y'],
                    'anchor_z': seed['anchor_z'],
                    'is_active': True,
                },
            )

    def _ensure_records(self, store: Store) -> None:
        now = timezone.now()
        for seed in RECORD_SEEDS:
            record, _ = Record.objects.get_or_create(
                store=store,
                author_nickname=seed['nickname'],
                content=seed['content'],
            )
            # Record.save()가 store.require_approval=True 때문에 pending으로 되돌리는 것을
            # 우회하기 위해 QuerySet.update()로 상태와 AI 필드를 강제 동기화한다.
            Record.objects.filter(pk=record.pk).update(
                status=Record.Status.APPROVED,
                is_deleted=False,
                deleted_at=None,
                visitor_name=seed['nickname'],
                anchor_x=seed['anchor_x'],
                anchor_y=seed['anchor_y'],
                anchor_z=seed['anchor_z'],
                ai_keywords=seed['ai_keywords'],
                ai_sentiment=seed['ai_sentiment'],
                ai_summary=seed['content'],
                ai_analyzed_at=now,
            )

    def _attach_marker(
        self,
        store: Store,
        marker_path: str | None,
        marker_width: float | None,
    ) -> None:
        # 옵션이 하나도 안 들어오면 기존 동작 유지 — 아무 것도 하지 않는다.
        if marker_path is None and marker_width is None:
            return

        dirty = False
        if marker_path is not None:
            if not os.path.isfile(marker_path):
                raise CommandError(f'--marker 경로에 파일이 없다: {marker_path}')
            filename = os.path.basename(marker_path)
            with open(marker_path, 'rb') as fh:
                store.marker_image.save(filename, File(fh), save=False)
            dirty = True
            self.stdout.write(f'[marker] 이미지 첨부: {store.marker_image.name}')

        if marker_width is not None:
            store.marker_real_size_m = marker_width
            dirty = True
            self.stdout.write(f'[marker] 실측 가로(m): {marker_width}')

        if dirty:
            store.save()

    def _print_summary(self, store: Store, anchor_count: int, record_count: int) -> None:
        self.stdout.write('')
        self.stdout.write(self.style.SUCCESS('[OK] 데모 시드 완료'))
        self.stdout.write(f'  매장 slug : {store.slug}')
        self.stdout.write(f'  앵커 수   : {anchor_count}')
        self.stdout.write(f'  방명록 수 : {record_count}')

    def _print_vibe_preview(self, store: Store) -> None:
        rows = (
            Record.objects.visible()
            .filter(store=store, ai_analyzed_at__isnull=False)
            .values_list('ai_keywords', 'ai_sentiment')
        )
        keyword_counter: Counter = Counter()
        sentiment_counter: Counter = Counter()
        for keywords, sentiment in rows:
            if isinstance(keywords, list):
                keyword_counter.update(str(k) for k in keywords if k)
            if sentiment:
                sentiment_counter[sentiment] += 1

        total = sum(sentiment_counter.values())
        if total > 0:
            ratio = {
                label: round(sentiment_counter.get(label, 0) / total, 4)
                for label in ('positive', 'neutral', 'negative')
            }
        else:
            ratio = {'positive': 0.0, 'neutral': 0.0, 'negative': 0.0}

        self.stdout.write('')
        self.stdout.write(f'GET /api/v1/public/places/{store.slug}/vibe/ 예상 응답:')
        self.stdout.write('  keywords:')
        for tag, count in keyword_counter.most_common():
            self.stdout.write(f'    - {{"tag": "{tag}", "count": {count}}}')
        self.stdout.write(f'  sentiment_ratio: {ratio}')
