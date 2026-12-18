"""Tests that each file type becomes its paragraphs, one per line."""

import io
import zipfile
from typing import Any

import pytest
from pypdf import PdfWriter

from src.config import TokenFactors
from src.services.document_text import (
    DocumentError,
    _drop_margins,
    check_size,
    count_words,
    estimate_tokens,
    extract_text,
    number_lines,
    split_lines,
)
from tests.fakes import make_settings


def _extract(name: str, data: bytes, **overrides: Any) -> list[str]:
    """Extract a file's lines with the settings in config.toml and overrides."""
    return extract_text(name, data, make_settings(**overrides))


def test_txt_joins_wrapped_lines() -> None:
    """Blank lines end paragraphs, and a BOM is dropped."""
    text = "﻿It was a bright\ncold day.\r\n\r\nThe clocks\n  were striking.\n"

    assert _extract("a.txt", text.encode()) == [
        "It was a bright cold day.",
        "The clocks were striking.",
    ]


def test_txt_without_blank_lines_has_a_paragraph_per_line() -> None:
    """A text with no blank line has one paragraph on each line."""
    assert _extract("a.txt", "　　他走了。\n　　她留下。\n".encode()) == [
        "他走了。",
        "她留下。",
    ]


def test_markdown_heading_is_its_own_line() -> None:
    """A heading stays apart from the text under it."""
    text = "# Part one\nIt began\nquietly.\n\nThen it ended."

    assert _extract("a.md", text.encode()) == [
        "# Part one",
        "It began quietly.",
        "Then it ended.",
    ]


@pytest.mark.parametrize(
    ("text", "encoding"),
    [
        ("“Ma’am,” said the café owner, “your crème brûlée is ready.” " * 20, "cp1252"),
        ("她推開門，看見母親坐在窗邊，手裡拿著一封舊信。" * 20, "big5"),
        ("It was a bright cold day in April. " * 20, "utf-16"),
    ],
)
def test_other_encodings_are_read(text: str, encoding: str) -> None:
    """Text that is not UTF-8 is decoded as the encoding that fits."""
    assert _extract("a.txt", text.encode(encoding)) == [text.strip()]


def test_empty_file_is_refused() -> None:
    """A file with no text says so."""
    with pytest.raises(DocumentError, match="No text found"):
        _extract("a.txt", b"\n \n")


def test_long_paragraph_splits_at_sentence_ends() -> None:
    """Each part is as long as fits, and nothing is lost."""
    paragraph = " ".join(f"Sentence {n} ends here." for n in range(10))

    lines = _extract("a.txt", paragraph.encode(), document_paragraph_max_chars=60)

    assert lines[0] == "Sentence 0 ends here. Sentence 1 ends here."
    assert all(len(line) <= 60 for line in lines)
    assert " ".join(lines) == paragraph


def _make_epub(chapters: dict[str, str], spine: list[str]) -> bytes:
    """Zip an EPUB with these chapters, in this reading order."""
    items = "".join(f'<item id="{n}" href="{n}.xhtml"/>' for n in chapters)
    refs = "".join(f'<itemref idref="{n}"/>' for n in spine)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as book:
        book.writestr(
            "META-INF/container.xml",
            '<container xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="OEBPS/book.opf"/></rootfiles>'
            "</container>",
        )
        book.writestr(
            "OEBPS/book.opf",
            '<package xmlns="http://www.idpf.org/2007/opf">'
            f"<manifest>{items}</manifest><spine>{refs}</spine></package>",
        )
        for name, body in chapters.items():
            book.writestr(
                f"OEBPS/{name}.xhtml",
                f"<html><head><title>{name}</title></head><body>{body}</body></html>",
            )
    return buffer.getvalue()


def test_epub_follows_its_spine() -> None:
    """Chapters come in reading order, one line per block, without the head."""
    book = _make_epub(
        {
            "two": "<p>Second.</p>",
            "one": "<h1>One</h1><p>First &amp; <i>best</i>.</p>",
        },
        ["one", "two"],
    )

    assert _extract("b.epub", book) == ["One", "First & best.", "Second."]


def test_epub_too_large_or_broken_is_refused() -> None:
    """A zip bomb and a file that is no EPUB are refused."""
    book = _make_epub({"one": "<p>First.</p>"}, ["one"])

    with pytest.raises(DocumentError, match="too large"):
        _extract("b.epub", book, epub_max_unzipped_bytes=10)
    with pytest.raises(DocumentError, match="not a readable EPUB"):
        _extract("b.epub", b"not a zip")


def test_margins_repeated_on_most_pages_are_dropped() -> None:
    """A running title and page numbers go. A line on one page stays."""
    pages = [
        "THE BOOK\nIt was dark.\nPage 1",
        "THE BOOK\nShe left.\nPage 2",
        "Preface\nThey met.\nPage 3",
    ]

    assert _drop_margins(pages, 1, 0.5) == "It was dark.\nShe left.\nPreface\nThey met."


