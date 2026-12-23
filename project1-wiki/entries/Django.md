# Django

**Django** is a free, open-source web framework written in [[Python]]. It follows a
model-template-view (MTV) architecture and its slogan -- *"the web framework for
perfectionists with deadlines"* -- captures its philosophy: ship sensible, secure
defaults rather than wiring everything together by hand.

## What you get out of the box

| Piece | What it does |
| --- | --- |
| ORM | Maps Python classes to database tables |
| URL dispatcher | Turns URL patterns into view calls |
| Template engine | Renders HTML with a small, safe expression language |
| Admin | An automatic CRUD interface for your models |
| Auth | Users, groups, permissions, password hashing |
| CSRF protection | Blocks cross-site request forgery by default |

## The request cycle

1. A request reaches the **URL dispatcher** (`urls.py`).
2. The matching **view** runs (`views.py`).
3. The view reads data (models, files, an API) and picks a **template**.
4. The template renders HTML, and Django returns the response.

## Views and URLs

```python
# urls.py
from django.urls import path, re_path
from . import views

urlpatterns = [
    path("", views.index, name="index"),
    re_path(r"^(?P<title>[^/]+)$", views.entry_page, name="entry"),
]
```

```python
# views.py
from django.shortcuts import render

def index(request):
    return render(request, "encyclopedia/index.html", {"entries": ["Python", "Django"]})
```

## Escaping and the safe filter

Django HTML-escapes every substituted variable, which prevents injected markup from
running. When a value is *already* trusted HTML -- for example Markdown you converted
yourself -- you opt out explicitly with the `safe` filter:

```django
{{ content|safe }}
```

This wiki uses exactly that trick: it stores [[Markdown]] and renders the converted HTML.

## See also

- [[Python]]
- [[HTML]]
- [[CS50W]]
