"""
MiddleSpace — 방명록 AI 분석 스크립트

방명록 글을 LLM에 넣어 키워드·감성·요약을 뽑고 서버에 저장한다.

실행:
    set GEMINI_API_KEY=발급받은키          (Windows PowerShell: $env:GEMINI_API_KEY="...")
    python analyze_memories.py             실제 저장
    python analyze_memories.py --dry-run   저장 없이 결과만 출력

의존성 없음 (표준 라이브러리만 사용).
API 키는 https://aistudio.google.com 에서 무료 발급.
"""

import json
import os
import sys
import time
import urllib.request
import urllib.error

# ─────────────────────────────────────────────────────────────
# 설정
# ─────────────────────────────────────────────────────────────
BASE = "https://middlespace-api-bokbuk1030.azurewebsites.net/api/v1"
EMAIL = "test3@naver.com"
PASSWORD = "test1234"

GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
GEMINI_MODEL = "gemini-2.5-flash"   # aistudio에서 사용 가능한 모델명으로 맞출 것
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


# ─────────────────────────────────────────────────────────────
# HTTP 유틸
# ─────────────────────────────────────────────────────────────
def request(url, method="GET", body=None, headers=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    h = {"Content-Type": "application/json; charset=utf-8"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as res:
            raw = res.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:400]
        raise SystemExit(f"[HTTP {e.code}] {method} {url}\n{detail}")


# ─────────────────────────────────────────────────────────────
# 1. 로그인
# ─────────────────────────────────────────────────────────────
def login():
    res = request(f"{BASE}/owner/auth/login/", "POST",
                  {"email": EMAIL, "password": PASSWORD})
    token = res.get("access")
    if not token:
        raise SystemExit(f"로그인 응답에 access 없음: {res}")
    return {"Authorization": f"Bearer {token}"}


# ─────────────────────────────────────────────────────────────
# 2. 방명록 목록
# ─────────────────────────────────────────────────────────────
def fetch_memories(auth):
    res = request(f"{BASE}/owner/memories/", headers=auth)
    return res.get("items", [])


# ─────────────────────────────────────────────────────────────
# 3. LLM 호출
# ─────────────────────────────────────────────────────────────
def analyze(content):
    prompt = PROMPT.format(tags=", ".join(CANDIDATE_TAGS), content=content)
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.2,
        },
    }
    res = request(f"{GEMINI_URL}?key={GEMINI_KEY}", "POST", body)
    try:
        text = res["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError):
        raise SystemExit(f"Gemini 응답 형태가 예상과 다름:\n{json.dumps(res, ensure_ascii=False)[:600]}")

    parsed = json.loads(text)

    # 최소 검증 — 형식이 어긋난 응답이 서버로 들어가지 않게
    kws = [str(k).strip().lstrip("#") for k in parsed.get("ai_keywords", [])][:4]
    sent = parsed.get("ai_sentiment", "neutral")
    if sent not in ("positive", "neutral", "negative"):
        sent = "neutral"
    return {
        "ai_keywords": kws,
        "ai_sentiment": sent,
        "ai_summary": str(parsed.get("ai_summary", ""))[:200],
    }


# ─────────────────────────────────────────────────────────────
# 4. 저장
# ─────────────────────────────────────────────────────────────
def save(auth, memory_id, result):
    return request(f"{BASE}/owner/memories/{memory_id}/analysis/",
                   "PATCH", result, auth)


# ─────────────────────────────────────────────────────────────
def main():
    dry = "--dry-run" in sys.argv
    if not GEMINI_KEY:
        raise SystemExit("환경변수 GEMINI_API_KEY 가 없습니다.\n"
                         '  PowerShell:  $env:GEMINI_API_KEY="발급받은키"')

    auth = login()
    memories = fetch_memories(auth)
    print(f"방명록 {len(memories)}건\n")

    tally = {}
    for i, m in enumerate(memories, 1):
        content = (m.get("content") or "").strip()
        if not content:
            continue

        result = analyze(content)
        for k in result["ai_keywords"]:
            tally[k] = tally.get(k, 0) + 1

        print(f"[{i}/{len(memories)}] {content[:40]}")
        print(f"    키워드 {result['ai_keywords']}")
        print(f"    감성   {result['ai_sentiment']}")
        print(f"    요약   {result['ai_summary']}")

        if not dry:
            save(auth, m["id"], result)
            print("    → 저장 완료")
        print()
        time.sleep(1)          # 무료 티어 rate limit 여유

    print("─" * 46)
    print("태그 집계 (1이 많으면 어휘가 흩어진 것 — 프롬프트를 조이자)")
    for tag, n in sorted(tally.items(), key=lambda x: -x[1]):
        print(f"  {tag:<16} {n}")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    main()
