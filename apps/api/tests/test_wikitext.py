"""Tests for reading MediaWiki source text."""

from src.services.wikitext import (
    clean_wikitext,
    find_templates,
    find_transclusions,
    read_cast,
    read_section,
    split_sections,
)

_PAGE = """{{Infobox film|name = Test}}
'''Test''' is a film.
== Production ==
Made in 2020.
== Plot ==
A [[thief]] enters dreams.
=== Ending ===
The top spins.
== Overview ==
An overview.
== Reception ==
Liked.
"""


def test_clean_keeps_link_labels() -> None:
    """Links keep their label, and plain links keep their target."""
    text = "[[Walter White|Walt]] meets [[Jesse Pinkman]]."
    assert clean_wikitext(text) == "Walt meets Jesse Pinkman."


def test_clean_drops_markup() -> None:
    """Refs, nested templates, files, comments and bold go. Entities decode."""
    text = (
        "'''Walt'''<ref name=a>{{cite web|url=x|title={{nowrap|y}}}}</ref> "
        "cooks<ref name=a/> &amp; sells.<!-- note -->"
        "[[File:Car.jpg|thumb|A [[car]] wash]]{{efn|A note.}}"
    )
    assert clean_wikitext(text) == "Walt cooks & sells."


def test_clean_keeps_paragraphs() -> None:
    """Paragraphs stay apart, but extra blank lines and spaces go."""
    text = "One   two.\n\n\n\nThree [https://example.test four]."
    assert clean_wikitext(text) == "One two.\n\nThree four."


def test_split_sections_reads_levels() -> None:
    """The lead comes first, then each heading with its level."""
    sections = split_sections(_PAGE)
    assert [(s.level, s.heading) for s in sections] == [
        (0, ""),
        (2, "Production"),
        (2, "Plot"),
        (3, "Ending"),
        (2, "Overview"),
        (2, "Reception"),
    ]
    assert sections[1].body.strip() == "Made in 2020."


def test_read_section_adds_subsections() -> None:
    """A section's body runs through its subsections, up to the next peer."""
    section = read_section(_PAGE, ["Plot"])
    assert section is not None
    assert clean_wikitext(section.body) == (
        "A thief enters dreams.\n\nEnding\nThe top spins."
    )


def test_read_section_prefers_earlier_names() -> None:
    """The first name the page has wins, even if a later one comes first."""
    section = read_section(_PAGE, ["Overview", "Plot"])
    assert section is not None and section.heading == "Overview"
    section = read_section(_PAGE, ["Synopsis", "plot"])
    assert section is not None and section.heading == "Plot"
    assert read_section(_PAGE, ["Synopsis"]) is None


def test_find_templates_reads_nested_params() -> None:
    """Templates inside others are found, and nested pipes do not split."""
    text = """{{Episode table |episodes =
{{Episode list/sublist|Show season 1
 |EpisodeNumber = 1
 |Title = [[Pilot (Show)|Pilot]]
 |ShortSummary = Walt {{efn|a|b}} cooks.
}}
{{Episode list |EpisodeNumber = 2 |Title = Two}}
}}
{{Episode table/part|c=1}}"""
    found = find_templates(text, ["Episode list", "Episode list/sublist"])
    assert found == [
        {
            "EpisodeNumber": "1",
            "Title": "[[Pilot (Show)|Pilot]]",
            "ShortSummary": "Walt {{efn|a|b}} cooks.",
        },
        {"EpisodeNumber": "2", "Title": "Two"},
    ]


def test_find_transclusions() -> None:
    """Only whole-page pulls, written with a colon, are found."""
    text = "{{:Friends season 1}}\n{{Main|List of episodes}}\n{{ : Friends season 2 }}"
    assert find_transclusions(text) == ["Friends season 1", "Friends season 2"]


def test_read_cast_finds_names_and_actors() -> None:
    """A name stops before its description. Actors without a link are left out."""
    text = """Opening line.
* [[Song Kang-ho]] as Kim Ki-taek ({{Korean|x}}), the father
* '''[[Jo Yeo-jeong|Cho Yeo-jeong]]''' as [[Yeon-gyo]]: the mother
* [[Heath Ledger]] as the Joker – a criminal
* [[Karen Maruyama]] as Gawker after Butch's accident
* Extra as Waiter
"""
    assert read_cast(text) == {
        "Kim Ki-taek": "Song Kang-ho",
        "Yeon-gyo": "Jo Yeo-jeong",
        "the Joker": "Heath Ledger",
        "Gawker": "Karen Maruyama",
    }
