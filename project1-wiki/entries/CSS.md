# CSS

**Cascading Style Sheets (CSS)** describes how [[HTML]] should look. A stylesheet is a
list of rules; each rule selects some elements and declares properties for them.

## A rule

```css
.entry-list a {
    color: #2f6fd0;
    text-decoration: none;
    font-weight: 500;
}
```

- `.entry-list a` is the **selector**.
- `color`, `text-decoration`, `font-weight` are **properties**.
- Everything between the braces is the **declaration block**.

## The cascade

When two rules disagree, the winner is chosen by:

1. **Importance** -- `!important` declarations win.
2. **Specificity** -- inline styles beat IDs, IDs beat classes, classes beat element names.
3. **Order** -- the later rule wins when everything else ties.

This "cascade" is where the name comes from, and it is why a single stylesheet can
restyle an entire site.

## Box model

Every element is a box made of four layers, from the inside out:

| Layer | Meaning |
| --- | --- |
| content | The text or image itself |
| padding | Space inside the border |
| border | The visible edge |
| margin | Space outside the border |

`box-sizing: border-box` makes `width` include padding and border, which is usually what
you actually want.

## Layout

- **Flexbox** -- one dimension: rows *or* columns.
- **Grid** -- two dimensions: rows *and* columns.
- **Media queries** -- restyle when the viewport changes size.

```css
@media (max-width: 900px) {
    .layout { flex-direction: column; }
}
```

## See also

- [[HTML]]
- [[CS50W]]
