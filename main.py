import io
import math
import numpy as np
import os
import threading
import time
import wave
from pathlib import Path

import requests
import serial
import soundcard as sc
import tkinter as tk


BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"

SAMPLE_RATE = 16000
CHANNELS = 1
SAMPLE_WIDTH = 2
BLOCK_DURATION_MS = 100
BLOCKSIZE = int(SAMPLE_RATE * BLOCK_DURATION_MS / 1000)
MAX_RECORD_SECONDS = 6.0
MIN_RECORD_SECONDS = 0.6
SILENCE_HOLD_SECONDS = 0.8
CALIBRATION_SECONDS = 1.5
ENERGY_THRESHOLD_MULTIPLIER = 2.2
MIN_ENERGY_THRESHOLD = 180


def load_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip("\"'")
    return values


ENV = load_env_file(ENV_PATH)

GROQ_API_KEY = os.getenv("GROQ_API_KEY") or os.getenv("API_KEY") or ENV.get("GROQ_API_KEY") or ENV.get("API_KEY")
GROQ_MODEL = os.getenv("GROQ_MODEL") or ENV.get("GROQ_MODEL") or "whisper-large-v3-turbo"
INPUT_LANGUAGE = os.getenv("INPUT_LANGUAGE") or ENV.get("INPUT_LANGUAGE") or "ko"
MIC_NAME = os.getenv("MIC_NAME") or ENV.get("MIC_NAME") or ""
ARDUINO_PORT = os.getenv("ARDUINO_PORT") or ENV.get("ARDUINO_PORT") or "COM3"
BAUD_RATE = int(os.getenv("BAUD_RATE") or ENV.get("BAUD_RATE") or "9600")
PROMPT = os.getenv("GROQ_PROMPT") or ENV.get("GROQ_PROMPT") or ""
REQUEST_TIMEOUT_SECONDS = 30

if not GROQ_API_KEY:
    raise RuntimeError(".env or environment must define GROQ_API_KEY or API_KEY.")


def open_arduino():
    try:
        arduino_conn = serial.Serial(ARDUINO_PORT, BAUD_RATE, timeout=1)
        time.sleep(2)
        print(f"Arduino connected on {ARDUINO_PORT}")
        return arduino_conn
    except Exception as exc:
        print(f"Arduino connection failed: {exc}")
        return None


def list_input_devices() -> list[tuple[int, str]]:
    devices: list[tuple[int, str]] = []
    for index, mic in enumerate(sc.all_microphones()):
        devices.append((index, mic.name))
    return devices


def select_input_device(preferred_name: str):
    microphones = sc.all_microphones()
    if not microphones:
        raise RuntimeError("No input devices found.")

    devices = list_input_devices()

    if preferred_name:
        lowered = preferred_name.lower()
        for index, name in devices:
            if lowered in name.lower():
                print(f"Input device selected by MIC_NAME: {name} (index={index})")
                return microphones[index]
        print(f"MIC_NAME '{preferred_name}' not found. Falling back to default input device.")

    bluetooth_keywords = ("galaxy buds", "bluetooth", "hands-free", "머리에 거는 수화기")
    for index, name in devices:
        lowered_name = name.lower()
        if any(keyword in lowered_name for keyword in bluetooth_keywords):
            print(f"Bluetooth input device selected automatically: {name} (index={index})")
            return microphones[index]

    index, name = devices[0]
    print(f"Using first available input device: {name} (index={index})")
    return microphones[index]


def encode_wav(audio_bytes: bytes) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(CHANNELS)
        wav_file.setsampwidth(SAMPLE_WIDTH)
        wav_file.setframerate(SAMPLE_RATE)
        wav_file.writeframes(audio_bytes)
    return buffer.getvalue()


def rms_int16(audio_bytes: bytes) -> int:
    if not audio_bytes:
        return 0

    sample_count = len(audio_bytes) // SAMPLE_WIDTH
    if sample_count == 0:
        return 0

    total = 0.0
    for index in range(0, len(audio_bytes), SAMPLE_WIDTH):
        sample = int.from_bytes(audio_bytes[index:index + SAMPLE_WIDTH], byteorder="little", signed=True)
        total += sample * sample
    return int(math.sqrt(total / sample_count))


