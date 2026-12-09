"""빌드 결과(_site)와 원본 파일을 검사한다. 사용법: bundle exec jekyll build 후 python tests/check_site.py"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "_site"

PROJECTS = ("ehr", "eland-folder-mall", "foodcare-cle", "group-ai-platform",
            "hl-science-mall", "investment-review-agent", "smilegate-global", "wegive")


def read(rel: str) -> str:
    p = SITE / rel
    assert p.exists(), f"{rel} 없음"
    return p.read_text(encoding="utf-8")


def check_existing_untouched():
    # front matter 없는 정적 페이지는 Jekyll이 손대지 않아야 한다
    for name in ("index.html", "resume.html", "about/index.html"):
        assert (SITE / name).read_bytes() == (ROOT / name).read_bytes(), f"{name} 빌드 결과가 원본과 다름"
    home = (ROOT / "index.html").read_text(encoding="utf-8")
    assert not re.search(r'(href|src)="(?!https?:|mailto:|#|/)', home), "index.html에 상대 경로 남음"
    assert 'url=/"' in read("about/index.html"), "/about/ → / 리다이렉트 없음"


def check_removed():
    # 블로그·타임라인은 제거했다
    for rel in ("blog", "log", "timeline", "feed.xml"):
        assert not (SITE / rel).exists(), f"{rel} 이(가) 남아 있음"


def check_not_deployed():
    for rel in ("files", "docs", "tests", "Gemfile", ".superpowers", "CLAUDE.md"):
        assert not (SITE / rel).exists(), f"{rel} 이(가) 배포됨"


def check_projects():
    for name in PROJECTS:
        html = read(f"projects/{name}.html")
        assert 'href="/#experience"' in html, f"{name} 뒤로가기 링크가 /#experience가 아님"
        src = (ROOT / "projects" / f"{name}.html").read_text(encoding="utf-8")
        h1 = re.search(r"<h1>.*</h1>", src).group(0)
        assert h1 in html, f"{name} 본문이 바뀜"


def check_no_placeholders():
    # 사용자가 채울 [[확인: ...]] 자리가 남은 채 배포되지 않게 막는다
    for f in [ROOT / "index.html", ROOT / "resume.html", *(ROOT / "projects").glob("*.html")]:
        left = f.read_text(encoding="utf-8").count("[[확인")
        assert not left, f"{f.relative_to(ROOT)}에 [[확인]] 표시 {left}개 남음"


def check_entry_points():
    home = (ROOT / "index.html").read_text(encoding="utf-8")
    assert 'href="/resume.pdf" download=' in home, "이력서 PDF 다운로드 링크 없음"
    assert (SITE / "resume.pdf").exists(), "resume.pdf 배포 안 됨"
    assert not re.search(r'href="/(timeline|blog|log)/', home), "제거한 페이지로 가는 링크 남음"
    for name in PROJECTS:
        assert f'href="/projects/{name}.html"' in home, f"메인에 {name} 링크 없음"


def main():
    assert SITE.exists(), "먼저 bundle exec jekyll build 실행"
    for check in (check_existing_untouched, check_removed, check_not_deployed,
                  check_projects, check_entry_points, check_no_placeholders):
        check()
    print("OK")


if __name__ == "__main__":
    try:
        main()
    except AssertionError as e:
        print(f"FAIL: {e}")
        sys.exit(1)
