"""
방명록 일괄 재분석 관리 명령.

기본:
    python manage.py analyze_memories        # ai_analyzed_at 이 비어 있는 것만 분석

옵션:
    --all             전체 재분석
    --store <slug>    특정 매장만
"""

from __future__ import annotations

import os
import time
from collections import Counter

from django.core.management.base import BaseCommand, CommandError

from records.ai import analyze_record
from records.models import Record


class Command(BaseCommand):
    help = "방명록(Record)을 Gemini 로 재분석해 ai_* 필드를 채운다."

    def add_arguments(self, parser):
        parser.add_argument("--all", action="store_true",
                            help="ai_analyzed_at 유무와 무관하게 전체 재분석")
        parser.add_argument("--store", type=str, default=None,
                            help="특정 매장 slug 로 한정")
        parser.add_argument("--sleep", type=float, default=1.0,
                            help="호출 간 대기 (초). 무료 티어 rate limit 여유용")

    def handle(self, *args, **opts):
        if not os.environ.get("GEMINI_API_KEY"):
            raise CommandError("환경변수 GEMINI_API_KEY 가 설정되지 않았습니다.")

        qs = Record.objects.all()
        if opts["store"]:
            qs = qs.filter(store__slug=opts["store"])
            if not qs.exists():
                raise CommandError(f"매장 slug '{opts['store']}' 에 해당하는 방명록이 없습니다.")

        if not opts["all"]:
            qs = qs.filter(ai_analyzed_at__isnull=True)

        qs = qs.order_by("id")
        total = qs.count()
        self.stdout.write(f"대상 방명록: {total}건")
        if total == 0:
            return

        tally: Counter[str] = Counter()
        ok = 0
        skipped = 0
        failed = 0
        sleep_s = float(opts["sleep"])

        for i, record in enumerate(qs.iterator(), 1):
            content = (record.content or "").strip()
            preview = content[:40].replace("\n", " ")
            if not content:
                skipped += 1
                self.stdout.write(f"[{i}/{total}] (빈 내용) skip")
                continue

            success = analyze_record(record)
            if success:
                ok += 1
                # 저장된 값을 즉시 읽어 집계.
                for kw in (record.ai_keywords or []):
                    tally[kw] += 1
                self.stdout.write(
                    f"[{i}/{total}] {preview} → "
                    f"{record.ai_sentiment} / {record.ai_keywords}"
                )
            else:
                failed += 1
                self.stdout.write(f"[{i}/{total}] {preview} → 실패")

            if sleep_s > 0 and i < total:
                time.sleep(sleep_s)

        self.stdout.write("─" * 46)
        self.stdout.write(f"완료: 성공 {ok}, 실패 {failed}, 스킵 {skipped}")

        if tally:
            self.stdout.write("")
            self.stdout.write("태그 집계 (1이 많으면 어휘가 흩어진 것 — 프롬프트를 조이자)")
            for tag, n in sorted(tally.items(), key=lambda x: -x[1]):
                self.stdout.write(f"  {tag:<16} {n}")
