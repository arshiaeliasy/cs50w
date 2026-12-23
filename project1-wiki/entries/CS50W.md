# CS50W

**CS50's Web Programming with Python and JavaScript** is a Harvard course that walks
through building web applications from the ground up. It starts with [[HTML]] and [[CSS]],
moves through [[Git]], [[Python]], [[Django]], SQL, JavaScript, and user interfaces, and
ends with testing, CI/CD, scalability, and security.

## The projects

| Project | Topic |
| --- | --- |
| 0 | Search -- HTML and CSS |
| 1 | Wiki -- Django |
| 2 | Commerce -- Django with models and auth |
| 3 | Mail -- JavaScript and APIs |
| 4 | Network -- a social network |

## Project 1: Wiki

This encyclopedia *is* Project 1. The requirements are:

1. **Entry page** -- `/wiki/TITLE` renders that entry, or an error page if it is missing.
2. **Index page** -- `/wiki/` lists every entry as a link.
3. **Search** -- an exact match redirects to the entry; otherwise show substring matches.
4. **New page** -- a form that creates an entry, rejecting duplicate titles.
5. **Edit page** -- a form pre-filled with the entry's Markdown.
6. **Random page** -- a link that jumps to a random entry.
7. **Markdown to HTML** -- entry content is converted before display.

## Why the design is interesting

Entries are stored as files on disk rather than rows in a database. That makes the content
human-friendly -- you can read and diff the `entries/` directory directly -- but it means
the application, not the database, is responsible for keeping filenames safe. Titles arrive
from the URL, so they must be sanitised before they ever touch the filesystem.

## See also

- [[Django]]
- [[Python]]
- [[Markdown]]
