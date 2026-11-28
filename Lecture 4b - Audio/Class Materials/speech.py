import asyncio
import base64
import json
import os
import re
import ssl
import subprocess
import tempfile
import time
import wave
from contextlib import suppress
from pathlib import Path
from types import SimpleNamespace

import certifi
import websockets
from openai import OpenAI

openai_client = OpenAI()

TTS_MODEL = 'gpt-4o-mini-tts'
TTS_VOICE = 'nova'
TTS_SPEED = 1.3
REALTIME_TTS_MODEL = 'gpt-realtime-2.1-mini'
AUDIO_ANALYSIS_MODEL = 'gpt-realtime-2.1'
TRANSCRIBE_MODEL = 'gpt-transcribe'
FFMPEG_PATH = '/opt/homebrew/bin/ffmpeg'
REALTIME_SAMPLE_RATE = 24000
REALTIME_CHUNK_BYTES = 48000
AUDIO_INPUT_DEVICE = ':1'                   # configure this for your audio device (run: ffmpeg -f avfoundation -list_devices true -i "")
SILENCE_DURATION_SECONDS = 0.2
SILENCE_THRESHOLD = '-60dB'
MAX_RECORDING_SECONDS = 12.0
MAX_WAIT_FOR_SPEECH_SECONDS = 8.0


def _write_speech_audio(response, out_path: Path) -> None:
    """Write TTS audio bytes from the API response to a local file."""
    if hasattr(response, 'write_to_file'):
        response.write_to_file(str(out_path))
        return

    content = getattr(response, 'content', None)
    if content is None and hasattr(response, 'read'):
        content = response.read()
    if content is None:
        raise RuntimeError('Unable to extract audio bytes from speech response.')
    out_path.write_bytes(content)


def generate_speech(
    text: str,
    model: str = TTS_MODEL,
    voice: str = TTS_VOICE,
    instructions: str = 'Speak in a clear, conversational, encouraging tone.',
    speed: float = TTS_SPEED,
    usages: list[tuple[str, object]] | None = None,
) -> Path:
    """Generate a temporary WAV file from text."""
    with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as handle:
        audio_path = Path(handle.name)

    try:
        response = openai_client.audio.speech.create(
            model=model,
            voice=voice,
            input=text,
            instructions=instructions,
            response_format='wav',
            speed=speed,
        )
        _write_speech_audio(response, audio_path)
    except Exception:
        with suppress(FileNotFoundError):
            audio_path.unlink()
        raise

    usage = getattr(response, 'usage', None)
    if usages is not None and usage is not None:
        usages.append((model, usage))
    return audio_path


