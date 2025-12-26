import os
import tempfile
import whisper
import threading
import uuid
import time
from flask import Flask, request, jsonify, render_template_string

app = Flask(__name__)
app.config['MAX_CONTENT_LENGTH'] = 2 * 1024 * 1024 * 1024  # 2GB max upload

# Job storage
jobs = {}

# Load the Whisper model
print("Loading Whisper model...")
model = whisper.load_model("base")
print("Model loaded!")

def transcribe_worker(job_id, file_path):
    """Background worker for transcription"""
    jobs[job_id]['status'] = 'processing'
    jobs[job_id]['started'] = time.time()
    audio_path = None

    try:
        # Extract audio first to avoid whisper ffmpeg issues
        audio_path = file_path.rsplit('.', 1)[0] + '_audio.wav'

        import subprocess
        ffmpeg_cmd = [
            'ffmpeg', '-i', file_path, '-vn', '-acodec', 'pcm_s16le',
            '-ar', '16000', '-ac', '1', '-y', audio_path
        ]
        result = subprocess.run(ffmpeg_cmd, capture_output=True, text=True)

        if result.returncode != 0 or not os.path.exists(audio_path):
            raise Exception(f"ffmpeg failed to extract audio: {result.stderr[:200]}")

        # Check if audio file has content
        if os.path.getsize(audio_path) < 1000:
            raise Exception("Audio extraction produced empty file - video may have no audio track")

        # Transcribe the extracted audio
        transcription = model.transcribe(audio_path)
        jobs[job_id]['status'] = 'done'
        jobs[job_id]['text'] = transcription['text']
        jobs[job_id]['finished'] = time.time()

    except Exception as e:
        jobs[job_id]['status'] = 'error'
        jobs[job_id]['error'] = str(e)
    finally:
        # Clean up temp files
        if os.path.exists(file_path):
            os.remove(file_path)
        if audio_path and os.path.exists(audio_path):
            os.remove(audio_path)

