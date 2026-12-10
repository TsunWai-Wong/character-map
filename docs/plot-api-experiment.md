# Experiment: free APIs for detailed movie and episode plots

Date: 2026-12-09

## Question

Is there a free API that returns a detailed plot for a movie or for a single TV episode?
"Detailed" means a full synopsis, not a one-line logline.

Signals used:
- About 300+ words of plot for a movie.
- A real summary (not a teaser) for a single episode.
- No paid key, and callable from code.

## Verdict

**Promising.** Wikipedia's free API gives a detailed plot for every movie tested (526–689 words, ending included) and for most episodes.
Fandom wikis give even longer scene-by-scene recaps, but only when a fan wiki exists and is filled in.
TVMaze gives only a one-line teaser.
TMDB and OMDb need a key (both return `401` without one), so they were not tested.

## What was tested

Sources (all keyless):
- **Wikipedia article**: the "Plot" section of the movie's or episode's own article.
- **Wikipedia episode table**: the `ShortSummary` field of the episode table on the season page, list page or main show page.
- **Fandom**: the show's or film's fan wiki, through its MediaWiki API. The wiki address is guessed from the title.
- **TVMaze**: the episode `summary` field. TV only.

Cases:
- Movies: Inception (2010), Parasite (2019), Sinners (2025), The Vast of Night (2019, indie).
- Episodes: Breaking Bad 5×14 "Ozymandias", Severance 1×1 "Good News About Hell", Stranger Things 1×1 "The Vanishing of Will Byers", Shrinking 1×3 "Fifteen Minutes" (a less-covered show).

## Results

Plot length in words:

| Case | Wikipedia article | Wikipedia episode table | Fandom | TVMaze |
|---|---|---|---|---|
| Inception | **678** | n/a | 825 | n/a |
| Parasite | **689** | n/a | no wiki | n/a |
| Sinners | **651** | n/a | 1,630 | n/a |
| The Vast of Night | **526** | n/a | no wiki | n/a |
| Breaking Bad 5×14 | **394** | 208 | 2,159 | 6 |
| Severance 1×1 | **576** | 149 | 3,390 | 19 |
| Stranger Things 1×1 | **330** | 179 | 1,468 | 25 |
| Shrinking 1×3 | no article | **107** | 25 (stub, "TBA") | 24 |

Calls per lookup:
- Wikipedia article: 2 (search + extract).
- Wikipedia episode table: 1–5, depending on where the table lives.
- Fandom: 2–3 when the wiki address is guessed right.
- TVMaze: 2 (show search + episode by number).

Every output was read by hand. All were the right page, and the plots matched the titles.

## Examples

**Breaking Bad, "Ozymandias"**

- TVMaze (6 words): "Everyone copes with radically changed circumstances."
- Wikipedia episode table (208 words): "…Walt begs Jack not to kill Hank, offering Jack $80 million in exchange for Hank's life. Nonetheless, Jack executes Hank…"
- Fandom (2,159 words): Teaser plus Act I–IV, scene by scene.

**Shrinking, 1×3**

- Fandom: the official one-line teaser plus "TBA".
- Wikipedia episode table (107 words): "Jimmy allows Sean to stay with him and Alice, since Sean's parents kicked him out… Paul… chastises Jimmy for moving a patient into his home…"

## Problems found

- **Wikipedia rate limit.** The first run hit `429 Too Many Requests` after about 25 calls.
  Per the [Wikimedia rate limits page](https://www.mediawiki.org/wiki/Wikimedia_APIs/Rate_limits), the limits are per minute and cover both the Action and REST APIs:
  - Unidentified clients (no contact info in the User-Agent): 10 requests/min.
  - Clients with a compliant User-Agent (an app name plus a contact URL or email): 200 requests/min.
  - Authenticated new users: 200 requests/min. Established editors: 2,000 requests/min.
  - On a 429, respect `Retry-After`. Without it, wait at least 5 seconds or back off exponentially.
- **Episode tables live in different places.** It can be a season page ("Breaking Bad season 5"), a "List of … episodes" page, or the main show article ("Severance (TV series)"). Finding the table took up to 5 calls.
- **Title matching is fragile.**
  - The search for "Fifteen Minutes" found an article about something else. A check that the show name appears in the article's lead caught it.
  - The test case itself first had the wrong episode title. Looking episodes up by season and number (for example through TVMaze) is safer than by title.
- **Fandom.**
  - There is no lookup from a show to its wiki. Guessing `severance.fandom.com` hit an unrelated wiki; the real one is `severance-tv.fandom.com`. Requiring a matching page title fixed it.
  - There was no wiki for Parasite or The Vast of Night.
  - Some pages are stubs ("TBA").
  - Image captions leak into the extracted text.
  - Text is fan-written and uneven; some pages copy Wikipedia.
- **Spoilers.** Wikipedia and Fandom tell the whole story, including the ending. TVMaze gives a spoiler-free teaser. The product has to choose which it wants.
- **Licensing.** Wikipedia text is CC BY-SA, so displaying it needs attribution. Fandom and TVMaze are believed to use CC BY-SA too, but this was not verified.

## Not tested

- **TMDB**: free key. Its `overview` field is a short blurb for movies and episodes.
- **OMDb**: free key, 1,000 calls/day. `plot=full` returns one longer paragraph.

Neither is expected to give a full synopsis.

## What building it would take

- A `get_plot` tool with this lookup order:
  - Movie: Wikipedia article "Plot" section.
  - Episode: map show + season/episode to the episode title (TVMaze), then:
    1. the episode's own Wikipedia article,
    2. the Wikipedia episode table `ShortSummary`,
    3. Fandom (optional),
    4. the TVMaze teaser as a last resort.
- A compliant User-Agent with the app's contact URL, plus a response cache. Plots rarely change.
- A source link in the UI for attribution.
- A rule for spoilers.

## Cost

- About 150 HTTP calls in total, all free. No paid calls and no keys used.
- Final run: 60 calls, 49 succeeded and 11 failed. All 11 failures were Fandom `404`s on guessed wiki addresses that do not exist, not outages.
- An earlier run had about 11 Wikipedia `429`s before pacing was added.
- About 20 minutes end to end.

## Files

The harness and raw results live in a temporary scratchpad and may be cleared on reboot:
- Harness: `/private/tmp/claude-501/s/191864639582/scratchpad/plot_harness.py`
- Raw results (one JSON line per case and source): `/private/tmp/claude-501/s/191864639582/scratchpad/results.jsonl`
- Full plot texts: `/private/tmp/claude-501/s/191864639582/scratchpad/plots/`
