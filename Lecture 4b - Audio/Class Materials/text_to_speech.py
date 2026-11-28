import argparse
from contextlib import suppress
from pathlib import Path

from speech import (
    REALTIME_TTS_MODEL,
    TTS_MODEL,
    TTS_SPEED,
    generate_speech,
    generate_speech_realtime,
    play_audio,
)
from usage import print_usage

DEFAULT_TEXT = 'Hello. This is a demo converting text to speech.'
DEFAULT_INSTRUCTIONS = 'Speak in a clear, conversational, friendly tone.'
DEFAULT_VOICE = 'marin'
VOICES = ('alloy', 'ash', 'ballad', 'coral', 'echo', 'sage', 'shimmer', 'verse', 'marin', 'cedar')
MIN_SPEED = 0.25
MAX_SPEED = 1.5


def load_text(text: str | None, text_file: Path | None) -> str:
    """Resolve the text to speak from a literal string or a file."""
    if text_file:
        return text_file.read_text().strip()
    if text:
        return text.strip()
    return ''


def parse_speed(value: str) -> float:
    """Parse a speed supported by both speech generation backends."""
    try:
        speed = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError('Speed must be a number.') from exc
    if not MIN_SPEED <= speed <= MAX_SPEED:
        raise argparse.ArgumentTypeError(
            f'Speed must be between {MIN_SPEED} and {MAX_SPEED} for both models.'
        )
    return speed


def show_menu(text: str, voice: str, speed: float, instructions: str) -> None:
    """Display the current settings and available commands."""
    preview = ' '.join(text.split())
    if len(preview) > 100:
        preview = preview[:97] + '...'

    print('\nWhat do you want to do?')
    print(f'v) change voice ({voice})')
    print(f's) change speed ({speed:g})')
    print(f'i) change instructions ({instructions!r})')
    print(f't) change text ({preview!r})')
    print(f'p) play with traditional TTS ({TTS_MODEL})')
    print(f'r) play with Realtime ({REALTIME_TTS_MODEL})')
    print('q) quit')


def main(
    text: str | None,
    text_file: Path | None,
    instructions: str,
    voice: str,
    speed: float = TTS_SPEED,
) -> None:
    usages: list[tuple[str, object]] = []
    current_text = load_text(text, text_file)
    current_instructions = instructions
    current_voice = voice
    current_speed = speed

    print('Text To Speech Demo')
    print('The same text and settings can be played with either speech API.')
    print('Shared voices:', ', '.join(VOICES))

    running = True
    while running:
        show_menu(current_text, current_voice, current_speed, current_instructions)
        command = input('Command: ').strip().lower()

        if command in {'q', 'quit'}:
            running = False
        elif command == 'v':
            print('Shared voices:', ', '.join(VOICES))
            new_voice = input(f'Voice [{current_voice}]: ').strip().lower()
            if new_voice in VOICES:
                current_voice = new_voice
            elif new_voice:
                print('Choose one of the shared voices shown above.')
        elif command == 's':
            new_speed = input(f'Speed, {MIN_SPEED} to {MAX_SPEED} [{current_speed:g}]: ').strip()
            if new_speed:
                try:
                    current_speed = parse_speed(new_speed)
                except argparse.ArgumentTypeError as exc:
                    print(exc)
        elif command == 'i':
            new_instructions = input('New speaking instructions (Enter keeps the current setting): ').strip()
            if new_instructions:
                current_instructions = new_instructions
        elif command == 't':
            new_text = input('New text (Enter keeps the current text): ').strip()
            if new_text:
                current_text = new_text
        elif command in {'p', 'r'}:
            if not current_text:
                print('Set some text first with t.')
                continue

            if command == 'p':
                generator = generate_speech
                model = TTS_MODEL
            else:
                generator = generate_speech_realtime
                model = REALTIME_TTS_MODEL

            audio_path = generator(
                current_text,
                model=model,
                voice=current_voice,
                instructions=current_instructions,
                speed=current_speed,
                usages=usages,
            )
            try:
                play_audio(audio_path)
            finally:
                with suppress(FileNotFoundError):
                    audio_path.unlink()
        else:
            print('Unknown command. Choose one of the listed options.')

    if usages:
        print()
        print_usage(usages)


if __name__ == '__main__':
    parser = argparse.ArgumentParser('TextToSpeechDemo')
    parser.add_argument('--text', default=DEFAULT_TEXT)
    parser.add_argument('--text-file', type=Path, default=None)
    parser.add_argument('--instructions', default=DEFAULT_INSTRUCTIONS)
    parser.add_argument('--voice', default=DEFAULT_VOICE, choices=VOICES)
    parser.add_argument('--speed', type=parse_speed, default=TTS_SPEED)
    args = parser.parse_args()
    main(args.text, args.text_file, args.instructions, args.voice, args.speed)
