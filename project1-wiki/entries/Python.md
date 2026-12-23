# Python

**Python** is a high-level, interpreted programming language created by [Guido van Rossum](https://en.wikipedia.org/wiki/Guido_van_Rossum)
and first released in 1991. It emphasises readable code and ships with a large standard library, which makes it a
popular first language and a workhorse for scripting, data science, and web backends.

## Why people like it

- Indentation defines blocks, so the layout of the code *is* the syntax.
- Dynamic typing keeps short programs short.
- The standard library covers a lot: `json`, `pathlib`, `re`, `sqlite3`, and more.
- Cross-platform: the same script runs on Windows, macOS, and Linux.

## A taste of the syntax

```python
from pathlib import Path

def word_count(path):
    """Count words in a text file."""
    text = Path(path).read_text(encoding="utf-8")
    return len(text.split())

print(word_count("notes.txt"))
```

## Lists and comprehensions

Comprehensions are one of Python's nicest features:

```python
squares = [n * n for n in range(10)]
evens = [n for n in squares if n % 2 == 0]
```

## Where Python fits in the web

Python powers many web frameworks. [[Django]] is the "batteries-included" option;
Flask and FastAPI are leaner alternatives. All of them lean on the same language
fundamentals: functions, modules, and data structures.

## See also

- [[Django]]
- [[CS50W]]
- [[Markdown]]