def generate_speech_realtime(
    text: str,
    model: str = REALTIME_TTS_MODEL,
    voice: str = TTS_VOICE,
    instructions: str = 'Speak in a clear, conversational, encouraging tone.',
    speed: float = TTS_SPEED,
    usages: list[tuple[str, object]] | None = None,
) -> Path:
    """Generate a temporary WAV file from text through a Realtime session."""
    if not 0.25 <= speed <= 1.5:
        raise ValueError('Realtime speech speed must be between 0.25 and 1.5.')

    api_key = os.environ.get('OPENAI_API_KEY')
    if not api_key:
        raise RuntimeError('OPENAI_API_KEY is not set.')

    realtime_instructions = (
        'You are a text-to-speech renderer. Read the text in the user message aloud exactly as '
        'written. Do not answer its meaning, paraphrase, summarize, translate, correct, or add '
        'words. Speak only the supplied text. Follow these delivery instructions: '
        f'{instructions}'
    )

    async def request_speech() -> tuple[bytes, dict | None]:
        url = f'wss://api.openai.com/v1/realtime?model={model}'
        ssl_context = ssl.create_default_context(cafile=certifi.where())
        async with websockets.connect(
            url,
            additional_headers={'Authorization': f'Bearer {api_key}'},
            max_size=None,
            ssl=ssl_context,
        ) as ws:
            async def send(event: dict) -> None:
                await ws.send(json.dumps(event))

            async def receive() -> dict:
                return json.loads(await ws.recv())

            await send({
                'type': 'session.update',
                'session': {
                    'type': 'realtime',
                    'model': model,
                    'instructions': realtime_instructions,
                    'output_modalities': ['audio'],
                    'audio': {
                        'output': {
                            'format': {
                                'type': 'audio/pcm',
                                'rate': REALTIME_SAMPLE_RATE,
                            },
                            'voice': voice,
                            'speed': speed,
                        },
                    },
                },
            })

            while True:
                event = await receive()
                if event.get('type') == 'session.updated':
                    break
                if event.get('type') == 'error':
                    error = event.get('error', {})
                    raise RuntimeError(error.get('message', 'Realtime session setup failed.'))

            await send({
                'type': 'conversation.item.create',
                'item': {
                    'type': 'message',
                    'role': 'user',
                    'content': [{'type': 'input_text', 'text': text}],
                },
            })
            await send({'type': 'response.create', 'response': {'output_modalities': ['audio']}})

            audio_chunks: list[bytes] = []
            usage = None
            while True:
                event = await receive()
                event_type = event.get('type')
                if event_type == 'response.output_audio.delta':
                    audio_chunks.append(base64.b64decode(event.get('delta', '')))
                elif event_type == 'response.done':
                    response = event.get('response') or {}
                    if response.get('status') != 'completed':
                        detail = response.get('status_details') or response.get('status')
                        raise RuntimeError(f'Realtime speech generation did not complete: {detail}')
                    usage = response.get('usage')
                    break
                elif event_type == 'error':
                    error = event.get('error', {})
                    raise RuntimeError(error.get('message', 'Realtime speech generation failed.'))

            return b''.join(audio_chunks), usage

    audio_bytes, usage = asyncio.run(request_speech())
    if not audio_bytes:
        raise RuntimeError('Realtime model completed without returning audio data.')

    with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as handle:
        audio_path = Path(handle.name)

    try:
        with wave.open(str(audio_path), 'wb') as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(REALTIME_SAMPLE_RATE)
            wav_file.writeframes(audio_bytes)
    except Exception:
        with suppress(FileNotFoundError):
            audio_path.unlink()
        raise

    if usages is not None and usage:
        def to_namespace(value):
            if isinstance(value, dict):
                return SimpleNamespace(**{key: to_namespace(item) for key, item in value.items()})
            return value

        usages.append((model, to_namespace(usage)))

    return audio_path


