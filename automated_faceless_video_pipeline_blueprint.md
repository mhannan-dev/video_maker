# Automated Faceless Video Pipeline - Architecture & Blueprint

This document serves as the complete technical blueprint and implementation guide for building a low-cost, automated, and **100% copyright-free** faceless video pipeline using Python.

---

## 1. Tech Stack Overview

* **Core Language:** Python 3.10+
* **Script & Keyword Generation:** DeepSeek API (`deepseek-chat`)
* **Voiceover (TTS Engine):** 
  * Primary (Free & Unlimited): `edge-tts` (Microsoft Azure Neural voices in local environment)
  * Secondary (Cloud Options): Google Cloud TTS / Microsoft Azure Speech / ElevenLabs
* **Stock Footage (B-Roll):** Pexels API / Pixabay API (Royalty-free for commercial use)
* **Subtitles & Captions:** OpenAI Whisper (Local execution for precise `.srt` generation)
* **Rendering & Mixing Engine:** FFmpeg (CLI / Python Subprocess)

---

## 2. Project Directory Structure

```text
video_pipeline/
│
├── .env                  # API keys (DeepSeek, Pexels, etc.)
├── requirements.txt      # Python dependencies
├── main.py               # Core orchestrator script
├── assets/
│   ├── bgm/              # Copyright-free background music tracks
│   ├── fonts/            # Custom fonts for subtitles
│   └── temp/             # Temporary working directory for video/audio clips
└── output/               # Final rendered videos
```

---

## 3. Copyright-Free & Monetization Safety Guidelines

To ensure your automated videos are 100% safe for YouTube monetization and free from copyright strikes:

1. **Script:** Generated fresh via DeepSeek AI. Completely unique and original text.
2. **Voiceover:** Generated using `edge-tts` or authorized AI voice engines. Safe for commercial use when paired with original editing and scripting.
3. **B-Roll Footage:** Downloaded via **Pexels API** or **Pixabay API**. All media on these platforms falls under their commercial-use license, requiring no mandatory attribution.
4. **Background Music (BGM):** Source tracks strictly from **YouTube Audio Library** or **Pixabay Audio** (filtered for royalty-free commercial use) to avoid Content ID claims.

---

## 4. Implementation Steps (`main.py` Workflow)

1. **Step 1:** Call DeepSeek API to generate the video script and a list of search keywords (`visual_keyword`) for each scene in JSON format.
2. **Step 2:** Loop through the keywords and download corresponding B-roll video clips from Pexels/Pixabay API into `assets/temp/`.
3. **Step 3:** Generate the voiceover audio file using `edge-tts` based on the script text.
4. **Step 4:** Run local Whisper to transcribe the audio and generate precise timestamps for subtitles (`.srt`).
5. **Step 5:** Use FFmpeg to stitch the video clips, overlay the voiceover, mix background music with audio ducking, and burn the subtitles onto the final video.

---

## 5. Dependencies (`requirements.txt`)

```text
requests
python-dotenv
edge-tts
openai-whisper
```