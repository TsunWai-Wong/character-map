"""Read MediaWiki source text: sections, template params and plain text."""

import html
import re
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Section:
    """A heading and the source text under it, up to the next heading."""

    # 0 for the lead before the first heading.
    level: int
    heading: str
    body: str


def split_sections(wikitext: str) -> list[Section]:
    """Split a page at every heading.

    Args:
        wikitext: The page's source text.

    Returns:
        The lead, then one section per heading, in page order. Headings are
        plain text.
    """
    text = re.sub(r"<!--.*?-->", "", wikitext, flags=re.S)
    headings = list(re.finditer(r"^(={1,6})\s*(.+?)\s*\1\s*$", text, re.M))
    ends = [match.start() for match in headings[1:]] + [len(text)]
    lead_end = headings[0].start() if headings else len(text)
    sections = [Section(0, "", text[:lead_end])]
    for match, end in zip(headings, ends):
        heading = clean_wikitext(match.group(2))
        sections.append(Section(len(match.group(1)), heading, text[match.end() : end]))
    return sections


def read_section(wikitext: str, names: Iterable[str]) -> Section | None:
    """Find a section by heading, with its subsections.

    Args:
        wikitext: The page's source text.
        names: The headings to look for, best first. Case is ignored.

    Returns:
        The section with the first name that the page has, with each
        subsection's heading and text added to the body. None if no heading
        matches.
    """
    sections = split_sections(wikitext)
    for name in names:
        for index, section in enumerate(sections):
            if not section.level or section.heading.casefold() != name.casefold():
                continue
            parts = [section.body]
            for sub in sections[index + 1 :]:
                if sub.level <= section.level:
                    break
                parts.append(f"\n{sub.heading}{sub.body}")
            return Section(section.level, section.heading, "".join(parts))
    return None


def find_templates(wikitext: str, names: Iterable[str]) -> list[dict[str, str]]:
    """Find every use of some templates and read their named params.

    Templates nested inside others are found too.

    Args:
        wikitext: The source text.
        names: The template names, such as "Episode list". Case is ignored.

    Returns:
        Each use's params, in page order. Values are raw source text.
    """
    choices = "|".join(re.escape(name) for name in names)
    start = re.compile(rf"\{{\{{\s*(?:{choices})\s*(?=[|}}])", re.I)
    return [
        _split_params(_read_until_close(wikitext, match.end()))
        for match in start.finditer(wikitext)
    ]


def find_transclusions(wikitext: str) -> list[str]:
    """Return the pages a text pulls in whole, as in {{:Friends season 1}}.

    Args:
        wikitext: The source text.

    Returns:
        The page titles, in order.
    """
    return re.findall(r"\{\{\s*:\s*([^{}|]+?)\s*\}\}", wikitext)


def read_cast(wikitext: str) -> dict[str, str]:
    """Read who plays whom from a cast list.

    Args:
        wikitext: The list's source text, with lines such as
            "* [[Song Kang-ho]] as Kim Ki-taek, the father".

    Returns:
        The title of each actor's article, by character. Actors without an
        article are left out.
    """
    # A name ends at punctuation, or where a description starts in lowercase.
    name_end = r"[,:;(]|\s(?=[a-z–—-])"
    lines = re.findall(r"^\*+[\s']*\[\[([^\[\]|]+).*?\bas\s+(.+)$", wikitext, re.M)
    return {
        re.split(name_end, clean_wikitext(role))[0].strip(): actor
        for actor, role in lines
    }


def clean_wikitext(wikitext: str) -> str:
    """Turn source text into the plain text a reader sees.

    Templates, references, tables, files and markup are dropped. Links keep
    their label.

    Args:
        wikitext: The source text.

    Returns:
        The text, with paragraphs kept and spaces collapsed.
    """
    text = re.sub(r"<!--.*?-->", "", wikitext, flags=re.S)
    text = re.sub(r"<ref[^>]*/>", "", text, flags=re.I)
    text = re.sub(r"<ref[^>]*>.*?</ref>", "", text, flags=re.S | re.I)
    text = re.sub(r"<br\s*/?>", " ", text, flags=re.I)
    text = _drop_nested(text, r"\{\{[^{}]*\}\}")
    text = _drop_nested(text, r"\{\|(?:(?!\{\|).)*?\|\}", re.S)
    previous = None
    while previous != text:
        previous = text
        text = re.sub(r"\[\[(?:File|Image|Category):[^\[\]]*\]\]", "", text, flags=re.I)
        text = re.sub(r"\[\[([^\[\]|]*)\|([^\[\]]*)\]\]", r"\2", text)
        text = re.sub(r"\[\[([^\[\]|]*)\]\]", r"\1", text)
    text = re.sub(r"\[(?:https?:)?//[^\s\]]+\s*([^\]]*)\]", r"\1", text)
    text = re.sub(r"^=+\s*(.*?)\s*=+\s*$", r"\1", text, flags=re.M)
    text = re.sub(r"'{2,}|__[A-Z]+__|<[^>]+>", "", text)
    lines = (" ".join(line.split()) for line in html.unescape(text).splitlines())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _drop_nested(text: str, pattern: str, flags: int = 0) -> str:
    """Remove a nestable construct, innermost first, until none is left.

    Args:
        text: The source text.
        pattern: Matches one construct with no other inside it.
        flags: Regex flags for the pattern.

    Returns:
        The text without it.
    """
    previous = None
    while previous != text:
        previous = text
        text = re.sub(pattern, "", text, flags=flags)
    return text


def _read_until_close(wikitext: str, start: int) -> str:
    """Return a template's inside, from after its name to its closing braces.

    Args:
        wikitext: The source text.
        start: Where the inside starts.

    Returns:
        The inside. Runs to the end of the text if the braces never close.
    """
    depth = 1
    index = start
    while index < len(wikitext):
        pair = wikitext[index : index + 2]
        if pair == "{{":
            depth += 1
        elif pair == "}}":
            depth -= 1
            if not depth:
                return wikitext[start:index]
        else:
            index += 1
            continue
        index += 2
    return wikitext[start:]


def _split_params(inside: str) -> dict[str, str]:
    """Read a template's named params, skipping pipes in nested markup.

    Args:
        inside: The template's inside, starting at its first pipe.

    Returns:
        Each named param's raw value. Unnamed params are left out.
    """
    parts = []
    depth = 0
    last = 0
    index = 0
    while index < len(inside):
        pair = inside[index : index + 2]
        if pair in ("{{", "[["):
            depth += 1
            index += 2
            continue
        if pair in ("}}", "]]"):
            depth -= 1
            index += 2
            continue
        if inside[index] == "|" and not depth:
            parts.append(inside[last:index])
            last = index + 1
        index += 1
    parts.append(inside[last:])
    params = {}
    for part in parts:
        name, equals, value = part.partition("=")
        if equals:
            params[name.strip()] = value.strip()
    return params
