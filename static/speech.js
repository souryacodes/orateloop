/**
 * Speech capture for orateloop.
 *
 * Single export: createSpeechCapture(options).
 * Returns a controller with start(), stop(), getResult(), isRecording(),
 * and direct transcript/durationSec/longPauses/pauseSource getters.
 * stop() and getResult() return:
 *   { transcript, durationSec, longPauses, pauseSource }
 *
 * pauseSource is "analyser" on laptop (Web Audio) and "gaps" on Android.
 */

const PAUSE_THRESHOLD_MS = 2000;
const ANALYSER_POLL_MS = 50;
const SPEECH_RMS_THRESHOLD = 0.02;
const RESTART_DELAY_MS = 150;

const ERROR_MESSAGES = {
  'not-allowed':
    'Microphone access is blocked. Allow microphone permission for this page and try again.',
  'service-not-allowed':
    'Speech recognition is not allowed in this browser. Check your browser settings and try again.',
  'no-speech': 'No speech was heard. Please speak clearly and try again.',
  'network':
    'Speech recognition needs an internet connection. Check your connection and try again.',
  'audio-capture':
    'No microphone was found or the microphone is unavailable. Connect a microphone and try again.',
  'language-not-supported':
    'English (India) speech recognition is not supported in this browser.',
};

const UNSUPPORTED_MESSAGE =
  'Speech recognition is not supported in this browser. Please open this page in Chrome or Edge.';

const FATAL_ERRORS = new Set([
  'not-allowed',
  'service-not-allowed',
  'audio-capture',
  'language-not-supported',
  'network',
]);

function isAndroidUserAgent() {
  if (typeof navigator === 'undefined') return false;
  const ua = navigator.userAgent || '';
  const platform = navigator.platform || '';
  return /Android/i.test(ua) || /Android/i.test(platform);
}

function toSeconds(ms) {
  return Math.round(ms / 100) / 10;
}

function mapMediaError(err) {
  const name = err && err.name ? err.name : '';
  if (name === 'NotAllowedError' || name === 'SecurityError') {
    return { code: 'not-allowed', message: ERROR_MESSAGES['not-allowed'] };
  }
  return { code: 'audio-capture', message: ERROR_MESSAGES['audio-capture'] };
}

