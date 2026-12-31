# Movie and series data

One read-only tool, built in `src/tools/`. It returns `ToolResult` JSON:
`items`, `sources_used`, `warnings`, and `error` (set only when every
source failed).

## `find_plot`

1. **Wikipedia article.** Search with the `wikipedia_search_filters` filter
   for the kind, such as `hastemplate:"Infobox television"`. Without it,
   "Breaking Bad TV series" finds "List of Breaking Bad episodes" first. The
   top hit can still be another title: "Dark" finds "Dark Shadows". So the
   first `wikipedia_search_limit` hits are checked for the exact title, with
   or without an ending such as "(TV series)". If several have it, the longest
   article wins, as it is mostly the best known: "Drive" is the 2011 film, not
   the 2019 one. If none has it, the top hit is used, so "Se7en" still finds
   "Seven (1995 film)".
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

## Character photos

Not a tool: the model never sees a photo's URL. After each reply, the server
looks up the characters the agent added, and those it named in an
`add_photos` block (`CharacterService.find_photos`). It sends their photos as
one change. The title is the one in the chat's last `find_plot` call.

1. **Fandom, exact titles.** One request covers the whole cast. Redirects are
   followed, so "Saul Goodman" finds the "Jimmy McGill" page. A page that only
   lists others, such as "Cobb (disambiguation)", is skipped (see
   `fandom_skip_categories`).
2. **Fandom, search.** Only for the names still missing, one request each. A
   hit must be in a character category (see `fandom_character_categories`) and
   match the asked name. Without these checks, "Saul" returns a photo of
   "Saul's House".
3. **TVmaze (series only).** The show's main cast, for the names still
   missing. TVmaze has no movies.
4. **Wikipedia (movies only).** The article is found as in `find_plot`. Its cast
   list says who plays whom, as in "Song Kang-ho as Kim Ki-taek". One more
   request gets the actors' photos.
5. **TMDB (movies only).** The movie's cast, with more of the small roles. It is
   off without `TMDB_ACCESS_TOKEN`.

Wikipedia and TMDB show the actor, not the character. So an animated movie skips
both, as its actors only lend their voices. Photos from Fandom and Wikipedia are
scaled down to `photo_size_px`, because originals can take megabytes.

The app does not credit photos yet. Before it goes public, Wikipedia's need their
author and license, and TMDB asks for its logo and a notice.

## Fandom wiki names

Fandom has no open cross-wiki search; it is behind a bot check. So the model
must name the wiki in `find_plot`'s `fandom_wiki`. The title alone is not enough:
"The Empire Strikes Back" is on `starwars`. If that wiki does not exist, photos
try the title ("Breaking Bad" → `breakingbad`), then the title without "The", as
"The Matrix" is on `matrix`. Fandom redirects moved wikis, such as `sherlock` to
`bakerstreet`.

## Rate limits

Wikipedia answers bursts with HTTP 429 and `Retry-After: 3`, and asks
clients to name themselves with a contact in `APP_USER_AGENT`.

When their search is busy, Wikipedia and Fandom send an error with HTTP 200. The
codes in `http_retry_codes` are retried like a 429.
