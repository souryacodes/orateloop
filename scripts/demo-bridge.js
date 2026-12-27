/*
 * Browser demo bridge for the GitHub Pages build of OrateLoop.
 *
 * The FastAPI backend is replaced by Pyodide running the repository's own
 * Python modules (metrics, db, drills, llm, agent) against a small SQLite file
 * stored in the browser's Pyodide filesystem and mirrored into localStorage.
 * Only the /api/* calls made by the frontend are intercepted; every other
 * request goes to the normal fetch implementation.
 */
(() => {
  const PYODIDE_URL =
    'https://cdn.jsdelivr.net/pyodide/v0.27.7/full/pyodide.mjs';
  const APP_FILES = [
    'app/__init__.py',
    'app/metrics.py',
    'app/drills.py',
    'app/db.py',
    'app/llm.py',
    'app/agent.py',
  ];
  const DB_PATH = '/tmp/orateloop_demo.db';
  const DB_KEY = 'orateloop_demo_sqlite_v1';
  const REPO_URL = 'https://github.com/souryacodes/orateloop';
  const SAMPLE_SCRIPTS = {
    baseline:
      'Um, hello everyone, my name is Asha and basically today I will present my seminar ' +
      'on solar water pumps. Um, actually the pump uses sunlight to move water for farms, ' +
      'and, you know, I will explain three parts: the panel, the controller and the motor.',
    after:
      'Hello everyone, my name is Asha and today I will present my seminar on solar water pumps. ' +
      'The pump uses sunlight to move water for farms, and I will explain three parts: ' +
      'the solar panel, the controller and the water pump motor.',
  };
  const SAMPLE_STOP_MS = 20600;

  const nativeFetch = window.fetch.bind(window);
  let pyodide = null;
  let handleApi = null;
  let statusEl = null;
  let sampleCard = null;
  let sampleMode = false;
  let nativeGetUserMedia = null;
  let nativeSpeechRecognition;
  let nativeWebkitSpeechRecognition;

  const ready = new Promise((resolve, reject) => {
    window.__orateloopReady = { resolve, reject };
  });

  function ensureStatus() {
    if (statusEl) return statusEl;
    if (!document.getElementById('demo-badge-styles')) {
      const style = document.createElement('style');
      style.id = 'demo-badge-styles';
      style.textContent = `
        body.orateloop-demo-badge-on { padding-bottom: 72px; }
        #orateloop-demo-badge {
          position: fixed;
          right: 14px;
          bottom: 14px;
          z-index: 9999;
          max-width: min(360px, calc(100vw - 28px));
          display: flex;
          align-items: flex-start;
          gap: 8px;
          padding: 9px 12px;
          border-radius: 12px;
          background: rgba(15, 118, 110, .96);
          color: #fff;
          font: 600 12px/1.35 ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif;
          box-shadow: 0 8px 28px rgba(0, 0, 0, .22);
          border: 1px solid rgba(255, 255, 255, .22);
          text-align: left;
          pointer-events: auto;
        }
        #orateloop-demo-badge.is-error { background: rgba(153, 27, 27, .96); }
        #orateloop-demo-badge a {
          color: #d1fae5;
          text-decoration: underline;
          font-weight: 600;
        }
        #orateloop-demo-badge .demo-badge-close {
          appearance: none;
          flex: 0 0 auto;
          width: 18px;
          height: 18px;
          padding: 0;
          border: 0;
          border-radius: 50%;
          background: rgba(255, 255, 255, .16);
          color: #fff;
          font: 700 12px/18px ui-sans-serif, system-ui, sans-serif;
          cursor: pointer;
        }
        #orateloop-demo-badge .demo-badge-close:hover { background: rgba(255, 255, 255, .28); }
        #orateloop-demo-badge .demo-badge-short { display: none; }
        @media (max-width: 640px) {
          body.orateloop-demo-badge-on { padding-bottom: 64px; }
          #orateloop-demo-badge {
            left: 12px;
            right: 12px;
            bottom: 10px;
            max-width: none;
            padding: 7px 10px;
            font-size: 11.5px;
          }
          #orateloop-demo-badge .demo-badge-long { display: none; }
          #orateloop-demo-badge .demo-badge-short { display: inline; }
        }
      `;
      document.head.appendChild(style);
    }
    document.body.classList.add('orateloop-demo-badge-on');
    statusEl = document.createElement('div');
    statusEl.id = 'orateloop-demo-badge';
    statusEl.setAttribute('role', 'status');
    document.body.appendChild(statusEl);
    return statusEl;
  }

  function setStatus(message, state = 'loading') {
    const el = ensureStatus();
    el.replaceChildren();
    el.classList.toggle('is-error', state === 'error');
    el.style.opacity = state === 'ready' ? '.94' : '1';

    const label = document.createElement('span');
    label.className = 'demo-badge-label';
    if (state === 'ready') {
      const long = document.createElement('span');
      long.className = 'demo-badge-long';
      long.textContent = message;
      const short = document.createElement('span');
      short.className = 'demo-badge-short';
      short.textContent = 'Live demo · runs in your browser';
      const link = document.createElement('a');
      link.href = REPO_URL;
      link.target = '_blank';
      link.rel = 'noopener';
      link.textContent = ' · source ↗';
      label.append(long, short, link);
    } else {
      label.textContent = message;
    }

    const close = document.createElement('button');
    close.type = 'button';
    close.className = 'demo-badge-close';
    close.setAttribute('aria-label', 'Dismiss browser demo badge');
    close.title = 'Dismiss';
    close.textContent = '×';
    close.addEventListener('click', () => {
      el.remove();
      document.body.classList.remove('orateloop-demo-badge-on');
    });

    el.append(label, close);
  }

  function bytesToBase64(bytes) {
    let binary = '';
    const chunk = 0x8000;
    for (let i = 0; i < bytes.length; i += chunk) {
      binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
    }
    return btoa(binary);
  }

  function persistDb() {
    if (!pyodide || !pyodide.FS.analyzePath(DB_PATH).exists) return;
    try {
      const bytes = pyodide.FS.readFile(DB_PATH);
      localStorage.setItem(DB_KEY, bytesToBase64(bytes));
    } catch (error) {
      console.warn('[OrateLoop demo] could not persist local demo DB', error);
    }
  }

  function restoreDb() {
    try {
      const encoded = localStorage.getItem(DB_KEY);
      if (!encoded) return;
      const binary = atob(encoded);
      const bytes = new Uint8Array(binary.length);
      for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
      pyodide.FS.writeFile(DB_PATH, bytes);
    } catch (error) {
      console.warn('[OrateLoop demo] could not restore local demo DB', error);
    }
  }

  const PY_SETUP = `
import json
import os
import sys
import types

# The static demo has no server-side dependencies: stub the two optional
# imports used by app.llm so the deterministic rule-based path runs cleanly.
dotenv = types.ModuleType("dotenv")
dotenv.load_dotenv = lambda *args, **kwargs: None
sys.modules["dotenv"] = dotenv

groq_module = types.ModuleType("groq")
class _BrowserGroqUnavailable:
    def __init__(self, *args, **kwargs):
        raise RuntimeError("Groq is disabled in the browser demo; rule-based coaching is used.")
groq_module.Groq = _BrowserGroqUnavailable
sys.modules["groq"] = groq_module

os.environ["MOCK_LLM"] = "1"
os.environ.pop("GROQ_API_KEY", None)
os.environ["ORATELOOP_DB"] = "${DB_PATH}"
if "/" not in sys.path:
    sys.path.insert(0, "/")

from app import agent, db, drills, llm, metrics

def _response(status, body):
    return json.dumps({"status": status, "body": body})

def handle_api(method, path, body_text):
    method = (method or "GET").upper()
    path = (path or "/").split("?", 1)[0]
    try:
        body = json.loads(body_text) if body_text else {}
    except Exception:
        return _response(400, {"detail": "Invalid JSON body"})
    if not isinstance(body, dict):
        return _response(400, {"detail": "JSON body must be an object"})
    if method == "GET" and path == "/api/health":
        return _response(200, {"status": "ok"})
    if method == "POST" and path == "/api/score":
        try:
            transcript = str(body.get("transcript", ""))
            duration = float(body.get("duration_sec", 0) or 0)
            pauses = int(body.get("long_pauses", 0) or 0)
        except (TypeError, ValueError):
            return _response(422, {"detail": "Invalid score payload"})
        result = metrics.compute_metrics(transcript, duration, pauses)
        issues = metrics.attempt_issues(duration, result["word_count"])
        weak = metrics.weakest_skill(result)
        severities = metrics.skill_severities(result)
        return _response(200, {
            **result,
            "valid": not issues,
            "invalid_reasons": issues,
            "weakest_skill": weak,
            "weakest_severity": severities[weak] if weak else 0.0,
        })
    if method == "POST" and path == "/api/diagnose":
        try:
            result = agent.diagnose(
                str(body.get("user_id", "")),
                str(body.get("task_type", "")),
                str(body.get("transcript", "")),
                float(body.get("duration_sec", 0) or 0),
                int(body.get("long_pauses", 0) or 0),
                memory=bool(body.get("memory", True)),
            )
        except Exception as exc:
            return _response(400, {"detail": str(exc)})
        return _response(200, result)
    if method == "POST" and path == "/api/verify":
        try:
            result = agent.verify_experience(
                int(body.get("experience_id", 0)),
                str(body.get("user_id", "")),
                str(body.get("transcript", "")),
                float(body.get("duration_sec", 0) or 0),
                int(body.get("long_pauses", 0) or 0),
            )
        except agent.ExperienceNotFoundError as exc:
            return _response(404, {"detail": str(exc)})
        except agent.ExperienceAlreadyVerifiedError as exc:
            return _response(409, {"detail": str(exc)})
        except Exception as exc:
            return _response(400, {"detail": str(exc)})
        return _response(200, result)
    if method == "DELETE" and path.startswith("/api/user/"):
        from urllib.parse import unquote
        user_id = unquote(path[len("/api/user/"):])
        deleted = db.delete_user(user_id)
        return _response(200, {"status": "deleted", "user_id": user_id, "deleted": deleted})
    return _response(404, {"detail": "Not found"})
`;

  /* Sample mode: lets visitors without a microphone walk the whole loop. */

  function ensureSampleStyles() {
    if (document.getElementById('demo-sample-styles')) return;
    const style = document.createElement('style');
    style.id = 'demo-sample-styles';
    style.textContent = `
      .demo-sample-card {
        display: flex;
        flex-wrap: wrap;
        align-items: center;
        justify-content: space-between;
        gap: 12px 16px;
        margin-top: 16px;
        padding: 14px 16px;
        border: 1px dashed var(--border-strong);
        border-radius: var(--radius-sm);
        background: var(--surface-2);
      }
      .demo-sample-card.is-on {
        border-style: solid;
        border-color: var(--accent);
        background: var(--accent-soft);
      }
      .demo-sample-copy {
        display: grid;
        gap: 2px;
        flex: 1 1 240px;
        min-width: 0;
      }
      .demo-sample-copy strong { font-size: 14px; }
      .demo-sample-copy span {
        color: var(--muted);
        font-size: 13px;
        line-height: 1.45;
      }
      .demo-sample-card.is-on .demo-sample-copy span { color: var(--text); }
      .demo-sample-btn { flex: 0 0 auto; }
    `;
    document.head.appendChild(style);
  }

  function ensureSampleCard() {
    if (sampleCard) return sampleCard;
    const setupPanel = document.getElementById('setup-panel');
    const actions = setupPanel ? setupPanel.querySelector('.setup-actions') : null;
    if (!actions) return null;
    ensureSampleStyles();

    const card = document.createElement('div');
    card.id = 'demo-sample-card';
    card.className = 'demo-sample-card';

    const copy = document.createElement('div');
    copy.className = 'demo-sample-copy';
    const title = document.createElement('strong');
    title.id = 'demo-sample-title';
    const body = document.createElement('span');
    body.id = 'demo-sample-body';
    copy.append(title, body);

    const button = document.createElement('button');
    button.type = 'button';
    button.id = 'demo-sample-toggle';
    button.className = 'btn btn-secondary demo-sample-btn';
    button.addEventListener('click', () => {
      if (sampleMode) exitSampleMode();
      else enterSampleMode();
    });

    card.append(copy, button);
    actions.insertAdjacentElement('afterend', card);
    sampleCard = card;
    return card;
  }

  function renderSampleCard() {
    const card = ensureSampleCard();
    if (!card) return;
    const title = card.querySelector('#demo-sample-title');
    const body = card.querySelector('#demo-sample-body');
    const button = card.querySelector('#demo-sample-toggle');
    const setupHint =
      card.previousElementSibling &&
      card.previousElementSibling.querySelector('.hint');
    card.classList.toggle('is-on', sampleMode);
    if (sampleMode) {
      title.textContent = 'Sample mode is on — no microphone needed';
      body.textContent =
        'Both attempts use built-in example transcripts (about 20 s each). ' +
        'Results are computed live by the real OrateLoop engine in this browser.';
      button.textContent = 'Switch to my microphone';
      if (setupHint) {
        setupHint.textContent =
          'Sample mode: no microphone is used. Only metrics, drills and lessons are stored.';
      }
    } else {
      title.textContent = 'No microphone? Try sample mode';
      body.textContent =
        'Walk through the full loop with two built-in example attempts ' +
        '(about 20 s each, no audio recorded).';
      button.textContent = 'Try sample mode';
      if (setupHint) {
        setupHint.textContent =
          'Allow microphone access when Chrome asks. Nothing is stored except metrics, drills and lessons.';
      }
    }
  }

  function createSampleStream() {
    const AudioContextCtor = window.AudioContext || window.webkitAudioContext;
    if (!AudioContextCtor) return null;
    const context = new AudioContextCtor();
    const destination = context.createMediaStreamDestination();
    const oscillator = context.createOscillator();
    const gain = context.createGain();
    oscillator.frequency.value = 220;
    gain.gain.value = 0.08;
    oscillator.connect(gain);
    gain.connect(destination);
    oscillator.start();
    const stream = destination.stream;
    const track = stream.getAudioTracks()[0];
    if (track) {
      track.addEventListener(
        'ended',
        () => {
          try {
            oscillator.stop();
          } catch {
            // already stopped
          }
          context.close().catch(() => {});
        },
        { once: true },
      );
    }
    if (context.state === 'suspended') context.resume().catch(() => {});
    return stream;
  }

  function createSampleRecognition() {
    return class SampleSpeechRecognition {
      constructor() {
        this.lang = 'en-IN';
        this.continuous = true;
        this.interimResults = false;
        this.maxAlternatives = 1;
        this.onresult = null;
        this.onerror = null;
        this.onend = null;
        this.timers = [];
      }

      clearTimers() {
        for (const timer of this.timers) clearTimeout(timer);
        this.timers = [];
      }

      start() {
        this.clearTimers();
        const phaseEl = document.getElementById('record-phase');
        const phaseText = phaseEl && phaseEl.textContent ? phaseEl.textContent : '';
        const key = /after/i.test(phaseText) ? 'after' : 'baseline';
        const words = SAMPLE_SCRIPTS[key].split(/\s+/);
        const chunks = [];
        for (let i = 0; i < words.length; i += 4) {
          chunks.push(words.slice(i, i + 4).join(' '));
        }
        const firstDelay = 500;
        const lastDelay = 18800;
        const step = chunks.length > 1 ? (lastDelay - firstDelay) / (chunks.length - 1) : 0;
        chunks.forEach((text, index) => {
          this.timers.push(
            setTimeout(
              () => {
                if (typeof this.onresult !== 'function') return;
                const alternative = { transcript: text, confidence: 0.98 };
                const result = [alternative];
                result.isFinal = true;
                this.onresult({ resultIndex: 0, results: [result] });
              },
              firstDelay + step * index,
            ),
          );
        });
        this.timers.push(
          setTimeout(() => {
            const stopButton = document.getElementById('stop-btn');
            if (stopButton && !stopButton.disabled) stopButton.click();
          }, SAMPLE_STOP_MS),
        );
      }

      stop() {
        this.clearTimers();
      }

      abort() {
        this.clearTimers();
      }
    };
  }

  function enterSampleMode() {
    if (sampleMode) return;
    sampleMode = true;
    nativeSpeechRecognition = window.SpeechRecognition;
    nativeWebkitSpeechRecognition = window.webkitSpeechRecognition;
    const SampleRecognition = createSampleRecognition();
    window.SpeechRecognition = SampleRecognition;
    window.webkitSpeechRecognition = SampleRecognition;
    if (navigator.mediaDevices) {
      if (!nativeGetUserMedia) {
        nativeGetUserMedia = navigator.mediaDevices.getUserMedia;
      }
      navigator.mediaDevices.getUserMedia = async () => createSampleStream();
    }
    renderSampleCard();
  }

  function exitSampleMode() {
    if (!sampleMode) return;
    sampleMode = false;
    if (nativeSpeechRecognition === undefined) delete window.SpeechRecognition;
    else window.SpeechRecognition = nativeSpeechRecognition;
    if (nativeWebkitSpeechRecognition === undefined) {
      delete window.webkitSpeechRecognition;
    } else {
      window.webkitSpeechRecognition = nativeWebkitSpeechRecognition;
    }
    if (navigator.mediaDevices && nativeGetUserMedia) {
      navigator.mediaDevices.getUserMedia = nativeGetUserMedia;
    }
    renderSampleCard();
  }

  async function init() {
    try {
      renderSampleCard();
      setStatus('Loading the browser demo engine…');
      const { loadPyodide } = await import(PYODIDE_URL);
      pyodide = await loadPyodide();
      await pyodide.loadPackage('sqlite3');

      const sources = await Promise.all(
        APP_FILES.map(async (file) => {
          const response = await nativeFetch('./' + file, { cache: 'no-store' });
          if (!response.ok) throw new Error(`Could not load ${file}`);
          return [file, await response.text()];
        }),
      );
      pyodide.FS.mkdirTree('/app');
      pyodide.FS.mkdirTree('/tmp');
      for (const [file, text] of sources) {
        pyodide.FS.writeFile('/' + file, text);
      }
      restoreDb();
      pyodide.runPython(PY_SETUP);
      handleApi = pyodide.globals.get('handle_api');
      setStatus('Live demo · Python engine runs in your browser via Pyodide', 'ready');
      window.__orateloopReady.resolve();
    } catch (error) {
      console.error('[OrateLoop demo] failed to initialise', error);
      setStatus(
        'The browser demo engine could not load. Check your connection and refresh.',
        'error',
      );
      window.__orateloopReady.reject(error);
    }
  }

  window.fetch = async (input, init = {}) => {
    const rawUrl =
      typeof input === 'string' ? input : input && input.url ? input.url : '';
    let path = null;
    try {
      path = new URL(rawUrl, window.location.href).pathname;
    } catch {
      path = null;
    }
    if (!path || !path.startsWith('/api/')) {
      return nativeFetch(input, init);
    }

    await ready;
    const method =
      (init && init.method) ||
      (input && typeof input !== 'string' && input.method) ||
      'GET';
    const body = init && init.body != null ? String(init.body) : '';
    let payload;
    try {
      const raw = handleApi(String(method).toUpperCase(), path, body);
      payload = JSON.parse(raw);
    } catch (error) {
      console.error('[OrateLoop demo] API call failed', error);
      return new Response(JSON.stringify({ detail: 'Browser demo error' }), {
        status: 500,
        headers: { 'Content-Type': 'application/json' },
      });
    }
    persistDb();
    return new Response(JSON.stringify(payload.body), {
      status: payload.status,
      headers: { 'Content-Type': 'application/json' },
    });
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init, { once: true });
  } else {
    init();
  }
})();
