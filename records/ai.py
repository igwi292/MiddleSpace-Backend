"""
records.ai
──────────
방명록(Record)을 Gemini 로 분석해 ai_keywords / ai_sentiment / ai_summary 를 채우는 유틸.

- 외부 라이브러리 없이 urllib 만 사용한다 (requirements.txt 변경 금지).
- GEMINI_API_KEY 가 없으면 조용히 스킵한다 (로컬 개발자를 막지 않기 위함).
- 어떤 예외도 방명록 저장 흐름을 방해하면 안 된다 — 삼키고 로깅만 한다.
- 프롬프트/후보 태그는 seed/analyze_memories_reference.py 의 것을 그대로 옮겼다.
  태그 어휘를 후보 목록으로 수렴시키는 게 핵심이라 임의로 바꾸지 않는다.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import urllib.error
import urllib.request

from django.utils import timezone


logger = logging.getLogger(__name__)


GEMINI_MODEL = "gemini-3.6-flash"
GEMINI_URL = (
    f"https://generativelanguage.googleapis.com/v1beta/models/"
    f"{GEMINI_MODEL}:generateContent"
)


# 태그 어휘를 수렴시키기 위한 후보 목록.
# 이게 없으면 "조용한대화 / 조용함 / 차분한분위기"로 흩어져 집계가 무의미해진다.
CANDIDATE_TAGS = [
    "조용한대화", "작업하기좋은", "커피맛집", "디저트맛집", "사진명소",
    "아늑한", "채광좋은", "친절한응대", "가성비", "혼자오기좋은",
    "대화하기좋은", "인테리어예쁨", "음악좋은", "넓은좌석", "콘센트많음",
]

PROMPT = """너는 카페 방문 후기를 분석하는 도구다.

아래 후기를 읽고 JSON으로만 답하라. 설명이나 코드블록 없이 JSON 객체만 출력한다.

{{
  "ai_keywords": ["...", "..."],
  "ai_sentiment": "positive" | "neutral" | "negative",
  "ai_summary": "한 문장 요약"
}}

규칙:
- ai_keywords 는 2~4개.
- 아래 후보 목록에서 고르는 것을 최우선으로 한다.
  후보: {tags}
- 후보에 도저히 맞는 것이 없을 때만 새 태그를 만든다.
  새로 만들 때도 공백·해시태그 없이 붙여쓴 명사구로 한다. (예: 반려동물동반)
- 후기에 직접 쓰이지 않은 표현이라도 의미가 같으면 후보 태그로 옮긴다.
  예) "사람이 적어서 두 시간 앉아있었다" -> 조용한대화
- ai_summary 는 40자 이내 한국어 한 문장.

후기:
{content}
"""


def _call_gemini(content: str, api_key: str, timeout: float = 30.0) -> dict | None:
    """Gemini 호출 → 파싱된 dict 반환. 실패 시 None."""
    prompt = PROMPT.format(tags=", ".join(CANDIDATE_TAGS), content=content)
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.2,
        },
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{GEMINI_URL}?key={api_key}",
        data=body,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as res:
        raw = res.read().decode("utf-8")
    payload = json.loads(raw)

    try:
        text = payload["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError):
        logger.warning("Gemini 응답 형태가 예상과 다름: %s", raw[:400])
        return None

    parsed = json.loads(text)

    kws = [str(k).strip().lstrip("#") for k in parsed.get("ai_keywords", []) if str(k).strip()][:4]
    sent = parsed.get("ai_sentiment", "neutral")
    if sent not in ("positive", "neutral", "negative"):
        sent = "neutral"
    summary = str(parsed.get("ai_summary", ""))[:200]

    return {
        "ai_keywords": kws,
        "ai_sentiment": sent,
        "ai_summary": summary,
    }


def analyze_record(record) -> bool:
    """
    Record 하나를 Gemini 로 분석하고 저장한다.

    - 키가 없으면 조용히 False.
    - content 가 비어 있으면 False.
    - 성공 시 True, 실패해도 예외를 던지지 않는다 (호출부는 fire-and-forget).
    """
    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        return False

    content = (record.content or "").strip()
    if not content:
        return False

    try:
        result = _call_gemini(content, api_key)
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "replace")[:400]
        except Exception:
            pass
        logger.warning("Gemini HTTP %s for record %s: %s", e.code, record.pk, detail)
        return False
    except Exception:
        logger.exception("Gemini 호출 실패 (record=%s)", record.pk)
        return False

    if not result:
        return False

    try:
        record.ai_keywords = result["ai_keywords"]
        record.ai_sentiment = result["ai_sentiment"]
        record.ai_summary = result["ai_summary"]
        record.ai_analyzed_at = timezone.now()
        record.save(update_fields=[
            "ai_keywords",
            "ai_sentiment",
            "ai_summary",
            "ai_analyzed_at",
        ])
    except Exception:
        logger.exception("AI 분석 결과 저장 실패 (record=%s)", record.pk)
        return False

    return True


def analyze_record_async(record_id: int) -> None:
    """
    백그라운드 스레드에서 분석을 실행한다.
    응답 뒤 fire-and-forget 하기 위한 헬퍼.
    """
    from records.models import Record

    def _run():
        try:
            record = Record.all_objects.get(pk=record_id)
        except Record.DoesNotExist:
            return
        analyze_record(record)

    threading.Thread(target=_run, name=f"analyze-record-{record_id}", daemon=True).start()
