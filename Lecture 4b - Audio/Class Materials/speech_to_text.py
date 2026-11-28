import argparse
from contextlib import suppress

from speech import (
    AUDIO_ANALYSIS_MODEL,
    TRANSCRIBE_MODEL,
    record_until_enter,
    record_until_silence,
    transcribe_audio,
    transcribe_audio_with_cues,
)
from usage import print_usage


def main(model: str, record_mode: str) -> None:
    usages: list[tuple[str, object]] = []
    record = record_until_enter if record_mode == 'enter' else record_until_silence

    print('Speech To Text Demo')
    print('Compare file transcription with Realtime speech analysis.')
    print(f'Transcription model: {TRANSCRIBE_MODEL}')
    print(f'Realtime model: {model}')
    print(f'Recording mode: {record_mode}')
    print('Say "quit" to finish.')
    while True:
        audio_path = record()
        try:
            transcript = transcribe_audio(audio_path, model=TRANSCRIBE_MODEL, usages=usages)
            print('\nStandard transcription:')
            print(transcript or '[no transcript returned]')

            realtime_transcript, audio_cues = transcribe_audio_with_cues(
                audio_path,
                model=model,
                usages=usages,
            )
        finally:
            with suppress(FileNotFoundError):
                audio_path.unlink()

        print('\nRealtime transcription:')
        print(realtime_transcript or '[no transcript returned]')
        print(f'Audio cues: {audio_cues or "[none reported]"}')

        # Use the standard transcription model for the spoken quit command.
        if transcript.strip().strip(' .!?').casefold() == 'quit':
            break

    if usages:
        print()
        print_usage(usages)


if __name__ == '__main__':
    parser = argparse.ArgumentParser('SpeechToTextDemo')
    parser.add_argument('--model', default=AUDIO_ANALYSIS_MODEL, help='Realtime audio analysis model.')
    parser.add_argument(
        '--mode',
        choices=['enter', 'silence'],
        default='enter',
        help='Stop recording with Enter (default) or after a pause in speech.',
    )
    args = parser.parse_args()
    main(args.model, args.mode)
