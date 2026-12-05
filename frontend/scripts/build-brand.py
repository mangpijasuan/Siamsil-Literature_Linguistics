#!/usr/bin/env python3
"""Rebuild Siamsil's monochrome brand assets from the two vector masters.

Run from frontend with Pillow and the project's optional sharp dependency.
The original design source PNGs remain archival and are never overwritten.
"""
from pathlib import Path
from xml.etree import ElementTree as ET
from io import BytesIO
import subprocess

from PIL import Image

FRONTEND = Path(__file__).resolve().parents[1]
PUBLIC = FRONTEND / "public"
NAVY = "#183153"
WHITE = "#ffffff"
NS = "http://www.w3.org/2000/svg"
LOCKUP_WIDTH = 1555
LOCKUP_HEIGHT = 280
WORDMARK_SCALE = 1.35


def drawing(name: str, color: str) -> str:
    root = ET.parse(PUBLIC / name).getroot()
    group = root.find(f"{{{NS}}}g")
    if group is None:
        raise ValueError(f"Missing vector artwork in {name}")
    ET.register_namespace("", NS)
    group.set("fill", color)
    return ET.tostring(group, encoding="unicode")


def lockup(color: str) -> str:
    emblem = drawing("siamsil-s-emblem.svg", color)
    wordmark = drawing("siamsil-wordmark.svg", color)
    wordmark_y = (LOCKUP_HEIGHT - 114 * WORDMARK_SCALE) / 2
    return (f'<svg xmlns="{NS}" viewBox="0 0 {LOCKUP_WIDTH} {LOCKUP_HEIGHT}">'
            '<title>Siamsil</title>'
            f'<g transform="scale({280 / 642}) translate(-305 -230)">{emblem}</g>'
            f'<g transform="translate(340 {wordmark_y:g}) scale({WORDMARK_SCALE}) translate(-575 -280)">{wordmark}</g></svg>\n')


def icon() -> str:
    emblem = drawing("siamsil-s-emblem.svg", WHITE)
    return (f'<svg xmlns="{NS}" viewBox="0 0 512 512"><title>Siamsil</title>'
            f'<rect width="512" height="512" rx="104" fill="{NAVY}"/>'
            f'<g transform="translate(80 80) scale({352 / 642}) translate(-305 -230)">{emblem}</g></svg>\n')


def render(svg: str, width: int, height: int) -> Image.Image:
    js = ("const sharp=require('sharp');"
          "let s='';process.stdin.on('data',d=>s+=d);"
          "process.stdin.on('end',()=>sharp(Buffer.from(s)).resize(+process.argv[1],+process.argv[2])"
          ".png().toBuffer().then(b=>process.stdout.write(b)).catch(e=>{console.error(e);process.exit(1)}));")
    result = subprocess.run(["node", "-e", js, str(width), str(height)], cwd=FRONTEND,
                            input=svg.encode(), stdout=subprocess.PIPE, check=True)
    return Image.open(BytesIO(result.stdout)).convert("RGBA")


def main() -> None:
    white, navy = lockup(WHITE), lockup(NAVY)
    mark = icon()
    for name, svg in [("siamsil-lockup-white.svg", white), ("siamsil-lockup-navy.svg", navy), ("siamsil-mark.svg", mark)]:
        (PUBLIC / name).write_text(svg, encoding="utf-8")
    render(white, LOCKUP_WIDTH, LOCKUP_HEIGHT).save(PUBLIC / "logo-lockup.png", optimize=True)
    render(navy, LOCKUP_WIDTH, LOCKUP_HEIGHT).save(PUBLIC / "logo-lockup-light.png", optimize=True)
    # Keep the preceding 960/1240 preview scale; a wider 1.90:1 canvas accommodates the enlarged lettering.
    og = Image.new("RGB", (1280, 672), NAVY)
    logo_width = round(960 * LOCKUP_WIDTH / 1240)
    logo = render(white, logo_width, round(logo_width * LOCKUP_HEIGHT / LOCKUP_WIDTH))
    og.paste(logo, ((og.width - logo.width) // 2, (og.height - logo.height) // 2), logo)
    og.save(PUBLIC / "logo-og.png", optimize=True)
    render(mark, 512, 512).save(PUBLIC / "logo.png", optimize=True)
    frames = [render(mark, size, size) for size in (16, 32, 48, 64)]
    frames[-1].save(FRONTEND / "app" / "favicon.ico", sizes=[(n, n) for n in (16, 32, 48, 64)], append_images=frames[:-1])


if __name__ == "__main__":
    main()
