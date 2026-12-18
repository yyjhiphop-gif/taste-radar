#!/usr/bin/env python3
"""
커피·위스키·향수 레이더 자동 수집 스크립트
- 디시인사이드(커피·위스키·향수 마이너 갤러리), 어미새, 뽐뿌 목록을 읽어
  취향레이더_아카이브.html 에서 바로 불러올 수 있는 radar.json 을 생성합니다.
- 기존 radar_base.json 의 케울 분쇄 표(roasterGrind / methodGrind)는 그대로 유지합니다.
"""
import json
import os
import re
from datetime import datetime, timezone, timedelta
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

KST = timezone(timedelta(hours=9))
TODAY = datetime.now(KST).strftime("%Y-%m-%d")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8",
}

BASE_PATH = "radar_base.json"
OUT_PATH = "radar.json"

# 추적할 핵심 키워드 목록 (원하는 로스터리/증류소/향수 브랜드를 자유롭게 추가하세요)
TRACK_KEYWORDS = {
    "coffee": [
        ("SEY(세이)", ["sey", "세이"], "로스터리(해외)"),
        ("포니익스프레스", ["포니익스프레스", "포니댁"], "로스터리"),
        ("언페이지", ["언페이지"], "로스터리"),
        ("커마고", ["커마고"], "로스터리"),
        ("로프트샵", ["로프트샵"], "로스터리"),
        ("아처스", ["아처스"], "로스터리"),
        ("클라리", ["클라리"], "로스터리(구독)"),
        ("타셋", ["타셋"], "로스터리"),
        ("리얼빈", ["리얼빈"], "로스터리"),
        ("아이덴티티커피랩", ["아이덴티티", "티티랩"], "로스터리"),
        ("향초", ["향초"], "로스터리"),
        ("로스톨로지", ["로스톨로지"], "로스터리"),
    ],
    "whiskey": [
        ("쿨일라", ["쿨일라", "쿨리", "caol ila"], "증류소 · 아일라"),
        ("사쿠라오", ["사쿠라오"], "증류소 · 일본"),
        ("라프로익", ["라프로익", "laphroaig"], "증류소 · 아일라"),
        ("카발란", ["카발란", "kavalan"], "증류소 · 대만"),
        ("클라이넬리시", ["클라이넬리시", "크라이넬리쉬", "clynelish"], "증류소 · 하이랜드"),
        ("부나하벤", ["부나하벤", "bunnahabhain"], "증류소 · 아일라"),
        ("글렌카담", ["글렌카담"], "증류소 · 하이랜드"),
        ("글렌키스", ["글렌키스"], "증류소 · 스페이사이드"),
        ("보모어", ["보모어", "bowmore"], "증류소 · 아일라"),
        ("글렌피딕", ["글렌피딕", "글렌피디크"], "증류소 · 스페이사이드"),
        ("아드벡", ["아드벡", "ardbeg"], "증류소 · 아일라"),
        ("글렌드로낙", ["글렌드로낙", "glendronach"], "증류소 · 하이랜드"),
    ],
    "hyang": [
        ("디올", ["디올", "dior", "디옴인"], "디자이너"),
        ("르 라보", ["르라보", "르 라보", "le labo"], "니치"),
        ("겔랑", ["겔랑", "guerlain"], "디자이너"),
        ("메종 프란시스 커정", ["mfk", "커정"], "니치"),
        ("샤넬", ["샤넬", "chanel"], "디자이너"),
        ("입생로랑", ["입생로랑", "ysl"], "디자이너"),
        ("킬리안", ["킬리안", "kilian"], "니치"),
        ("메종 마르지엘라", ["마르지엘라", "레플리카"], "니치"),
        ("아무아쥬", ["아무아쥬", "amouage"], "니치"),
        ("톰 포드", ["톰포드", "톰 포드", "tom ford"], "디자이너"),
        ("바이레도", ["바이레도", "byredo"], "니치"),
        ("루이비통", ["루이비통"], "디자이너"),
    ],
}

BUY_RULES = {
    "가격·할인": ["할인", "세일", "가격", "특가", "저렴", "버그", "나눔", "무료"],
    "입고·신상": ["입고", "신상", "출시", "발매", "재입고", "리스탁", "떴음"],
    "행사·예약": ["행사", "팝업", "시음", "이벤트", "예약", "커핑", "페스타", "와인그랩"],
    "조심": ["논란", "사태", "조심", "용량", "사기", "주의", "환불"],
}

