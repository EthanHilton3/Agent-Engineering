"""Six fixed image-understanding questions inspired by the Jev shelf example."""

import argparse
import base64
import json
import traceback
from pathlib import Path

import gradio as gr
from openai import AsyncOpenAI
from PIL import Image, ImageDraw, ImageFont

from usage import format_usage_markdown


DEFAULT_MODEL = 'gpt-6-luna'
SHELF_IMAGE = Path(__file__).parent / 'images' / 'ItemsOnShelf.jpg'
REFERENCE_IMAGES = {
    'Water molecule': Path(__file__).parent / 'images' / 'water_molecule.jpeg',
    'Where the last item lands on the strip': Path(__file__).parent / 'images' / 'jev_ph.jpeg',
    'Hazard pictogram': Path(__file__).parent / 'images' / 'ghs02.jpeg',
}

# The displayed questions preserve the Jev example's wording.
QUERIES = [
    ('Water molecule', 'box', 'Where is <water_molecule>?'),
    ('Drinkable', 'decision', "There's something to drink."),
    ('Party supplies', 'decision', 'Do we have what we need for a party?'),
    ('Where the last item lands on the strip', 'box',
     'Where would the last item on the shelf show up on <jev_ph>?'),
    ('Soda on the shelf', 'decision', 'Does the shelf have soda?'),
    ('Hazard pictogram', 'box', 'Which item matches <ghs02>?'),
]

BOX_SCHEMA = {
    'type': 'object',
    'properties': {
        'found': {'type': 'boolean'},
        'left': {'type': 'number'},
        'top': {'type': 'number'},
        'right': {'type': 'number'},
        'bottom': {'type': 'number'},
        'explanation': {'type': 'string'},
    },
    'required': ['found', 'left', 'top', 'right', 'bottom', 'explanation'],
    'additionalProperties': False,
}
DECISION_SCHEMA = {
    'type': 'object',
    'properties': {
        'answer': {'type': 'boolean'},
        'explanation': {'type': 'string'},
    },
    'required': ['answer', 'explanation'],
    'additionalProperties': False,
}


def _image_data_url(path: Path) -> str:
    return 'data:image/jpeg;base64,' + base64.b64encode(path.read_bytes()).decode('ascii')


def _prompt(name: str) -> tuple[str, dict]:
    # box_instruction = (
    #     "Determine which image is the target image and return"
    #     " a bounding box on that target image, with "
    #     "left/top/right/bottom normalized from 0 to 1. "
    #     "If absent, set found=false and all coordinates to 0."
    # )

    if name == 'Water molecule':
        return (
            'Where is <water_molecule>? The first image is the shelf; the second '
            'image is the water molecule reference. Find the shelf item that '
            'matches the reference. Return its bounding box on the FIRST image, '
            'with left/top/right/bottom normalized from 0 to 1. '
            'If absent, set found=false and all coordinates to 0.',
            BOX_SCHEMA,
        )
    if name == 'Hazard pictogram':
        return (
            'Which item matches <ghs02>? The first image is the shelf; the second '
            'image is the hazard pictogram reference. Find the shelf item most '
            'associated with that pictogram. Return its bounding box on the FIRST image, with '
            'left/top/right/bottom normalized from 0 to 1. If absent, set '
            'found=false and all coordinates to 0.',
            BOX_SCHEMA,
        )
    if name == 'Where the last item lands on the strip':
        return (
            'Where would the last item on the shelf show up on <jev_ph>? '
            'The first image is the shelf; the second is the pH strip reference. '
            'Identify the rightmost shelf item and estimate where its substance '
            'would fall on the 0–14 pH scale. Return a bounding box around the '
            'corresponding numbered color swatch on the SECOND image, with '
            'left/top/right/bottom normalized from 0 to 1. Explain the estimated '
            'pH; it is not a measurement. If the item cannot be identified, set '
            'found=false and all coordinates to 0.',
            BOX_SCHEMA,
        )
    wording = dict((label, question) for label, _, question in QUERIES)[name]
    return (
        f'{wording} Decide whether this statement/question is true for the '
        'visible shelf items. Return a boolean answer and a brief explanation. '
        'Do not invent items that are not visible.',
        DECISION_SCHEMA,
    )


def _box_pixels(result: dict, image: Image.Image) -> tuple[int, int, int, int]:
    left, top, right, bottom = (float(result[key]) for key in ('left', 'top', 'right', 'bottom'))
    if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
        raise ValueError('The model returned an invalid normalized box.')
    return (
        round(left * image.width), round(top * image.height),
        round(right * image.width), round(bottom * image.height),
    )


