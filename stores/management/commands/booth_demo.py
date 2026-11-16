"""
stores.management.commands.booth_demo
─────────────────────────────────────
졸업작품 경진대회 부스 시연용 설정.

seed_demo 의 콘텐츠는 실제 카페 크기(마커에서 1~3.5m)로 배치되어 있어
부스에서 A4 마커/노트북 화면을 비추면 거의 보이지 않는다.
이 명령은 같은 콘텐츠를 마커 주변 약 40cm 안으로 모으고,
관람객이 쓴 글이 승인 없이 바로 AR에 뜨도록 바꾼다.

사용:
    python manage.py booth_demo                     # 부스 모드 켜기
    python manage.py booth_demo --marker-width 0.2  # 마커 실제 가로(m)도 함께 지정
    python manage.py booth_demo --clear-posts       # 관람객이 쓴 글 정리(소프트 삭제)
    python manage.py booth_demo --restore           # 원래 카페 배치·승인 필요로 되돌리기

좌표계(백엔드 기준, 단위 m, 원점=마커 중심):
    x: 마커 오른쪽 +, y: 마커 위쪽(이미지 윗변 방향) +, z: 마커 앞면(보는 사람 쪽) +
"""

from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from records.models import Record
from stores.management.commands.seed_demo import (
    DEMO_STORE_SLUG,
    RECORD_SEEDS,
)
from stores.models import Store, StoreAnchor


# 매장 콘텐츠: 마커 위쪽에 띠처럼
BOOTH_ANCHORS = {
    StoreAnchor.AnchorType.NOTICE: (0.00, 0.30, 0.05),
    StoreAnchor.AnchorType.MENU: (-0.26, 0.20, 0.05),
    StoreAnchor.AnchorType.COUPON: (0.26, 0.20, 0.05),
    StoreAnchor.AnchorType.NPC: (0.30, -0.08, 0.08),
}

# 방명록: 마커 양옆·아래에 흩어지게 (seed_demo RECORD_SEEDS 순서와 같음)
BOOTH_RECORDS = [
    (-0.30, 0.02, 0.10),   # 지민
    (-0.22, 0.38, 0.10),   # 현우
    (0.24, 0.40, 0.10),    # 서연
    (-0.28, -0.16, 0.10),  # 민준
    (0.05, -0.20, 0.10),   # 수아
]


class Command(BaseCommand):
    help = '경진대회 부스 시연용으로 데모 매장 콘텐츠를 마커 주변에 모으고 즉시 공개로 바꾼다.'

    def add_arguments(self, parser):
        parser.add_argument('--marker-width', dest='marker_width', type=float, default=None,
                            help='마커 실제 가로(m). 예: A4 출력본 0.2')
        parser.add_argument('--clear-posts', action='store_true',
                            help='시드가 아닌(관람객이 쓴) 글을 소프트 삭제한다.')
        parser.add_argument('--restore', action='store_true',
                            help='seed_demo 원래 배치와 승인 필요 설정으로 되돌린다.')

    @transaction.atomic
    def handle(self, *args, **options):
        store = Store.objects.filter(slug=DEMO_STORE_SLUG).first()
        if store is None:
            self.stdout.write('[booth] 데모 매장이 없어 seed_demo 를 먼저 실행합니다.')
            call_command('seed_demo')
            store = Store.objects.get(slug=DEMO_STORE_SLUG)

        if options['restore']:
            call_command('seed_demo')  # 앵커·방명록 좌표를 원래 값으로 되돌린다
            store.refresh_from_db()
            store.require_approval = True
            store.save(update_fields=['require_approval'])
            self.stdout.write(self.style.SUCCESS('[booth] 원래 카페 배치 + 승인 필요로 되돌림'))
            return

        if options['clear_posts']:
            seed_pairs = {(s['nickname'], s['content']) for s in RECORD_SEEDS}
            cleared = 0
            for record in Record.objects.filter(store=store, is_deleted=False):
                if (record.author_nickname, record.content) not in seed_pairs:
                    Record.objects.filter(pk=record.pk).update(
                        is_deleted=True, deleted_at=timezone.now(),
                    )
                    cleared += 1
            self.stdout.write(f'[booth] 관람객 글 {cleared}개 정리')

        if len(BOOTH_RECORDS) != len(RECORD_SEEDS):
            raise CommandError('BOOTH_RECORDS 개수가 seed_demo RECORD_SEEDS 와 다릅니다.')

        call_command('seed_demo')  # 시드 콘텐츠가 빠져 있으면 채운다
        store.refresh_from_db()

        for anchor_type, (x, y, z) in BOOTH_ANCHORS.items():
            StoreAnchor.objects.filter(store=store, anchor_type=anchor_type).update(
                anchor_x=x, anchor_y=y, anchor_z=z, is_active=True,
            )
        for seed, (x, y, z) in zip(RECORD_SEEDS, BOOTH_RECORDS):
            Record.objects.filter(
                store=store, author_nickname=seed['nickname'], content=seed['content'],
            ).update(anchor_x=x, anchor_y=y, anchor_z=z)

        store.require_approval = False
        fields = ['require_approval']
        if options['marker_width'] is not None:
            if options['marker_width'] <= 0:
                raise CommandError('--marker-width 는 0보다 커야 합니다.')
            store.marker_real_size_m = options['marker_width']
            fields.append('marker_real_size_m')
        store.save(update_fields=fields)

        self.stdout.write(self.style.SUCCESS('[booth] 부스 모드 켜짐'))
        self.stdout.write(f'  매장 코드     : {store.slug}')
        self.stdout.write(f'  마커 가로     : {store.marker_real_size_m} m')
        self.stdout.write('  새 글         : 승인 없이 바로 AR에 표시')
        self.stdout.write('  콘텐츠 배치   : 마커 중심에서 약 40cm 이내')
