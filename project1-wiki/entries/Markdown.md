# Markdown

**Markdown** is a lightweight markup language created by John Gruber in 2004. The goal
was a plain-text format that reads naturally *as text* but converts cleanly to HTML.

## Core syntax

### Headings

```markdown
# Heading 1
## Heading 2
### Heading 3
```

### Emphasis

```markdown
*italic*  or  _italic_
**bold**  or  __bold__
***both***
```

### Lists

```markdown
- unordered item
- another item

1. ordered item
2. another item
```

### Links and images

```markdown
[label](https://example.com)
![alt text](image.png)
```

### Quotes and code

```markdown
> A quotation.

`inline code`

    an indented code block
```

### Tables

```markdown
| Language | Year |
| --- | --- |
| Python | 1991 |
| Django | 2005 |
```

## Rendered examples

Here is **bold text**, *italic text*, and `inline code`.

- An unordered list
- With a second item

1. An ordered list
2. With a second item

> Markdown is intended to be as easy-to-read and easy-to-write as is feasible.
> -- John Gruber

| Language | Year |
| --- | --- |
| Python | 1991 |
| Django | 2005 |

## Markdown in this wiki

Every entry in this wiki is a Markdown file in the `entries/` directory. When you open an
entry, the server converts the Markdown to HTML and renders it. That is why this page shows
real headings, tables, and code blocks instead of punctuation.

## See also

- [[Python]]
- [[HTML]]
- [[Git]]
