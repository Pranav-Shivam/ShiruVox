"""Rebuild the eval corpus from Project Gutenberg texts and YouTube captions.

Deterministic: same inputs -> same PDFs/page files. Run from repo root:
    python eval/build_corpus.py fetch   # download raw texts + transcripts (network)
    python eval/build_corpus.py build   # raw -> eval/corpus/*.pdf + pages/*.json

Each PDF page holds one paragraph-aligned block of ~2600 chars, because
DocumentService indexes one chunk per PDF page.
"""
import json
import re
import sys
import urllib.request
from pathlib import Path

CORPUS = Path(__file__).parent / "corpus"
RAW = CORPUS / "raw"
PAGE_CHARS = 2600

# slug -> (gutenberg id, title, start marker regex, end marker regex, note)
DOCS = {
    "relativity_part1": (30155, "Relativity: The Special Theory (Einstein, Part I)",
                         r"^PART I: THE SPECIAL THEORY OF RELATIVITY", r"^PART II: THE GENERAL THEORY OF RELATIVITY"),
    "modest_proposal": (1080, "A Modest Proposal (Swift)", r"^A Modest Proposal$", r"^\*\*\* END OF THE PROJECT"),
    "art_of_war_1_3": (132, "The Art of War, Chapters I-III (Sun Tzu, trans. Giles)",
                       r"^Chapter I\. LAYING PLANS", r"^Chapter IV\. TACTICAL DISPOSITIONS"),
}
VIDEOS = {
    "yt_curiosity_launch": "aU_Z-6snF0Q",
    "yt_webb_engineering": "-_87MZXVA2o",
}


def fetch() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for slug, (gid, *_rest) in DOCS.items():
        url = f"https://www.gutenberg.org/cache/epub/{gid}/pg{gid}.txt"
        (RAW / f"{gid}.txt").write_bytes(urllib.request.urlopen(url).read())
    from youtube_transcript_api import YouTubeTranscriptApi
    (CORPUS / "transcripts").mkdir(exist_ok=True)
    for slug, vid in VIDEOS.items():
        snippets = [{"start": s.start, "duration": s.duration, "text": s.text} for s in YouTubeTranscriptApi().fetch(vid)]
        (CORPUS / "transcripts" / f"{slug}.json").write_text(json.dumps({"video_id": vid, "snippets": snippets}, indent=1, ensure_ascii=False), encoding="utf-8")


# 1:1 character map so the PDFs can use the built-in Helvetica (no embedded font,
# so no font-licence question) and keep the same page breaks as the source text.
_ASCII = str.maketrans({
    "’": "'", "‘": "'", "“": '"', "”": '"', "—": "-", "–": "-",
    "′": "'", "″": '"', "→": ">", "ŭ": "u", "β": "b", "Δ": "D",
    "æ": "a", "ô": "o",
})


def _paragraphs(raw: str, start_re: str, end_re: str) -> list[str]:
    lines = raw.replace("\r\n", "\n").split("\n")
    s = next(i for i, l in enumerate(lines) if re.search(start_re, l))
    e = next(i for i, l in enumerate(lines) if i > s and re.search(end_re, l))
    body = "\n".join(lines[s:e]).translate(_ASCII)
    paras = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", body)]
    return [p for p in paras if p]


def paginate(paras: list[str]) -> list[str]:
    pages, cur = [], ""
    for p in paras:
        while len(p) > PAGE_CHARS:  # split very long paragraphs on sentence boundary
            cut = p.rfind(". ", 0, PAGE_CHARS) + 1 or PAGE_CHARS
            if cur:
                pages.append(cur)
                cur = ""
            pages.append(p[:cut].strip())
            p = p[cut:].strip()
        if cur and len(cur) + len(p) + 2 > PAGE_CHARS:
            pages.append(cur)
            cur = ""
        cur = f"{cur}\n\n{p}" if cur else p
    if cur:
        pages.append(cur)
    return pages


def write_pdf(pages: list[str], path: Path) -> None:
    import fitz
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        left = page.insert_textbox(fitz.Rect(54, 54, 541, 788), text, fontname="helv", fontsize=9)
        assert left >= 0, f"page overflow in {path.name}"
    doc.set_metadata({})
    doc.save(str(path), deflate=True, no_new_id=True)


def build() -> None:
    (CORPUS / "pages").mkdir(exist_ok=True)
    for slug, (gid, _title, start, end) in DOCS.items():
        raw = (RAW / f"{gid}.txt").read_text(encoding="utf-8")
        pages = paginate(_paragraphs(raw, start, end))
        write_pdf(pages, CORPUS / f"{slug}.pdf")
        (CORPUS / "pages" / f"{slug}.json").write_text(
            json.dumps([{"page": i + 1, "text": t} for i, t in enumerate(pages)], indent=1, ensure_ascii=False), encoding="utf-8")
        print(slug, len(pages), "pages", sum(map(len, pages)), "chars")


if __name__ == "__main__":
    {"fetch": fetch, "build": build}[sys.argv[1]]()
