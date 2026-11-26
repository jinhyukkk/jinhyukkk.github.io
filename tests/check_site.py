"""빌드 결과(_site)와 원본 파일을 검사한다. 사용법: bundle exec jekyll build 후 python tests/check_site.py"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "_site"
NAME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z0-9-]+\.md$")


def read(rel: str) -> str:
    p = SITE / rel
    assert p.exists(), f"{rel} 없음"
    return p.read_text(encoding="utf-8")


def check_existing_untouched():
    # front matter 없는 기존 페이지는 Jekyll이 손대지 않아야 한다
    for name in ("about/index.html", "resume.html", "blog/index.html", "log/index.html"):
        assert (SITE / name).read_bytes() == (ROOT / name).read_bytes(), f"{name} 빌드 결과가 원본과 다름"
    # 포트폴리오를 /about/으로 옮겼으므로 상대 경로가 남아 있으면 깨진다
    about = (ROOT / "about/index.html").read_text(encoding="utf-8")
    assert not re.search(r'(href|src)="(?!https?:|mailto:|#|/)', about), "about/index.html에 상대 경로 남음"
    assert 'url=/"' in read("blog/index.html") and 'url=/timeline/"' in read("log/index.html"), "옛 주소 리다이렉트 없음"


def check_not_deployed():
    for rel in ("files", "docs", "tests", "Gemfile", ".superpowers"):
        assert not (SITE / rel).exists(), f"{rel} 이(가) 배포됨"


def content_files():
    # 하위 폴더·.markdown까지 모두 검사 대상 (Jekyll은 둘 다 글로 빌드한다)
    for folder in ("_posts", "_log"):
        d = ROOT / folder
        if d.exists():
            yield from (f for f in d.rglob("*") if f.is_file())


def front_matter(f: Path) -> dict:
    # 최상위 키만 단순 파싱 (본문의 코드 블록은 보지 않는다)
    lines = f.read_text(encoding="utf-8").splitlines()
    assert lines and lines[0] == "---", f"front matter 없음: {f.name}"
    end = lines.index("---", 1)
    data = {}
    for line in lines[1:end]:
        m = re.match(r"^([A-Za-z_]\w*):\s*(.*)$", line)
        if m:
            data[m.group(1)] = m.group(2).strip().strip("\"'")
    return data


def check_filenames():
    slugs = {}
    for f in content_files():
        assert f.parent.name in ("_posts", "_log") and NAME_RE.match(f.name),             f"파일명 규칙 위반: {f.relative_to(ROOT)}"
        # 로그·글 URL에는 날짜가 없으므로 같은 slug는 서로 덮어쓴다
        key = (f.parent.name, f.name[11:])
        assert key not in slugs, f"slug 중복: {slugs.get(key)} / {f.name}"
        slugs[key] = f.name


def entries(folder: str) -> list:
    """(slug, front matter) 목록. URL 규칙: _posts → /blog/<slug>/, _log → 상세 없음(/timeline/ 한 페이지)"""
    d = ROOT / folder
    return [(f.stem[11:], front_matter(f)) for f in sorted(d.glob("*.md"))] if d.exists() else []


def check_blog():
    idx = read("index.html")  # 블로그 메인이 글 목록을 맡는다
    assert "localStorage.getItem('lang')" in idx, "언어 유지 스크립트 없음"
    assert "/projects/project.css" in idx and "/assets/blog.css" in idx, "스타일 링크 없음"
    # title_en·summary_en이 없을 때 빈 칸 대신 한국어로 대체되어야 한다
    assert not re.search(r'<span lang="en">\s*</span>', idx), "EN 빈 칸 있음"
    posts = entries("_posts")
    if not posts:
        assert 'class="empty"' in idx, "글이 없을 때 안내 문구 없음"
    for slug, fm in posts:
        assert f'href="/blog/{slug}/"' in idx and fm["title"] in idx, f"목록에 {slug} 없음"
        page = read(f"blog/{slug}/index.html")
        assert "This post is written in Korean." in page, f"{slug} EN 안내 없음"
        assert not re.search(r'<span lang="en">\s*</span>', page), f"{slug} EN 빈 칸 있음"


def check_feed():
    feed = read("feed.xml")
    for slug, fm in entries("_posts"):
        assert fm["title"] in feed, f"피드에 {slug} 없음"


def check_log():
    idx = read("timeline/index.html")
    feed = read("feed.xml")
    for slug, fm in entries("_log"):
        assert fm["title"] in idx and fm["date"][:4] in idx, f"타임라인에 {slug} 없음"
        assert not (SITE / "timeline" / slug).exists(), f"이력 상세 페이지가 생김: {slug}"
        assert fm["title"] not in feed, f"이력 {slug} 가 피드에 들어감"
        if "project" in fm:
            assert f'href="/projects/{fm["project"]}.html"' in idx, f"{slug} 프로젝트 링크 없음"


PROJECTS = ("ehr", "eland-folder-mall", "foodcare-cle", "group-ai-platform",
            "hl-science-mall", "investment-review-agent", "smilegate-global", "wegive")


def check_related():
    for name in PROJECTS:
        html = read(f"projects/{name}.html")
        want = [f"/blog/{s}/" for s, fm in entries("_posts") if fm.get("project") == name]
        if want:
            assert 'class="related"' in html, f"{name} 관련 글 섹션 없음"
            for url in want:
                assert url in html, f"{name} 관련 글에 {url} 없음"
        else:
            assert 'class="related"' not in html, f"{name}: 관련 글 없는데 섹션이 생김"
        assert 'href="/about/#experience"' in html, f"{name} 뒤로가기 링크가 /about/이 아님"
        src = (ROOT / "projects" / f"{name}.html").read_text(encoding="utf-8")
        h1 = re.search(r"<h1>.*</h1>", src).group(0)
        assert h1 in html, f"{name} 본문이 바뀜"


ALLOWED_KEYS = {"title", "title_en", "summary", "summary_en", "project", "tags", "date", "layout"}


def check_project_values():
    # 키·값 오타로 관련 글이 조용히 사라지는 것을 막는다
    for f in content_files():
        fm = front_matter(f)
        unknown = set(fm) - ALLOWED_KEYS
        assert not unknown, f"{f.name}: 알 수 없는 키 {sorted(unknown)}"
        if "project" in fm:
            assert fm["project"] in PROJECTS, f"{f.name}: 알 수 없는 project '{fm['project']}'"


def check_entry_points():
    src = (ROOT / "about/index.html").read_text(encoding="utf-8")
    side = re.search(r'<nav aria-label="Sections">.*?</nav>', src, re.S).group(0)
    dock = re.search(r'<nav class="dock".*?</nav>', src, re.S).group(0)
    assert 'href="/"' in side and 'href="/timeline/"' in side, "사이드바에 Blog/Timeline 링크 없음"
    assert 'href="/"' in dock, "독에 Blog 링크 없음"
    home = read("index.html")
    assert 'href="/about/"' in home and 'href="/timeline/"' in home, "블로그 메인에 포트폴리오/이력 링크 없음"
    assert 'aria-label="Tistory"' in src and 'aria-label="Blog"' not in src, "Tistory 라벨 미수정"


def main():
    assert SITE.exists(), "먼저 bundle exec jekyll build 실행"
    for check in (check_existing_untouched, check_not_deployed, check_filenames,
                  check_blog, check_feed, check_log,
                  check_related, check_project_values, check_entry_points):
        check()
    print("OK")


if __name__ == "__main__":
    try:
        main()
    except AssertionError as e:
        print(f"FAIL: {e}")
        sys.exit(1)
