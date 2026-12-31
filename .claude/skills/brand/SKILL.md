---
name: brand
description: The project's brand colors and how to use them. Use whenever making, styling or reviewing anything visual for this project, such as the analytics dashboard, web pages, charts, reports, slides or graphics, even if the user doesn't mention the brand or colors. Also use when the user asks for "our colors", "the palette", "on brand" or any color by name (jet black, iron grey, bone, parchment, emerald depths, pine blue, blaze orange, pumpkin spice). Not for captions burned into shorts.
---

# Brand

This skill decides color. Other design skills decide layout, type and motion; if
one suggests its own palette, use this one instead.

## Colors

Copy these exactly. The last two digits (`ff`) mean fully opaque; drop them for
tools that only accept six digits.

```css
:root {
  --jet-black: #2c3639ff;
  --iron-grey: #3f4e4fff;
  --bone: #dcd7c9ff;
  --parchment: #f6f5f1ff;
  --emerald-depths: #236650ff;
  --pine-blue: #377d72ff;
  --blaze-orange: #ff6100ff;
  --pumpkin-spice: #ff6f17ff;
}
```

The look is calm and warm: mostly parchment and jet black, green for things you
can act on, and a little orange where the eye should go first. If orange is in
more than one or two places on a screen, it stops pointing at anything.

## Roles

Style with roles, not raw colors, so a change happens in one place. Light is the
default. Include the dark set only if the design has a dark theme.

```css
:root {
  --page: var(--parchment);
  --panel: var(--bone);
  --divider: var(--bone);
  --text: var(--jet-black);
  --text-muted: var(--iron-grey);
  --control-border: var(--iron-grey);
  --link: var(--emerald-depths);
  --action: var(--emerald-depths);
  --action-hover: var(--jet-black);
  --on-action: var(--parchment);
  --focus: var(--emerald-depths);
  --highlight: var(--blaze-orange);
  --chart-main: var(--pine-blue);
  --chart-highlight: var(--blaze-orange);
}

[data-theme="dark"] {
  --page: var(--jet-black);
  --panel: var(--iron-grey);
  --divider: var(--iron-grey);
  --text: var(--parchment);
  --text-muted: var(--bone);
  --control-border: var(--bone);
  --link: var(--parchment);
  --action: var(--parchment);
  --action-hover: var(--bone);
  --on-action: var(--jet-black);
  --focus: var(--parchment);
  --highlight: var(--pumpkin-spice);
  --chart-main: var(--bone);
  --chart-highlight: var(--pumpkin-spice);
}
```

Underline links, especially in the dark set, where they match the text color.

## Readable pairs

Contrast ratios. Normal text needs 4.5. Large text (24px, or 19px bold), icons
and control borders need 3.

| Color | On parchment | On bone | On iron grey | On jet black |
|---|---|---|---|---|
| Jet black | 11.36 | 8.62 | 1.43 | |
| Iron grey | 7.97 | 6.05 | | 1.43 |
| Emerald depths | 6.23 | 4.73 | 1.28 | 1.82 |
| Pine blue | 4.44 | 3.37 | 1.80 | 2.56 |
| Blaze orange | 2.77 | 2.10 | 2.88 | 4.11 |
| Pumpkin spice | 2.55 | 1.94 | 3.12 | 4.45 |
| Bone | 1.32 | | 6.05 | 8.62 |
| Parchment | | 1.32 | 7.97 | 11.36 |

What this means in practice:

- **Orange is not a text color on light backgrounds.** Use it for a bar, dot,
  line or block, with a label in jet black beside it.
- **No brand color is readable as small text on orange.** Jet black comes closest
  (4.11 on blaze orange, 4.45 on pumpkin spice), so keep text on orange large.
  Never put parchment on it. This is why main buttons are emerald.
- **Pine blue just misses for normal text on parchment.** Use emerald depths for
  green text, and pine blue for large text, icons and chart marks.
- **Bone barely shows against parchment.** It works for panels and dividers, but
  a text field needs the darker control border to be seen.

## Charts

- One series: `--chart-main`. To pick out one bar or point, use
  `--chart-highlight` for it.
- Two series: `--chart-main` and `--chart-highlight`. Label both directly.
- Never use emerald depths and pine blue as two series, or the two oranges. Each
  pair is too alike to tell apart, even with full color vision.
- Three or more series: split into separate charts, or show the ones that matter
  in color and the rest in one grey. The palette has only two clearly different
  chart colors.
- The `dataviz` skill's checker reports the greens as too muted, and orange as low
  contrast on parchment. Both are known. Direct labels make up for them, so don't
  swap in other colors.

## When the palette isn't enough

There is no red or yellow, and orange already means "look here". Show errors and
warnings with an icon and plain words, not with color alone. If a design truly
needs another color, tell the user which one and why instead of adding it
quietly.
