"""Compare Jev and Luna boxes for a text query.

Usage:
    python find.py picture.png "a potted houseplant"

Set TYPESAFE_API_KEY and OPENAI_API_KEY before running.
"""

import argparse
import json
import os
import textwrap
import time
from pathlib import Path

from openai import OpenAI
from PIL import Image as PILImage
from PIL import ImageDraw, ImageFont
from typesafe_sdk import Box, TypeSafeClient

from find_jev import load_image as load_jev_image
from find_luna import BOX_SCHEMA, load_image as load_luna_image


JEV_INPUT_COST_PER_MILLION = 0.042
LUNA_INPUT_COST_PER_MILLION = 0.10
LUNA_OUTPUT_COST_PER_MILLION = 0.50


def font() -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    bold_fonts = (
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    )
    font_path = next((path for path in bold_fonts if Path(path).is_file()), None)
    return (
        ImageFont.truetype(font_path, size=125)
        if font_path
        else ImageFont.load_default(size=125)
    )


def annotate(
    picture: PILImage.Image,
    box: tuple[float, float, float, float],
    query: str,
    confidence: float,
    response_seconds: float,
    cost: float,
    prefix: str,
) -> PILImage.Image:
    width, height = picture.size
    left, top, right, bottom = (
        round(box[0] * width),
        round(box[1] * height),
        round(box[2] * width),
        round(box[3] * height),
    )
    display = picture.copy()
    draw = ImageDraw.Draw(display)
    line_width = max(1, min(width, height) // 200)
    draw.rectangle((left, top, right, bottom), outline="red", width=line_width)

    query_lines = textwrap.wrap(query, width=30) or [""]
    query_lines[0] = f"{prefix}: {query_lines[0]}"
    header_lines = query_lines[:-1] + [
        f"{query_lines[-1]} (c: {confidence:.2f}; "
        f"t: {response_seconds:.2f}s; $: {cost:.6f})"
    ]
    header_text = "\n".join(header_lines)
    label_font = font()
    header_box = draw.multiline_textbbox(
        (0, 0), header_text, font=label_font, spacing=8
    )
    header_height = header_box[3] - header_box[1] + 40

    annotated = PILImage.new("RGB", (width, height + header_height), "white")
    annotated.paste(display, (0, header_height))
    ImageDraw.Draw(annotated).multiline_text(
        (20, 20), header_text, fill="black", font=label_font, spacing=8
    )
    return annotated


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("filename", type=Path)
    parser.add_argument("query")
    args = parser.parse_args()

    if not os.environ.get("TYPESAFE_API_KEY"):
        raise SystemExit("Set the TYPESAFE_API_KEY environment variable first.")
    if not os.environ.get("OPENAI_API_KEY"):
        raise SystemExit("Set the OPENAI_API_KEY environment variable first.")
    if not args.filename.is_file():
        raise SystemExit(f"Image not found: {args.filename}")

    jev_image, picture = load_jev_image(args.filename)
    luna_url, _ = load_luna_image(args.filename)

    jev_start = time.perf_counter()
    with TypeSafeClient() as client:
        jev_response = client.system_one(
            state=jev_image,
            questions={"target": Box(instructions=args.query)},
            model="jev-latest",
            extra_headers={"TypeSafe-Danger-Zone-Images": "true"},
        )
    jev_seconds = time.perf_counter() - jev_start
    jev_answer = jev_response.answers["target"]
    jev_usage = jev_response.usage
    jev_input = jev_usage.input_tokens or 0
    jev_output = jev_usage.output_tokens or 0
    jev_cost = jev_input * JEV_INPUT_COST_PER_MILLION / 1_000_000
    jev_box = (
        jev_answer.box.left,
        jev_answer.box.top,
        jev_answer.box.right,
        jev_answer.box.bottom,
    )

    luna_start = time.perf_counter()
    luna_response = OpenAI().responses.create(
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
                    {"type": "input_image", "image_url": luna_url},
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
    luna_seconds = time.perf_counter() - luna_start
    luna_result = json.loads(luna_response.output_text)
    luna_left, luna_top, luna_right, luna_bottom = (
        float(luna_result[key])
        for key in ("left", "top", "right", "bottom")
    )
    if not (0 <= luna_left < luna_right <= 1 and 0 <= luna_top < luna_bottom <= 1):
        raise SystemExit(f"Luna returned an invalid box: {luna_result}")
    luna_usage = luna_response.usage
    luna_input = (luna_usage.input_tokens or 0) if luna_usage else 0
    luna_output = (luna_usage.output_tokens or 0) if luna_usage else 0
    luna_cost = (
        luna_input * LUNA_INPUT_COST_PER_MILLION
        + luna_output * LUNA_OUTPUT_COST_PER_MILLION
    ) / 1_000_000

    jev_display = annotate(
        picture,
        jev_box,
        args.query,
        jev_answer.confidence,
        jev_seconds,
        jev_cost,
        "Jev",
    )
    luna_display = annotate(
        picture,
        (luna_left, luna_top, luna_right, luna_bottom),
        args.query,
        float(luna_result["confidence"]),
        luna_seconds,
        luna_cost,
        "Luna",
    )
    final = PILImage.new(
        "RGB",
        (jev_display.width + luna_display.width, max(jev_display.height, luna_display.height)),
        "white",
    )
    final.paste(jev_display, (0, 0))
    final.paste(luna_display, (jev_display.width, 0))

    print(f"Jev confidence: {jev_answer.confidence}")
    print(f"Jev usage: {jev_input} input, {jev_output} output tokens")
    print(f"Jev cost: ${jev_cost:.6f}")
    print(f"Jev response time: {jev_seconds:.2f} seconds")
    print(f"Luna confidence: {luna_result['confidence']}")
    print(f"Luna usage: {luna_input} input, {luna_output} output tokens")
    print(f"Luna cost: ${luna_cost:.6f}")
    print(f"Luna response time: {luna_seconds:.2f} seconds")
    final.show(title=f"Jev and Luna: {args.query}")


if __name__ == "__main__":
    main()