export function createSpeechCapture(options = {}) {
  const onUpdate = typeof options.onUpdate === 'function' ? options.onUpdate : null;
  const onError = typeof options.onError === 'function' ? options.onError : null;
  const onResult = typeof options.onResult === 'function' ? options.onResult : null;

  const android = isAndroidUserAgent();

  let recognition = null;
  let isRecording = false;
  let sessionId = 0;

  let startTime = 0;
  let durationSec = 0;
  let transcript = '';
  let lastFinalText = '';
  let longPauses = 0;
  let pauseSource = android ? 'gaps' : 'analyser';

  let timerId = null;
  let restartTimerId = null;

  // Android / fallback gap tracking
  let lastResultAt = null;

  // Laptop Web Audio analyser
  let audioStream = null;
  let audioContext = null;
  let audioSource = null;
  let analyser = null;
  let analyserData = null;
  let analyserTimerId = null;
  let silenceStart = null;
  let silenceCounted = false;

  function currentDurationSec() {
    if (!isRecording) return durationSec;
    return toSeconds(performance.now() - startTime);
  }

  function getResult() {
    return {
      transcript,
      durationSec: currentDurationSec(),
      longPauses,
      pauseSource,
    };
  }

  function emitUpdate() {
    if (!onUpdate) return;
    onUpdate({
      ...getResult(),
      recording: isRecording,
    });
  }

  function emitError(codeOrMessage, maybeCode) {
    if (!onError) return;
    let code = maybeCode;
    let message = codeOrMessage;
    if (!maybeCode && Object.prototype.hasOwnProperty.call(ERROR_MESSAGES, codeOrMessage)) {
      code = codeOrMessage;
      message = ERROR_MESSAGES[code];
    }
    onError(message, code || 'error');
  }

  function clearTimer() {
    if (timerId !== null) {
      clearInterval(timerId);
      timerId = null;
    }
  }

  function clearRestartTimer() {
    if (restartTimerId !== null) {
      clearTimeout(restartTimerId);
      restartTimerId = null;
    }
  }

  function cleanupAnalyser() {
    if (analyserTimerId !== null) {
      clearInterval(analyserTimerId);
      analyserTimerId = null;
    }
    analyser = null;
    analyserData = null;
    if (audioSource) {
      try {
        audioSource.disconnect();
      } catch (_) {
        // ignore disconnect errors during cleanup
      }
      audioSource = null;
    }
    if (audioStream) {
      audioStream.getTracks().forEach((track) => {
        try {
          track.stop();
        } catch (_) {
          // ignore track stop errors
        }
      });
      audioStream = null;
    }
    if (audioContext) {
      const ctx = audioContext;
      audioContext = null;
      try {
        ctx.close();
      } catch (_) {
        // ignore close errors
      }
    }
    silenceStart = null;
    silenceCounted = false;
  }

  function sampleAnalyser() {
    if (!isRecording || !analyser || !analyserData || pauseSource !== 'analyser') return;

    analyser.getByteTimeDomainData(analyserData);
    let sumSquares = 0;
    for (let i = 0; i < analyserData.length; i += 1) {
      const sample = (analyserData[i] - 128) / 128;
      sumSquares += sample * sample;
    }
    const rms = Math.sqrt(sumSquares / analyserData.length);
    const now = performance.now();

    if (rms >= SPEECH_RMS_THRESHOLD) {
      silenceStart = null;
      silenceCounted = false;
      return;
    }

    if (silenceStart === null) {
      silenceStart = now;
      silenceCounted = false;
      return;
    }

    if (!silenceCounted && now - silenceStart >= PAUSE_THRESHOLD_MS) {
      longPauses += 1;
      silenceCounted = true;
      emitUpdate();
    }
  }

  async function startAnalyser(session) {
    const AudioContextCtor =
      typeof window !== 'undefined' ? window.AudioContext || window.webkitAudioContext : null;

    if (
      !AudioContextCtor ||
      typeof navigator === 'undefined' ||
      !navigator.mediaDevices ||
      typeof navigator.mediaDevices.getUserMedia !== 'function'
    ) {
      // Web Audio is unavailable: estimate pauses from result gaps instead.
      pauseSource = 'gaps';
      lastResultAt = null;
      emitUpdate();
      return;
    }

    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      if (session !== sessionId || !isRecording) return;
      const mapped = mapMediaError(err);
      emitError(mapped.message, mapped.code);
      stop();
      return;
    }

    if (session !== sessionId || !isRecording) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    audioStream = stream;

    try {
      audioContext = new AudioContextCtor();
      if (audioContext.state === 'suspended') {
        await audioContext.resume();
      }
      if (session !== sessionId || !isRecording) {
        cleanupAnalyser();
        return;
      }

      audioSource = audioContext.createMediaStreamSource(audioStream);
      analyser = audioContext.createAnalyser();
      analyser.fftSize = 1024;
      analyser.smoothingTimeConstant = 0.2;
      audioSource.connect(analyser);
      analyserData = new Uint8Array(analyser.fftSize);
      silenceStart = null;
      silenceCounted = false;
      analyserTimerId = setInterval(sampleAnalyser, ANALYSER_POLL_MS);
      emitUpdate();
    } catch (_) {
      if (session !== sessionId || !isRecording) {
        cleanupAnalyser();
        return;
      }
      // Fall back to gap estimation if Web Audio setup fails on this device.
      cleanupAnalyser();
      pauseSource = 'gaps';
      lastResultAt = null;
      emitUpdate();
    }
  }

  function recordResultGap(now) {
    if (lastResultAt !== null && now - lastResultAt >= PAUSE_THRESHOLD_MS) {
      longPauses += 1;
    }
    lastResultAt = now;
  }

  function handleResult(event) {
    let accepted = false;

    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const result = event.results[i];
      if (!result.isFinal) continue;

      const alternative = result[0];
      const rawText = alternative && alternative.transcript ? alternative.transcript : '';
      const text = rawText.trim().replace(/\s+/g, ' ');
      if (!text) continue;

      // Skip a final result identical to the previous final result.
      if (text === lastFinalText) continue;

      lastFinalText = text;
      transcript = transcript ? `${transcript} ${text}` : text;
      accepted = true;
    }

    if (!accepted) return;

    if (pauseSource === 'gaps') {
      recordResultGap(performance.now());
    }
    emitUpdate();
  }

  function scheduleAndroidRestart() {
    if (!isRecording || !android || !recognition) return;
    clearRestartTimer();
    restartTimerId = setTimeout(() => {
      restartTimerId = null;
      if (!isRecording || !recognition) return;
      try {
        recognition.start();
      } catch (_) {
        // Browser may not be ready yet; try again if still recording.
        scheduleAndroidRestart();
      }
    }, RESTART_DELAY_MS);
  }

  function stop() {
    if (!isRecording) return getResult();

    isRecording = false;
    sessionId += 1;

    const stopTime = performance.now();
    durationSec = toSeconds(stopTime - startTime);
    clearTimer();
    clearRestartTimer();

    if (pauseSource === 'analyser') {
      if (silenceStart !== null && !silenceCounted) {
        if (stopTime - silenceStart >= PAUSE_THRESHOLD_MS) {
          longPauses += 1;
        }
      }
    } else if (pauseSource === 'gaps') {
      // Phone / fallback: count a long silence after the last spoken word.
      if (lastResultAt !== null && stopTime - lastResultAt >= PAUSE_THRESHOLD_MS) {
        longPauses += 1;
      }
    }
    cleanupAnalyser();

    if (recognition) {
      const rec = recognition;
      recognition = null;
      rec.onresult = null;
      rec.onerror = null;
      rec.onend = null;
      try {
        rec.stop();
      } catch (_) {
        // ignore errors when stopping an already-ended recognition
      }
    }

    const result = getResult();
    emitUpdate();
    if (onResult) onResult(result);
    return result;
  }

  function start() {
    if (isRecording) return;

    if (typeof window === 'undefined') return;
    const RecognitionCtor = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!RecognitionCtor) {
      emitError(UNSUPPORTED_MESSAGE, 'unsupported');
      return;
    }

    sessionId += 1;
    const session = sessionId;

    isRecording = true;
    startTime = performance.now();
    durationSec = 0;
    transcript = '';
    lastFinalText = '';
    longPauses = 0;
    pauseSource = android ? 'gaps' : 'analyser';
    lastResultAt = null;
    silenceStart = null;
    silenceCounted = false;

    const rec = new RecognitionCtor();
    recognition = rec;
    rec.lang = 'en-IN';
    rec.continuous = !android;
    rec.interimResults = false;
    rec.maxAlternatives = 1;

    rec.onresult = (event) => {
      if (!isRecording || session !== sessionId) return;
      handleResult(event);
    };

    rec.onerror = (event) => {
      if (!isRecording || session !== sessionId) return;
      const code = event && event.error ? event.error : 'unknown';
      const message =
        ERROR_MESSAGES[code] || `Speech recognition error (${code}). Please try again.`;
      emitError(message, code);

      if (FATAL_ERRORS.has(code)) {
        stop();
      } else if (!android) {
        // On laptop continuous mode, a non-fatal error ends this recognition run.
        stop();
      }
      // On Android, onend restarts recognition while still recording.
    };

    rec.onend = () => {
      if (!isRecording || session !== sessionId) return;
      if (android) {
        scheduleAndroidRestart();
      }
    };

    emitUpdate();
    timerId = setInterval(emitUpdate, 100);

    try {
      rec.start();
    } catch (_) {
      emitError('Could not start speech recognition. Close other tabs using the microphone and try again.', 'start-failed');
      stop();
      return;
    }

    if (!android) {
      startAnalyser(session);
    }
  }

  return {
    start,
    stop,
    getResult,
    isRecording: () => isRecording,
    get transcript() {
      return transcript;
    },
    get durationSec() {
      return currentDurationSec();
    },
    get longPauses() {
      return longPauses;
    },
    get pauseSource() {
      return pauseSource;
    },
  };
}