def play_audio(audio_path: Path) -> None:
    """Play a WAV file through the system audio output."""
    subprocess.run(
        ['/usr/bin/afplay', str(audio_path)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def speak_text(message: str) -> None:
    """Generate, play, and clean up speech for the agent demos."""
    audio_path = generate_speech(message)
    try:
        play_audio(audio_path)
    finally:
        with suppress(FileNotFoundError):
            audio_path.unlink()


def record_until_enter() -> Path:
    """Record microphone audio until Enter is pressed a second time."""
    input('Press Enter to start recording. ')

    with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as handle:
        audio_path = Path(handle.name)

    process = subprocess.Popen(
        [
            FFMPEG_PATH,
            '-nostdin',
            '-hide_banner',
            '-loglevel',
            'error',
            '-y',
            '-f',
            'avfoundation',
            '-i',
            AUDIO_INPUT_DEVICE,
            '-ac',
            '1',
            '-ar',
            '16000',
            str(audio_path),
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )

    try:
        input('Recording... press Enter to stop. ')
    finally:
        with suppress(ProcessLookupError):
            process.terminate()
        with suppress(subprocess.TimeoutExpired):
            process.wait(timeout=5)
        if process.poll() is None:
            with suppress(ProcessLookupError):
                process.kill()

    if not audio_path.exists() or audio_path.stat().st_size == 0:
        raise RuntimeError('No audio was captured from the microphone.')

    return audio_path


def record_until_silence() -> Path:
    """Record microphone audio to a temporary WAV file until the user stops speaking."""
    with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as handle:
        audio_path = Path(handle.name)

    print('Listening...')
    process = subprocess.Popen(
        [
            FFMPEG_PATH,
            '-nostdin',
            '-hide_banner',
            '-y',
            '-f',
            'avfoundation',
            '-i',
            AUDIO_INPUT_DEVICE,
            '-ac',
            '1',
            '-ar',
            '16000',
            '-af',
            f'silencedetect=noise={SILENCE_THRESHOLD}:d={SILENCE_DURATION_SECONDS}',
            str(audio_path),
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        stdin=subprocess.DEVNULL,
        text=True,
        bufsize=1,
    )

    heard_speech = False
    start_time = time.monotonic()
    stderr_lines: list[str] = []

    try:
        assert process.stderr is not None
        for line in process.stderr:
            stderr_lines.append(line.rstrip())
            if len(stderr_lines) > 40:
                stderr_lines.pop(0)

            elapsed = time.monotonic() - start_time

            if 'silence_end:' in line:
                heard_speech = True
            elif heard_speech and 'silence_start:' in line:
                break

            if elapsed >= MAX_RECORDING_SECONDS:
                break
    finally:
        with suppress(ProcessLookupError):
            process.terminate()
        with suppress(subprocess.TimeoutExpired):
            process.wait(timeout=5)
        if process.poll() is None:
            with suppress(ProcessLookupError):
                process.kill()

    if process.returncode not in (0, 255):
        stderr_tail = '\n'.join(stderr_lines[-10:])
        raise RuntimeError(f'Audio capture failed.\n{stderr_tail}')

    if not audio_path.exists() or audio_path.stat().st_size == 0:
        raise RuntimeError('No audio was captured from the microphone.')

    return audio_path


def transcribe_audio(
    audio_path: Path,
    model: str = TRANSCRIBE_MODEL,
    usages: list[tuple[str, object]] | None = None,
) -> str:
    """Send recorded audio to the transcription model and return the text."""
    with audio_path.open('rb') as audio_file:
        response = openai_client.audio.transcriptions.create(
            file=audio_file,
            model=model,
        )

    usage = getattr(response, 'usage', None)
    if usages is not None and usage is not None:
        usages.append((model, usage))

    if isinstance(response, str):
        return response.strip()

    text = getattr(response, 'text', '')
    return text.strip()


def transcribe_audio_with_cues(
    audio_path: Path,
    model: str = AUDIO_ANALYSIS_MODEL,
    usages: list[tuple[str, object]] | None = None,
) -> tuple[str, str]:
    """Return a transcript and vocal cues from one Realtime API session."""
    try:
        pcm_audio = subprocess.run(
            [
                FFMPEG_PATH,
                '-nostdin',
                '-hide_banner',
                '-loglevel',
                'error',
                '-i',
                str(audio_path),
                '-f',
                's16le',
                '-acodec',
                'pcm_s16le',
                '-ac',
                '1',
                '-ar',
                str(REALTIME_SAMPLE_RATE),
                '-',
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ).stdout
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode(errors='replace').strip()
        raise RuntimeError(f'Could not convert the recording for Realtime audio analysis. {detail}') from exc

    api_key = os.environ.get('OPENAI_API_KEY')
    if not api_key:
        raise RuntimeError('OPENAI_API_KEY is not set.')

    async def analyze_audio() -> tuple[str, dict | None]:
        url = f'wss://api.openai.com/v1/realtime?model={model}'
        ssl_context = ssl.create_default_context(cafile=certifi.where())
        async with websockets.connect(
            url,
            additional_headers={'Authorization': f'Bearer {api_key}'},
            max_size=None,
            ssl=ssl_context,
        ) as ws:
            async def send(event: dict) -> None:
                await ws.send(json.dumps(event))

            async def receive() -> dict:
                return json.loads(await ws.recv())

            await send({
                'type': 'session.update',
                'session': {
                    'type': 'realtime',
                    'model': model,
                    'output_modalities': ['text'],
                    'instructions': (
                        'Analyze the supplied recording. Transcribe the spoken words faithfully, '
                        'preserving names and numbers; mark unclear words as [inaudible] rather '
                        'than guessing. Separately describe observable vocal cues such as pace, '
                        'pitch movement, emphasis, pauses, and volume. Summarize the the audio '
                        'cues with one or two words capturing your best assessment of the '
                        'speaker\'s emotion. Do not infer emotion from the words alone. '
                        'Return two labeled sections exactly: '
                        'Transcript: followed by the spoken words, then Audible delivery cues: '
                        'followed by the voice analysis. If there is no intelligible speech, say so.'
                    ),
                    'audio': {
                        'input': {
                            'format': {
                                'type': 'audio/pcm',
                                'rate': REALTIME_SAMPLE_RATE,
                            },
                            'turn_detection': None,
                        },
                    },
                },
            })

            while True:
                event = await receive()
                if event.get('type') == 'session.updated':
                    break
                if event.get('type') == 'error':
                    error = event.get('error', {})
                    raise RuntimeError(error.get('message', 'Realtime session setup failed.'))

            for start in range(0, len(pcm_audio), REALTIME_CHUNK_BYTES):
                chunk = pcm_audio[start:start + REALTIME_CHUNK_BYTES]
                await send({
                    'type': 'input_audio_buffer.append',
                    'audio': base64.b64encode(chunk).decode('ascii'),
                })
            await send({'type': 'input_audio_buffer.commit'})

            while True:
                event = await receive()
                if event.get('type') == 'input_audio_buffer.committed':
                    break
                if event.get('type') == 'error':
                    error = event.get('error', {})
                    raise RuntimeError(error.get('message', 'Realtime audio input failed.'))

            await send({'type': 'response.create', 'response': {'output_modalities': ['text']}})
            text_parts: list[str] = []
            usage = None
            while True:
                event = await receive()
                event_type = event.get('type')
                if event_type == 'response.output_text.delta':
                    text_parts.append(event.get('delta', ''))
                elif event_type == 'response.done':
                    usage = (event.get('response') or {}).get('usage')
                    break
                elif event_type == 'error':
                    error = event.get('error', {})
                    raise RuntimeError(error.get('message', 'Realtime audio analysis failed.'))

            return ''.join(text_parts).strip(), usage

    response_text, usage = asyncio.run(analyze_audio())
    match = re.search(
        r'Transcript:\s*(.*?)\s*Audible delivery cues:\s*(.*)',
        response_text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not match:
        raise RuntimeError('Realtime model returned speech analysis in an unexpected format.')

    transcript = match.group(1).strip().strip('"“”')
    audio_cues = match.group(2).strip()
    if usages is not None and usage:
        def to_namespace(value):
            if isinstance(value, dict):
                return SimpleNamespace(**{key: to_namespace(item) for key, item in value.items()})
            return value

        usages.append((model, to_namespace(usage)))
    return transcript, audio_cues


def listen_for_user() -> str:
    """Record the user, transcribe the speech, and return the resulting text."""
    for attempt in range(2):
        audio_path = record_until_silence()
        try:
            transcript = transcribe_audio(audio_path)
        finally:
            with suppress(FileNotFoundError):
                audio_path.unlink()

        if transcript:
            print(f'User: {transcript}')
            return transcript

        if attempt == 0:
            print('I did not catch that. Please try again.')

    raise RuntimeError(
        'Audio was recorded twice, but no transcript was returned. '
        'Try speaking louder, closer to the microphone, or increasing the pause after you finish speaking.'
    )
