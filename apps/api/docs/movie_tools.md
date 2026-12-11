# Movie and series tools

Two read-only tools, built in `src/tools/`. Each returns `ToolResult` JSON:
`items`, `sources_used`, `warnings`, and `error` (set only when every
source failed).

## `find_plot`

1. **Wikipedia article.** Search with the `wikipedia_search_filters` filter
   for the kind, such as `hastemplate:"Infobox television"`. Without it,
   "Breaking Bad TV series" finds "List of Breaking Bad episodes" first.
2. **Plot section.** Take the first of `plot_section_names` that the page
   has. Articles vary: "Plot" for films, "Premise" for most series,
   "Overview" (Stranger Things), "Season synopses" (The Office).
3. **Cast list.** Take the first of `cast_section_names` that the article
   has, with its subsections. Plots keep to 400–700 words, so side
   characters are often named only here. It comes right after the plot, so
   a cut in the tool's output hits the episodes first.
4. **Fandom fallback.** If Wikipedia has no plot section, search the Fandom
   wiki. Fandom's exact titles are often disambiguation pages, so this
   searches instead of looking up the title.
5. **Episode table (series only).** The infobox's `list_episodes` names the
   list page. A miniseries has none, so its own article is used. In the
   list page's top-level "Episodes" section, each "Season N" or "Series N"
   heading starts a season. Other headings, such as "Special (2016)", are
   skipped, as is anything outside "Episodes", such as minisodes under
   "Other media". A season either holds `{{Episode list}}` templates or
   pulls in its season page, as in `{{:Friends season 1}}`. That page holds
   the summaries (`ShortSummary`).

`plot_seasons_max` and `plot_episodes_max` bound the calls and the output.
Asking for a season range avoids both limits.

## `find_character_photos`

1. **Fandom, exact title.** Redirects are followed, so "Saul Goodman" finds
   the "Jimmy McGill" page.
2. **Fandom, search.** A search hit must be in a character category (see
   `fandom_character_categories`) and match the asked name. Without these
   checks, "Saul" returns a photo of "Saul's House".
3. **TVmaze (series only).** The show's main cast, fetched once per call.
   TVmaze has no movies.

## Fandom wiki names

Fandom has no open cross-wiki search; it is behind a bot check. The wiki is
guessed from the title ("Breaking Bad" → `breakingbad`). Fandom redirects
moved wikis, such as `sherlock` to `bakerstreet`. When the guess is wrong,
the tool's caller passes `fandom_wiki`.

## Rate limits

Wikipedia answers bursts with HTTP 429 and `Retry-After: 3`, and asks
clients to name themselves with a contact in `APP_USER_AGENT`.