KLA_BOARDS = [
    ("최신 도서관 뉴스", 2, "1,9", 12),
    ("협회소식", 6, "1,7", 10),
    ("도서관계 소식", 1, "1,8", 8),
    ("성명서·입장문", 3, "1,10", 5),
]


def fetch_html(url: str) -> str | None:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"
        return resp.text
    except Exception as e:
        print(f"[WARN] fetch failed {url}: {e}")
        return None


def scrape_dcinside(gall_id: str, pages: int = 3) -> list[dict]:
    posts = []
    seen = set()
    for page in range(1, pages + 1):
        url = f"https://gall.dcinside.com/mgallery/board/lists/?id={gall_id}&page={page}"
        html = fetch_html(url)
        if not html:
            continue
        soup = BeautifulSoup(html, "html.parser")
        for tr in soup.select("tr.ub-content.us-post"):
            a = tr.select_one("td.gall_tit a")
            if not a:
                continue
            href = a.get("href", "")
            if not href or "javascript" in href:
                continue
            full_url = urljoin("https://gall.dcinside.com", href)
            if full_url in seen:
                continue
            seen.add(full_url)
            title = a.get_text(" ", strip=True)
            is_concept = bool(tr.select_one(".icon_recomimg, .icon_pic_b"))
            date_txt = (tr.select_one("td.gall_date") or {}).get_text(strip=True) if tr.select_one("td.gall_date") else ""
            rec_txt = (tr.select_one("td.gall_recommend") or {}).get_text(strip=True) if tr.select_one("td.gall_recommend") else "0"
            view_txt = (tr.select_one("td.gall_count") or {}).get_text(strip=True) if tr.select_one("td.gall_count") else "0"
            rec = int(re.sub(r"[^\d]", "", rec_txt) or "0")
            views = int(re.sub(r"[^\d]", "", view_txt) or "0")
            posts.append({
                "title": title,
                "url": full_url,
                "date": date_txt,
                "rec": rec,
                "views": views,
                "concept": is_concept or rec >= 10,
            })
    return posts


def scrape_eomisae() -> list[dict]:
    html = fetch_html("https://eomisae.co.kr/fs")
    if not html:
        return []
    soup = BeautifulSoup(html, "html.parser")
    items = []
    for card in soup.select("div.card_el")[:18]:
        a = card.select_one("h3 a.pjax, .card_content a")
        if not a:
            continue
        title = a.get_text(" ", strip=True)
        url = urljoin("https://eomisae.co.kr", a.get("href", ""))
        tag_el = card.select_one(".cate, .c_cate")
        tag = tag_el.get_text(strip=True) if tag_el else "핫딜"
        if any(k in title for k in ["종료", "품절", "끝"]):
            continue
        items.append({"tag": tag, "title": title, "url": url, "meta": f"{TODAY} 수집"})
        if len(items) >= 12:
            break
    return items


def scrape_ppomppu() -> list[dict]:
    html = fetch_html("https://www.ppomppu.co.kr/zboard/zboard.php?id=ppomppu")
    if not html:
        return []
    soup = BeautifulSoup(html, "html.parser")
    items = []
    for tr in soup.select("tr.baseList, tr.list0, tr.list1"):
        a = tr.select_one("a.baseList-title, font.list_title")
        if not a:
            continue
        parent_a = a if a.name == "a" else a.find_parent("a")
        if not parent_a:
            continue
        title = a.get_text(" ", strip=True)
        if not title or "공지" in title or any(k in title for k in ["종료", "품절"]):
            continue
        url = urljoin("https://www.ppomppu.co.kr/zboard/", parent_a.get("href", ""))
        cat_el = tr.select_one("small.list_vspace, span.baseList-c")
        tag = cat_el.get_text(strip=True) if cat_el else "뽐뿌"
        items.append({"tag": tag, "title": title, "url": url, "meta": f"{TODAY} 수집"})
        if len(items) >= 12:
            break
    return items


