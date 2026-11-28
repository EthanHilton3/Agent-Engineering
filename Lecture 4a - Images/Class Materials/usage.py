# Pricing per 1M tokens (USD) for current OpenAI models, including audio-capable models,
# from the official OpenAI pricing page.
import logging
import sys

from openai.types.responses import ResponseUsage

logger = logging.getLogger(__name__)

PRICING = {
    # Current general-purpose and reasoning models.
    'gpt-6-astra': {'input': 10.00, 'cached': 1.00, 'output': 50.00},
    'gpt-6-sol': {'input': 2.00, 'cached': 0.20, 'output': 10.00},
    'gpt-6-luna': {'input': 0.10, 'cached': 0.01, 'output': 0.50},
    'gpt-5.6-sol': {'input': 4.00, 'cached': 0.40, 'output': 20.00},
    'gpt-5.6-terra': {'input': 2.00, 'cached': 0.20, 'output': 12.00},
    'gpt-5.6-luna': {'input': 0.20, 'cached': 0.02, 'output': 1.20},
    'gpt-5.6-cyber': {'input': 12.50, 'cached': 1.25, 'output': 75.00},
    'gpt-daybreak-blue-latest': {'input': 4.00, 'cached': 0.40, 'output': 20.00},
    'gpt-daybreak-red-latest': {'input': 12.50, 'cached': 1.25, 'output': 75.00},
    'chat-latest': {'input': 5.00, 'cached': 0.50, 'output': 30.00},
    'gpt-5.4': {'input': 2.25, 'cached': 0.225, 'output': 18.00},
    'gpt-5.4-pro': {'input': 27.00, 'cached': 0.0, 'output': 216.00},
    'gpt-5.3-chat-latest': {'input': 1.75, 'cached': 0.175, 'output': 14.00},
    'gpt-5.3-codex': {'input': 1.75, 'cached': 0.175, 'output': 14.00},
    'gpt-5.2': {'input': 1.75, 'cached': 0.175, 'output': 14.00},
    'gpt-5.2-chat-latest': {'input': 1.75, 'cached': 0.175, 'output': 14.00},
    'gpt-5.2-codex': {'input': 1.75, 'cached': 0.175, 'output': 14.00},
    'gpt-5.2-pro': {'input': 21.00, 'cached': 0.0, 'output': 168.00},
    'gpt-5.1': {'input': 1.25, 'cached': 0.125, 'output': 10.00},
    'gpt-5.1-chat-latest': {'input': 1.25, 'cached': 0.125, 'output': 10.00},
    'gpt-5.1-codex': {'input': 1.25, 'cached': 0.125, 'output': 10.00},
    'gpt-5.1-codex-max': {'input': 1.25, 'cached': 0.125, 'output': 10.00},
    'gpt-5': {'input': 1.25, 'cached': 0.125, 'output': 10.00},
    'gpt-5-chat-latest': {'input': 1.25, 'cached': 0.125, 'output': 10.00},
    'gpt-5-codex': {'input': 1.25, 'cached': 0.125, 'output': 10.00},
    'gpt-5-pro': {'input': 15.00, 'cached': 0.0, 'output': 120.00},
    'gpt-5-mini': {'input': 0.25, 'cached': 0.025, 'output': 2.00},
    'gpt-5-nano': {'input': 0.05, 'cached': 0.005, 'output': 0.40},
    'gpt-4.1': {'input': 2.00, 'cached': 0.50, 'output': 8.00},
    'gpt-4.1-mini': {'input': 0.40, 'cached': 0.10, 'output': 1.60},
    'gpt-4.1-nano': {'input': 0.10, 'cached': 0.025, 'output': 0.40},
    'gpt-4o-transcribe': {'input': 0.0, 'cached': 0.0, 'output': 10.00, 'audio_input': 2.50},
    'gpt-4o-mini-transcribe': {'input': 0.0, 'cached': 0.0, 'output': 5.00, 'audio_input': 1.25},
    'gpt-4o-mini-tts': {'input': 0.60, 'cached': 0.0, 'output': 0.0, 'audio_output': 12.00},
    'gpt-4o-audio-preview': {
        'input': 2.50,
        'cached': 1.25,
        'output': 10.00,
        'audio_input': 40.00,
        'audio_output': 80.00,
    },
    'gpt-4o-mini-audio-preview': {
        'input': 0.15,
        'cached': 0.075,
        'output': 0.60,
        'audio_input': 10.00,
        'audio_output': 20.00,
    },
    'gpt-audio': {
        'input': 2.50,
        'cached': 1.25,
        'output': 10.00,
        'audio_input': 32.00,
        'audio_output': 64.00,
    },
    'gpt-audio-mini': {'input': 0.60, 'cached': 0.30, 'output': 2.40},
    'gpt-realtime-2.1': {
        'input': 4.00,
        'cached': 0.40,
        'output': 24.00,
        'audio_input': 32.00,
        'audio_output': 64.00,
    },
    'gpt-realtime-2.1-mini': {
        'input': 0.60,
        'cached': 0.06,
        'output': 2.40,
        'audio_input': 10.00,
        'audio_output': 20.00,
    },
    'gpt-image-2.5-sunburst': {'input': 5.00, 'cached': 1.25, 'output': 0.0},
    'gpt-image-2.5-flare': {'input': 5.00, 'cached': 1.25, 'output': 0.0},
    'whisper-1': {'input': 0.006, 'cached': 0.0, 'output': 0.0},
}