HTML_PAGE = '''
<!DOCTYPE html>
<html lang="en" data-theme="dark">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>transcribe</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Instrument+Serif:ital@0;1&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }

        :root {
            --bg: #171615;
            --bg-elevated: #1e1d1b;
            --border: #3d3a34;
            --text: #e8e4dc;
            --text-muted: #8a857a;
            --accent: #ff5722;
            --accent-hover: #ff7043;
            --transcript-bg: #1e1d1b;
        }

        [data-theme="light"] {
            --bg: #f5f2ec;
            --bg-elevated: #ffffff;
            --border: #d4d0c8;
            --text: #1a1a1a;
            --text-muted: #6b6860;
            --accent: #e64a19;
            --accent-hover: #ff5722;
            --transcript-bg: #ffffff;
        }

        body {
            font-family: 'JetBrains Mono', monospace;
            background: var(--bg);
            color: var(--text);
            min-height: 100vh;
            padding: 3rem 2rem;
            transition: background 0.3s, color 0.3s;
        }

        .container {
            max-width: 720px;
            margin: 0 auto;
        }

        /* Header */
        .header {
            margin-bottom: 2.5rem;
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
        }

        .header-left { flex: 1; }

        .title {
            font-family: 'Instrument Serif', serif;
            font-style: italic;
            font-size: 4rem;
            font-weight: 400;
            letter-spacing: -0.02em;
            line-height: 1;
            margin-bottom: 0.75rem;
        }

        .subtitle {
            font-size: 0.7rem;
            text-transform: uppercase;
            letter-spacing: 0.15em;
            color: var(--text-muted);
        }

        /* Theme toggle */
        .theme-toggle {
            background: transparent;
            border: 1px solid var(--border);
            color: var(--text-muted);
            padding: 0.5rem 0.75rem;
            font-family: inherit;
            font-size: 0.65rem;
            text-transform: uppercase;
            letter-spacing: 0.1em;
            cursor: pointer;
            transition: all 0.2s;
            margin-top: 0.5rem;
        }

        .theme-toggle:hover {
            border-color: var(--text);
            color: var(--text);
        }

        /* Drop Zone */
        .drop-zone {
            position: relative;
            border: 2px solid var(--border);
            padding: 4rem 2rem;
            text-align: center;
            cursor: pointer;
            transition: all 0.2s ease;
            background: var(--bg);
        }

        .drop-zone::before {
            content: '';
            position: absolute;
            top: 4px; left: 4px; right: 4px; bottom: 4px;
            border: 1px solid var(--border);
            pointer-events: none;
            transition: border-color 0.2s ease;
        }

        .drop-zone:hover {
            border-color: var(--text-muted);
        }

        .drop-zone:hover::before {
            border-color: var(--text-muted);
        }

        .drop-zone.active {
            border-color: var(--accent);
            background: rgba(255, 87, 34, 0.08);
        }

        [data-theme="light"] .drop-zone.active {
            background: rgba(230, 74, 25, 0.06);
        }

        .drop-zone.active::before {
            border-color: var(--accent);
        }

        .drop-zone.active .drop-text {
            color: var(--accent);
        }

        .drop-zone.active .drop-subtext {
            color: var(--accent);
            opacity: 0.7;
        }

        .drop-zone.disabled {
            pointer-events: none;
            opacity: 0.5;
        }

        .drop-text {
            font-family: 'Instrument Serif', serif;
            font-style: italic;
            font-size: 1.75rem;
            margin-bottom: 0.5rem;
            transition: color 0.2s ease;
        }

        .drop-subtext {
            font-size: 0.65rem;
            text-transform: uppercase;
            letter-spacing: 0.15em;
            color: var(--text-muted);
            transition: color 0.2s ease;
        }

        .file-input { display: none; }

        /* File info */
        .file-info {
            margin-top: 1.5rem;
            padding: 0.875rem 1rem;
            background: var(--bg-elevated);
            border-left: 3px solid var(--accent);
            font-size: 0.8rem;
            display: none;
        }

        .file-info.visible {
            display: block;
            animation: slideIn 0.3s ease-out;
        }

        @keyframes slideIn {
            from { opacity: 0; transform: translateX(-8px); }
            to { opacity: 1; transform: translateX(0); }
        }

        /* Status / Progress */
        .status {
            margin-top: 1.5rem;
            display: none;
        }

        .status.processing { display: block; }
        .status.error { display: block; }

        .status-box {
            padding: 1rem;
            background: var(--bg-elevated);
            border-left: 3px solid var(--accent);
        }

        .status.error .status-box {
            border-left-color: #c00;
        }

        .status-line {
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .status-left {
            display: flex;
            align-items: center;
            gap: 0.5rem;
        }

        .status-text {
            font-size: 0.75rem;
        }

        .elapsed {
            font-size: 0.7rem;
            color: var(--text-muted);
            font-variant-numeric: tabular-nums;
        }

        .progress-bar {
            margin-top: 0.75rem;
            height: 2px;
            background: var(--border);
            overflow: hidden;
        }

        .progress-fill {
            height: 100%;
            background: var(--accent);
            animation: indeterminate 1.5s ease-in-out infinite;
        }

        @keyframes indeterminate {
            0% { transform: translateX(-100%); width: 40%; }
            50% { transform: translateX(150%); width: 40%; }
            100% { transform: translateX(400%); width: 40%; }
        }

        /* Transcript section */
        .transcript-section {
            margin-top: 2.5rem;
            display: none;
        }

        .transcript-section.visible {
            display: block;
            animation: fadeIn 0.4s ease-out;
        }

        @keyframes fadeIn {
            from { opacity: 0; }
            to { opacity: 1; }
        }

        .transcript-header {
            display: flex;
            justify-content: space-between;
            align-items: baseline;
            margin-bottom: 1rem;
            padding-bottom: 0.75rem;
            border-bottom: 1px solid var(--border);
        }

        .transcript-title {
            font-family: 'Instrument Serif', serif;
            font-style: italic;
            font-size: 1.5rem;
        }

        .result-meta {
            font-size: 0.65rem;
            text-transform: uppercase;
            letter-spacing: 0.1em;
            color: var(--text-muted);
        }

        .transcript-content {
            padding: 1.25rem;
            background: var(--transcript-bg);
            border-left: 3px solid var(--border);
            font-size: 0.875rem;
            line-height: 1.8;
            max-height: 350px;
            overflow-y: auto;
            white-space: pre-wrap;
        }

        .transcript-content::-webkit-scrollbar { width: 4px; }
        .transcript-content::-webkit-scrollbar-track { background: var(--bg); }
        .transcript-content::-webkit-scrollbar-thumb { background: var(--border); }

        /* Buttons */
        .button-group {
            display: flex;
            gap: 0.5rem;
            margin-top: 1.5rem;
            flex-wrap: wrap;
        }

        .btn {
            padding: 0.75rem 1.25rem;
            font-family: inherit;
            font-size: 0.65rem;
            text-transform: uppercase;
            letter-spacing: 0.15em;
            border: none;
            cursor: pointer;
            transition: all 0.2s ease;
        }

        .btn-primary {
            background: var(--text);
            color: var(--bg);
        }

        .btn-primary:hover {
            background: var(--accent);
            color: #fff;
        }

        .btn-secondary {
            background: transparent;
            color: var(--text);
            border: 1px solid var(--border);
        }

        .btn-secondary:hover {
            border-color: var(--text);
        }

        /* Footer */
        .footer {
            margin-top: 4rem;
            padding-top: 1.5rem;
            border-top: 1px solid var(--border);
            font-size: 0.6rem;
            text-transform: uppercase;
            letter-spacing: 0.15em;
            color: var(--text-muted);
        }

        .footer a {
            color: var(--accent);
            text-decoration: none;
        }

        .footer a:hover { text-decoration: underline; }

        ::selection {
            background: var(--accent);
            color: #fff;
        }
    </style>
</head>
<body>
    <div class="container">
        <header class="header">
            <div class="header-left">
                <h1 class="title">transcribe</h1>
                <p class="subtitle">drop a video, get text. runs locally via whisper.</p>
            </div>
            <button class="theme-toggle" id="themeToggle">light</button>
        </header>

        <div class="drop-zone" id="dropZone">
            <p class="drop-text">drop your file here</p>
            <p class="drop-subtext">or click to browse — mp4, mkv, mp3, wav, etc</p>
            <input type="file" class="file-input" id="fileInput" accept="video/*,audio/*">
        </div>

        <div class="file-info" id="fileInfo"></div>

        <div class="status" id="status">
            <div class="status-box">
                <div class="status-line">
                    <div class="status-left">
                        <span class="status-text" id="statusText">uploading...</span>
                    </div>
                    <span class="elapsed" id="elapsed"></span>
                </div>
                <div class="progress-bar"><div class="progress-fill"></div></div>
            </div>
        </div>

        <section class="transcript-section" id="transcriptSection">
            <div class="transcript-header">
                <h2 class="transcript-title">transcript</h2>
                <span class="result-meta" id="resultMeta"></span>
            </div>
            <div class="transcript-content" id="transcript"></div>
            <div class="button-group">
                <button class="btn btn-primary" id="copyBtn">copy</button>
                <button class="btn btn-secondary" id="downloadBtn">download .txt</button>
                <button class="btn btn-secondary" id="newFileBtn">new file</button>
            </div>
        </section>

        <footer class="footer">
            powered by <a href="https://github.com/openai/whisper" target="_blank">openai whisper</a> — vibecoded by <a href="https://x.com/0x_cos" target="_blank">@0x_cos</a>
        </footer>
    </div>

    <script>
        // Theme
        const themeToggle = document.getElementById('themeToggle');
        const html = document.documentElement;

        function setTheme(theme) {
            html.setAttribute('data-theme', theme);
            themeToggle.textContent = theme === 'dark' ? 'light' : 'dark';
            localStorage.setItem('theme', theme);
        }

        themeToggle.addEventListener('click', () => {
            const current = html.getAttribute('data-theme');
            setTheme(current === 'dark' ? 'light' : 'dark');
        });

        // Load saved theme or default to dark
        const savedTheme = localStorage.getItem('theme') || 'dark';
        setTheme(savedTheme);

        // Elements
        const dropZone = document.getElementById('dropZone');
        const fileInput = document.getElementById('fileInput');
        const fileInfo = document.getElementById('fileInfo');
        const status = document.getElementById('status');
        const statusText = document.getElementById('statusText');
        const elapsed = document.getElementById('elapsed');
        const transcriptSection = document.getElementById('transcriptSection');
        const transcript = document.getElementById('transcript');
        const resultMeta = document.getElementById('resultMeta');
        const copyBtn = document.getElementById('copyBtn');
        const downloadBtn = document.getElementById('downloadBtn');
        const newFileBtn = document.getElementById('newFileBtn');

        let currentFileName = '';
        let currentJobId = null;
        let startTime = null;
        let timerInterval = null;

        // Drop zone
        dropZone.addEventListener('click', () => fileInput.click());

        dropZone.addEventListener('mousedown', () => {
            dropZone.classList.add('active');
        });

        dropZone.addEventListener('mouseup', () => {
            dropZone.classList.remove('active');
        });

        dropZone.addEventListener('mouseleave', () => {
            dropZone.classList.remove('active');
        });

        dropZone.addEventListener('dragover', (e) => {
            e.preventDefault();
            dropZone.classList.add('active');
        });

        dropZone.addEventListener('dragleave', () => {
            dropZone.classList.remove('active');
        });

        dropZone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropZone.classList.remove('active');
            const file = e.dataTransfer.files[0];
            if (file) handleFile(file);
        });

        fileInput.addEventListener('change', () => {
            const file = fileInput.files[0];
            if (file) handleFile(file);
        });

        function formatTime(seconds) {
            const m = Math.floor(seconds / 60);
            const s = Math.floor(seconds % 60);
            return m + ':' + s.toString().padStart(2, '0');
        }

        function startTimer() {
            startTime = Date.now();
            timerInterval = setInterval(() => {
                const secs = (Date.now() - startTime) / 1000;
                elapsed.textContent = formatTime(secs);
            }, 1000);
        }

        function stopTimer() {
            if (timerInterval) {
                clearInterval(timerInterval);
                timerInterval = null;
            }
        }

        async function handleFile(file) {
            currentFileName = file.name.replace(/\\.[^/.]+$/, '');

            const sizeMB = (file.size / (1024 * 1024)).toFixed(2);
            fileInfo.textContent = file.name + ' (' + sizeMB + ' MB)';
            fileInfo.classList.add('visible');

            status.className = 'status processing';
            statusText.textContent = 'uploading...';
            elapsed.textContent = '';
            transcriptSection.classList.remove('visible');
            dropZone.classList.add('disabled');

            const formData = new FormData();
            formData.append('file', file);

            try {
                const response = await fetch('/transcribe', {
                    method: 'POST',
                    body: formData
                });

                const data = await response.json();

                if (data.error) {
                    showError(data.error);
                    return;
                }

                currentJobId = data.job_id;

                // Estimate time based on file size
                // ~1MB ≈ 30-60s of video, whisper processes at ~1-2x realtime
                const sizeMB = data.file_size / (1024 * 1024);
                let estimate = '';
                if (sizeMB < 10) {
                    estimate = ' · est. < 1 min';
                } else if (sizeMB < 50) {
                    estimate = ' · est. 1-3 min';
                } else if (sizeMB < 200) {
                    estimate = ' · est. 3-10 min';
                } else if (sizeMB < 500) {
                    estimate = ' · est. 10-20 min';
                } else {
                    const mins = Math.round(sizeMB / 30);
                    estimate = ' · est. ' + mins + '+ min';
                }

                statusText.textContent = 'working on it.. transcribing' + estimate;
                startTimer();
                pollStatus();

            } catch (error) {
                showError(error.message);
            }
        }

        async function pollStatus() {
            if (!currentJobId) return;

            try {
                const response = await fetch('/status/' + currentJobId);
                const data = await response.json();

                if (data.status === 'done') {
                    stopTimer();
                    status.style.display = 'none';
                    status.className = 'status';
                    transcript.textContent = data.text;

                    const words = data.text.trim().split(/\\s+/).length;
                    const duration = data.duration ? formatTime(data.duration) : '';
                    resultMeta.textContent = words + ' words' + (duration ? ' · ' + duration : '');

                    transcriptSection.classList.add('visible');
                    dropZone.classList.remove('disabled');

                } else if (data.status === 'error') {
                    showError(data.error);

                } else {
                    setTimeout(pollStatus, 1000);
                }
            } catch (error) {
                showError(error.message);
            }
        }

        function showError(message) {
            stopTimer();
            status.className = 'status error';
            statusText.textContent = 'error: ' + message;
            dropZone.classList.remove('disabled');
        }

        copyBtn.addEventListener('click', async () => {
            await navigator.clipboard.writeText(transcript.textContent);
            copyBtn.textContent = 'copied!';
            setTimeout(() => copyBtn.textContent = 'copy', 2000);
        });

        downloadBtn.addEventListener('click', () => {
            const blob = new Blob([transcript.textContent], { type: 'text/plain' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = currentFileName + '_transcript.txt';
            a.click();
            URL.revokeObjectURL(url);
        });

        newFileBtn.addEventListener('click', () => {
            currentJobId = null;
            fileInfo.classList.remove('visible');
            status.style.display = 'none';
            status.className = 'status';
            transcriptSection.classList.remove('visible');
            dropZone.classList.remove('disabled');
            fileInput.value = '';
        });
    </script>
</body>
</html>
'''

