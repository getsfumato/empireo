---
name: Empireo
description: A forge for brains — a top bar, a brain header with its tabs, content beside a metadata rail, two verdict stamps that never fuse — on the Oktubre cover's black, paper and red, in Geist, in sentence case, with Doré's rose printed in red where a page has something to say.
colors:
  pitch: "#131313"
  soot: "#191a19"
  smoke: "#242625"
  ash: "#373a38"
  cinder: "#4b4f4c"
  lit: "#e7ebe4"
  veiled: "#acb2ac"
  muted: "#8c928d"
  faint: "#7f8681"
  vermilion: "#e52216"
  vermilion-lit: "#f4543e"
  vermilion-pale: "#ffb0a3"
  robe: "#bc2925"
  dried: "#6f1915"
  verdigris: "#7d9177"
  verdigris-lit: "#a2b69b"
  verdigris-dim: "#5a6d55"
  sphere: "#18201a"
  ochre: "#ae8554"
  ochre-lit: "#c99e6c"
  ochre-ground: "#2a2117"
  black: "#000000"
typography:
  display:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "clamp(2.75rem, 4.72vw, 4.25rem)"
    fontWeight: 600
    lineHeight: 1.02
    letterSpacing: "-0.035em"
  title:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "1.625rem"
    fontWeight: 600
    lineHeight: 1.15
    letterSpacing: "-0.022em"
  heading:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 600
    lineHeight: 1.25
    letterSpacing: "-0.012em"
  text:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 500
    letterSpacing: "0em"
  mono:
    fontFamily: "Geist Mono, ui-monospace, monospace"
    fontSize: "0.86em"
    fontFeature: "tnum"
  micro:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "0.75rem"
  small:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "0.875rem"
  reading:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "1rem"
  lede:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "1.0625rem"
  lead:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "1.25rem"
  name:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "1.375rem"
  figure:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "1.875rem"
  page:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "2rem"
  poster:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "2.25rem"
  closing:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "clamp(2rem, 3.34vw, 3rem)"
  sect:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "clamp(1.625rem, 2.36vw, 2rem)"
  hero-lede:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "clamp(1.0625rem, 1.32vw, 1.25rem)"
rounded:
  xs: "2px"
  sm: "4px"
  md: "6px"
  lg: "8px"
  2xl: "12px"
  pill: "999px"
components:
  button:
    backgroundColor: "{colors.smoke}"
    textColor: "{colors.lit}"
    rounded: "{rounded.md}"
    height: "36px"
    padding: "0 13px"
  button-primary:
    backgroundColor: "{colors.robe}"
    textColor: "{colors.lit}"
    rounded: "{rounded.md}"
    height: "36px"
    padding: "0 13px"
  chip:
    textColor: "{colors.veiled}"
    rounded: "999px"
    height: "22px"
    padding: "0 9px"
  chip-ok:
    backgroundColor: "{colors.sphere}"
    textColor: "{colors.verdigris-lit}"
    rounded: "999px"
  chip-warn:
    backgroundColor: "{colors.ochre-ground}"
    textColor: "{colors.ochre-lit}"
    rounded: "999px"
  seal-ok:
    backgroundColor: "{colors.sphere}"
    textColor: "{colors.verdigris-lit}"
    rounded: "999px"
    padding: "4px 10px"
  input:
    backgroundColor: "{colors.soot}"
    textColor: "{colors.lit}"
    rounded: "{rounded.md}"
    height: "38px"
    padding: "0 11px"
  tabs:
    textColor: "{colors.veiled}"
    height: "44px"
    padding: "0 12px"
  lockup:
    textColor: "{colors.lit}"
    size: "26px"
  box:
    backgroundColor: "{colors.soot}"
    rounded: "{rounded.lg}"
  command-row:
    backgroundColor: "{colors.pitch}"
    textColor: "{colors.lit}"
    rounded: "{rounded.md}"
    padding: "8px 8px 8px 12px"
---

# Empireo — how it looks

<!-- impeccable:design-map -->
Name: Empireo
Colors: pitch #131313, soot #191a19, smoke #242625, ash #373a38, cinder #4b4f4c, lit #e7ebe4, veiled #acb2ac, muted #8c928d, faint #7f8681, vermilion #e52216, vermilion-lit #f4543e, vermilion-pale #ffb0a3, robe #bc2925, dried #6f1915 (+7 more in the frontmatter)
Fonts: Geist (display, title, heading, text, label); Geist Mono (mono)
Type sizes: display clamp(2.75rem, 4.72vw, 4.25rem), title 1.625rem, heading 1.125rem, text 0.9375rem, label 0.8125rem, mono 0.86em, micro 0.75rem, small 0.875rem, reading 1rem, lede 1.0625rem, lead 1.25rem, name 1.375rem, figure 1.875rem, page 2rem, poster 2.25rem, closing clamp(2rem, 3.34vw, 3rem), sect clamp(1.625rem, 2.36vw, 2rem), hero-lede clamp(1.0625rem, 1.32vw, 1.25rem)
Radius: xs 2px, sm 4px, md 6px, lg 8px, 2xl 12px, pill 999px
Components (7): Buttons, Chips, Stamps, Inputs, Tabs, A command, The example's tabs
Map: design/v2
Map: design/v2/README.md
Map: apps/web/app/styles/tokens.css
Map: PRODUCT.md
Map: apps/web/components/ui
Map: apps/web/app/styles/
Map: design/v2/landing.html
Full: .impeccable/design-full.md (read a section when you need its detail)