IMAGE_PRICING = {
    # Standard USD rates per 1M tokens for the hosted image generation tool.
    'gpt-image-2.6-sunburst': {
        'text_input': 5.00,
        'cached_text_input': 1.25,
        'text_output': 0.0,
        'image_input': 8.00,
        'cached_image_input': 2.00,
        'image_output': 30.00,
    },
    'gpt-image-1.5': {
        'text_input': 5.00,
        'cached_text_input': 1.25,
        'text_output': 10.00,
        'image_input': 8.00,
        'cached_image_input': 2.00,
        'image_output': 32.00,
    },
}


def _field(value, name: str, default=None):
    if isinstance(value, dict):
        return value.get(name, default)
    return getattr(value, name, default)


def _reported_image_tool_usage(response):
    tool_usage = _field(response, 'tool_usage')
    if tool_usage is None:
        tool_usage = _field(_field(response, 'model_extra'), 'tool_usage')
    image_usage = _field(tool_usage, 'image_gen')
    if image_usage and (
        (_field(image_usage, 'input_tokens', 0) or 0)
        or (_field(image_usage, 'output_tokens', 0) or 0)
    ):
        return image_usage
    return None


async def get_image_tool_usage(response, client):
    usage = _reported_image_tool_usage(response)
    if usage is not None:
        return usage
    try:
        retrieved = await client.responses.retrieve(response.id)
    except Exception as exc:
        logger.warning('Could not retrieve image tool usage: %s', exc)
        return None
    return _reported_image_tool_usage(retrieved)


def _aggregate_image_usage(usages: list) -> dict[str, int]:
    totals = {
        'text_input': 0,
        'image_input': 0,
        'cached_text_input': 0,
        'cached_image_input': 0,
        'text_output': 0,
        'image_output': 0,
        'unclassified_output': 0,
    }
    for usage in usages:
        input_details = _field(usage, 'input_tokens_details')
        totals['text_input'] += _field(input_details, 'text_tokens', 0) or 0
        totals['image_input'] += _field(input_details, 'image_tokens', 0) or 0

        cached_details = _field(usage, 'cached_tokens_details')
        totals['cached_text_input'] += _field(cached_details, 'cached_text_tokens', 0) or 0
        totals['cached_image_input'] += _field(cached_details, 'cached_image_tokens', 0) or 0

        output_details = _field(usage, 'output_tokens_details')
        text_output = _field(output_details, 'text_tokens', 0) or 0
        image_output = _field(output_details, 'image_tokens', 0) or 0
        totals['text_output'] += text_output
        totals['image_output'] += image_output
        totals['unclassified_output'] += max(
            (_field(usage, 'output_tokens', 0) or 0) - text_output - image_output,
            0,
        )
    return totals


def _image_cost_usd(model: str, totals: dict[str, int]) -> float | None:
    rates = IMAGE_PRICING.get(model)
    if rates is None:
        return None
    cost = 0.0
    for modality in ('text', 'image'):
        input_tokens = totals[f'{modality}_input']
        cached_tokens = totals[f'cached_{modality}_input']
        cost += max(input_tokens - cached_tokens, 0) * rates[f'{modality}_input']
        cost += cached_tokens * rates[f'cached_{modality}_input']
        cost += totals[f'{modality}_output'] * rates[f'{modality}_output']
    # Treat output without a modality breakdown as image output.
    cost += totals['unclassified_output'] * rates['image_output']
    return cost / 1_000_000