def scrape_kla_news() -> list[dict]:
    groups = []
    for label, board_id, menu_ids, limit in KLA_BOARDS:
        api_url = (
            f"https://www.kla.kr/api/boards/{board_id}/posts"
            f"?currentPageNo=1&pageSize=10&recordCountPerPage={limit}"
        )
        menu_id = menu_ids.split(",")[1]
        board_url = f"https://www.kla.kr/menus/{menu_id}/boards/{board_id}/list?menuIds={menu_ids}"
        try:
            resp = requests.get(api_url, headers={**HEADERS, "Accept": "application/json"}, timeout=15)
            resp.raise_for_status()
            data = resp.json()
        except Exception as e:
            print(f"[WARN] kla fetch failed ({label}): {e}")
            continue

        items = []
        seen = set()
        for raw in (data.get("items") or [])[:limit]:
            post_id = raw.get("id")
            title = re.sub(r"\s+", " ", str(raw.get("title") or "")).strip()
            if not post_id or not title or post_id in seen:
                continue
            seen.add(post_id)

            media = ""
            report_day = ""
            for col in raw.get("postColumnValues") or []:
                cname = col.get("columnName")
                cval = str(col.get("columnValue") or "").strip()
                if cname == "report_media" and cval:
                    media = cval
                elif cname == "report_day" and cval:
                    report_day = cval[:10]

            add_dt = str(raw.get("addDateTime") or "").strip().replace(".", "-")
            date_str = report_day or add_dt
            link_url = str(raw.get("linkUrl") or "").strip()
            url = (
                link_url
                if link_url.startswith(("http://", "https://"))
                else f"https://www.kla.kr/boards/{board_id}/posts/{post_id}?menuIds={menu_ids}"
            )
            views = int(raw.get("viewCount") or 0)
            meta_parts = [p for p in [media, date_str] if p]
            if not media and views:
                meta_parts.append(f"조회 {views:,}")

            items.append({
                "tag": label,
                "media": media,
                "title": title,
                "url": url,
                "date": date_str,
                "meta": " · ".join(meta_parts),
            })

        if items:
            groups.append({"board": label, "boardUrl": board_url, "items": items})
    return groups


def rank_keywords(posts: list[dict], keywords: list[tuple[str, list[str], str]]) -> list[dict]:
    stats = []
    for display, aliases, sub in keywords:
        matched = []
        for p in posts:
            low = p["title"].lower()
            if any(alias.lower() in low for alias in aliases):
                matched.append(p)
        if not matched:
            continue
        con = sum(1 for p in matched if p["concept"])
        score = len(matched) + con
        best = sorted(matched, key=lambda x: (x["rec"], x["views"]), reverse=True)[0]
        stats.append({
            "name": display,
            "sub": sub,
            "count": len(matched),
            "concept": con,
            "score": score,
            "delta": "–",
            "deltaDir": "",
            "exTitle": best["title"],
            "exUrl": best["url"],
        })
    stats.sort(key=lambda x: (x["score"], x["count"]), reverse=True)
    top = stats[:12]
    max_cnt = max([x["count"] for x in top], default=1)
    for idx, it in enumerate(top, 1):
        it["rank"] = idx
        it["barAll"] = round(it["count"] / max_cnt * 100, 2)
        it["barCon"] = round(it["concept"] / max_cnt * 100, 2)
    return top


def build_signals(posts_by_g: dict[str, list[dict]]) -> list[dict]:
    out = []
    for sig_name, kws in BUY_RULES.items():
        collected = []
        for g_label, posts in posts_by_g.items():
            for p in posts:
                if any(k in p["title"] for k in kws):
                    collected.append({
                        "gallery": g_label,
                        "title": p["title"],
                        "url": p["url"],
                        "meta": f"{p['date']} · 추천 {p['rec']} · 조회 {p['views']:,}",
                        "score": p["rec"] * 20 + p["views"],
                    })
        collected.sort(key=lambda x: x["score"], reverse=True)
        out.append({
            "title": sig_name,
            "warn": sig_name == "조심",
            "items": [{k: v for k, v in it.items() if k != "score"} for it in collected[:14]],
        })
    return out


