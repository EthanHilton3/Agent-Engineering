"""Draw a box around the object described by a text query using gpt-6-luna.

Usage:
    python find_luna.py picture.png "a potted houseplant"

Set OPENAI_API_KEY before running.
"""

import argparse
import base64
import io
import json
import os
import textwrap
import time
from pathlib import Path

from openai import OpenAI
from PIL import Image as PILImage
from PIL import ImageDraw, ImageFont


# Matches the course pricing table: dollars per million tokens.
INPUT_COST_PER_MILLION = 0.10
OUTPUT_COST_PER_MILLION = 0.50


BOX_SCHEMA = {
    "type": "object",
    "properties": {
        "left": {"type": "number"},
        "top": {"type": "number"},
        "right": {"type": "number"},
        "bottom": {"type": "number"},
        "confidence": {"type": "number"},
    },
    "required": ["left", "top", "right", "bottom", "confidence"],
    "additionalProperties": False,
}


def load_image(path: Path) -> tuple[str, PILImage.Image]:
    """Return a JPEG data URL and the original image for drawing."""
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
    upload.thumbnail((1024, 1024), PILImage.Resampling.LANCZOS)
    encoded = io.BytesIO()
    upload.save(encoded, format="JPEG", quality=95)
    data = base64.b64encode(encoded.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{data}", original


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("filename", type=Path)
    parser.add_argument("query")
    args = parser.parse_args()

    if not os.environ.get("OPENAI_API_KEY"):
        raise SystemExit("Set the OPENAI_API_KEY environment variable first.")
    if not args.filename.is_file():
        raise SystemExit(f"Image not found: {args.filename}")

    image_url, picture = load_image(args.filename)
    client = OpenAI()
    start_time = time.perf_counter()
    response = client.responses.create(
        model="gpt-6-luna",
        input=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_text",
                        "text": (
                            f"Find {args.query} in this image. Return the smallest "
                            "bounding box around it. Coordinates must be normalized "
                            "from 0 to 1, measured from the top-left corner."
                        ),
                    },
                    {"type": "input_image", "image_url": image_url},
                ],
            }
        ],
        text={
            "format": {
                "type": "json_schema",
                "name": "image_box",
                "schema": BOX_SCHEMA,
                "strict": True,
            }
        },
    )
    response_seconds = time.perf_counter() - start_time

    result = json.loads(response.output_text)
    usage = response.usage
    input_tokens = (usage.input_tokens or 0) if usage else 0
    output_tokens = (usage.output_tokens or 0) if usage else 0
    cost = (
        input_tokens * INPUT_COST_PER_MILLION
        + output_tokens * OUTPUT_COST_PER_MILLION
    ) / 1_000_000
    left, top, right, bottom = (
        float(result[key]) for key in ("left", "top", "right", "bottom")
    )
    if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
        raise SystemExit(f"Model returned an invalid box: {result}")

    width, height = picture.size
    box = (
        round(left * width),
        round(top * height),
        round(right * width),
        round(bottom * height),
    )
    display = picture.copy()
    draw = ImageDraw.Draw(display)
    line_width = max(1, min(width, height) // 200)
    draw.rectangle(box, outline="red", width=line_width)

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
    query_lines[0] = f"Luna: {query_lines[0]}"
    header_lines = query_lines[:-1] + [
        f"{query_lines[-1]} (c: {float(result['confidence']):.2f}; "
        f"t: {response_seconds:.2f}s; $: {cost:.6f})"
    ]
    header_text = "\n".join(header_lines)
    header_box = draw.multiline_textbbox((0, 0), header_text, font=font, spacing=8)
    header_height = header_box[3] - header_box[1] + 40

    annotated = PILImage.new("RGB", (width, height + header_height), "white")
    annotated.paste(display, (0, header_height))
    ImageDraw.Draw(annotated).multiline_text(
        (20, 20), header_text, fill="black", font=font, spacing=8
    )

    print(f"confidence: {result['confidence']}")
    print(f"box: left={box[0]}, top={box[1]}, right={box[2]}, bottom={box[3]}")
    print(f"usage: {input_tokens} input, {output_tokens} output tokens")
    print(f"cost: ${cost:.6f}")
    print(f"response time: {response_seconds:.2f} seconds")
    annotated.show(title=f"Box: {args.query}")


if __name__ == "__main__":
    main()
