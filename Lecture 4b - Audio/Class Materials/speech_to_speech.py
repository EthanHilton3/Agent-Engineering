"""Gradio/FastRTC speech-to-speech demo.

Browser microphone -> FastRTC WebRTC -> Python -> OpenAI Realtime WebSocket.
"""

import asyncio
import base64
import os

import gradio as gr
import numpy as np
from fastrtc import AdditionalOutputs, AsyncStreamHandler, WebRTC, wait_for_item
from openai import AsyncOpenAI


MODEL = "gpt-realtime-2.1"
TRANSCRIBE_MODEL = "gpt-transcribe"
VOICE = "cedar"
SAMPLE_RATE = 24_000
INSTRUCTIONS = "You are a helpful assistant. Keep your messages brief and concise."


class RealtimeHandler(AsyncStreamHandler):
    """One OpenAI Realtime connection and transcript per browser audio stream."""

    def __init__(self):
        super().__init__(
            expected_layout="mono",
            input_sample_rate=SAMPLE_RATE,
            output_sample_rate=SAMPLE_RATE,
        )
        self.connection = None
        self.output_queue = asyncio.Queue()
        self.messages = []

    def copy(self):
        return RealtimeHandler()

    async def start_up(self):
        client = AsyncOpenAI()
        try:
            async with client.realtime.connect(model=MODEL) as connection:
                await connection.session.update(
                    session={
                        "type": "realtime",
                        "model": MODEL,
                        "instructions": INSTRUCTIONS,
                        "output_modalities": ["audio"],
                        "audio": {
                            "input": {
                                "format": {"type": "audio/pcm", "rate": SAMPLE_RATE},
                                "transcription": {"model": TRANSCRIBE_MODEL},
                                "turn_detection": {
                                    "type": "server_vad",
                                    "threshold": 0.85,
                                    "prefix_padding_ms": 300,
                                    "silence_duration_ms": 700,
                                    "create_response": True,
                                    "interrupt_response": True,
                                },
                            },
                            "output": {
                                "format": {"type": "audio/pcm", "rate": SAMPLE_RATE},
                                "voice": VOICE,
                            },
                        },
                    }
                )
                self.connection = connection

                async for event in connection:
                    if event.type == "input_audio_buffer.speech_started":
                        # Discard audio still waiting to be sent to the browser,
                        # but keep the latest transcript snapshot. Both kinds of
                        # items share output_queue, and snapshots are cumulative.
                        self.clear_queue()
                        latest_transcript = None
                        while not self.output_queue.empty():
                            item = self.output_queue.get_nowait()
                            if isinstance(item, AdditionalOutputs):
                                latest_transcript = item
                        if latest_transcript is not None:
                            self.output_queue.put_nowait(latest_transcript)
                    elif event.type == "conversation.item.input_audio_transcription.completed":
                        self._add_message("user", event.transcript)
                    elif event.type == "response.output_audio_transcript.done":
                        self._add_message("assistant", event.transcript)
                    elif event.type == "response.output_audio.delta":
                        audio = np.frombuffer(base64.b64decode(event.delta), dtype=np.int16)
                        await self.output_queue.put((SAMPLE_RATE, audio.reshape(1, -1)))
                    elif event.type == "error":
                        self._add_message("assistant", f"Realtime error: {event.error.message}")
                    elif event.type == "response.done" and event.response.status == "failed":
                        details = event.response.status_details
                        message = details.error.message if details and details.error else "Response failed."
                        self._add_message("assistant", message)
        except Exception as exc:
            self._add_message("assistant", f"Connection error: {exc}")
        finally:
            self.connection = None
            await client.close()

    def _add_message(self, role, text):
        if text:
            self.messages.append({"role": role, "content": text})
            self.output_queue.put_nowait(AdditionalOutputs(self.messages.copy()))

    async def receive(self, frame):
        if self.connection is None:
            return
        _, audio = frame
        pcm = np.ascontiguousarray(audio.squeeze(), dtype=np.int16)
        await self.connection.input_audio_buffer.append(
            audio=base64.b64encode(pcm.tobytes()).decode("ascii")
        )

    async def emit(self):
        return await wait_for_item(self.output_queue)

    async def shutdown(self):
        if self.connection is not None:
            await self.connection.close()


def build_demo():
    with gr.Blocks(title="Speech to Speech: Gradio") as demo:
        gr.Markdown(
            "# Speech to speech with Gradio\n"
            "Click **Connect** to start, then speak naturally. Click **Stop** to disconnect. "
            "Try interrupting the assistant while it answers."
        )
        with gr.Row():
            with gr.Column(scale=1):
                audio = WebRTC(
                    label="Conversation",
                    mode="send-receive",
                    modality="audio",
                    button_labels={
                        "start": "Connect",
                        "stop": "Stop",
                        "waiting": "Connecting…",
                    },
                    full_screen=False,
                )
                gr.Markdown(f"**Model:** `{MODEL}` · **Voice:** `{VOICE}`")
            with gr.Column(scale=1):
                transcript = gr.Chatbot(
                    label="Transcript", type="messages", height=480, allow_tags=False
                )

        audio.stream(RealtimeHandler(), inputs=[audio], outputs=[audio], time_limit=3600)
        audio.on_additional_outputs(
            lambda messages: messages,
            outputs=[transcript],
            queue=False,
            show_progress="hidden",
        )
    return demo


if __name__ == "__main__":
    if not os.environ.get("OPENAI_API_KEY"):
        raise SystemExit("Set OPENAI_API_KEY before running this demo.")
    build_demo().launch(server_name="127.0.0.1")