def build_reviews(posts_by_g: dict[str, list[dict]]) -> list[dict]:
    out = []
    for g_label, posts in posts_by_g.items():
        revs = [p for p in posts if any(k in p["title"] for k in ["리뷰", "후기", "시향기", "위위리", "위나리"])]
        revs.sort(key=lambda x: (x["rec"], x["views"]), reverse=True)
        for p in revs[:15]:
            out.append({
                "gallery": g_label,
                "title": p["title"],
                "url": p["url"],
                "brand": "",
                "date": p["date"],
                "rec": str(p["rec"]),
                "views": f"{p['views']:,}",
            })
    return out


def main():
    base = json.load(open(BASE_PATH, encoding="utf-8")) if os.path.exists(BASE_PATH) else {}
    prev = json.load(open(OUT_PATH, encoding="utf-8")) if os.path.exists(OUT_PATH) else {}

    coffee_posts = scrape_dcinside("coffee", pages=3)
    whisky_posts = scrape_dcinside("whiskey", pages=3)
    hyang_posts = scrape_dcinside("hyang", pages=3)
    eomisae = scrape_eomisae()
    ppomppu = scrape_ppomppu()
    kla_news = scrape_kla_news()
    prev_kla = prev.get("klaNews") or base.get("klaNews", [])

    # 수집이 하나도 안 된 경우 기존 데이터 유지 (실패 시 덮어쓰기 방지)
    if not (coffee_posts or whisky_posts or hyang_posts or eomisae or ppomppu or kla_news):
        print("[WARN] No live posts fetched; keeping base snapshot.")
        fallback = prev if (prev.get("rankings") or prev.get("deals") or prev.get("reviews")) else base
        fallback["snapshotDate"] = TODAY
        json.dump(fallback, open(OUT_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        return

    rankings = []
    if coffee_posts:
        rankings.append({"title": "☕ 로스터리", "meta": "커피 갤러리 · 상위 12", "items": rank_keywords(coffee_posts, TRACK_KEYWORDS["coffee"])})
    if whisky_posts:
        rankings.append({"title": "🥃 증류소", "meta": "위스키 갤러리 · 상위 12", "items": rank_keywords(whisky_posts, TRACK_KEYWORDS["whiskey"])})
    if hyang_posts:
        rankings.append({"title": "🌸 향수 브랜드", "meta": "향수 갤러리 · 상위 12", "items": rank_keywords(hyang_posts, TRACK_KEYWORDS["hyang"])})

    posts_by_g = {"커피": coffee_posts, "위스키": whisky_posts, "향수": hyang_posts}
    signals = build_signals(posts_by_g)
    reviews = build_reviews(posts_by_g)

    top_c = rankings[0]["items"][0]["name"] if len(rankings) > 0 and rankings[0]["items"] else "—"
    top_w = rankings[1]["items"][0]["name"] if len(rankings) > 1 and rankings[1]["items"] else "—"
    top_h = rankings[2]["items"][0]["name"] if len(rankings) > 2 and rankings[2]["items"] else "—"

    final_kla = kla_news if kla_news else prev_kla
    kla_cnt = sum(len(g.get("items", [])) for g in final_kla)
    result = {
        "snapshotDate": TODAY,
        "title": "커피·위스키 레이더",
        "lede": f"최근 커피 갤러리에서는 {top_c}, 위스키 갤러리에서는 {top_w}, 향수 갤러리에서는 {top_h}이(가) 많이 언급됐어요.",
        "meta": f"{TODAY} 자동 수집 스냅샷이에요. 커피 {len(coffee_posts)}개, 위스키 {len(whisky_posts)}개, 향수 {len(hyang_posts)}개 글 기준" + (f" · 한국도서관협회 {kla_cnt}건." if kla_cnt else "."),
        "rankings": rankings if rankings else base.get("rankings", []),
        "signals": signals if any(s["items"] for s in signals) else base.get("signals", []),
        "deals": [
            {"title": "어미새", "meta": "최신 인기", "items": eomisae or base.get("deals", [{}])[0].get("items", [])},
            {"title": "뽐뿌", "meta": "최신 인기", "items": ppomppu or (base.get("deals", [{}, {}])[1].get("items", []) if len(base.get("deals", [])) > 1 else [])},
        ],
        "roasterGrind": base.get("roasterGrind", []),
        "methodGrind": base.get("methodGrind", []),
        "reviews": reviews if reviews else base.get("reviews", []),
        "klaNews": final_kla,
    }

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"[OK] Wrote {OUT_PATH} for {TODAY}")


if __name__ == "__main__":
    main()