@app.route('/')
def index():
    return render_template_string(HTML_PAGE)

@app.route('/transcribe', methods=['POST'])
def transcribe():
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400

    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400

    # Save uploaded file to temp location
    suffix = os.path.splitext(file.filename)[1]
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    file.save(tmp.name)
    tmp.close()

    # Get file size
    file_size = os.path.getsize(tmp.name)

    # Create job
    job_id = str(uuid.uuid4())[:8]
    jobs[job_id] = {
        'status': 'queued',
        'filename': file.filename,
        'file_size': file_size,
        'created': time.time()
    }

    # Start background thread
    thread = threading.Thread(target=transcribe_worker, args=(job_id, tmp.name))
    thread.daemon = True
    thread.start()

    print(f"Job {job_id} started for: {file.filename}")
    return jsonify({'job_id': job_id, 'file_size': file_size})

@app.route('/status/<job_id>')
def get_status(job_id):
    if job_id not in jobs:
        return jsonify({'error': 'Job not found'}), 404

    job = jobs[job_id]
    response = {'status': job['status']}

    if job['status'] == 'done':
        response['text'] = job['text']
        if 'started' in job and 'finished' in job:
            response['duration'] = job['finished'] - job['started']
    elif job['status'] == 'error':
        response['error'] = job.get('error', 'Unknown error')

    return jsonify(response)

if __name__ == '__main__':
    print("\n" + "="*50)
    print("Video Transcriber is running!")
    print("Open your browser to: http://localhost:5000")
    print("="*50 + "\n")
    app.run(debug=False, port=5000, threaded=True)
