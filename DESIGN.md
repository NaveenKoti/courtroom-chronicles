# Courtroom Chronicles: DESIGN.md

Draft, 28 December 2026. Written from `assets/style.css` and the live pages.
Use it for the site, episode covers, banners and social images.

Lines marked **Target** are proposals that the site does not follow yet. Everything else describes the site today.

## 1. Visual theme and atmosphere

- A well-made law book, not a crime tabloid. Calm paper background, dark ink, one deep maroon.
- Photography carries the drama. The interface around it stays quiet.
- Plain English first: the layout helps someone with no legal training read, listen and check a source.
- Serif for titles and storytelling. Sans-serif for reading, controls and data.

## 2. Colour palette and roles

| Token | Light | Dark | Use |
|---|---|---|---|
| `--bg` | `#faf8f4` | `#14110f` | Page background |
| `--surface` | `#ffffff` | `#1d1916` | Cards, inputs, header |
| `--tint` | `#f3ece6` | `#241e1b` | Hero, player box, notes |
| `--text` | `#1d1b19` | `#efe9e1` | Main text |
| `--muted` | `#615b54` | `#aaa196` | Secondary text, metadata |
| `--line` | `#e3ddd3` | `#342e29` | Borders, dividers |
| `--accent` | `#7a1f2b` | `#d98a96` | Primary buttons, active states, episode numbers |
| `--accent-ink` | `#ffffff` | `#1a1210` | Text on accent |
| `--link` | `#7a1f2b` | `#e7a2ad` | Links in text |
| `--key` | `#8a6217` | `#d9b25f` | Key timeline dates, "Latest" label |

- Maroon means "you can act on this" or "this is selected". Gold means "this moment matters". Do not swap them.
- Gold is never a button colour on the site.
- Spotify, Apple Podcasts and YouTube colours appear only on their own platform buttons.
- Normal text needs a contrast of at least 4.5:1 in both modes.
- **Target:** add `--line-strong` (light `#e3ddd3`, dark `#4a4a52` or a warmer match) for card borders, replacing the fixed grey in dark mode.
- **Target:** move the platform colours and the no-artwork gradient (`#7a1f2b` to `#4a1019`) into tokens.

## 3. Typography

- Headings, hooks and case titles: Source Serif 4 (400 and 700), falling back to Georgia.
- Everything else: the system sans-serif stack.
- Body: 17px on desktop, 16px at 640px and below, line height 1.65.

**Target** scale. It replaces the 26 different font sizes in the stylesheet:

| Token | Size | Use |
|---|---|---|
| `--t-xs` | 0.75rem | Episode numbers, small labels, card tags |
| `--t-sm` | 0.875rem | Metadata, captions, chips |
| `--t-md` | 1rem | Controls, card text, lists |
| `--t-lg` | 1.15rem | Card titles, lead paragraphs, h3 |
| `--t-xl` | 1.5rem | h2, stat numbers |
| `--t-hero` | clamp(1.9rem, 5.5vw, 2.8rem) | h1 only |

- One h1 per page.
- Uppercase with letter spacing is only for short labels, never for sentences.
- Introductions on index pages use the sans-serif lead style. The serif hook style is for episodes and single topics, tags or laws.

## 4. Components

**Primary button.** Filled maroon pill, at least 44px high. One per group: "Play latest episode", "Play · 18 min".

**Secondary button.** Outlined pill. "Surprise me", share and platform links.

**Chip.** Outlined pill for filters and topics. The selected chip is filled maroon.

**Card.** Surface background, 1px border, 16px padding. Order: artwork, episode number, title, hook, metadata, tags, actions.
- On phones, episode cards put a 96px image on the left.
- Cards with no image stack in one column. They must not use the image grid.

**Player.** Tint background. Contains the speed tip, audio control, speed button and platform links, and nothing else.

**Timeline.** Vertical line with dots. Gold marks key dates only.

**Collapsible section.** Heading with an arrow at the right. Long reference sections start closed on phones.

**Vote box.** End of the episode page. Pressed state is filled maroon.

**Links inside cards.** If a link is not the card title or a tag, it needs an underline or accent colour so people can see it.

## 5. Layout

- Page width 980px. Episode reading width 760px. Side padding 16px.
- Spacing steps: 4, 8, 16, 24, 40, 64px (`--s1` to `--s6`).
- **Target:** new rules use only these steps. Several existing gaps (10, 12, 14, 18, 22, 34px) do not.
- Episode page order: title, hook, player, share, artwork, facts, contents, story, timeline, decision, takeaways, principles, law, sources, vote. Never show the outcome before the story.

## 6. Depth and elevation

Borders separate things. Shadows are only for things that float or lead.

**Target** levels:

| Token | Value | Use |
|---|---|---|
| `--e0` | none | Cards, lists, player box |
| `--e1` | 0 6px 22px rgba(0,0,0,.06) | Latest episode card |
| `--e2` | 0 6px 20px rgba(0,0,0,.25) | Mini player, feedback button |

**Target** corner radii: 8px (inputs, thumbnails, small boxes), 12px (cards, panels), 999px (buttons, chips). Today the site also uses 10, 11 and 14px.

## 7. Do and don't

Do
- Use real objects from the case in artwork: a document, a key, a room, a street.
- Keep one light source and deep shadows in covers.
- Show the source for every quoted line from a judgment.

Don't
- Show gavels, robed judges, courtrooms, pillars or the national emblem in episode artwork. The scales belong to the logo only.
- Show victims, bodies, blood or recognisable real people.
- Let the image tool draw the show name. It comes out in a different typeface each time. **Target:** generate the picture without text, then add "COURTROOM CHRONICLES" in Source Serif 4 Bold at a fixed size and position.
- Add a second accent colour for a new feature.
- Write hype: "shocking", "explosive", "landmark" without support.

## 8. Responsive behaviour

**Target** breakpoints. They replace 480, 640, 700, 720, 899, 900 and 1259px:

| Width | Behaviour |
|---|---|
| 640px and below | One column, compact cards, filter chips scroll sideways, long sections, glossary letters and Acts closed, no tags on cards |
| 641 to 899px | Menu button, cards fill the available width |
| 900px and above | Full navigation |
| 1260px and above | Floating feedback button appears |

- Buttons, chips, menu items, A to Z letters and footer links: at least 44px high. Small tags inside cards: at least 32px.
- No page may scroll sideways at 390px.
- Respect the reader's dark-mode and reduced-motion settings.

## 9. Prompt guide

**For a page or component**

> Follow DESIGN.md. Use only the existing CSS variables. Serif for titles, sans-serif for controls. One filled maroon button per group. Check 390px and 1280px in light and dark mode. No sideways scrolling, 44px tap targets, 4.5:1 text contrast.

**For an episode cover**

> Square 1:1 documentary photograph of [one object from the case] in [real place and year], single warm light source, deep shadows, muted colours, realistic paper and surface texture, empty darker area across the top fifth. No text, no lettering, no people, no gavel, no scales, no courtroom.

**For a banner**

> 728 x 90. Maroon #7a1f2b background, gold #b8892f line art and button, cream #faf8f4 title in Source Serif 4 Bold. One short line and one button.

Banner gold `#b8892f` is brighter than the site's `--key`. Use it only on maroon, and use a gold button only in banners.
