import os
import re
import json
import tempfile
from flask import Flask, request, jsonify, render_template_string

try:
    import yt_dlp
except ImportError:
    yt_dlp = None

app = Flask(__name__)

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Reel Transcript</title>
    <style>
        *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }

        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, sans-serif;
            background: #f5f5f5;
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
            padding: 1.5rem;
        }

        .container {
            width: 100%;
            max-width: 580px;
        }

        h1 {
            font-size: 1.25rem;
            font-weight: 600;
            color: #111;
            text-align: center;
            margin-bottom: 1.75rem;
            letter-spacing: -0.01em;
        }

        .row {
            display: flex;
            gap: 0.6rem;
        }

        input[type="url"] {
            flex: 1;
            padding: 0.8rem 1rem;
            border: 1.5px solid #ddd;
            border-radius: 10px;
            font-size: 0.9rem;
            color: #111;
            background: #fff;
            outline: none;
            transition: border-color 0.15s;
        }
        input[type="url"]:focus { border-color: #111; }
        input[type="url"]::placeholder { color: #bbb; }

        button {
            padding: 0.8rem 1.25rem;
            background: #111;
            color: #fff;
            border: none;
            border-radius: 10px;
            font-size: 0.9rem;
            font-weight: 500;
            cursor: pointer;
            white-space: nowrap;
            display: flex;
            align-items: center;
            gap: 0.5rem;
            transition: opacity 0.15s;
        }
        button:hover:not(:disabled) { opacity: 0.8; }
        button:disabled { opacity: 0.45; cursor: not-allowed; }

        .spinner {
            width: 14px;
            height: 14px;
            border: 2px solid rgba(255,255,255,0.35);
            border-top-color: #fff;
            border-radius: 50%;
            animation: spin 0.75s linear infinite;
            display: none;
        }
        .spinning .spinner { display: block; }
        @keyframes spin { to { transform: rotate(360deg); } }

        .error {
            margin-top: 1rem;
            font-size: 0.875rem;
            color: #c0392b;
            display: none;
        }
        .error.visible { display: block; }

        .result {
            margin-top: 1.5rem;
            display: none;
        }
        .result.visible { display: block; }

        .label {
            font-size: 0.72rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.09em;
            color: #999;
            margin-bottom: 0.6rem;
            display: flex;
            align-items: center;
            justify-content: space-between;
        }

        .copy-btn {
            background: none;
            border: 1px solid #ddd;
            color: #666;
            border-radius: 6px;
            padding: 0.2rem 0.6rem;
            font-size: 0.72rem;
            font-weight: 500;
            cursor: pointer;
            text-transform: none;
            letter-spacing: 0;
            transition: background 0.15s;
        }
        .copy-btn:hover { background: #f0f0f0; }

        .transcript {
            background: #fff;
            border: 1.5px solid #e8e8e8;
            border-radius: 10px;
            padding: 1.1rem 1.2rem;
            font-size: 0.9rem;
            line-height: 1.75;
            color: #222;
            white-space: pre-wrap;
            max-height: 420px;
            overflow-y: auto;
        }

        .method-tag {
            font-size: 0.7rem;
            color: #aaa;
            margin-top: 0.5rem;
            text-align: right;
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>Reel Transcript</h1>

        <div class="row">
            <input type="url" id="urlInput" placeholder="Paste Instagram Reel URL…" autocomplete="off" />
            <button id="btn" onclick="run()">
                <span id="btnText">Transcribe</span>
                <span class="spinner"></span>
            </button>
        </div>

        <div class="error" id="error"></div>

        <div class="result" id="result">
            <div class="label">
                <span>Transcript</span>
                <button class="copy-btn" onclick="copyText()">Copy</button>
            </div>
            <div class="transcript" id="transcript"></div>
            <div class="method-tag" id="methodTag"></div>
        </div>
    </div>

    <script>
        async function run() {
            const url = document.getElementById('urlInput').value.trim();
            if (!url) return;

            const btn = document.getElementById('btn');
            const btnText = document.getElementById('btnText');
            const result = document.getElementById('result');
            const error = document.getElementById('error');

            btn.disabled = true;
            btn.classList.add('spinning');
            btnText.textContent = 'Analysing…';
            result.classList.remove('visible');
            error.classList.remove('visible');

            try {
                const res = await fetch('/transcribe', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ url })
                });
                const data = await res.json();

                if (data.error) {
                    error.textContent = data.error;
                    error.classList.add('visible');
                } else {
                    document.getElementById('transcript').textContent = data.transcript;
                    document.getElementById('methodTag').textContent =
                        data.method === 'captions' ? 'via closed captions' : 'via audio transcription';
                    result.classList.add('visible');
                }
            } catch {
                error.textContent = 'Something went wrong. Please try again.';
                error.classList.add('visible');
            } finally {
                btn.disabled = false;
                btn.classList.remove('spinning');
                btnText.textContent = 'Transcribe';
            }
        }

        function copyText() {
            const text = document.getElementById('transcript').textContent;
            navigator.clipboard.writeText(text).then(() => {
                const btn = document.querySelector('.copy-btn');
                btn.textContent = 'Copied!';
                setTimeout(() => btn.textContent = 'Copy', 1500);
            });
        }

        document.getElementById('urlInput').addEventListener('keydown', e => {
            if (e.key === 'Enter') run();
        });
    </script>
</body>
</html>"""


def parse_subtitle_file(path):
    """Parse .vtt, .srt, or .json3 subtitle file into plain text."""
    if path.endswith('.json3'):
        with open(path) as f:
            data = json.load(f)
        lines = []
        for event in data.get('events', []):
            text = ''.join(s.get('utf8', '') for s in event.get('segs', [])).strip()
            if text and text != '\n':
                lines.append(text)
        return ' '.join(lines).strip()

    with open(path) as f:
        raw = f.read()

    # Strip VTT/SRT headers, timestamps, tags
    raw = re.sub(r'WEBVTT[^\n]*\n', '', raw)
    raw = re.sub(r'\d{2}:\d{2}:\d{2}[.,]\d+ --> \d{2}:\d{2}:\d{2}[.,]\d+[^\n]*', '', raw)
    raw = re.sub(r'^\d+\s*$', '', raw, flags=re.MULTILINE)
    raw = re.sub(r'<[^>]+>', '', raw)

    lines = [l.strip() for l in raw.split('\n') if l.strip()]
    # Deduplicate consecutive identical lines
    deduped = []
    for line in lines:
        if not deduped or deduped[-1] != line:
            deduped.append(line)
    return ' '.join(deduped).strip()


def try_captions(url, tmpdir):
    """Return caption text if the reel has embedded subtitles, else None."""
    opts = {
        'writesubtitles': True,
        'writeautomaticsub': True,
        'subtitlesformat': 'json3/vtt/srt',
        'subtitleslangs': ['en', 'en-US', 'en-GB'],
        'skip_download': True,
        'outtmpl': os.path.join(tmpdir, 'video'),
        'quiet': True,
        'no_warnings': True,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    except Exception:
        return None

    for fname in os.listdir(tmpdir):
        fpath = os.path.join(tmpdir, fname)
        if any(fname.endswith(ext) for ext in ('.json3', '.vtt', '.srt')):
            try:
                text = parse_subtitle_file(fpath)
                if text:
                    return text
            except Exception:
                continue
    return None


def try_whisper(url, tmpdir):
    """Download audio and transcribe with Whisper. Returns (text, error_msg)."""
    try:
        import whisper
    except ImportError:
        return None, (
            "No captions found and openai-whisper is not installed. "
            "Run: pip install openai-whisper  (also requires ffmpeg)"
        )

    opts = {
        'format': 'bestaudio/best',
        'outtmpl': os.path.join(tmpdir, 'audio.%(ext)s'),
        'postprocessors': [{'key': 'FFmpegExtractAudio', 'preferredcodec': 'mp3'}],
        'quiet': True,
        'no_warnings': True,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    except Exception as e:
        return None, f"Could not download reel: {e}"

    audio_file = next(
        (os.path.join(tmpdir, f) for f in os.listdir(tmpdir)
         if f.startswith('audio') and not f.endswith('.json3')),
        None
    )
    if not audio_file:
        return None, "Could not extract audio from reel."

    try:
        model = whisper.load_model('base')
        result = model.transcribe(audio_file)
        return result['text'].strip(), None
    except Exception as e:
        return None, f"Transcription failed: {e}"


@app.route('/')
def index():
    return render_template_string(TEMPLATE)


@app.route('/transcribe', methods=['POST'])
def transcribe():
    if yt_dlp is None:
        return jsonify({'error': 'yt-dlp is not installed. Run: pip install yt-dlp'}), 500

    data = request.get_json(silent=True) or {}
    url = (data.get('url') or '').strip()

    if not url:
        return jsonify({'error': 'Please provide a URL.'}), 400
    if 'instagram.com' not in url:
        return jsonify({'error': 'Please provide a valid Instagram Reel URL.'}), 400

    with tempfile.TemporaryDirectory() as tmpdir:
        text = try_captions(url, tmpdir)
        if text:
            return jsonify({'transcript': text, 'method': 'captions'})

        text, err = try_whisper(url, tmpdir)
        if text:
            return jsonify({'transcript': text, 'method': 'whisper'})

        return jsonify({
            'error': err or 'Could not extract transcript. Make sure the reel is public.'
        }), 422


if __name__ == '__main__':
    app.run(debug=False, port=5001)
