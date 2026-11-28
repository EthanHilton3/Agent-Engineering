"""Draw a box around the object described by a text query.

Usage:
    python find_jev.py picture.png "a potted houseplant"

Set TYPESAFE_API_KEY before running.
"""

import argparse
import os
import textwrap
import time
from pathlib import Path

from PIL import Image as PILImage
from PIL import ImageDraw, ImageFont
from typesafe_sdk import Box, Image, TypeSafeClient


# TypeSafe pricing: $0.042 per million input tokens; output is free.
INPUT_COST_PER_MILLION = 0.042


def load_image(path: Path) -> tuple[Image, PILImage.Image]:
    """Return a resized upload image and the original image for drawing."""
    if path.suffix.lower() in {".heic", ".heif"}:
        try:
            import pillow_heif
        except ImportError as error:
            raise SystemExit(
                "HEIC support requires pillow-heif. Install it with: "
                "pip install pillow-heif"
            ) from error
        pillow_heif.register_heif_opener()

    original = PILImage.open(path).convert("RGB")
    upload = original.copy()
    # TypeSafe currently rejects very large image dimensions. Box coordinates
    # are normalized, so resizing does not change how we draw the answer.
    upload.thumbnail((1024, 1024), PILImage.Resampling.LANCZOS)
    return Image.from_pil(upload, format="jpeg"), original


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("filename", type=Path)
    parser.add_argument("query")
    args = parser.parse_args()

    if not os.environ.get("TYPESAFE_API_KEY"):
        raise SystemExit("Set the TYPESAFE_API_KEY environment variable first.")
    if not args.filename.is_file():
        raise SystemExit(f"Image not found: {args.filename}")

    image, picture = load_image(args.filename)

    start_time = time.perf_counter()
    with TypeSafeClient() as client:
        response = client.system_one(
            state=image,
            questions={"target": Box(instructions=args.query)},
            model="jev-latest",
            extra_headers={"TypeSafe-Danger-Zone-Images": "true"},
        )
    response_seconds = time.perf_counter() - start_time

    answer = response.answers["target"]
    usage = response.usage
    input_tokens = usage.input_tokens or 0
    output_tokens = usage.output_tokens or 0
    cost = input_tokens * INPUT_COST_PER_MILLION / 1_000_000
    box = answer.box
    width, height = picture.size
    left = round(box.left * width)
    top = round(box.top * height)
    right = round(box.right * width)
    bottom = round(box.bottom * height)

    display = picture.copy()
    draw = ImageDraw.Draw(display)
    line_width = max(1, min(width, height) // 200)
    draw.rectangle((left, top, right, bottom), outline="red", width=line_width)

    bold_fonts = (
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    )
    font_path = next((font for font in bold_fonts if Path(font).is_file()), None)
    font = (
        ImageFont.truetype(font_path, size=125)
        if font_path
        else ImageFont.load_default(size=125)
    )

    query_lines = textwrap.wrap(args.query, width=30) or [""]
    query_lines[0] = f"Jev: {query_lines[0]}"
    header_lines = query_lines[:-1] + [
        f"{query_lines[-1]} (c: {answer.confidence:.2f}; "
        f"t: {response_seconds:.2f}s; $: {cost:.6f})"
    ]
    header_text = "\n".join(header_lines)
    header_box = draw.multiline_textbbox((0, 0), header_text, font=font, spacing=8)
    header_height = header_box[3] - header_box[1] + 40
    margin = 20

    annotated = PILImage.new("RGB", (width, height + header_height), "white")
    annotated.paste(display, (0, header_height))
    header_draw = ImageDraw.Draw(annotated)
    header_draw.multiline_text(
        (margin, margin), header_text, fill="black", font=font, spacing=8
    )

    print(f"confidence: {answer.confidence}")
    print(f"box: left={left}, top={top}, right={right}, bottom={bottom}")
    print(f"usage: {input_tokens} input, {output_tokens} output tokens")
    print(f"cost: ${cost:.6f}")
    print(f"response time: {response_seconds:.2f} seconds")
    annotated.show(title=f"Box: {args.query}")


if __name__ == "__main__":
    main()