def float32_to_pcm16(audio_chunk: np.ndarray) -> bytes:
    clipped = np.clip(audio_chunk, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype(np.int16, copy=False)
    return pcm.tobytes()


def transcribe_with_groq(audio_bytes: bytes) -> str:
    wav_bytes = encode_wav(audio_bytes)
    headers = {"Authorization": f"Bearer {GROQ_API_KEY}"}
    files = {"file": ("speech.wav", wav_bytes, "audio/wav")}
    data = {
        "model": GROQ_MODEL,
        "language": INPUT_LANGUAGE,
        "temperature": "0",
        "response_format": "json",
    }
    if PROMPT:
        data["prompt"] = PROMPT

    response = requests.post(
        "https://api.groq.com/openai/v1/audio/transcriptions",
        headers=headers,
        files=files,
        data=data,
        timeout=REQUEST_TIMEOUT_SECONDS,
    )
    response.raise_for_status()

    payload = response.json()
    return (payload.get("text") or "").strip()


class SpeechLoop:
    def __init__(self, root_window: tk.Tk, subtitle_widget: tk.Label, arduino_conn):
        self.root = root_window
        self.subtitle_label = subtitle_widget
        self.arduino = arduino_conn
        self.microphone = select_input_device(MIC_NAME)
        self.stop_event = threading.Event()
        self.energy_threshold = MIN_ENERGY_THRESHOLD

    def update_subtitle(self, text: str) -> None:
        self.root.after(0, lambda: self.subtitle_label.config(text=text))

    def send_to_arduino(self, text: str) -> None:
        if self.arduino and self.arduino.is_open:
            self.arduino.write((text + "\n").encode("utf-8"))

    def calibrate_noise_floor(self) -> None:
        print("Calibrating microphone noise floor...")
        samples: list[int] = []
        blocks_needed = max(1, int(CALIBRATION_SECONDS * 1000 / BLOCK_DURATION_MS))

        with self.microphone.recorder(samplerate=SAMPLE_RATE, channels=CHANNELS, blocksize=BLOCKSIZE) as recorder:
            for _ in range(blocks_needed):
                chunk = float32_to_pcm16(recorder.record(numframes=BLOCKSIZE))
                samples.append(rms_int16(chunk))

        baseline = sum(samples) / len(samples)
        self.energy_threshold = max(int(baseline * ENERGY_THRESHOLD_MULTIPLIER), MIN_ENERGY_THRESHOLD)
        print(f"Noise floor={baseline:.1f}, threshold={self.energy_threshold}")

    def capture_phrase(self) -> bytes | None:
        speech_started = False
        silence_blocks = 0
        max_blocks = int(MAX_RECORD_SECONDS * 1000 / BLOCK_DURATION_MS)
        min_blocks = int(MIN_RECORD_SECONDS * 1000 / BLOCK_DURATION_MS)
        silence_limit = int(SILENCE_HOLD_SECONDS * 1000 / BLOCK_DURATION_MS)
        frames: list[bytes] = []

        with self.microphone.recorder(samplerate=SAMPLE_RATE, channels=CHANNELS, blocksize=BLOCKSIZE) as recorder:
            while not self.stop_event.is_set():
                chunk = float32_to_pcm16(recorder.record(numframes=BLOCKSIZE))
                energy = rms_int16(chunk)

                if not speech_started:
                    if energy >= self.energy_threshold:
                        speech_started = True
                        frames.append(chunk)
                        silence_blocks = 0
                    continue

                frames.append(chunk)
                if energy < self.energy_threshold:
                    silence_blocks += 1
                else:
                    silence_blocks = 0

                if len(frames) >= min_blocks and silence_blocks >= silence_limit:
                    break
                if len(frames) >= max_blocks:
                    break

        if not frames:
            return None
        return b"".join(frames)

    def run(self) -> None:
        self.calibrate_noise_floor()
        self.update_subtitle("Listening...")

        while not self.stop_event.is_set():
            try:
                audio_bytes = self.capture_phrase()
                if not audio_bytes:
                    continue

                print("Sending audio to Groq...")
                text = transcribe_with_groq(audio_bytes)
                if not text:
                    continue

                print(f"Transcript: {text}")
                self.update_subtitle(text)
                self.send_to_arduino(text)
            except requests.HTTPError as exc:
                detail = exc.response.text if exc.response is not None else str(exc)
                print(f"Groq API error: {detail}")
                self.update_subtitle("Groq API error")
                time.sleep(1)
            except Exception as exc:
                print(f"Runtime error: {exc}")
                self.update_subtitle("Runtime error")
                time.sleep(1)

    def stop(self) -> None:
        self.stop_event.set()


def build_ui() -> tuple[tk.Tk, tk.Label]:
    root = tk.Tk()
    root.title("Groq Speech Subtitle")
    root.geometry("900x180")
    root.configure(bg="black")
    root.attributes("-topmost", True)

    subtitle_label = tk.Label(
        root,
        text="Preparing microphone...",
        font=("Helvetica", 24, "bold"),
        fg="lightgreen",
        bg="black",
        wraplength=850,
        justify="center",
    )
    subtitle_label.pack(expand=True, fill="both")
    return root, subtitle_label


def main() -> None:
    print("Available input devices:")
    for index, name in list_input_devices():
        print(f"  [{index}] {name}")

    arduino_conn = open_arduino()
    root, subtitle_label = build_ui()
    speech_loop = SpeechLoop(root, subtitle_label, arduino_conn)

    worker = threading.Thread(target=speech_loop.run, daemon=True)
    worker.start()

    def shutdown() -> None:
        speech_loop.stop()
        if arduino_conn and arduino_conn.is_open:
            arduino_conn.close()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", shutdown)
    root.mainloop()


if __name__ == "__main__":
    main()
