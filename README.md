# transcribe

local video transcription. drop a file, get text. that's it.

runs [whisper](https://github.com/openai/whisper) on your machine - no api keys, no cloud, no costs. works with mp4, mkv, mp3, wav, whatever ffmpeg can handle.

![dark mode](https://img.shields.io/badge/theme-dark%20%2F%20light-171615)

## why

needed transcripts from videos without uploading them somewhere or paying per minute. whisper is free and runs locally. wrapped it in a web ui because drag & drop is nice.

## setup

```bash
# clone it
git clone https://github.com/YOUR_USERNAME/transcribe.git
cd transcribe

# install deps
pip install -r requirements.txt

# you need ffmpeg
# windows: winget install ffmpeg
# mac: brew install ffmpeg
# linux: apt install ffmpeg

# run it
python app.py
```

open `http://localhost:5000` in your browser.

## notes

- uses whisper `base` model (~140mb, decent accuracy)
- long videos work fine, just takes a while (~realtime speed on cpu)
- shows time estimate based on file size
- 2gb max upload
- dark/light theme toggle, remembers your preference

## change the model

edit `app.py` line 17:

```python
model = whisper.load_model("base")  # options: tiny, base, small, medium, large
```

bigger = more accurate but slower and more ram.

| model  | size   | ram   | speed      |
|--------|--------|-------|------------|
| tiny   | 39mb   | ~1gb  | fastest    |
| base   | 140mb  | ~1gb  | fast       |
| small  | 466mb  | ~2gb  | moderate   |
| medium | 1.5gb  | ~5gb  | slow       |
| large  | 2.9gb  | ~10gb | very slow  |

## stack

- flask (server)
- whisper (transcription)
- vanilla js (frontend)
- ffmpeg (audio extraction)

---

vibecoded by [@0x_cos](https://x.com/0x_cos)
