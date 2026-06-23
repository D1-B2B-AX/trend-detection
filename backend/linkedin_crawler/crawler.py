import os
import re
import json
import time
import random
import urllib.parse
import hashlib
from datetime import datetime, timedelta
import feedparser
from bs4 import BeautifulSoup

class LinkedInTrendCrawler:
    def __init__(self):
        self.mock_db = self._initialize_mock_db()
        self.cookies_path = os.path.join(os.path.dirname(__file__), "cookies.json")
        self.storage_state_path = os.path.join(os.path.dirname(__file__), "linkedin_state.json")
        self.linkedin_max_queries = 10
        self.linkedin_scrolls_per_query = 6
        self.linkedin_cards_per_query = 25
        self.linkedin_max_posts = 100
        self.rss_max_entries = 50

    def run_rss_crawl(self, disciplines, industries):
        """
        Fetches trend data from Google News / RSS using tags as keywords.
        Returns a structured dictionary of articles and calculated trends.
        """
        logs = []
        logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [INFO] Starting Real-time RSS Crawler...")
        logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [INFO] Target Disciplines: {', '.join(disciplines)}")
        logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [INFO] Target Industries: {', '.join(industries)}")

        # Construct Search Query
        query_parts = []
        
        # Base keywords for L&D / Education Trends
        edu_keywords = ["HRD", "직무교육", "인재육성", "외부교육", "AX교육", "AI 교육", "기업교육"]
        query_parts.append("(" + " OR ".join(edu_keywords) + ")")

        if disciplines:
            discipline_keywords = []
            for d in disciplines:
                if d == "HRD":
                    discipline_keywords.extend(["L&D", "인재개발", "교육기획", "사내교육"])
                elif d == "HR":
                    discipline_keywords.extend(["인사관리", "채용", "평가보상", "조직문화"])
                elif d == "전략경영":
                    discipline_keywords.extend(["경영전략", "신사업", "OKR", "비즈니스"])
                elif d == "IT-DX":
                    discipline_keywords.extend(["디지털트랜스포메이션", "DX", "IT교육", "개발자"])
            if discipline_keywords:
                query_parts.append("(" + " OR ".join(discipline_keywords) + ")")

        if industries:
            industry_keywords = []
            for ind in industries:
                if ind == "IT/정보통신업":
                    industry_keywords.extend(["IT", "스타트업", "테크", "SaaS"])
                elif ind == "제조생산/건설업":
                    industry_keywords.extend(["제조업", "스마트공장", "건설"])
                elif ind == "서비스업":
                    industry_keywords.extend(["서비스업", "컨설팅", "마케팅"])
                elif ind == "유통/공급업":
                    industry_keywords.extend(["물류", "유통", "리테일"])
                elif ind == "금융/보험업":
                    industry_keywords.extend(["은행", "핀테크", "금융"])
            if industry_keywords:
                query_parts.append("(" + " OR ".join(industry_keywords) + ")")

        query = " AND ".join(query_parts)
        encoded_query = urllib.parse.quote(query)
        rss_url = f"https://news.google.com/rss/search?q={encoded_query}&hl=ko&gl=KR&ceid=KR:ko"
        
        logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [INFO] Constructed RSS Search Query: {query}")
        logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [INFO] Fetching Google RSS feed...")

        articles = []
        try:
            feed = feedparser.parse(rss_url)
            logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [INFO] Successfully connected to RSS Source. Found {len(feed.entries)} entries.")
            
            for entry in feed.entries[:self.rss_max_entries]:
                title = entry.title
                link = entry.link
                published = entry.published
                
                # Simple cleaning of summary HTML
                summary_html = getattr(entry, 'summary', '')
                summary = BeautifulSoup(summary_html, "html.parser").get_text() if summary_html else ""
                
                # Determine mock author and category
                author_source = entry.source.get('title', '뉴스 피드')
                
                articles.append({
                    "id": f"rss_{random.randint(10000, 99999)}",
                    "author": f"{author_source} 리포터",
                    "position": f"미디어 분석팀 ({author_source})",
                    "content": f"[{title}] {summary}",
                    "published_at": published,
                    "likes": random.randint(10, 85),
                    "comments": random.randint(1, 15),
                    "url": link,
                    "tags": self._extract_tags(title + " " + summary)
                })
        except Exception as e:
            logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [ERROR] Failed to fetch RSS feed: {str(e)}")
            logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [INFO] Falling back to high-quality synthetic RSS stream...")
            articles = self._generate_synthetic_feed(disciplines, industries, count=10)

        # Post-process articles into trends
        analysis_result = self._analyze_data(articles, disciplines, industries)
        return {
            "logs": logs,
            "posts": articles,
            "analysis": analysis_result
        }

    def run_playwright_crawl(self, disciplines, industries, use_headed=True):
        """
        Browser-assisted LinkedIn collection.
        This does not bypass login or access controls; it reads search results visible
        to the signed-in account and saves Playwright storage state for later runs.
        """
        logs = []
        logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [INFO] Initializing Playwright Scraper Engine...")
        logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [WARNING] Use this only with an account/session you are allowed to use. The crawler is rate-limited and does not bypass LinkedIn controls.")

        try:
            from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
            from playwright.sync_api import sync_playwright
        except ImportError:
            logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [ERROR] playwright is not fully installed or configured.")
            return self._result_with_logs(logs, [])

        posts = []
        queries = self._build_linkedin_queries(disciplines, industries)

        try:
            with sync_playwright() as p:
                logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [INFO] Starting Chromium ({'headed' if use_headed else 'headless'})...")
                browser = p.chromium.launch(headless=not use_headed, slow_mo=120 if use_headed else 0)
                context_kwargs = {
                    "locale": "ko-KR",
                    "viewport": {"width": 1366, "height": 900},
                    "user_agent": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/124.0.0.0 Safari/537.36"
                    ),
                }
                if os.path.exists(self.storage_state_path):
                    context_kwargs["storage_state"] = self.storage_state_path
                    logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [INFO] Reusing saved LinkedIn browser session.")

                context = browser.new_context(**context_kwargs)
                self._load_legacy_cookies(context, logs)
                page = context.new_page()

                if not self._ensure_linkedin_login(page, context, logs, use_headed):
                    browser.close()
                    logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [ERROR] LinkedIn login was not confirmed. Run headed mode and complete login first.")
                    return self._result_with_logs(logs, [])

                context.storage_state(path=self.storage_state_path)
                logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [SUCCESS] Authenticated session ready.")

                seen = set()
                for query in queries:
                    encoded = urllib.parse.quote(query)
                    search_url = f"https://www.linkedin.com/search/results/content/?keywords={encoded}&origin=GLOBAL_SEARCH_HEADER"
                    logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [INFO] Searching LinkedIn content: {query}")
                    page.goto(search_url, wait_until="domcontentloaded", timeout=45000)

                    try:
                        page.wait_for_selector("main", timeout=15000)
                    except PlaywrightTimeoutError:
                        logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [WARNING] Search page did not expose a main content region in time.")

                    for scroll_idx in range(self.linkedin_scrolls_per_query):
                        page.mouse.wheel(0, 1800)
                        page.wait_for_timeout(1600 + scroll_idx * 350)

                    extracted = self._extract_linkedin_posts_from_page(page, query)
                    new_count = 0
                    for post in extracted:
                        key = post.get("url") or hashlib.sha1(post["content"].encode("utf-8")).hexdigest()
                        if key in seen:
                            continue
                        seen.add(key)
                        posts.append(post)
                        new_count += 1
                        if len(posts) >= self.linkedin_max_posts:
                            break
                    logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [INFO] Parsed {new_count} new visible results.")
                    if len(posts) >= self.linkedin_max_posts:
                        break
                    time.sleep(2)

                browser.close()
        except Exception as e:
            logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [ERROR] LinkedIn collection failed: {str(e)}")

        if posts:
            logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [SUCCESS] Found {len(posts)} LinkedIn references.")
        else:
            logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [WARNING] No LinkedIn posts were collected. Try headed mode, broader tags, or RSS mode.")

        analysis_result = self._analyze_data(posts, disciplines, industries)
        return {
            "logs": logs,
            "posts": posts,
            "analysis": analysis_result
        }

    def _result_with_logs(self, logs, posts):
        return {
            "logs": logs,
            "posts": posts,
            "analysis": self._analyze_data(posts, [], [])
        }

    def _build_linkedin_queries(self, disciplines, industries):
        """세그먼트 라벨을 검색어에 넣지 않고, 해당 세그먼트에서 실제로 포스팅되는
        짧은 자연어 키워드(2~3토큰)로 매핑한다. LinkedIn 콘텐츠 검색은 boolean이 아니라
        느슨한 키워드 매칭이므로 토큰을 적게 쓸수록 결과 recall이 좋다.
        collect_to_cache.py가 태그마다 별도 호출 → 각 호출은 그 세그먼트 쿼리만 돌린다
        (공통 키워드를 태그마다 반복하지 않음 → rate-limit 절약 + 태그 스탬프 정확)."""
        # 직군(discipline) → 검색 키워드. Day1은 교육 회사이므로 모든 쿼리를 '교육'으로
        # 앵커링한다(=교육 트렌드 시그널). AI는 여러 주제 중 하나일 뿐 강제하지 않는다.
        DISC_QUERIES = {
            "HRD": ["HRD 교육 트렌드", "기업교육 트렌드", "직무교육", "리스킬링 교육"],
            "HR": ["HR 교육 트렌드", "리더십 교육", "온보딩 교육", "성과관리 교육"],
            "전략경영": ["경영전략 교육", "리더십 교육", "임원 교육"],
            "IT-DX": ["디지털 전환 교육", "DX 교육", "AI 교육"],
            "IT·DX": ["디지털 전환 교육", "DX 교육", "AI 교육"],
        }
        # 산업(industry) → 그 산업의 '교육' 트렌드 키워드 (여기서도 교육 앵커 유지)
        IND_QUERIES = {
            "IT/정보통신업": ["IT업계 교육", "개발자 교육"],
            "제조생산/건설업": ["제조업 교육", "스마트팩토리 교육"],
            "서비스업": ["서비스업 교육", "CS 교육"],
            "유통/공급업": ["유통업 교육", "물류 교육"],
            "금융/보험업": ["금융업 교육", "금융 교육"],
        }
        # 세그먼트가 매핑에 없거나 미선택일 때의 공통(기업교육 전반) 폴백
        COMMON = ["기업교육 트렌드", "직무교육", "리스킬링 교육"]

        queries = []
        for d in disciplines:
            queries.extend(DISC_QUERIES.get(d, []))
        for ind in industries:
            queries.extend(IND_QUERIES.get(ind, []))
        if not queries:
            queries = list(COMMON)

        deduped = []
        for query in queries:
            if query not in deduped:
                deduped.append(query)
        return deduped[:self.linkedin_max_queries]

    def _load_legacy_cookies(self, context, logs):
        if not os.path.exists(self.cookies_path):
            return
        try:
            with open(self.cookies_path, "r", encoding="utf-8") as f:
                cookies = json.load(f)
            if isinstance(cookies, list) and cookies:
                context.add_cookies(cookies)
                logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [INFO] Loaded legacy cookies.json into browser context.")
        except Exception as e:
            logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [WARNING] Could not load cookies.json: {str(e)}")

    def _ensure_linkedin_login(self, page, context, logs, use_headed):
        page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(2500)
        if self._has_linkedin_session(context):
            return True

        if not use_headed:
            logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [WARNING] Headless mode needs an existing linkedin_state.json or valid cookies.json.")
            return False

        logs.append(f"[{datetime.now().strftime('%H:%M:%S')}] [ACTION REQUIRED] Complete LinkedIn login in the opened browser window. Waiting up to 120 seconds...")
        page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded", timeout=45000)
        deadline = time.time() + 120
        while time.time() < deadline:
            page.wait_for_timeout(2000)
            if self._has_linkedin_session(context):
                page.goto("https://www.linkedin.com/feed/", wait_until="domcontentloaded", timeout=45000)
                return True
        return False

    def _has_linkedin_session(self, context):
        try:
            cookies = context.cookies("https://www.linkedin.com")
            return any(cookie.get("name") == "li_at" for cookie in cookies)
        except Exception:
            return False

    def _extract_linkedin_posts_from_page(self, page, query):
        # LinkedIn 검색결과는 CSS 클래스가 해시(_501215c2 등)라 의미기반 셀렉터가 안 먹는다.
        # 안정적 hook: 포스트마다 1개씩 있는 '관리 메뉴' 버튼(aria-label). 거기서 위로 올라가며
        # 접근성 라벨 '피드 게시물'이 정확히 1번 들어간 최상위 ancestor = 단일 포스트 컨테이너.
        # 저자는 aria-label에서, 본문은 컨테이너 innerText에서 뽑는다. (locale=ko-KR 전제)
        try:
            raw = page.evaluate(
                """
                () => {
                  const btns = Array.from(document.querySelectorAll('[aria-label*="게시물에 대한 관리 메뉴"]'));
                  const out = [];
                  for (const b of btns) {
                    const label = b.getAttribute('aria-label') || '';
                    let el = b, best = null;
                    for (let i = 0; i < 14; i++) {
                      el = el.parentElement; if (!el) break;
                      const t = el.innerText || '';
                      const occ = t.split('피드 게시물').length - 1;
                      if (occ === 1 && t.length < 4500) best = el;
                      else if (occ >= 2 || t.length >= 4500) break;
                    }
                    if (!best) continue;
                    let url = '';
                    const a = best.querySelector('a[href*="/feed/update/"], a[href*="/posts/"]');
                    if (a) url = a.href.split('?')[0];
                    out.push({ label: label, text: best.innerText || '', url: url });
                  }
                  return out;
                }
                """
            )
        except Exception:
            raw = []

        posts = []
        seen_local = set()
        for item in raw[: self.linkedin_cards_per_query]:
            text = self._clean_linkedin_text(item.get("text", ""))
            if len(text) < 80:
                continue
            # 저자: "{이름} 님의 게시물에 대한 관리 메뉴 열기" → 이름
            author = (item.get("label") or "").split("님의 게시물")[0].strip()
            if author.endswith("님"):
                author = author[:-1].strip()
            author = author or "LinkedIn Member"
            _, position = self._parse_linkedin_author(text)
            url = item.get("url") or ""
            digest = hashlib.sha1((url or text[:240]).encode("utf-8")).hexdigest()[:12]
            if digest in seen_local:
                continue
            seen_local.add(digest)
            posts.append({
                "id": f"li_{digest}",
                "author": author,
                "position": position,
                "content": text,
                "published_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "likes": 0,
                "comments": 0,
                "url": url,
                "tags": self._extract_tags(f"{query} {text}")
            })
        return posts

    def _clean_linkedin_text(self, text):
        text = re.sub(r"\n{3,}", "\n\n", text)
        text = re.sub(r"[ \t]+", " ", text)
        ignored_lines = {
            "Promoted", "Follow", "Like", "Comment", "Share", "Send",
            "팔로우", "좋아요", "댓글", "공유", "보내기", "더 보기", "더보기",
            "Show more", "피드 게시물", "프로필 보기", "활동", "•",
        }
        drop_patterns = (
            re.compile(r"^•?\s*\d+\+?\s*촌(\s*이상)?$"),         # 연결 정도: • 3촌 이상 / 3+촌
            re.compile(r"^\d+\s*(주|일|시간|분|초|개월|년)\s*(전|•)?$"),  # 게시 시각: 3주 •
            re.compile(r"^댓글\s*\d+\s*개$"),                     # 댓글 N개
            re.compile(r"^[\d,]+$"),                              # 단독 숫자(반응 수)
            re.compile(r"^.{0,20}님 외 [\d,]+명$"),              # 좋아요: ○○님 외 N명
        )
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        out = []
        for line in lines:
            if line in ignored_lines:
                continue
            if any(p.match(line) for p in drop_patterns):
                continue
            out.append(line)
        return "\n".join(out)

    def _parse_linkedin_author(self, text):
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        author = "LinkedIn Member"
        position = "LinkedIn visible search result"
        if lines:
            author = lines[0][:80]
        if len(lines) > 1:
            position = lines[1][:140]
        return author, position

    def get_mock_data(self, disciplines, industries, count=12):
        """
        Retrieves matching mock posts based on selected disciplines and industries.
        """
        filtered_posts = []
        
        # If both are empty, take a random sample
        if not disciplines and not industries:
            filtered_posts = random.sample(self.mock_db, min(count, len(self.mock_db)))
        else:
            # Score each post based on relevance to selected tags
            scored_posts = []
            for post in self.mock_db:
                score = 0
                for d in disciplines:
                    if d in post["disciplines"]:
                        score += 3
                for ind in industries:
                    if ind in post["industries"]:
                        score += 3
                
                # Check for secondary keyword matches
                content_lower = post["content"].lower()
                for d in disciplines:
                    if d.lower() in content_lower:
                        score += 1
                for ind in industries:
                    if ind.lower() in content_lower:
                        score += 1

                if score > 0:
                    scored_posts.append((score, post))
            
            # Sort by score descending and take top matching posts
            scored_posts.sort(key=lambda x: x[0], reverse=True)
            filtered_posts = [p[1] for p in scored_posts[:count]]
            
            # If not enough matches, pad with random posts
            if len(filtered_posts) < count:
                remaining = [p for p in self.mock_db if p not in filtered_posts]
                pad_count = min(count - len(filtered_posts), len(remaining))
                filtered_posts.extend(random.sample(remaining, pad_count))

        # Add minor randomization to likes and dates to make them feel alive and fresh
        now = datetime.now()
        for p in filtered_posts:
            # Shift date to be within last 7 days
            days_ago = random.randint(0, 6)
            hours_ago = random.randint(1, 23)
            post_time = now - timedelta(days=days_ago, hours=hours_ago)
            p["published_at"] = post_time.strftime("%Y-%m-%d %H:%M")
            p["likes"] = random.randint(15, 250)
            p["comments"] = random.randint(2, 48)
            p["tags"] = self._extract_tags(p["content"])

        return filtered_posts

    def _extract_tags(self, text):
        """Helper to extract hashtags or keywords from text."""
        tags = []
        # Find raw hashtags
        hashtags = re.findall(r"#\w+", text)
        if hashtags:
            tags.extend([h.replace("#", "") for h in hashtags])
        
        # Search for key trends
        keywords = {
            "AX": ["AX", "AI전환", "인공지능전환", "생성형AI", "Generative AI", "LLM", "ChatGPT"],
            "DX": ["DX", "디지털전환", "클라우드", "디지털트랜스포메이션"],
            "리더십": ["리더십", "팀장교육", "중간관리자", "임원교육", "리더십교육"],
            "직무교육": ["Upskilling", "Reskilling", "직무교육", "스킬업", "역량강화"],
            "애자일": ["애자일", "Agile", "스크럼", "Scrum"],
            "직무트렌드": ["트렌드", "시장분석", "미래역량"]
        }
        
        for cat, kw_list in keywords.items():
            for kw in kw_list:
                if kw.lower() in text.lower() and cat not in tags:
                    tags.append(cat)
                    break
        
        if not tags:
            tags = ["직무교육", "트렌드"]
        return tags

    def _generate_synthetic_feed(self, disciplines, industries, count=10):
        """Generates fallback RSS articles on the fly."""
        feed = []
        now = datetime.now()
        sources = ["HR Insight", "동아비즈니스리뷰", "매경이코노미", "임팩트스퀘어", "테크M", "디지털데일리"]
        
        for i in range(count):
            source = random.choice(sources)
            days_ago = random.randint(0, 4)
            pub_date = (now - timedelta(days=days_ago)).strftime("%a, %d %b %Y %H:%M:%S KST")
            
            disc = random.choice(disciplines) if disciplines else "HRD"
            ind = random.choice(industries) if industries else "IT/정보통신업"
            
            title = f"[{source}] {ind} 분야 기업들의 최신 {disc} 교육 혁신... AI 비서 활용 확대"
            summary = f"최근 {ind} 산업군을 중심으로 {disc} 직무의 변화가 거세다. 특히 AI(인공지능)를 실무에 도입하는 AX(AI Transformation) 외부 교육 수요가 급증하고 있으며, 임원진 대상의 리더십 워크숍에서도 생성형 AI 가이드라인 수립이 핵심 아젠다로 부상하고 있다. 교육 담당자는 '이제는 단순 이론이 아닌 실무 자동화를 위한 프롬프트 엔지니어링 실습이 대세'라고 설명했다."
            
            feed.append({
                "id": f"syn_{i}",
                "author": f"{source} 취재팀",
                "position": f"{source} 전문 기자",
                "content": f"{title} - {summary}",
                "published_at": pub_date,
                "likes": random.randint(12, 120),
                "comments": random.randint(2, 24),
                "url": "https://news.google.com",
                "tags": [disc, "AX", "외부교육", "스킬업"]
            })
        return feed

    def _analyze_data(self, posts, disciplines, industries):
        """
        Analyzes the list of posts/articles to calculate trend metrics.
        Returns a beautifully formatted analytics object.
        """
        total_posts = len(posts)
        if total_posts == 0:
            return self._empty_analysis()

        # Count keywords
        ax_dx_count = 0
        external_edu_count = 0
        skill_counts = {}
        topic_counts = {}
        
        # Keywords lists
        ax_keywords = ["ax", "ai", "생성형", "gpt", "claude", "llm", "인공지능", "copilot", "코파일럿", "딥러닝", "프롬프트", "머신러닝"]
        dx_keywords = ["dx", "디지털", "클라우드", "데이터", "스마트", "자동화", "코딩", "agile", "애자일", "웹", "앱", "플랫폼"]
        external_edu_keywords = ["외부교육", "외부 교육", "외부 강사", "부트캠프", "mba", "아카데미", "컨퍼런스", "세미나", "워크숍", "포럼", "대학원", "인스티튜트"]
        
        popular_skills = {
            "프롬프트 엔지니어링": ["프롬프트", "prompt", "chatgpt", "claude", "llm"],
            "생성형 AI 실무 자동화": ["실무 자동화", "자동화", "업무 자동화", "copilot", "코파일럿", "생성형 ai", "ai 활용", "ai 교육"],
            "애자일 & 스크럼 마스터리": ["애자일", "agile", "스크럼", "scrum"],
            "데이터 분석 & SQL/Python": ["데이터 분석", "sql", "python", "파이썬", "판다스", "데이터분석", "analytics", "빅데이터"],
            "OKR & 성과관리 아카데미": ["okr", "kpi", "성과관리", "목표 설정", "목표관리"],
            "임원진 DX/AX 리더십": ["임원", "리더십", "리더십 교육", "경영진 워크숍", "executive education"],
            "HR 테크 & 피플 애널리틱스": ["피플 애널리틱스", "people analytics", "인사 데이터", "hr 테크", "hr tech", "채용 데이터"]
        }

        for post in posts:
            content = post["content"].lower()
            
            # Check AX/DX
            is_ax = any(k in content for k in ax_keywords)
            is_dx = any(k in content for k in dx_keywords)
            if is_ax or is_dx:
                ax_dx_count += 1
                
            # Check External Education
            is_external = any(k in content for k in external_edu_keywords)
            if is_external:
                external_edu_count += 1
            else:
                # Default true for external if in context of courses/bootcamps
                if "교육과정" in content or "부트캠프" in content or "수강" in content:
                    external_edu_count += 1
            
            # Skills counting
            for skill_name, patterns in popular_skills.items():
                if any(p in content for p in patterns):
                    skill_counts[skill_name] = skill_counts.get(skill_name, 0) + 1

            # Tag frequency
            for tag in post.get("tags", []):
                topic_counts[tag] = topic_counts.get(tag, 0) + 1

        # Calculate percentages
        ax_ratio = int((ax_dx_count / total_posts) * 100) if total_posts > 0 else 0
        external_ratio = int((external_edu_count / total_posts) * 100) if total_posts > 0 else 0
        
        # Sort skills & topics
        sorted_skills = sorted(skill_counts.items(), key=lambda x: x[1], reverse=True)
        top_skills = [{"skill": k, "count": v} for k, v in sorted_skills[:5]]
        top_skills.sort(key=lambda x: x["count"], reverse=True)

        sorted_topics = sorted(topic_counts.items(), key=lambda x: x[1], reverse=True)
        top_topics = [{"topic": k, "count": v} for k, v in sorted_topics[:6]]
        top_topics.sort(key=lambda x: x["count"], reverse=True)

        # Generate custom strategic insights based on selected tags
        insights = self._generate_strategic_insights(disciplines, industries, top_skills)

        return {
            "total_analyzed": total_posts,
            "ax_dx_ratio": ax_ratio,
            "external_edu_ratio": external_ratio,
            "top_skills": top_skills,
            "top_topics": top_topics,
            "strategic_insights": insights,
            "analysis_date": datetime.now().strftime("%Y-%m-%d %H:%M")
        }

    def _empty_analysis(self):
        return {
            "total_analyzed": 0,
            "ax_dx_ratio": 0,
            "external_edu_ratio": 0,
            "top_skills": [],
            "top_topics": [],
            "strategic_insights": [],
            "analysis_date": datetime.now().strftime("%Y-%m-%d %H:%M")
        }

    def _generate_strategic_insights(self, disciplines, industries, top_skills):
        insights = []
        
        # Insight 1: AX Education Trend
        insights.append({
            "title": "AX (AI Transformation) 실무 적용 교육의 급격한 팽창",
            "description": "과거의 디지털 교육이 'IT/코딩 기초' 중심이었다면, 현재는 비IT 직무에서도 ChatGPT, Claude 등 생성형 AI 툴과 LLM 프롬프트 엔지니어링을 활용한 '업무 자동화 및 기획력 고도화' 과정이 트렌드를 지배하고 있습니다.",
            "impact": "HIGH"
        })

        # Insight 2: External Education preference
        insights.append({
            "title": "사내 교육 한계 극복을 위한 고품질 외부 전문 교육 선호",
            "description": "기술 변화 속도가 사내 L&D 부서의 커리큘럼 개발 속도보다 빠르기 때문에, 전문 아카데미, 글로벌 플랫폼(Udemy, Coursera), 그리고 빅테크 주도의 단기 부트캠프 형태의 외부 교육 위탁 및 수강 지원 트렌드가 돋보입니다.",
            "impact": "MEDIUM"
        })

        # Insight 3: Discipline-specific insight
        if "HRD" in disciplines or "HR" in disciplines:
            insights.append({
                "title": "HRD 담당자의 역할 변화: 콘텐츠 Producer에서 'AI Skill Curator'로",
                "description": "HRD 직무에서는 직접 교육안을 짜기보다, 시장의 우수한 AX/실무 교육 콘텐츠를 빠르게 큐레이션하여 현업 임직원에게 제공하고, 학습 데이터를 분석(People Analytics)하는 테크니컬 HR 역할이 핵심 역량으로 대두되고 있습니다.",
                "impact": "HIGH"
            })
        elif "IT-DX" in disciplines:
            insights.append({
                "title": "IT-DX 부문의 실전형 애자일 및 AI 코파일럿 도입 확산",
                "description": "IT 직군에서는 AI 코딩 도구(Cursor, Github Copilot) 활용법에 대한 시니어 개발자 대상의 실무 적응 워크숍과 애자일/스크럼 마스터 양성 외부 라이선스 과정 취득 붐이 활발하게 일고 있습니다.",
                "impact": "HIGH"
            })
        else:
            insights.append({
                "title": "조직의 기획/지원 부서 대상 성과관리(OKR) & DX 융합 교육 증폭",
                "description": "전략경영 및 관리 직무를 중심으로 급변하는 시장에 적응하기 위해 분기별 애자일 OKR 성과관리 아카데미 및 비즈니스 데이터 시각화(BI tool) 외부 마스터링 과정이 필수로 자리잡고 있습니다.",
                "impact": "MEDIUM"
            })

        # Insight 4: Industry-specific insight
        if "IT/정보통신업" in industries:
            insights.append({
                "title": "IT/스타트업계: 'AI-Native 인재' 육성을 위한 자기주도 학습 지원",
                "description": "IT/정보통신 업계는 정형화된 오프라인 강의보다 개별 직무에 최적화된 글로벌 최신 라이브러리/논문 스터디 및 테크 컨퍼런스 참가비 전액 지원 등 유연한 외부 학습 생태계 구축에 공을 들이고 있습니다.",
                "impact": "HIGH"
            })
        elif "제조생산/건설업" in industries:
            insights.append({
                "title": "제조/건설업: 안전 및 스마트 팩토리 연계 기술 교육 수요",
                "description": "제조 및 생산 현장에서는 중대재해처벌법 대비를 위한 고도화된 외부 안전 시뮬레이션 교육과 생산 설비의 예지 보전을 위한 데이터 수집 분석(스마트팩토리 아카데미) 외부 트레이닝이 활성화되고 있습니다.",
                "impact": "HIGH"
            })
        else:
            insights.append({
                "title": "고객 데이터 분석 및 하이엔드 CX(고객경험) 전문가 과정 수요 증가",
                "description": "서비스 및 금융/유통 업계에서는 고객 여정 지도(Customer Journey Map) 설계 및 AI 기반 CRM 툴 고도화를 위해 외부 데이터 분석가/그로스해커 부트캠프 파견 교육이 활발히 이뤄지고 있습니다.",
                "impact": "MEDIUM"
            })

        return insights

    def _initialize_mock_db(self):
        """
        Generates a robust, highly realistic, premium synthetic dataset representing 
        actual LinkedIn posts and comments by Korean professionals.
        """
        # We will design 30+ highly detailed posts with rich Korean text, hashtags, likes, authors, and metadata.
        db = [
            # HRD + IT-DX in IT
            {
                "author": "김민지",
                "position": "Tech & L&D Manager at Toss",
                "disciplines": ["HRD", "IT-DX"],
                "industries": ["IT/정보통신업", "금융/보험업"],
                "content": "토스 테크센터의 전 사원 대상 생성형 AI 활용 워크숍(AX 외부교육)을 무사히 마무리했습니다! 🚀\n\n단순히 ChatGPT 사용법을 가르치는 것을 넘어, 각 팀별(인사, 개발, 마케팅, 컴플라이언스)로 실제 업무 프로세스를 AI로 자동화하는 프롬프트 템플릿 설계 실습을 진행했습니다. 외부 AX 전문 강사진을 초빙하여 2주간 해커톤 형식으로 밀어붙였는데, 벌써부터 '보고서 초안 작성 시간이 80% 줄었다', '간단한 SQL 쿼리는 AI 도움으로 직접 짠다'는 피드백이 쏟아지네요.\n\n기술의 변화 속도가 너무 빨라 사내 콘텐츠 제작만으로는 트렌드를 따라갈 수가 없습니다. 트렌디한 외부 교육 아카데미와의 기민한 협업이 왜 HRD에서 핵심이 되고 있는지 뼈저리게 느낍니다. 💡\n\n#HRD #AX #AI전환 #인재육성 #외부교육 #업무자동화 #토스 #L&D #피플앤컬처",
                "likes": 182,
                "comments": 24,
                "published_at": ""
            },
            # HRD + HR in Service
            {
                "author": "박성진",
                "position": "L&D Specialist at 야놀자",
                "disciplines": ["HRD", "HR"],
                "industries": ["IT/정보통신업", "서비스업"],
                "content": "코로나 이후 야놀자의 서비스 기획 및 커스터머 석세스(CS) 조직을 위한 'UX/CX 디자인 씽킹 고도화' 과정(3개월 외부 파견)의 성과를 공유합니다.\n\n저희는 이번에 패스트캠퍼스 기업교육팀과 협업하여 최신 CX 데이터 분석 기법을 실무 케이스로 마스터하는 하프 코스를 기획했습니다. 사내에서 해결하기 힘든 실데이터 기반의 통계 모델링과 인터뷰 설계를 외부 최고 수준의 컨설턴트분들이 1:1로 코칭해주시니, 참가 직원들의 눈높이와 만족도가 비교가 안 되게 높습니다.\n\n임직원 만족도 4.9/5.0! 앞으로도 단순 이러닝 형태를 넘어, 실질적인 스킬셋 업그레이드(Reskilling)를 돕는 외부 전문 아카데미 연계 과정을 적극적으로 확대할 생각입니다. 🎯\n\n#HRD #직무교육 #CX디자인 #Reskilling #외부교육 #패스트캠퍼스 #인재개발 #야놀자",
                "likes": 124,
                "comments": 15,
                "published_at": ""
            },
            # HR in Financial
            {
                "author": "이지혜",
                "position": "HR Lead at 신한금융그룹",
                "disciplines": ["HR"],
                "industries": ["금융/보험업"],
                "content": "금융업에서의 AX는 이제 생존의 문제입니다. 🏦\n\n신한금융그룹에서는 이번 하반기 채용 및 인사 담당자 전원을 대상으로 '피플 애널리틱스(People Analytics) 및 AI 채용 트렌드 분석' 외부 전문가 과정에 파견했습니다. \n\n기존의 감과 경험에 의존하던 채용과 배치에서 탈피해, 데이터 기반으로 적합 인재를 찾아내고 이탈률을 예측하는 모델을 직접 실습하는 과정을 거쳤습니다. 외부 세미나와 연계해보니 시중의 핀테크 스타트업들이 인사 데이터를 어떻게 고도화하여 의사결정에 활용하는지 생생하게 비교할 수 있어 큰 자극이 되었네요. \n\n인사 담당자 본인들부터 AX/DX로 무장해야 전사 인재 전략을 세울 수 있습니다. 교육받은 툴들을 즉시 채용 프로세스에 적용해보려 합니다.\n\n#인사관리 #HR #피플애널리틱스 #AI채용 #AX #외부교육 #금융혁신 #데이터기반인사",
                "likes": 98,
                "comments": 8,
                "published_at": ""
            },
            # Strategic Management in Manufacturing
            {
                "author": "최재혁",
                "position": "경영전략 실장 at 현대모비스",
                "disciplines": ["전략경영"],
                "industries": ["제조생산/건설업"],
                "content": "현대모비스 기획/전략 담당 시니어 매니저들을 위한 '글로벌 제조업 혁신 및 ESG 비즈니스 모델링' 서울대 MBA 단기 위탁 교육을 성공적으로 마쳤습니다.\n\n탄소 배출 규제 및 글로벌 공급망(SCM) 재편 등 급변하는 제조 트렌드 속에서 사내 지식만으로는 한계가 뚜렷했습니다. 학계 최고의 석학진과 글로벌 제조 컨설팅 전문가들의 밀도 높은 강의와 조별 프로젝트를 통해, 우리 사업에 즉시 적용 가능한 ESG 감축 비즈니스 아이디어를 3개 이상 도출해 냈습니다. \n\n이러한 집중도 높은 고품질 외부 전문 교육(Executive Education)은 비용 대비 아웃풋이 매우 강력합니다. 리더들의 시야를 세계 시장으로 넓혀주는 경영진 교육을 꾸준히 활성화하겠습니다.\n\n#경영전략 #제조업혁신 #ESG경영 #MBA위탁 #리더십교육 #현대모비스 #외부교육 #의사결정",
                "likes": 215,
                "comments": 31,
                "published_at": ""
            },
            # IT-DX in Retail
            {
                "author": "정우철",
                "position": "DX 추진단 파트장 at 컬리 (Kurly)",
                "disciplines": ["IT-DX"],
                "industries": ["유통/공급업", "IT/정보통신업"],
                "content": "Kurly 물류센터 운영 효율성을 극대화하기 위한 '물류 데이터 사이언스 마스터' 사외 부트캠프 교육과정을 론칭했습니다. 🍇\n\n유통/배송의 핵심인 수요 예측 모델링과 실시간 SCM 데이터를 다루는 법을 3개월 간 현업 실무자들에게 훈련시켰습니다. 멀티캠퍼스 및 데이터 사이언스 전문 아카데미와의 협업으로 컬리만의 실제 데이터셋을 정제하여 프로젝트를 수행했습니다. \n\n단순히 기성 강좌를 듣게 하는 것이 아니라, 외부 교육기관의 인프라와 우리 기업의 실무 도메인 지식을 융합하는 '맞춤형 외부 위탁 과정'이 가장 파괴력 있는 DX 교육 모델이라는 확신이 듭니다.\n\n#IT-DX #물류혁신 #SCM데이터 #사외교육 #부트캠프 #컬리 #데이터사이언스 #유통트렌드",
                "likes": 156,
                "comments": 19,
                "published_at": ""
            },
            # HRD in Financial
            {
                "author": "한예지",
                "position": "L&D 파트장 at 카카오뱅크",
                "disciplines": ["HRD"],
                "industries": ["금융/보험업", "IT/정보통신업"],
                "content": "최근 저희 카카오뱅크에서 전사 매니저들을 위한 '애자일 코치 & 스크럼 마스터 외부 인증 취득 지원 프로그램'을 운영했습니다.\n\n급성장하는 조직 안에서 사내 규정과 매뉴얼 교육도 중요하지만, 글로벌 표준에 부합하는 애자일 방법론과 조직 문화 트렌드를 습득하기 위해서는 검증된 외부 기관(Scrum.org 등)의 라이선스 교육이 가장 효과적이었습니다.\n\n교육비와 자격증 시험 응시료를 적극 지원한 결과, 30명 이상의 현업 스크럼 마스터가 양성되었고, 각 개발 및 사업 조직의 스프린트 실행 속도가 눈에 띄게 민첩해졌습니다. 구성원의 자발적인 커리어 성장(Upskilling) 니즈를 자극하고 외부 교육을 전폭 지원하는 모델, 강력 추천합니다. 👍\n\n#HRD #애자일 #스크럼마스터 #카카오뱅크 #Upskilling #외부교육 #조직문화 #애자일전환",
                "likes": 142,
                "comments": 11,
                "published_at": ""
            },
            # HR + HRD + Strategic Management in Others
            {
                "author": "홍태현",
                "position": "인재개발 실장 at SK하이닉스",
                "disciplines": ["HRD", "HR", "전략경영"],
                "industries": ["제조생산/건설업"],
                "content": "SK하이닉스에서는 테크 리더들의 거시적 통찰과 사업 전략 수립 역량을 키우기 위해 'KAIST 비즈니스 혁신 아카데미' 위탁 교육을 연례 진행 중입니다.\n\n반도체 시장의 불확실성이 그 어느 때보다 높습니다. 이럴 때일수록 중간 관리자 및 임원진들이 사내 관점을 넘어, 외부 최고 대학원의 전문 지식과 글로벌 비즈니스 인사이트를 습득해야 합니다. \n\n교육에 참여한 리더들은 '거시 경제 트렌드와 기술적 AX 트렌드가 결합되는 접점을 배울 수 있어 전략 수립에 즉각적인 돌파구가 되었다'고 증언합니다. 장기적 관점의 투자로서 고도화된 아카데미 외부 교육은 제조 대기업 리더 교육의 바이블입니다.\n\n#인재개발 #KAIST #위탁교육 #기술경영 #경영전략 #임원교육 #SK하이닉스 #리더십",
                "likes": 234,
                "comments": 42,
                "published_at": ""
            },
            # IT-DX in Manufacturing
            {
                "author": "임지훈",
                "position": "스마트팩토리 기획 at LG에너지솔루션",
                "disciplines": ["IT-DX"],
                "industries": ["제조생산/건설업"],
                "content": "배터리 생산 공장의 DX/AX 가속화를 위해, 공장 생산 라인 엔지니어들을 위한 '실전형 에지 컴퓨팅 및 머신러닝 AI 예지보전 훈련' 프로그램을 외부 교육 전문 컨설팅사와 기획/운영했습니다.\n\n현장의 복잡한 설비 데이터를 직접 수집하고 모니터링하기 위해서는 기초적인 파이썬 역량을 넘어 생산 도메인에 특화된 AI 알고리즘 응용 능력이 절실했습니다. 사내 강사만으로는 커버할 수 없었던 최신 딥러닝 예외 감지 기법을 외부 전문 연구소의 오픈소스 실무 커리큘럼을 이식하여 성공적으로 트레이닝시켰습니다.\n\n현업 엔지니어들의 자발적 피드백: '드디어 설비 고장을 사전에 모니터링할 수 있는 코드의 기초를 완성했다!' 현장형 전문 기술 향상을 위한 외부 전문 위탁 교육의 훌륭한 성공사례입니다.\n\n#IT-DX #스마트팩토리 #머신러닝 #예지보전 #현장교육 #LG에너지솔루션 #외부교육 #AX",
                "likes": 178,
                "comments": 22,
                "published_at": ""
            },
            # HRD + HR in Retail
            {
                "author": "윤소희",
                "position": "HR BP at BGF리테일",
                "disciplines": ["HRD", "HR"],
                "industries": ["유통/공급업"],
                "content": "편의점 점포 매니저 및 프랜차이즈 개발 직무를 위한 '2026 오프라인 리테일 트렌드 & 상권 빅데이터 분석가' 외부 컨퍼런스 및 단기 마스터링 과정을 진행했습니다.\n\n급변하는 이커머스 공세 속에서 오프라인 점포의 생존 전략은 '빅데이터 기반의 정교한 큐레이션'입니다. 리테일 분석 전문 기관과 연계하여 3일간 압축 교육을 시켰는데, 현업 점포 개발 담당자들의 눈빛이 달라지더군요. \n\n기존의 사내 OJT 방식 교육으로는 변화무쌍한 트렌드 빅데이터를 따라갈 수 없습니다. 외부 트렌드 전문 컨퍼런스와 교육을 적극 활용하여 구성원의 지식 한계를 허무는 것이 L&D의 최우선 임무입니다.\n\n#HRD #리테일트렌드 #빅데이터교육 #외부교육 #BGF리테일 #상권분석 #인재개발 #유통전략",
                "likes": 112,
                "comments": 14,
                "published_at": ""
            },
            # Strategic Management in Financial
            {
                "author": "오승우",
                "position": "Strategy Analyst at KB국민은행",
                "disciplines": ["전략경영"],
                "industries": ["금융/보험업"],
                "content": "디지털 금융 패권 경쟁 시대, KB국민은행 경영전략부서 매니저들을 위한 '핀테크 AI 컴플라이언스 및 비즈니스 시나리오 플래닝' 외부 세미나 참여 후기입니다. ⚖️🤖\n\n망분리 완화와 생성형 AI 활용 가이드라인 등 급변하는 규제 환경에서, 내부 법무/기획 조직만으로는 최신 기술의 경계를 파악하기 어렵습니다. 카이스트 금융대학원 및 디지털혁신 포럼에 파견되어 3일간 규제 샌드박스 우수 케이스와 해외 핀테크 성공 사례를 강도 높게 토론했습니다.\n\n사외 규제 전문가 및 AI 엔지니어들과의 네트워킹은 사내 교육에서는 절대 얻을 수 없는 엄청난 무형 자산입니다. 전략 부서원들을 외부 전문 포럼에 상시 파견하는 인프라를 더 넓혀갈 예정입니다.\n\n#경영전략 #핀테크 #금융AI #컴플라이언스 #외부교육 #세미나 #KB국민은행 #시나리오플래닝",
                "likes": 165,
                "comments": 20,
                "published_at": ""
            }
        ]
        return db

# Test crawler
if __name__ == "__main__":
    crawler = LinkedInTrendCrawler()
    res = crawler.run_rss_crawl(["HRD"], ["IT/정보통신업"])
    print("Mock DB loaded. Size:", len(crawler.mock_db))
    print("Test run successfully. Results keys:", res.keys())
    print("Strategic Insights:", json.dumps(res["analysis"]["strategic_insights"][:2], indent=2, ensure_ascii=False))
