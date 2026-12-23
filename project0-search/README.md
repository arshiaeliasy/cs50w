# Project 0 — Search (Google front-end clone)

A static, dependency-free front end for **Google Search**, **Google Image Search**, and
**Google Advanced Search**, built with plain HTML5 and a single shared CSS file.

This is Project 0 of CS50's *Web Programming with Python and JavaScript*. The forms submit
real GET requests to Google's own servers, so the searches you perform are genuine.

## What it does

| Page | Purpose |
| --- | --- |
| `index.html` | Google Search: centred, rounded search bar with a **Google Search** button and an **I'm Feeling Lucky** button. |
| `images.html` | Google Image Search: the same search bar, submitting to Google's image results. |
| `advanced.html` | Google Advanced Search: four stacked, left-aligned fields plus a blue **Advanced Search** button. |

No JavaScript, no build step, no server-side code — just three pages and one stylesheet.

## How to open / run it

**Option 1 — open the file directly.** Double-click `index.html`, or drag it into a browser.

**Option 2 — serve it locally** (recommended, mirrors how a grader will view it):

```sh
# from the project folder
python -m http.server 8000
```

Then visit <http://localhost:8000/>.

Any static server works (`python -m http.server`, `npx serve`, VS Code Live Server, …).

## How the forms work

Every form uses `method="get"`, so the inputs are appended to the destination URL as a query
string — exactly how Google's own search forms behave.

| Form | `action` | Parameters sent |
| --- | --- | --- |
| Google Search | `https://www.google.com/search` | `q` |
| I'm Feeling Lucky | `https://www.google.com/search` | `q` and `btnI` |
| Image Search | `https://www.google.com/search` | `q` and `tbm=isch` |
| Advanced Search | `https://www.google.com/search` | `as_q`, `as_epq`, `as_oq`, `as_eq` |

* `q` — the search query.
* `btnI` — a submit button carrying this `name` adds a `btnI` parameter to the query string,
  which is what Google reads to jump straight to the first result instead of the results list.
  This mirrors Google's own homepage, where the "I'm Feeling Lucky" button is exactly
  `<input name="btnI" type="submit" value="I'm Feeling Lucky">`.
* `tbm=isch` — a hidden input that switches Google to Image Search results.
* `as_q` — all these words · `as_epq` — this exact word or phrase ·
  `as_oq` — any of these words · `as_eq` — none of these words.

## Spec checklist

| # | Spec requirement | Where it is implemented |
| --- | --- | --- |
| 1 | At least three pages; regular search must be `index.html` | [index.html](index.html), [images.html](images.html), [advanced.html](advanced.html) |
| 2 | Upper-right links to Image Search and Advanced Search on the main page | [index.html](index.html) — `<nav class="top-nav">` with `Images` and `Advanced Search` |
| 3 | Links back to Google Search on the other two pages | [images.html](images.html) and [advanced.html](advanced.html) — `<nav class="top-nav">` with `Google Search` |
| 4 | Text search: type a query, click "Google Search", land on Google's results | [index.html](index.html) — form `action="https://www.google.com/search" method="get"`, `<input type="text" name="q">`, submit value `Google Search` |
| 5 | Search bar centred with rounded corners; button centred beneath it | [styles.css](styles.css) — `.search-box` (`border-radius: 24px`) and `.button-row` (`justify-content: center`) under `.home` (`align-items: center`) |
| 6 | Image search: type a query, click a button, land on Google Image results | [images.html](images.html) — hidden `<input type="hidden" name="tbm" value="isch">` plus `name="q"` |
| 7 | Advanced Search: the four named fields ("all these words", "this exact word or phrase", "any of these words", "none of these words") | [advanced.html](advanced.html) — `as_q`, `as_epq`, `as_oq`, `as_eq` |
| 8 | Four options stacked vertically, text fields left aligned | [styles.css](styles.css) — `.field-row` is a one-column-per-row grid, labels in a fixed left column, inputs left aligned in `minmax(0, 1fr)` |
| 9 | "Advanced Search" button blue with white text; submits the query to the results page | [advanced.html](advanced.html) `.gbtn--primary` + [styles.css](styles.css) `.gbtn--primary { background-color: #4285f4; color: #fff; }`; form action is `https://www.google.com/search` |
| 10 | "I'm Feeling Lucky" button that jumps to the first result | [index.html](index.html) — second submit input with `name="btnI"` |
| 11 | Aesthetics resembling Google's own | [styles.css](styles.css) — Google logo, colours `#4285f4`/`#ea4335`/`#fbbc05`/`#34a853`, grey pill search box, `#f8f9fa` buttons with hover border, `#d93025` advanced heading, blue primary button |
| 12 | Standards-compliant HTML with proper `name` attributes and `action`/`method` on forms | All three pages: HTML5 doctype, `lang="en"`, labelled inputs (each advanced input has a matching `<label for>`), explicit `method="get"` and `action` on every form |

## Files

```
project0-search/
├── index.html      # Google Search + I'm Feeling Lucky
├── images.html     # Google Image Search
├── advanced.html   # Google Advanced Search
├── styles.css      # single shared stylesheet for all three pages
├── README.md       # this file
└── .gitignore
```

## Notes

* The search bar's magnifier glyph and the favicon are inline SVG, so the site needs no image
  files and no network access to render correctly.
* Google may show a redirect notice after using **I'm Feeling Lucky**; that is an expected
  consequence of a Google security feature and is documented in the project specification.

---

## AI use disclosure

Generative AI was used extensively to produce this project. The application code and this documentation were written by an AI assistant working from the published CS50W Project 0 (Search) specification, then verified by running the checks recorded above. Any use of this work for course credit should cite that assistance, as CS50's academic honesty policy requires.
