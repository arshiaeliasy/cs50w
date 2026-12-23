# HTML

**HyperText Markup Language (HTML)** is the standard language for describing the
*structure* of a web page. A browser parses HTML into a tree of elements -- the DOM --
and then decides how to lay those elements out on screen.

## Anatomy of an element

```html
<a href="/wiki/Python" class="entry-link">Read about Python</a>
```

- `<a>` is the **tag**.
- `href` and `class` are **attributes**.
- "Read about Python" is the **content**.
- `</a>` closes the element.

## A whole document

```html
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="utf-8">
    <title>My page</title>
</head>
<body>
    <h1>Hello</h1>
    <p>Some text with a <a href="https://example.com">link</a>.</p>
</body>
</html>
```

## Common elements

- Headings: `<h1>` through `<h6>`
- Paragraphs: `<p>`
- Lists: `<ul>`, `<ol>`, `<li>`
- Links: `<a href="...">`
- Images: `<img src="..." alt="...">`
- Forms: `<form>`, `<input>`, `<textarea>`, `<button>`
- Semantic containers: `<header>`, `<nav>`, `<main>`, `<article>`, `<footer>`

## Accessibility basics

> Every image needs a meaningful `alt` attribute, every form input needs a `<label>`,
> and heading levels should not skip.

Those three habits alone fix most of the accessibility problems found in the wild.

## HTML is not alone

HTML describes structure; [[CSS]] describes presentation; JavaScript describes behaviour.
Keeping the three concerns separate is one of the oldest and most useful ideas in web
development.

## See also

- [[CSS]]
- [[Markdown]]
- [[CS50W]]
