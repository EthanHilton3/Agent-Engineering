# Audio Demos

This directory contains several small demos for teaching speech, transcription, and realtime audio interaction with OpenAI models.

## `speech.py`
Shared helper module for the file-based audio steps:

- `record_until_enter()` and `record_until_silence()` capture microphone audio
  with `ffmpeg`; the demos choose the stopping behavior.
- `transcribe_audio(path, model=...)` sends a recording to the speech-to-text
  model. The default is `gpt-transcribe`.
- `generate_speech(text, model=..., voice=...)` creates a WAV file with the
  text-to-speech model. The default is `gpt-4o-mini-tts` (available to this
  project; deprecated January 6, 2027).
- `generate_speech_realtime(text, model=..., voice=...)` creates a WAV file by
  collecting the audio chunks from one Realtime WebSocket session. The default
  model is `gpt-realtime-2.1-mini`.
- `play_audio(path)` plays that file with `afplay`. `speak_text(text)` combines
  generation, playback, and cleanup for the agent and chained translation demos.

Change the default speech models near the top of this file. The file transcription
model remains the default for the chained agent and translation demos.
`speech_to_text.py` runs both this transcription model and a Realtime audio
analysis model on each clip. This helper is used by other demos and is not meant
to be run directly. Other Realtime demos stream microphone audio through
separate WebSocket paths.

## `speech_as_tool/`
Isolated agent demo showing spoken interaction exposed to an LLM as a tool call.

- `agents.py` runs an agent from a YAML configuration.
- `run_agent.py` implements the Responses API agent loop; `tools.py` registers
  and executes function tools.
- The agent's `talk_to_user` and `talk_to_user_realtime` tools return text to
  the agent after speaking to the user and listening for a reply. `realtime.py`
  implements the streamed-microphone version with `gpt-realtime-2.1` and uses
  `gpt-transcribe` to return the completed user turn; playback still finishes
  before listening starts.
- `talking_agent.yaml` configures a short national-park planning conversation;
  `twenty_questions.yaml` configures the animal guessing game.

Install the shared Python dependencies from this directory with
`python -m pip install -r requirements.txt`.

Run from this directory:

```bash
python -m speech_as_tool.agents speech_as_tool/talking_agent.yaml
python -m speech_as_tool.agents speech_as_tool/twenty_questions.yaml
```

## `speech_to_text.py`
Command-line comparison of standard transcription and Realtime audio analysis.
Each recorded WAV is sent to `gpt-transcribe` through the transcription
endpoint and to `gpt-realtime-2.1` through the Realtime WebSocket. The demo prints
both transcripts and the Realtime model's audible delivery cues. The standard
transcription determines whether the spoken command is `quit`.

- By default, press Enter to start recording and again to stop
- Use `--record-mode silence` to start immediately and stop after a pause in speech
- Prints both transcripts and an audio-based description of vocal delivery
- Keeps recording after each transcript; say "quit" to stop
- Tracks usage across runs and prints totals when you stop

Examples:

```bash
python speech_to_text.py
python speech_to_text.py --record-mode silence
```

## `text_to_speech.py`
Command-line comparison of the Speech API and Realtime audio generation. The
Realtime model is prompted to read the supplied text verbatim, but it may still
rephrase because it generates a response rather than synthesizing a fixed script.

- Change voice, speed, speaking instructions, and text while the demo is running
- Play the text with either the traditional TTS model or the Realtime model
- Uses only voices supported by both approaches; changing voice takes effect on
  the next playback because each Realtime playback starts a new session
- Plays the collected WAV file locally with `afplay`
- Tracks usage across runs and prints totals when you quit

Examples:

```bash
python text_to_speech.py
python text_to_speech.py --text "Hello class"
python text_to_speech.py --voice marin
python text_to_speech.py --speed 1.0 --instructions "Speak in a warm, friendly tone."
```

## `translate.py`
Command-line English speech translation in three modes.

- **Chained:** press Enter to start and stop a recording. The app prints the
  English transcript, translates that text with `gpt-6-luna`, then speaks the
  result with the same TTS helper used by the other demos. It then returns to
  the recording prompt; press Ctrl+C to quit.
- **Realtime:** streams the microphone to `gpt-realtime-translate`, prints both
  transcripts as they arrive, using `gpt-realtime-whisper` for the live input
  transcript and language-switch detection, and plays translated audio through
  the selected system output device. Press Enter to end the session and drain
  any remaining audio.
- **Turn:** streams the microphone to `gpt-realtime-2.1`, but waits for a pause
  before speaking each translation. This uses the same server voice activity
  detection timing as `speech_to_speech.py`, so it feels more like a conversation
  than simultaneous interpretation. It uses `gpt-transcribe` for the completed
  English turn and language-switch command detection. The microphone is muted
  during playback to prevent speaker audio from being transcribed as a new user
  turn; speaking over the translation will not interrupt it. Press Enter to
  stop and drain the last turn.
- Choose a supported output language with `--target`, or say **"switch to
  French"** (substitute any listed language) during either live mode. In chained
  mode, record that command as its own clip. In Realtime mode, the command is
  recognized from the optional English transcript and changes the active
  session; the command itself may also be translated before the switch takes
  effect. In Turn mode, the conversational model acknowledges the command and
  uses the new target on later turns.
- English is always the spoken input. Live playback uses `sounddevice` and the
  system's default output device. Change the output device in the operating
  system's sound settings if needed. Headphones help prevent translated speech
  from reaching the mic.

Use the existing `.venv` environment. If it is missing, create it with
`python3.13 -m venv .venv`. Run these commands from this directory:

```bash
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python translate.py --mode chained --target Spanish
.venv/bin/python translate.py --mode realtime --target French
.venv/bin/python translate.py --mode turn --target Spanish
```

Set `OPENAI_API_KEY` first. Run `.venv/bin/python translate.py --help` to see
the language choices. The chained mode demonstrates inspectable
intermediate text; the Realtime mode demonstrates continuous speech
interpretation.

## `speech_to_speech.py`
Gradio/FastRTC speech-to-speech conversation demo.

- Uses browser WebRTC to reach the local Python server, then a server-side
  WebSocket to `gpt-realtime-2.1`; `gpt-transcribe` supplies the completed user
  transcript shown beside the microphone
- The model receives audio directly, and the user can interrupt its speech
- FastRTC 0.0.34 requires Gradio 5, so use a separate Python environment if
  another demo has installed Gradio 6

From this directory, with `OPENAI_API_KEY` already set, use a separate virtual
environment so these Gradio 5 dependencies stay isolated:

```bash
python3.13 -m venv .venv-speech-to-speech
.venv-speech-to-speech/bin/python -m pip install -r speech_to_speech_requirements.txt
.venv-speech-to-speech/bin/python speech_to_speech.py
```

Open `http://127.0.0.1:7860`, click the microphone, and allow browser microphone
access. Stop the microphone to end the session. This demo uses the API key on the
Python server; it does not mint an ephemeral browser key.

## `usage.py`
Utility for aggregating and printing token/cost usage across calls.
