"""
pdf_extractor.py
=================
A composite, PyMuPDF-free PDF extraction engine for Python.

Why this exists
----------------
No single permissively-licensed library matches PyMuPDF's combined
speed + table accuracy + rendering + reading order. Benchmarks agree
on that. But production pipelines don't rely on one library either —
they route each page to whichever tool is best at the job at hand,
and fall back to a second tool when the first one comes back empty.
This module implements exactly that pattern using only MIT / BSD /
Apache-2.0 licensed dependencies:

    pypdfium2     -> fast page open/render, quick text probe, images
    pdfminer.six  -> precise character/layout-aware text extraction
    pdfplumber    -> table detection/extraction (built on pdfminer.six)
    pypdf         -> metadata, page count, encryption/structural info

No OCR engine is used. Per the operating rule for this tool: any page
that turns out to be a scanned image or a hand drawing (i.e. it has
no usable embedded text layer) is DETECTED and SKIPPED, not OCR'd.
It's reported back clearly so nothing is silently dropped.

Core capability: the caller can process a PDF `n` pages at a time
(streaming, memory-bounded) or the whole document at once, by setting
`batch_size`. Small/simple PDFs: leave batch_size=None (whole file).
Large PDFs: set batch_size=3..5 so each batch's parser objects are
released before the next batch loads, keeping memory flat regardless
of document length.

Usage
-----
    from pdf_extractor import PDFExtractor

    extractor = PDFExtractor("contract.pdf")

    # Whole document at once
    result = extractor.extract()

    # Stream 3 pages at a time
    for batch in extractor.extract_stream(batch_size=3):
        handle(batch)

    # Command line
    $ python pdf_extractor.py contract.pdf --batch-size 5 --out result.json
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Iterator, Optional

import pdfplumber
import pypdfium2 as pdfium
from pdfminer.high_level import extract_pages
from pdfminer.layout import LTChar, LTImage, LTTextContainer
from pypdf import PdfReader
from pypdf.errors import PdfReadError

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger("pdf_extractor")

# A page is treated as having no usable text layer if the total
# stripped-character count found by every text-capable library is
# below this threshold. Real digital pages clear this easily; scans
# and hand drawings normally yield 0.
MIN_CHARS_FOR_TEXT_PAGE = 5


# --------------------------------------------------------------------------
# Data model
# --------------------------------------------------------------------------

@dataclass
class TableResult:
    page_number: int
    source: str                  # which library produced this table, e.g. "pdfplumber"
    table_index: int
    row_count: int
    col_count: int
    rows: list = field(default_factory=list)


@dataclass
class ImageResult:
    page_number: int
    index: int
    width: int
    height: int
    format: str


@dataclass
class PageResult:
    """Everything every extractor found for this page, labeled by source.

    Nothing is discarded or silently 'picked' here — each library's raw
    output is kept separate so a downstream LLM (or a human) can compare
    and reconcile them itself. `agreement` is a cheap heuristic signal
    (not a verdict) so a consumer can skip full reconciliation on pages
    where every extractor already agrees, and spend more attention only
    on pages that are actually contested.
    """
    page_number: int
    status: str                 # "extracted" | "skipped_scanned_or_drawing" | "error"
    text_by_extractor: dict = field(default_factory=dict)   # {"pdfminer.six": "...", "pypdfium2": "..."}
    char_counts: dict = field(default_factory=dict)         # {"pdfminer.six": 812, "pypdfium2": 809}
    agreement: dict = field(default_factory=dict)           # {"agree": bool, "length_ratio": float}
    tables: list = field(default_factory=list)      # list[TableResult], tagged by source inside each
    images: list = field(default_factory=list)       # list[ImageResult]
    extractors_used: list = field(default_factory=list)
    note: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        return d


@dataclass
class DocumentMeta:
    file_name: str
    page_count: int
    is_encrypted: bool
    metadata: dict = field(default_factory=dict)


# --------------------------------------------------------------------------
# Core engine
# --------------------------------------------------------------------------

class PDFExtractor:
    """Composite extractor: routes each page to the right library and
    skips pages with no extractable text layer (scans / hand drawings)."""

    def __init__(self, file_path: str):
        self.file_path = Path(file_path)
        if not self.file_path.exists():
            raise FileNotFoundError(f"No such file: {file_path}")

        # pypdf: cheap structural/metadata pass, also our page-count source
        try:
            self._pypdf_reader = PdfReader(str(self.file_path))
        except PdfReadError as e:
            raise ValueError(f"Could not open PDF (corrupt or unsupported): {e}")

        self.is_encrypted = self._pypdf_reader.is_encrypted
        self.page_count = len(self._pypdf_reader.pages)

    # ---- metadata -------------------------------------------------------

    def get_metadata(self) -> DocumentMeta:
        raw_meta = {}
        try:
            if self._pypdf_reader.metadata:
                raw_meta = {k.lstrip("/"): str(v) for k, v in self._pypdf_reader.metadata.items()}
        except Exception:
            pass
        return DocumentMeta(
            file_name=self.file_path.name,
            page_count=self.page_count,
            is_encrypted=self.is_encrypted,
            metadata=raw_meta,
        )

    # ---- public API -------------------------------------------------------

    def extract(self, pages: Optional[list[int]] = None, dedupe_identical: bool = False) -> dict:
        """Extract the whole document (or a specific 1-indexed page list) in one call.

        dedupe_identical: when True, if two or more extractors returned
        byte-identical text for a page, collapse them into one entry tagged
        with all agreeing sources instead of repeating the string. This is
        a pure token-cost optimization for whatever consumes the JSON next
        (e.g. an LLM) — it changes nothing about what was extracted, only
        how redundantly it's serialized. Leave False to get every
        extractor's raw output untouched, one field each.
        """
        page_results = list(self._extract_pages(pages or list(range(1, self.page_count + 1))))
        return self._assemble(page_results, dedupe_identical=dedupe_identical)

    def extract_stream(self, batch_size: int = 5, pages: Optional[list[int]] = None,
                        dedupe_identical: bool = False) -> Iterator[dict]:
        """Yield one result dict per batch of `batch_size` pages, releasing
        each batch's resources before moving to the next. Use this for large
        PDFs to keep memory flat."""
        if batch_size < 1:
            raise ValueError("batch_size must be >= 1")

        target_pages = pages or list(range(1, self.page_count + 1))
        for start in range(0, len(target_pages), batch_size):
            chunk = target_pages[start:start + batch_size]
            page_results = list(self._extract_pages(chunk))
            yield self._assemble(page_results, batch_pages=chunk, dedupe_identical=dedupe_identical)

    # ---- internals ----------------------------------------------------

    def _assemble(self, page_results: list[PageResult], batch_pages: Optional[list[int]] = None,
                  dedupe_identical: bool = False) -> dict:
        skipped = [p.page_number for p in page_results if p.status == "skipped_scanned_or_drawing"]
        errored = [p.page_number for p in page_results if p.status == "error"]
        pages_out = [p.to_dict() for p in page_results]
        if dedupe_identical:
            pages_out = [self._dedupe_page(p) for p in pages_out]
        return {
            "file": self.file_path.name,
            "pages_processed": [p.page_number for p in page_results] if batch_pages is None else batch_pages,
            "page_count_total": self.page_count,
            "pages_skipped_scanned_or_drawing": skipped,
            "pages_errored": errored,
            "pages": pages_out,
        }

    @staticmethod
    def _dedupe_page(page: dict) -> dict:
        """Collapse text_by_extractor entries that are byte-identical into
        text_variants: [{"text": ..., "sources": [...]}]. Purely a
        serialization-size optimization; see `extract(dedupe_identical=)`."""
        text_by_extractor = page.get("text_by_extractor") or {}
        groups: dict = {}
        for source, text in text_by_extractor.items():
            groups.setdefault(text, []).append(source)
        page["text_variants"] = [
            {"text": text, "sources": sources} for text, sources in groups.items()
        ]
        del page["text_by_extractor"]
        return page

    def _extract_pages(self, page_numbers: list[int]) -> Iterator[PageResult]:
        """Process a set of 1-indexed page numbers, opening each backend
        scoped to just this call so objects are released afterward."""
        # pdfium: open once per batch, close explicitly (fast, low memory)
        pdfium_doc = pdfium.PdfDocument(str(self.file_path))
        try:
            # pdfplumber: open once per batch too
            with pdfplumber.open(str(self.file_path)) as plumber_doc:
                for page_no in page_numbers:
                    try:
                        yield self._extract_single_page(page_no, pdfium_doc, plumber_doc)
                    except Exception as e:
                        logger.warning(f"Page {page_no}: extraction error: {e}")
                        yield PageResult(page_number=page_no, status="error", note=str(e))
        finally:
            pdfium_doc.close()

    def _extract_single_page(self, page_no: int, pdfium_doc, plumber_doc) -> PageResult:
        """Run every text-capable extractor on this page and keep ALL of
        their raw outputs, labeled by source. Nothing is picked as 'the'
        answer here — that reconciliation is left to whoever consumes this
        JSON (an LLM, or a human), per the ensemble/consensus pattern:
        redundant independent extractions catch more than any single one,
        as long as the consumer can see which source said what."""
        idx = page_no - 1
        extractors_used = []
        text_by_extractor: dict = {}

        # --- pypdfium2: fast native text layer ---
        pdfium_page = pdfium_doc[idx]
        pdfium_text = pdfium_page.get_textpage().get_text_range().strip()
        text_by_extractor["pypdfium2"] = pdfium_text
        if pdfium_text:
            extractors_used.append("pypdfium2")

        # --- pdfminer.six: character/layout-aware text ---
        miner_text = ""
        try:
            miner_text = self._pdfminer_text_for_page(idx).strip()
            text_by_extractor["pdfminer.six"] = miner_text
            if miner_text:
                extractors_used.append("pdfminer.six")
        except Exception as e:
            logger.debug(f"pdfminer failed on page {page_no}: {e}")
            text_by_extractor["pdfminer.six"] = ""

        # --- pdfplumber: its own word/line clustering (independent of pdfminer's) ---
        plumber_page = plumber_doc.pages[idx]
        plumber_text = ""
        try:
            plumber_text = (plumber_page.extract_text() or "").strip()
            text_by_extractor["pdfplumber"] = plumber_text
            if plumber_text:
                extractors_used.append("pdfplumber")
        except Exception as e:
            logger.debug(f"pdfplumber text extraction failed on page {page_no}: {e}")
            text_by_extractor["pdfplumber"] = ""

        char_counts = {name: len(t) for name, t in text_by_extractor.items()}
        max_chars = max(char_counts.values(), default=0)

        # --- Diagnose: no usable text layer from ANY extractor -> scanned image / hand drawing ---
        if max_chars < MIN_CHARS_FOR_TEXT_PAGE:
            return PageResult(
                page_number=page_no,
                status="skipped_scanned_or_drawing",
                text_by_extractor=text_by_extractor,
                char_counts=char_counts,
                extractors_used=extractors_used,
                note="No extractable text layer found by any extractor (likely a "
                     "scanned image or hand drawing). OCR is intentionally not run; "
                     "page left as-is.",
            )

        # Cheap agreement signal: do the non-empty extractors roughly agree on
        # length? This doesn't judge correctness, it just flags contested pages
        # worth a closer look downstream, vs. easy pages where every source
        # already lines up.
        nonzero = [c for c in char_counts.values() if c > 0]
        length_ratio = (min(nonzero) / max(nonzero)) if nonzero else 0.0
        agreement = {
            "agree": length_ratio >= 0.85,
            "length_ratio": round(length_ratio, 3),
        }

        # --- Tables: pdfplumber is the table specialist here ---
        tables: list[TableResult] = []
        try:
            raw_tables = plumber_page.extract_tables()
            for t_idx, raw in enumerate(raw_tables):
                if not raw:
                    continue
                tables.append(TableResult(
                    page_number=page_no,
                    source="pdfplumber",
                    table_index=t_idx,
                    row_count=len(raw),
                    col_count=max((len(r) for r in raw), default=0),
                    rows=raw,
                ))
            if raw_tables:
                extractors_used.append("pdfplumber(tables)")
        except Exception as e:
            logger.debug(f"pdfplumber table extraction failed on page {page_no}: {e}")

        # --- Embedded images via pypdfium2 ---
        images: list[ImageResult] = []
        try:
            for i, obj in enumerate(pdfium_page.get_objects(filter=(pdfium.raw.FPDF_PAGEOBJ_IMAGE,))):
                bitmap = obj.get_bitmap()
                images.append(ImageResult(
                    page_number=page_no,
                    index=i,
                    width=bitmap.width,
                    height=bitmap.height,
                    format="raster",
                ))
            if images:
                extractors_used.append("pypdfium2(images)")
        except Exception as e:
            logger.debug(f"Image extraction failed on page {page_no}: {e}")

        return PageResult(
            page_number=page_no,
            status="extracted",
            text_by_extractor=text_by_extractor,
            char_counts=char_counts,
            agreement=agreement,
            tables=[asdict(t) for t in tables],
            images=[asdict(i) for i in images],
            extractors_used=extractors_used,
        )

    def _pdfminer_text_for_page(self, idx: int) -> str:
        """Run pdfminer.six's layout analysis restricted to a single page index."""
        chunks = []
        for page_layout in extract_pages(str(self.file_path), page_numbers=[idx]):
            for element in page_layout:
                if isinstance(element, LTTextContainer):
                    chunks.append(element.get_text())
        return "".join(chunks)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Composite PDF extractor (no PyMuPDF, no OCR).")
    parser.add_argument("file", help="Path to the PDF file")
    parser.add_argument("--batch-size", type=int, default=0,
                         help="Pages to process at a time (0 = whole document at once)")
    parser.add_argument("--pages", type=str, default=None,
                         help="Comma-separated 1-indexed page numbers to extract, e.g. 1,2,5")
    parser.add_argument("--out", type=str, default=None, help="Write JSON result to this file")
    parser.add_argument("--dedupe-identical", action="store_true",
                         help="Collapse byte-identical text across extractors into one "
                              "entry tagged with all agreeing sources, to cut token/JSON "
                              "size when feeding this to an LLM. Off by default: every "
                              "extractor's raw output is kept separate.")
    args = parser.parse_args()

    extractor = PDFExtractor(args.file)
    meta = extractor.get_metadata()
    logger.info(f"Opened {meta.file_name}: {meta.page_count} pages, encrypted={meta.is_encrypted}")

    page_list = [int(p) for p in args.pages.split(",")] if args.pages else None

    if args.batch_size and args.batch_size > 0:
        all_batches = []
        for batch in extractor.extract_stream(batch_size=args.batch_size, pages=page_list,
                                               dedupe_identical=args.dedupe_identical):
            logger.info(
                f"Batch pages {batch['pages_processed']}: "
                f"skipped={batch['pages_skipped_scanned_or_drawing']} "
                f"errors={batch['pages_errored']}"
            )
            all_batches.append(batch)
        result = {"meta": asdict(meta), "batches": all_batches}
    else:
        doc_result = extractor.extract(pages=page_list, dedupe_identical=args.dedupe_identical)
        result = {"meta": asdict(meta), "result": doc_result}

    output = json.dumps(result, indent=2, ensure_ascii=False)
    if args.out:
        Path(args.out).write_text(output, encoding="utf-8")
        logger.info(f"Wrote result to {args.out}")
    else:
        print(output)


if __name__ == "__main__":
    main()