"""
records.ai
??????????
諛⑸챸濡?Record)??Gemini 濡?遺꾩꽍??ai_keywords / ai_sentiment / ai_summary 瑜?梨꾩슦???좏떥.

- ?몃? ?쇱씠釉뚮윭由??놁씠 urllib 留??ъ슜?쒕떎 (requirements.txt 蹂寃?湲덉?).
- GEMINI_API_KEY 媛 ?놁쑝硫?議곗슜???ㅽ궢?쒕떎 (濡쒖뺄 媛쒕컻?먮? 留됱? ?딄린 ?꾪븿).
- ?대뼡 ?덉쇅??諛⑸챸濡?????먮쫫??諛⑺빐?섎㈃ ???쒕떎 ???쇳궎怨?濡쒓퉭留??쒕떎.
- ?꾨＼?꾪듃/?꾨낫 ?쒓렇??seed/analyze_memories_reference.py ??寃껋쓣 洹몃?濡???꼈??
  ?쒓렇 ?댄쐶瑜??꾨낫 紐⑸줉?쇰줈 ?섎졃?쒗궎??寃??듭떖?대씪 ?꾩쓽濡?諛붽씀吏 ?딅뒗??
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


# ?쒓렇 ?댄쐶瑜??섎졃?쒗궎湲??꾪븳 ?꾨낫 紐⑸줉.
# ?닿쾶 ?놁쑝硫?"議곗슜?쒕???/ 議곗슜??/ 李⑤텇?쒕텇?꾧린"濡??⑹뼱??吏묎퀎媛 臾댁쓽誘명빐吏꾨떎.
CANDIDATE_TAGS = [
    "議곗슜?쒕???, "?묒뾽?섍린醫뗭?", "而ㅽ뵾留쏆쭛", "?붿??몃쭧吏?, "?ъ쭊紐낆냼",
    "?꾨뒔??, "梨꾧킅醫뗭?", "移쒖젅?쒖쓳?", "媛?깅퉬", "?쇱옄?ㅺ린醫뗭?",
    "??뷀븯湲곗쥕?", "?명뀒由ъ뼱?덉겏", "?뚯븙醫뗭?", "?볦?醫뚯꽍", "肄섏꽱?몃쭖??,
]

PROMPT = """?덈뒗 移댄럹 諛⑸Ц ?꾧린瑜?遺꾩꽍?섎뒗 ?꾧뎄??

?꾨옒 ?꾧린瑜??쎄퀬 JSON?쇰줈留??듯븯?? ?ㅻ챸?대굹 肄붾뱶釉붾줉 ?놁씠 JSON 媛앹껜留?異쒕젰?쒕떎.

{{
  "ai_keywords": ["...", "..."],
  "ai_sentiment": "positive" | "neutral" | "negative",
  "ai_summary": "??臾몄옣 ?붿빟"
}}

洹쒖튃:
- ai_keywords ??2~4媛?
- ?꾨옒 ?꾨낫 紐⑸줉?먯꽌 怨좊Ⅴ??寃껋쓣 理쒖슦?좎쑝濡??쒕떎.
  ?꾨낫: {tags}
- ?꾨낫???꾩???留욌뒗 寃껋씠 ?놁쓣 ?뚮쭔 ???쒓렇瑜?留뚮뱺??
  ?덈줈 留뚮뱾 ?뚮룄 怨듬갚쨌?댁떆?쒓렇 ?놁씠 遺숈뿬??紐낆궗援щ줈 ?쒕떎. (?? 諛섎젮?숇Ъ?숇컲)
- ?꾧린??吏곸젒 ?곗씠吏 ?딆? ?쒗쁽?대씪???섎?媛 媛숈쑝硫??꾨낫 ?쒓렇濡???릿??
  ?? "?щ엺???곸뼱?????쒓컙 ?됱븘?덉뿀?? -> 議곗슜?쒕???- ai_summary ??40???대궡 ?쒓뎅????臾몄옣.

?꾧린:
{content}
"""


def _call_gemini(content: str, api_key: str, timeout: float = 30.0) -> dict | None:
    """Gemini ?몄텧 ???뚯떛??dict 諛섑솚. ?ㅽ뙣 ??None."""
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
        logger.warning("Gemini ?묐떟 ?뺥깭媛 ?덉긽怨??ㅻ쫫: %s", raw[:400])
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
    Record ?섎굹瑜?Gemini 濡?遺꾩꽍?섍퀬 ??ν븳??

    - ?ㅺ? ?놁쑝硫?議곗슜??False.
    - content 媛 鍮꾩뼱 ?덉쑝硫?False.
    - ?깃났 ??True, ?ㅽ뙣?대룄 ?덉쇅瑜??섏?吏 ?딅뒗??(?몄텧遺??fire-and-forget).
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
        logger.exception("Gemini ?몄텧 ?ㅽ뙣 (record=%s)", record.pk)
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
        logger.exception("AI 遺꾩꽍 寃곌낵 ????ㅽ뙣 (record=%s)", record.pk)
        return False

    return True


def analyze_record_async(record_id: int) -> None:
    """
    諛깃렇?쇱슫???ㅻ젅?쒖뿉??遺꾩꽍???ㅽ뻾?쒕떎.
    ?묐떟 ??fire-and-forget ?섍린 ?꾪븳 ?ы띁.
    """
    from records.models import Record

    def _run():
        try:
            record = Record.all_objects.get(pk=record_id)
        except Record.DoesNotExist:
            return
        analyze_record(record)

    threading.Thread(target=_run, name=f"analyze-record-{record_id}", daemon=True).start()