def _make_pdf(pages: list[list[str]]) -> bytes:
    """Write a PDF whose pages show these lines, in Helvetica."""
    kids = " ".join(f"{4 + 2 * i} 0 R" for i in range(len(pages)))
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for i, lines in enumerate(pages):
        shown = " ".join(f"({line}) Tj 0 -14 Td" for line in lines)
        content = f"BT /F1 12 Tf 72 720 Td {shown} ET"
        objects += [
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {5 + 2 * i} 0 R >>",
            f"<< /Length {len(content)} >>\nstream\n{content}\nendstream",
        ]
    pdf = "%PDF-1.4\n"
    offsets = []
    for number, body in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf += f"{number} 0 obj\n{body}\nendobj\n"
    table = "".join(f"{offset:010} 00000 n \n" for offset in offsets)
    pdf += (
        f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n{table}"
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{len(pdf)}\n%%EOF\n"
    )
    return pdf.encode("latin-1")


def test_pdf_loses_its_margins_and_broken_words() -> None:
    """The text runs on across pages, without the title, numbers or hyphens."""
    pdf = _make_pdf(
        [
            ["The Title", "It was the begin-", "ning of the end.", "Page 1"],
            ["The Title", "Then they left.", "Page 2"],
        ]
    )

    lines = _extract("s.pdf", pdf, pdf_margin_lines=1, pdf_min_chars_per_page=10)

    assert lines == ["It was the beginning of the end. Then they left."]


def test_pdf_without_text_is_taken_for_a_scan() -> None:
    """Blank pages say the PDF may be a scan. A broken file says it is unreadable."""
    writer = PdfWriter()
    writer.add_blank_page(612, 792)
    buffer = io.BytesIO()
    writer.write(buffer)

    with pytest.raises(DocumentError, match="It may be a scan"):
        _extract("s.pdf", buffer.getvalue())
    with pytest.raises(DocumentError, match="not a readable PDF"):
        _extract("s.pdf", b"not a pdf")


def test_words_count_each_chinese_character() -> None:
    """Spaces split words, and Chinese has none."""
    assert count_words("Hello there, world.") == 3
    assert count_words("他走了 then he came back") == 7


def test_tokens_are_estimated_by_script_and_line() -> None:
    """Each script has its own cost a character, and each line costs its number."""
    factors = TokenFactors(latin=0.25, dense=0.9, other=0.5, line=6)
    lines = ["a" * 40, "я" * 40, "你" * 40, "한" * 40, "ก" * 40, "。" * 40]

    # Latin 10, Cyrillic 10, Chinese 36, Korean 36, Thai 20, punctuation 36,
    # and six lines at 6.
    assert estimate_tokens(lines, factors) == 10 + 10 + 36 + 36 + 20 + 36 + 36
    assert estimate_tokens([], factors) == 0


def _count_never(text: str) -> int:
    """Fail if a model is asked to count."""
    raise AssertionError("The estimate should have decided.")


def test_lines_are_numbered_for_the_reader() -> None:
    """Each line follows its number, from 1."""
    assert number_lines(["One.", "Two."]) == "1| One.\n2| Two."


def test_size_is_decided_by_the_estimate_away_from_the_limit() -> None:
    """The same length passes in English and not in Chinese, and nothing counts."""
    settings = make_settings(document_max_tokens=1000)
    english = ["word " * 600]
    chinese = ["字" * 3000]

    check_size(english, settings, _count_never)
    with pytest.raises(DocumentError) as error:
        check_size(chinese, settings, _count_never)

    assert str(error.value) == (
        "This document is too long: about 3,000 tokens; the limit is 1,000."
    )


def test_size_near_the_limit_is_counted() -> None:
    """The count decides on either side, and is of the lines as the reader gets them."""
    settings = make_settings(document_max_tokens=10000)
    lines = ["a" * 44000]  # An estimate of 11,006: over, but within the band.
    asked: list[str] = []

    def count(text: str) -> int:
        asked.append(text)
        return 9000

    check_size(lines, settings, count)

    assert asked == [number_lines(lines)]
    with pytest.raises(DocumentError) as error:
        check_size(lines, settings, lambda text: 12000)
    assert str(error.value) == (
        "This document is too long: about 12,000 tokens; the limit is 10,000."
    )


def test_size_falls_back_to_the_estimate_when_nothing_counts() -> None:
    """With no count, the estimate decides, even near the limit."""
    settings = make_settings(document_max_tokens=10000)

    with pytest.raises(DocumentError):
        check_size(["a" * 44000], settings, lambda text: None)
    check_size(["a" * 36000], settings, lambda text: None)


def test_lines_are_numbered_from_any_start() -> None:
    """A part keeps the numbers its lines have in the whole document."""
    assert number_lines(["Three.", "Four."], 3) == "3| Three.\n4| Four."


def test_document_is_cut_into_parts_between_lines() -> None:
    """Parts hold about the most tokens, and a line over it is a part of its own."""
    factors = TokenFactors(latin=0.25, dense=0.9, other=0.45, line=6)
    line = "a" * 40  # 16 tokens.

    assert split_lines([], factors, 40) == []
    assert split_lines([line] * 5, factors, 1000) == [(0, 5)]
    assert split_lines([line] * 5, factors, 40) == [(0, 2), (2, 4), (4, 5)]
    assert split_lines([line, "b" * 400, line], factors, 40) == [(0, 1), (1, 2), (2, 3)]