def _calculate_cost_usd(totals: dict[str, dict]) -> float:
    total = 0
    for model, usage in totals.items():
        rates = PRICING.get(model)
        if not rates:
            logger.warning('No pricing rates configured for model %s', model)
            continue

        audio_input = usage.get('audio_input', 0)
        audio_output = usage.get('audio_output', 0)
        text_input = max(usage['input'] - usage['cached'] - audio_input, 0)
        cached_input = usage['cached']
        text_output = max(usage['output'] - audio_output, 0)

        total += text_input * rates.get('input', 0.0)
        total += cached_input * rates.get('cached', rates.get('input', 0.0))
        total += text_output * rates.get('output', 0.0)
        total += audio_input * rates.get('audio_input', 0.0)
        total += audio_output * rates.get('audio_output', 0.0)
    # Prices are per 1M tokens.
    return total / 1_000_000


def _aggregate_usage(usages: list[tuple[str, ResponseUsage]]):
    total = {}
    for model, usage in usages:
        if model not in total:
            total[model] = {
                'input': 0,
                'cached': 0,
                'output': 0,
                'reasoning': 0,
                'audio_input': 0,
                'audio_output': 0,
            }
        total[model]['input'] += usage.input_tokens
        if hasattr(usage, 'input_tokens_details'):
            total[model]['cached'] += usage.input_tokens_details.cached_tokens
        if hasattr(usage, 'input_token_details'):
            total[model]['audio_input'] += getattr(usage.input_token_details, 'audio_tokens', 0)
        total[model]['output'] += usage.output_tokens
        if hasattr(usage, 'output_tokens_details'):
            total[model]['reasoning'] += usage.output_tokens_details.reasoning_tokens
        if hasattr(usage, 'output_token_details'):
            total[model]['audio_output'] += getattr(usage.output_token_details, 'audio_tokens', 0)
    return total


def print_usage(usages: list[tuple[str, ResponseUsage]], file=sys.stderr):
    print(' Usage '.center(30, '-'), file=file)
    totals = _aggregate_usage(usages)
    for model, total in totals.items():
        print(model.center(30, '~'), file=file)
        for key, value in total.items():
            if value:
                print(f'{key.title()} (tokens):', value, file=file)
        cost = _calculate_cost_usd({model: total})
        print(f'{model} cost (USD): ${cost:.6f}', file=file)

    cost = _calculate_cost_usd(totals)
    print('~'*30, file=file)
    print(f'Total cost (USD): ${cost:.6f}', file=file)


def format_usage_markdown(
    model: str,
    usages: list[ResponseUsage],
    image_model: str | None = None,
    image_usages: list | None = None,
    image_tool_calls: int = 0,
) -> str:
    """Format single-model usage as Markdown for lecture UIs."""
    if not isinstance(usages, list):
        usages = [usages]
    totals = _aggregate_usage([(model, usage) for usage in usages])
    total = totals.get(model, {
        'input': 0,
        'cached': 0,
        'output': 0,
        'reasoning': 0,
        'audio_input': 0,
        'audio_output': 0,
    })
    cost = _calculate_cost_usd({model: total})
    token_table = '\n'.join(
        f"| {key.title()} | {value} |"
        for key, value in total.items()
        if value
    )
    cost_label = 'Model cost (estimated)' if image_tool_calls and image_model else 'Total cost'
    markdown = (
        "# Usage\n\n"
        f"**Model**: `{model}`\n\n"
        "|    | Tokens |\n"
        "|----|--------|\n"
        f"{token_table}\n\n"
        f"**{cost_label}**: ${cost:.6f}\n"
    )
    if not image_tool_calls or not image_model:
        return markdown

    image_usages = image_usages or []
    if not image_usages:
        return markdown + f"\n**Image model**: `{image_model}` — image token counts were unavailable for this call.\n"

    image_totals = _aggregate_image_usage(image_usages)
    image_cost = _image_cost_usd(image_model, image_totals)
    image_table = '\n'.join(
        f'| {key.replace("_", " ").title()} | {value} |'
        for key, value in image_totals.items()
        if value
    )
    markdown += (
        f"\n**Image model**: `{image_model}`\n\n"
        "|    | Tokens |\n"
        "|----|--------|\n"
        f"{image_table}\n\n"
    )
    if image_totals['unclassified_output']:
        markdown += '*Output breakdown was not reported; output tokens are priced as image tokens.*\n\n'
    if image_cost is None:
        return markdown + '**Image cost**: rate unavailable.\n'
    markdown += (
        f'**Image cost (estimated)**: ${image_cost:.6f}\n\n'
        + f'**Combined cost of reported usage (estimated)**: ${cost + image_cost:.6f}\n\n'
    )
    return markdown
