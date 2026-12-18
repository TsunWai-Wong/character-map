"""Turn an uploaded file into its paragraphs, one per line."""

import io
import re
import zipfile
from collections import Counter
from html.parser import HTMLParser
from pathlib import PurePosixPath
from urllib.parse import unquote
from xml.etree import ElementTree

from charset_normalizer import from_bytes
from pypdf import PdfReader

from src.config import Settings

# A sentence and the spaces after it. Chinese and Japanese put none.
_SENTENCE = re.compile(r".+?(?:[.!?][\"'”’]?\s+|[。！？][」』”’\"]?\s*|$)")
_BROKEN_WORD = re.compile(r"(?<=[^\W\d_])-\n(?=[a-z])")
_BLANK_LINE = re.compile(r"\n\s*\n")
# Chinese and Japanese have no spaces, so each character counts as a word.
_CJK = "぀-ヿ㐀-鿿豈-﫿"
_WORD = re.compile(rf"[{_CJK}]|[^\s{_CJK}]+")
_BLOCK_TAGS = frozenset(
    {"p", "div", "br", "li", "tr", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6"}
)
_SKIPPED_TAGS = frozenset({"head", "script", "style"})


class DocumentError(ValueError):
    """A file the app cannot read. The message is for the user."""


def extract_text(name: str, data: bytes, settings: Settings) -> list[str]:
    """Return a file's paragraphs, in order.

    Args:
        name: The file name. Its extension gives the type.
        data: The file.
        settings: Application settings.

    Returns:
        The paragraphs, none of them blank. A long one is split.

    Raises:
        DocumentError: The file has no text the app can read.
    """
    suffix = PurePosixPath(name).suffix.lower()
    if suffix == ".pdf":
        paragraphs = _join_wrapped(_read_pdf(data, settings))
    elif suffix == ".epub":
        paragraphs = _read_epub(data, settings)
    else:
        text = _decode(data, settings.document_encodings)
        paragraphs = _read_plain(text, suffix == ".md")
    max_chars = settings.document_paragraph_max_chars
    lines = [part for p in paragraphs for part in _split_long(p, max_chars)]
    if not lines:
        raise DocumentError("No text found.")
    return lines


def count_words(text: str) -> int:
    """Count a text's words. A Chinese or Japanese character is one."""
    return len(_WORD.findall(text))


def _decode(data: bytes, encodings: list[str]) -> str:
    """Decode UTF-8, or else the best fit among the encodings."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        best = from_bytes(data, cp_isolation=encodings).best()
    if best is None:
        raise DocumentError("Couldn't read the text. Save it as UTF-8 and try again.")
    return str(best)


def _read_plain(text: str, is_markdown: bool) -> list[str]:
    """Split plain text or Markdown into paragraphs.

    Blank lines end paragraphs. A text without any has one per line. A Markdown
    heading is a paragraph of its own.
    """
    if not _BLANK_LINE.search(text):
        return [" ".join(line.split()) for line in text.splitlines() if line.strip()]
    if is_markdown:
        text = re.sub(r"^#.*$", r"\n\g<0>\n", text, flags=re.MULTILINE)
    return _join_wrapped(text)


def _join_wrapped(text: str) -> list[str]:
    """Join the wrapped lines of each paragraph. Blank lines end paragraphs."""
    return [" ".join(block.split()) for block in _BLANK_LINE.split(text)]


def _split_long(paragraph: str, max_chars: int) -> list[str]:
    """Split a paragraph over max_chars at sentence ends, into the fewest parts.

    A single sentence over the limit stays whole.
    """
    if len(paragraph) <= max_chars:
        return [paragraph] if paragraph else []
    parts = [""]
    for sentence in _SENTENCE.findall(paragraph):
        if parts[-1] and len(parts[-1]) + len(sentence) > max_chars:
            parts.append("")
        parts[-1] += sentence
    return [part.strip() for part in parts]


def _read_pdf(data: bytes, settings: Settings) -> str:
    """Return a PDF's text without page headers, footers and broken words."""
    try:
        pages = [page.extract_text() for page in PdfReader(io.BytesIO(data)).pages]
    except Exception as error:
        # pypdf raises many kinds of errors on a broken file.
        raise DocumentError("This is not a readable PDF.") from error
    chars = sum(len(page.strip()) for page in pages)
    if chars < settings.pdf_min_chars_per_page * len(pages):
        raise DocumentError("No text found. It may be a scan.")
    text = _drop_margins(
        pages, settings.pdf_margin_lines, settings.pdf_margin_min_share
    )
    return _BROKEN_WORD.sub("", text)


def _drop_margins(pages: list[str], margin: int, min_share: float) -> str:
    """Join the pages without the lines that repeat at the top or bottom of most.

    Digits count as the same, so "Page 3" and "Page 4" repeat.

    Args:
        pages: Each page's text.
        margin: How many lines at each end of a page may repeat.
        min_share: The share of the pages a line must be on.

    Returns:
        The text, one line per line of the pages.
    """
    split = [page.splitlines() for page in pages]
    counts = Counter(
        key
        for lines in split
        for key in {_mask_digits(line) for line in lines[:margin] + lines[-margin:]}
    )
    repeated = {
        key
        for key, count in counts.items()
        if key and count >= max(2, min_share * len(pages))
    }
    return "\n".join(
        line
        for lines in split
        for i, line in enumerate(lines)
        if not (
            (i < margin or i >= len(lines) - margin) and _mask_digits(line) in repeated
        )
    )


def _mask_digits(line: str) -> str:
    """Return the line with each number as #, so page numbers compare equal."""
    return re.sub(r"\d+", "#", line.strip())


def _read_epub(data: bytes, settings: Settings) -> list[str]:
    """Return an EPUB's paragraphs in reading order, which its spine gives."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as book:
            unzipped = sum(info.file_size for info in book.infolist())
            if unzipped > settings.epub_max_unzipped_bytes:
                raise DocumentError("This EPUB is too large once unzipped.")
            container = ElementTree.fromstring(book.read("META-INF/container.xml"))
            opf_path = container.findall(".//{*}rootfile")[0].attrib["full-path"]
            opf = ElementTree.fromstring(book.read(opf_path))
            hrefs = {
                item.attrib["id"]: item.attrib["href"]
                for item in opf.iterfind(".//{*}manifest/{*}item")
            }
            folder = PurePosixPath(opf_path).parent
            pages = [
                book.read(str(folder / unquote(hrefs[ref.attrib["idref"]])))
                for ref in opf.iterfind(".//{*}spine/{*}itemref")
            ]
    except (KeyError, IndexError, zipfile.BadZipFile, ElementTree.ParseError) as error:
        raise DocumentError("This is not a readable EPUB.") from error
    parser = _TextParser()
    for page in pages:
        parser.feed(_decode(page, settings.document_encodings))
    parser.close()
    return [" ".join(p.split()) for p in parser.paragraphs if p.strip()]


class _TextParser(HTMLParser):
    """Collect the text of web pages, with a new paragraph at each block tag."""

    def __init__(self) -> None:
        """Start with no text."""
        super().__init__()
        self.paragraphs = [""]
        self._skipping = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        """Start a paragraph, or skip what is not text."""
        if tag in _SKIPPED_TAGS:
            self._skipping += 1
        elif tag in _BLOCK_TAGS:
            self.paragraphs.append("")

    def handle_endtag(self, tag: str) -> None:
        """End a paragraph, or what was skipped."""
        if tag in _SKIPPED_TAGS:
            self._skipping = max(self._skipping - 1, 0)
        elif tag in _BLOCK_TAGS:
            self.paragraphs.append("")

    def handle_data(self, data: str) -> None:
        """Add text to the paragraph."""
        if not self._skipping:
            self.paragraphs[-1] += data
