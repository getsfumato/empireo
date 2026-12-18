# Art sources

Every work here is in the public domain. `art.py` derives everything else in this folder from the files under `src/`.
`src/` is not in git (about 23 MB): download the four Commons files below into `src/paradiso-31/paradiso-canto-31.jpg`,
`src/santo-tomas/incredulity-of-saint-thomas.jpg`, `src/judith/judith-beheading-holofernes.jpg` and
`src/medusa/medusa-uffizi.jpg` to run `art.py` again.

## Scans from Wikimedia Commons

Kept unmodified. The first two were downloaded on 2026-12-16, the last two on 2026-12-18; Commons marks all four as
public domain (`PD-old-100-expired` / `PD-Art`).

| Work | Author, date | Commons file | Scan | Used as |
| --- | --- | --- | --- | --- |
| The Empyrean, plate for Canto 31 of the third cantica | Gustave Doré, 1868 | `File:Paradiso Canto 31 (no caption).jpg` | 2448 × 2992, 3,062,420 bytes | `rose.svg` (vector trace), `pair.svg` (the two figures) |
| The Incredulity of Saint Thomas | Caravaggio, 1601–02 (Sanssouci, Potsdam) | `File:The Incredulity of Saint Thomas-Caravaggio (1601-2).jpg` | 8550 × 6325, 7,293,633 bytes | `wound.svg` (line engraving of the hands at the wound) |
| Judith Beheading Holofernes | Caravaggio, c. 1598–99 (Palazzo Barberini, Rome) | `File:Judith Beheading Holofernes-Caravaggio (c.1598-9).jpg` | 11145 × 8268, 10,001,160 bytes | `judith.svg` (line engraving of Judith's head and shoulders) |
| Medusa | Caravaggio, c. 1597 (Uffizi, Florence) | `File:Medusa-Caravaggio (Uffizi).jpg` | 3425 × 3543, 2,570,011 bytes | `medusa.svg` (line engraving of the shield, without its frame) |

## Earlier sources

The first `judith.svg` and `medusa.svg` (2026-12-16) were cut from two screen captures of unknown origin in
`empireo-refs/`, to judge the treatment. They were redone from the Commons scans above on 2026-12-18 with the same
crop and settings; no capture is used any more.

`art.py` calls `ffmpeg` and `ffprobe` and needs `numpy`. Without them installed, `uv run --no-project --with numpy
--with imageio-ffmpeg` provides numpy and an ffmpeg binary; `ffprobe` is only asked for an image's width and height.
