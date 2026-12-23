"""Filesystem storage helpers for encyclopedia entries.

Every entry is one Markdown file inside ``ENTRIES_DIR``.  Entry titles arrive
straight from the URL or from a form, so every path built here first passes
through :func:`safe_filename`, which guarantees the resulting file lives
directly inside ``ENTRIES_DIR``.
"""

from pathlib import Path
import re

# <project root>/entries -- one .md file per encyclopedia entry.
ENTRIES_DIR = Path(__file__).resolve().parent.parent / "entries"

MARKDOWN_SUFFIX = ".md"

# Anything outside this set is replaced by a hyphen.  Note that "/" and "\\"
# are absent, so a title can never contribute a path separator.  "+" and "#"
# are kept so common titles such as "C++" and "C#" survive intact.
_UNSAFE_CHARS = re.compile(r"[^A-Za-z0-9 ._\-,!+#'()\u00c0-\u024f]+")
_DASH_RUN = re.compile(r"-{2,}")
_MAX_STEM_LENGTH = 120


class InvalidTitle(ValueError):
    """Raised when a requested title cannot describe a real entry file."""


def safe_filename(title):
    """Return a bare filename (no directory parts) for ``title``.

    Only the basename is kept, so ``'../../secret'`` becomes ``'secret.md'``
    and ``'../a/b'`` becomes ``'b.md'``: the value is a plain name inside
    ``ENTRIES_DIR`` and cannot address anything else.  Raises
    :class:`InvalidTitle` when nothing usable remains.
    """
    if title is None:
        raise InvalidTitle("A title is required.")

    # Drop any path prefix such as "../../" so that ``../../Python`` still
    # names the entry ``Python`` rather than being mangled into ``....Python``.
    name = str(title).replace("\x00", "").replace("\\", "/").split("/")[-1]

    if name.lower().endswith(MARKDOWN_SUFFIX):
        name = name[: -len(MARKDOWN_SUFFIX)]

    # Replace everything outside the safe set, then tidy the result.  A
    # leading dot would make the file hidden on Unix (and therefore invisible
    # to list_entries), so a name with no stem at all is rejected.
    name = _UNSAFE_CHARS.sub("-", name)
    name = _DASH_RUN.sub("-", name)
    name = name.strip(" .-?,")

    if not name or not any(character.isalnum() for character in name):
        raise InvalidTitle("A title must contain at least one letter or digit.")

    return f"{name[:_MAX_STEM_LENGTH]}{MARKDOWN_SUFFIX}"


def entry_path(title, *, require_safe=True):
    """Absolute path of the file backing ``title``.

    With ``require_safe`` (the default) a title containing a path separator or
    a ``..`` segment is rejected outright instead of being silently rewritten,
    so callers can tell a hostile title apart from a merely unusual one.
    """
    if title is None:
        raise InvalidTitle("A title is required.")

    raw = str(title).strip()

    if require_safe:
        normalised = raw.replace("\\", "/")
        if "/" in normalised or normalised.strip() in {".", ".."}:
            raise InvalidTitle(f"{title!r} is not a valid entry title.")
        if ".." in normalised:
            raise InvalidTitle(f"{title!r} is not a valid entry title.")

    path = (ENTRIES_DIR / safe_filename(raw)).resolve()
    base = ENTRIES_DIR.resolve()

    # Belt-and-braces check: even if sanitising ever regressed, never touch a
    # file that is not directly inside entries/.
    if path.parent != base:
        raise InvalidTitle(f"{title!r} escapes the entries directory.")

    return path


def entry_name(path):
    """Readable title for an entry file: its filename without ``.md``."""
    return Path(path).stem


def list_entries():
    """Every entry title, sorted case-insensitively."""
    if not ENTRIES_DIR.is_dir():
        return []
    titles = [entry_name(p) for p in ENTRIES_DIR.glob(f"*{MARKDOWN_SUFFIX}") if p.is_file()]
    return sorted(titles, key=lambda title: (title.casefold(), title))


def entry_exists(title):
    """True when ``title`` names an entry (case-insensitive fallback)."""
    try:
        if entry_path(title).is_file():
            return True
    except InvalidTitle:
        return False
    return find_entry(title) is not None


def find_entry(title):
    """Canonical title of the entry named by ``title``, or ``None``.

    Matching is exact first, then case-insensitive, so ``/wiki/python`` finds
    the entry stored as ``Python``.
    """
    if title is None:
        return None

    raw = str(title).strip()
    if not raw:
        return None

    for candidate in (raw, raw[:1].upper() + raw[1:]):
        try:
            if entry_path(candidate).is_file():
                return entry_name(entry_path(candidate))
        except InvalidTitle:
            return None

    wanted = raw.casefold()
    for existing in list_entries():
        if existing.casefold() == wanted:
            return existing
    return None


def get_entry(title):
    """Markdown content of the entry ``title``, or ``None`` if it is missing."""
    canonical = find_entry(title)
    if canonical is None:
        return None
    try:
        return entry_path(canonical).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def entry_filename(title):
    """Filename that :func:`save_entry` would use for ``title``."""
    return entry_path(title, require_safe=False).name


def save_entry(title, content):
    """Write ``content`` to disk as the entry ``title``; return the filename.

    The write is atomic (temp file in the same directory, then ``replace``) so
    a crash cannot leave a half-written entry behind.
    """
    path = entry_path(title, require_safe=False)

    # DEFENSIVE: never write outside entries/.
    path.parent.mkdir(parents=True, exist_ok=True)
    base = ENTRIES_DIR.resolve()
    if path.resolve().parent != base:
        raise InvalidTitle(f"Refusing to write outside {base}.")

    temporary = path.with_name(f".{path.name}.tmp")
    try:
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(path)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise
    return path.name


def search_entries(query):
    """Titles containing ``query`` as a substring, case-insensitively."""
    if not query:
        return []
    needle = query.casefold()
    return [title for title in list_entries() if needle in title.casefold()]