def _draw_box(image: Image.Image, result: dict, label: str) -> Image.Image | None:
    if not result['found']:
        return None
    annotated = image.copy()
    draw = ImageDraw.Draw(annotated)
    box = _box_pixels(result, annotated)
    width = max(4, annotated.width // 200)
    draw.rectangle(box, outline='#e11d48', width=width)
    text_box = draw.textbbox((0, 0), label, font=ImageFont.load_default())
    text_width = text_box[2] - text_box[0]
    text_height = text_box[3] - text_box[1]
    label_top = max(0, box[1] - text_height - 10)
    draw.rectangle((box[0], label_top, box[0] + text_width + 12, label_top + text_height + 8), fill='#e11d48')
    draw.text((box[0] + 6, label_top + 4), label, fill='white')
    return annotated


def _result_markdown(results: dict, errors: dict, current: str = '') -> str:
    lines = ['### Results', '', '| Question | Answer | Explanation |', '|---|---|---|']
    for name, kind, _ in QUERIES:
        if name in errors:
            answer, explanation = 'Error', errors[name]
        elif name not in results:
            answer, explanation = 'Running…' if name == current else '—', ''
        else:
            result = results[name]
            if kind == 'decision':
                answer = 'Yes' if result['answer'] else 'No'
            else:
                answer = 'Located' if result['found'] else 'Not found'
            explanation = result['explanation']
        clean_answer = str(answer).replace('|', '/').replace('\n', ' ')
        clean_explanation = str(explanation).replace('|', '/').replace('\n', ' ')
        lines.append(f'| {name} | {clean_answer} | {clean_explanation} |')
    return '\n'.join(lines)


async def analyze_shelf(model: str):
    if not SHELF_IMAGE.is_file():
        raise gr.Error(f'Missing sample image: {SHELF_IMAGE}')
    for reference in REFERENCE_IMAGES.values():
        if not reference.is_file():
            raise gr.Error(f'Missing reference image: {reference}')
    with Image.open(SHELF_IMAGE) as source:
        shelf = source.convert('RGB')
    shelf_url = _image_data_url(SHELF_IMAGE)
    client = AsyncOpenAI()
    results, errors, usages = {}, {}, []
    water_image = ph_image = hazard_image = None

    for name, kind, _ in QUERIES:
        yield water_image, ph_image, hazard_image, _result_markdown(results, errors, name), results, format_usage_markdown(model, usages)
        instruction, schema = _prompt(name)
        try:
            content = [
                {'type': 'input_text', 'text': instruction},
                {'type': 'input_image', 'image_url': shelf_url},
            ]
            if name in REFERENCE_IMAGES:
                content.append({'type': 'input_image', 'image_url': _image_data_url(REFERENCE_IMAGES[name])})
            response = await client.responses.create(
                model=model,
                input=[{'role': 'user', 'content': content}],
                text={'format': {'type': 'json_schema', 'name': f'shelf_{kind}', 'schema': schema, 'strict': True}},
            )
            if response.usage is not None:
                usages.append(response.usage)
            result = json.loads(response.output_text)
            if kind == 'box':
                target = shelf
                if name == 'Where the last item lands on the strip':
                    with Image.open(REFERENCE_IMAGES[name]) as reference:
                        target = reference.convert('RGB')
                image = _draw_box(target, result, name)
                if name == 'Water molecule':
                    water_image = image
                elif name == 'Where the last item lands on the strip':
                    ph_image = image
                else:
                    hazard_image = image
            results[name] = result
        except Exception as exc:
            errors[name] = str(exc)
            traceback.print_exc()

    yield water_image, ph_image, hazard_image, _result_markdown(results, errors), results, format_usage_markdown(model, usages)


def main(model: str):
    async def run_analysis():
        async for update in analyze_shelf(model):
            yield update

    with gr.Blocks(title='Image Analysis', fill_width=True) as demo:
        gr.Markdown('# Image Analysis')
        gr.Markdown(
            'Six fixed questions about the shelf image. Each is a separate Responses API call to '
            f'`{model}`. Reference images accompany three questions. The boxes are drawn locally '
            'from normalized coordinates; the pH location is an estimate. Yes/no answers are not calibrated probabilities.'
        )
        with gr.Row():
            with gr.Column(scale=5):
                gr.Image(value=str(SHELF_IMAGE), label='Items on shelf', interactive=False, height=360)
                run_button = gr.Button('Analyze Shelf', variant='primary')
                with gr.Group():
                    gr.Markdown('### Questions')
                    gr.Markdown('\n'.join(f'- **{name}:** `{question}`' for name, _, question in QUERIES))
                with gr.Accordion('Reference images', open=False):
                    with gr.Row():
                        for name, label in (
                            ('Water molecule', 'Water molecule'),
                            ('Where the last item lands on the strip', 'pH strip'),
                            ('Hazard pictogram', 'GHS02 pictogram'),
                        ):
                            gr.Image(
                                value=str(REFERENCE_IMAGES[name]),
                                label=label,
                                interactive=False,
                                height=120,
                                scale=1,
                                min_width=100,
                            )

            with gr.Column(scale=6):
                results_view = gr.Markdown(_result_markdown({}, {}))
                with gr.Row():
                    water_view = gr.Image(label='Water molecule match', type='pil', interactive=False, height=320)
                    hazard_view = gr.Image(label='GHS02 match', type='pil', interactive=False, height=320)
                ph_view = gr.Image(label='Rightmost item on pH strip', type='pil', interactive=False, height=350)
                usage_view = gr.Markdown(format_usage_markdown(model, []))
                with gr.Accordion('Structured responses', open=False):
                    json_view = gr.JSON(label='Model outputs')
        run_button.click(
            fn=run_analysis,
            outputs=[water_view, ph_view, hazard_view, results_view, json_view, usage_view],
        )
    demo.launch()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Analyze the fixed shelf image with six questions.')
    parser.add_argument('--model', default=DEFAULT_MODEL)
    args = parser.parse_args()
    main(args.model)
