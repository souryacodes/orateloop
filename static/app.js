/* orateloop frontend logic. */

import { createSpeechCapture } from './speech.js';

const FAILURE_MESSAGE =
  "That drill didn't help. That was my mistake, so I'll try another.";

const FILLER_KEYS = [
  'um',
  'uh',
  'hmm',
  'basically',
  'actually',
  'literally',
  'like',
  'you know',
  'i mean',
];

const SINGLE_FILLERS = new Set([
  'um',
  'uh',
  'hmm',
  'basically',
  'actually',
  'literally',
  'like',
]);

const PHRASE_FILLERS = new Set(['you know', 'i mean']);
const TOKEN_RE = /[A-Za-z0-9]+(?:['’\-][A-Za-z0-9]+)*/g;

const SKILL_LABELS = {
  pace: 'Pace',
  fillers: 'Filler words',
  pauses: 'Long pauses',
};

const CAUSE_TEXT = {
  no_change: 'no change from the baseline',
  got_worse: 'the skill got worse',
  small_gain: 'a small gain below the 15% target',
  new_weakness: 'the target skill improved but another skill got worse',
};

const STEP_ORDER = ['task', 'baseline', 'diagnose', 'drill', 'rerecord', 'verdict'];

const STORAGE_USER = 'orateloop_user_id';
const STORAGE_MEMORY = 'orateloop_memory';
const STORAGE_CONSENT = 'orateloop_consent_v1';
const STORAGE_FAILURE_PREFIX = 'orateloop_last_failure_';

/* Elements */

const consentScreen = document.getElementById('consent-screen');
const appShell = document.getElementById('app-shell');
const consentTitleEl = document.getElementById('consent-title');
const consentDeletedNote = document.getElementById('consent-deleted-note');
const consentForm = document.getElementById('consent-form');
const consentCheckbox = document.getElementById('consent-checkbox');
const consentError = document.getElementById('consent-error');
const consentAcceptBtn = document.getElementById('consent-accept-btn');
const deleteDataBtn = document.getElementById('delete-data-btn');
const deleteConfirm = document.getElementById('delete-confirm');
const deleteError = document.getElementById('delete-error');
const deleteCancelBtn = document.getElementById('delete-cancel-btn');
const deleteConfirmBtn = document.getElementById('delete-confirm-btn');
const deleteStatus = document.getElementById('delete-status');

const setupPanel = document.getElementById('setup-panel');
const recordPanel = document.getElementById('record-panel');
const diagnosisPanel = document.getElementById('diagnosis-panel');
const verdictPanel = document.getElementById('verdict-panel');

const memoryToggle = document.getElementById('memory-toggle');
const memoryStateEl = document.getElementById('memory-state');
const stepperItems = Array.from(document.querySelectorAll('#stepper li'));

const startBaselineBtn = document.getElementById('start-baseline-btn');
const recordPhaseEl = document.getElementById('record-phase');
const recordTitleEl = document.getElementById('record-title');
const statusEl = document.getElementById('status');
const recordDotEl = document.getElementById('record-dot');
const timerEl = document.getElementById('timer');
const longPausesEl = document.getElementById('long-pauses');
const pauseSourceEl = document.getElementById('pause-source');
const recordPromptEl = document.getElementById('record-prompt');
const errorEl = document.getElementById('error');
const transcriptEl = document.getElementById('transcript');
const stopBtn = document.getElementById('stop-btn');
const recordAgainInvalidBtn = document.getElementById('record-again-invalid-btn');

const diagnosisSkillBadge = document.getElementById('diagnosis-skill-badge');
const nextSessionNote = document.getElementById('next-session-note');
const invalidDiagnosis = document.getElementById('invalid-diagnosis');
const invalidDiagnosisText = document.getElementById('invalid-diagnosis-text');
const retryBaselineBtn = document.getElementById('retry-baseline-btn');
const retryBaselineBtn2 = document.getElementById('retry-baseline-btn-2');
const diagnosisContent = document.getElementById('diagnosis-content');

const clarityScoreEl = document.getElementById('clarity-score');
const structureScoreEl = document.getElementById('structure-score');
const clarityTipEl = document.getElementById('clarity-tip');
const claritySourceEl = document.getElementById('clarity-source');
const wordCountEl = document.getElementById('word-count');
const wpmEl = document.getElementById('wpm');
const fillerTotalEl = document.getElementById('filler-total');
const fillersPerMinEl = document.getElementById('fillers-per-min');
const pausesPerMinEl = document.getElementById('pauses-per-min');
const weakestSkillEl = document.getElementById('weakest-skill');
const fillerListEl = document.getElementById('filler-list');

const drillCard = document.getElementById('drill-card');
const drillTitleEl = document.getElementById('drill-title');
const drillInstructionEl = document.getElementById('drill-instruction');
const drillSkillEl = document.getElementById('drill-skill');
const recordDrillBtn = document.getElementById('record-drill-btn');
const noWeakSkill = document.getElementById('no-weak-skill');
const recalledList = document.getElementById('recalled-list');

const verdictBadge = document.getElementById('verdict-badge');
const verdictInvalid = document.getElementById('verdict-invalid');
const verdictInvalidText = document.getElementById('verdict-invalid-text');
const retryVerifyBtn = document.getElementById('retry-verify-btn');
const verdictContent = document.getElementById('verdict-content');
const verdictHeadline = document.getElementById('verdict-headline');
const failureMessage = document.getElementById('failure-message');
const verdictExplanation = document.getElementById('verdict-explanation');
const verdictExplanationSource = document.getElementById('verdict-explanation-source');
const comparisonSkill = document.getElementById('comparison-skill');
const beforeWpmEl = document.getElementById('before-wpm');
const afterWpmEl = document.getElementById('after-wpm');
const deltaWpmEl = document.getElementById('delta-wpm');
const beforeFillersEl = document.getElementById('before-fillers');
const afterFillersEl = document.getElementById('after-fillers');
const deltaFillersEl = document.getElementById('delta-fillers');
const beforePausesEl = document.getElementById('before-pauses');
const afterPausesEl = document.getElementById('after-pauses');
const deltaPausesEl = document.getElementById('delta-pauses');
const lessonCard = document.getElementById('lesson-card');
const lessonVersionEl = document.getElementById('lesson-version');
const lessonTextEl = document.getElementById('lesson-text');
const lessonWinsEl = document.getElementById('lesson-wins');
const lessonLossesEl = document.getElementById('lesson-losses');
const nextRoundBtn = document.getElementById('next-round-btn');

const traceStatusEl = document.getElementById('trace-status');
const traceStepEls = {};
const traceTextEls = {
  observe: document.getElementById('trace-observe'),
  diagnose: document.getElementById('trace-diagnose'),
  recall: document.getElementById('trace-recall'),
  drill: document.getElementById('trace-drill'),
  verify: document.getElementById('trace-verify'),
  learn: document.getElementById('trace-learn'),
};

const TRACE_DEFAULTS = {
  observe: 'I will measure your first recording.',
  diagnose: 'I will find the weakest skill.',
  recall: 'I will check lessons from memory.',
  drill: 'I will choose one practice drill.',
  verify: 'I will compare your attempt after the drill.',
  learn: 'I will save what worked or what did not.',
};

document.querySelectorAll('#trace-steps li').forEach((item) => {
  traceStepEls[item.dataset.traceStep] = item;
});

const rawTraceDetails = document.getElementById('raw-trace-details');
const rawTraceList = document.getElementById('raw-trace-list');

/* Small storage and formatting helpers */

function storageGet(key) {
  try {
    return window.localStorage.getItem(key);
  } catch (_) {
    return null;
  }
}

function storageSet(key, value) {
  try {
    window.localStorage.setItem(key, value);
  } catch (_) {
    // Storage can be unavailable in private modes; the app still works.
  }
}

function storageRemove(key) {
  try {
    window.localStorage.removeItem(key);
  } catch (_) {
    // Ignore storage errors.
  }
}

function storageClearAll() {
  try {
    window.localStorage.clear();
  } catch (_) {
    // Ignore storage errors.
  }
}

function createUserId() {
  if (
    typeof window !== 'undefined' &&
    window.crypto &&
    typeof window.crypto.randomUUID === 'function'
  ) {
    return window.crypto.randomUUID();
  }
  return `u-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

function loadUserId() {
  let id = storageGet(STORAGE_USER);
  if (!id) {
    id = createUserId();
    storageSet(STORAGE_USER, id);
  }
  return id;
}

function lastFailureKey() {
  return `${STORAGE_FAILURE_PREFIX}${state.userId}`;
}

function loadLastFailure() {
  const raw = storageGet(lastFailureKey());
  if (!raw) return null;
  try {
    const data = JSON.parse(raw);
    if (data && typeof data.drillTitle === 'string' && data.drillTitle) {
      return data;
    }
  } catch (_) {
    // Ignore malformed stored value.
  }
  return null;
}

function saveLastFailure(drillTitle, drillId, skill) {
  if (!drillTitle) return;
  storageSet(
    lastFailureKey(),
    JSON.stringify({
      drillTitle,
      drillId: drillId || '',
      skill: skill || '',
      at: Date.now(),
    }),
  );
}

function clearLastFailure() {
  storageRemove(lastFailureKey());
}

function skillLabel(skill) {
  if (!skill) return 'Skill';
  return SKILL_LABELS[skill] || skill;
}

function sourceNote(source) {
  if (source === 'llm') return 'Written by the AI coach.';
  if (source === 'rules') return 'Written by the rule-based fallback.';
  return '';
}

function formatFixed(value, digits = 1) {
  const number = Number(value);
  return Number.isFinite(number) ? number.toFixed(digits) : '-';
}

function formatInteger(value) {
  const number = Number(value);
  return Number.isFinite(number) ? String(Math.round(number)) : '-';
}

function formatDelta(diff, unit) {
  if (!Number.isFinite(diff)) return '';
  const rounded = Number(diff.toFixed(1));
  if (rounded === 0) return `0.0 ${unit}`;
  const sign = rounded > 0 ? '+' : '-';
  return `${sign}${Math.abs(rounded).toFixed(1)} ${unit}`;
}

function causeText(cause) {
  if (!cause) return 'the outcome was checked in code';
  return CAUSE_TEXT[cause] || String(cause).replaceAll('_', ' ');
}

/* State */

const state = {
  userId: loadUserId(),
  taskType: 'self_intro',
  memory: storageGet(STORAGE_MEMORY) !== '0',
  consentAccepted: storageGet(STORAGE_CONSENT) === '1',
  deleteBusy: false,
  phase: 'baseline',
  busy: false,
  experienceId: null,
  beforeMetrics: null,
  beforeDurationSec: 0,
  drill: null,
  memoryUsed: true,
  rawTrace: [],
};

function setMemoryUI() {
  memoryToggle.checked = state.memory;
  memoryStateEl.textContent = state.memory ? 'On' : 'Off';
}

/* Consent and delete-data controls */

function setConsentError(message) {
  if (!consentError) return;
  if (!message) {
    consentError.hidden = true;
    consentError.textContent = '';
    return;
  }
  consentError.hidden = false;
  consentError.textContent = message;
}

function showConsentScreen({ deleted = false } = {}) {
  if (appShell) appShell.hidden = true;
  if (consentScreen) consentScreen.hidden = false;
  if (consentCheckbox) consentCheckbox.checked = false;
  if (consentAcceptBtn) consentAcceptBtn.disabled = true;
  setConsentError('');
  if (consentDeletedNote) {
    consentDeletedNote.hidden = !deleted;
    consentDeletedNote.textContent = deleted
      ? 'All your data was deleted from this device and the server.'
      : '';
  }
}

function showApp() {
  if (consentScreen) consentScreen.hidden = true;
  if (appShell) appShell.hidden = false;
  setMemoryUI();
  updateStepper('task');
  resetTrace();
  showPanels({ setup: true });
}

function acceptConsent() {
  if (!consentCheckbox || !consentCheckbox.checked) {
    setConsentError('Please confirm that you are 18 or older and agree to continue.');
    return;
  }
  state.consentAccepted = true;
  storageSet(STORAGE_CONSENT, '1');
  storageSet(STORAGE_USER, state.userId);
  setConsentError('');
  if (consentDeletedNote) {
    consentDeletedNote.hidden = true;
    consentDeletedNote.textContent = '';
  }
  showApp();
  if (startBaselineBtn) startBaselineBtn.focus({ preventScroll: true });
}

function hasConsent() {
  if (state.consentAccepted) return true;
  showConsentScreen();
  return false;
}

function setDeleteError(message) {
  if (!deleteError) return;
  if (!message) {
    deleteError.hidden = true;
    deleteError.textContent = '';
    return;
  }
  deleteError.hidden = false;
  deleteError.textContent = message;
}

function setDeleteStatus(message) {
  if (!deleteStatus) return;
  deleteStatus.hidden = !message;
  deleteStatus.textContent = message || '';
}

function setDeleteControlsDisabled(disabled) {
  if (deleteConfirmBtn) deleteConfirmBtn.disabled = disabled;
  if (deleteCancelBtn) deleteCancelBtn.disabled = disabled;
  if (deleteDataBtn) deleteDataBtn.disabled = disabled;
}

function closeDeleteConfirm({ restoreFocus = false } = {}) {
  if (!deleteConfirm) return;
  deleteConfirm.hidden = true;
  if (deleteDataBtn) {
    deleteDataBtn.setAttribute('aria-expanded', 'false');
  }
  if (!state.deleteBusy) {
    if (deleteConfirmBtn) deleteConfirmBtn.textContent = 'Yes, delete my data';
    setDeleteControlsDisabled(false);
  }
  setDeleteError('');
  if (restoreFocus && deleteDataBtn) {
    deleteDataBtn.focus({ preventScroll: true });
  }
}

function openDeleteConfirm() {
  if (!deleteConfirm || state.deleteBusy) return;
  if (capture.isRecording()) {
    setDeleteStatus('Stop the current recording before deleting your data.');
    return;
  }
  if (state.busy) {
    setDeleteStatus('Please wait for the current step to finish before deleting your data.');
    return;
  }
  setDeleteStatus('');
  setDeleteError('');
  deleteConfirm.hidden = false;
  deleteDataBtn.setAttribute('aria-expanded', 'true');
  deleteCancelBtn.focus({ preventScroll: true });
}

function resetFlowForFreshUser() {
  state.userId = createUserId();
  state.memory = true;
  state.consentAccepted = false;
  state.phase = 'baseline';
  state.busy = false;
  state.experienceId = null;
  state.beforeMetrics = null;
  state.beforeDurationSec = 0;
  state.drill = null;
  state.memoryUsed = true;
  setMemoryUI();
  resetRecorderDisplay();
  resetTrace();
  nextSessionNote.hidden = true;
  nextSessionNote.textContent = '';
  invalidDiagnosis.hidden = true;
  diagnosisContent.hidden = false;
  verdictInvalid.hidden = true;
  verdictContent.hidden = false;
  lessonCard.hidden = true;
  lessonCard.classList.remove('slide-in');
  if (deleteConfirmBtn) deleteConfirmBtn.textContent = 'Yes, delete my data';
  closeDeleteConfirm();
  showPanels({ setup: true });
  updateStepper('task');
}

async function confirmDeleteData() {
  if (state.deleteBusy) return;
  if (capture.isRecording()) {
    setDeleteError('Stop the current recording before deleting your data.');
    return;
  }
  if (state.busy) {
    setDeleteError('Please wait for the current step to finish before deleting your data.');
    return;
  }

  const userId = state.userId;
  state.deleteBusy = true;
  setDeleteError('');
  setDeleteStatus('');
  deleteConfirmBtn.textContent = 'Deleting…';
  setDeleteControlsDisabled(true);

  try {
    const response = await fetch(`/api/user/${encodeURIComponent(userId)}`, {
      method: 'DELETE',
    });
    if (!response.ok) {
      throw new Error(
        `Could not delete your data (server returned ${response.status}).`,
      );
    }
    storageClearAll();
    cancelSpeech();
    state.deleteBusy = false;
    resetFlowForFreshUser();
    showConsentScreen({ deleted: true });
    if (consentTitleEl) consentTitleEl.focus({ preventScroll: true });
  } catch (error) {
    state.deleteBusy = false;
    deleteConfirmBtn.textContent = 'Yes, delete my data';
    setDeleteControlsDisabled(false);
    setDeleteError(
      error instanceof Error ? error.message : 'Could not delete your data.',
    );
  }
}

/* Transcript highlighting */

let lastTranscriptText = null;

function tokenizeWithPositions(text) {
  const tokens = [];
  TOKEN_RE.lastIndex = 0;
  let match;
  while ((match = TOKEN_RE.exec(text)) !== null) {
    tokens.push({
      lower: match[0].toLowerCase(),
      start: match.index,
      end: match.index + match[0].length,
    });
  }
  return tokens;
}

function renderHighlightedTranscript(text) {
  const value = text || '';
  if (lastTranscriptText === value) return;
  lastTranscriptText = value;
  transcriptEl.textContent = '';
  if (!value) return;

  const tokens = tokenizeWithPositions(value);
  let cursor = 0;
  let index = 0;

  while (index < tokens.length) {
    let matchStart = null;
    let matchEnd = null;
    let step = 1;

    if (index + 1 < tokens.length) {
      const pair = `${tokens[index].lower} ${tokens[index + 1].lower}`;
      if (PHRASE_FILLERS.has(pair)) {
        matchStart = tokens[index].start;
        matchEnd = tokens[index + 1].end;
        step = 2;
      }
    }

    if (matchStart === null && SINGLE_FILLERS.has(tokens[index].lower)) {
      matchStart = tokens[index].start;
      matchEnd = tokens[index].end;
    }

    if (matchStart !== null) {
      if (matchStart > cursor) {
        transcriptEl.appendChild(
          document.createTextNode(value.slice(cursor, matchStart)),
        );
      }
      const mark = document.createElement('mark');
      mark.className = 'filler';
      mark.textContent = value.slice(matchStart, matchEnd);
      transcriptEl.appendChild(mark);
      cursor = matchEnd;
      index += step;
    } else {
      index += 1;
    }
  }

  if (cursor < value.length) {
    transcriptEl.appendChild(document.createTextNode(value.slice(cursor)));
  }
}

function renderFillerList(fillers) {
  fillerListEl.textContent = '';
  let shown = 0;
  for (const key of FILLER_KEYS) {
    const count = fillers && fillers[key] ? Number(fillers[key]) : 0;
    if (count <= 0) continue;
    const item = document.createElement('li');
    item.textContent = `${key}: ${count}`;
    fillerListEl.appendChild(item);
    shown += 1;
  }
  if (shown === 0) {
    const item = document.createElement('li');
    item.textContent = 'No fillers detected.';
    fillerListEl.appendChild(item);
  }
}

/* UI helpers */

function showError(message) {
  if (!message) {
    errorEl.hidden = true;
    errorEl.textContent = '';
    return;
  }
  errorEl.hidden = false;
  errorEl.textContent = message;
}

function clearError() {
  showError('');
}

function setRecordDot(active) {
  recordDotEl.classList.toggle('is-recording', Boolean(active));
}

function showPanels({ setup = false, record = false, diagnosis = false, verdict = false }) {
  setupPanel.hidden = !setup;
  recordPanel.hidden = !record;
  diagnosisPanel.hidden = !diagnosis;
  verdictPanel.hidden = !verdict;
}

function updateStepper(step) {
  const target = Math.max(0, STEP_ORDER.indexOf(step));
  stepperItems.forEach((item) => {
    const index = STEP_ORDER.indexOf(item.dataset.step);
    item.removeAttribute('aria-current');
    if (index < target) {
      item.dataset.state = 'done';
    } else if (index === target) {
      item.dataset.state = 'current';
      item.setAttribute('aria-current', 'step');
    } else {
      item.dataset.state = 'pending';
    }
  });
}

function resetRecorderDisplay() {
  lastTranscriptText = null;
  renderHighlightedTranscript('');
  timerEl.textContent = '0.0';
  longPausesEl.textContent = '0';
  pauseSourceEl.textContent = '-';
  statusEl.textContent = 'Idle';
  setRecordDot(false);
  clearError();
}

function getGauge(name) {
  return document.querySelector(`[data-gauge="${name}"]`);
}

function setGauge(gaugeEl, wpm) {
  if (!gaugeEl) return;
  const needle = gaugeEl.querySelector('[data-gauge-needle]');
  const valueEl = gaugeEl.querySelector('[data-gauge-value]');
  const svg = gaugeEl.querySelector('svg');
  const numeric = Number(wpm);
  if (!Number.isFinite(numeric)) {
    if (valueEl) valueEl.textContent = '-';
    return;
  }
  const min = 60;
  const max = 210;
  const ratio = Math.max(0, Math.min(1, (numeric - min) / (max - min)));
  const rotation = -90 + 180 * ratio;
  if (needle) {
    needle.setAttribute('transform', `rotate(${rotation.toFixed(1)} 100 100)`);
  }
  if (valueEl) valueEl.textContent = String(Math.round(numeric));
  if (svg) {
    const label = svg.getAttribute('aria-label') || 'Speech pace gauge';
    svg.setAttribute(
      'aria-label',
      `${label}: ${numeric.toFixed(1)} words per minute, target 110 to 160.`,
    );
  }
}

/* Speech synthesis for failed drills */

function cancelSpeech() {
  if (
    typeof window !== 'undefined' &&
    'speechSynthesis' in window &&
    typeof window.speechSynthesis.cancel === 'function'
  ) {
    try {
      window.speechSynthesis.cancel();
    } catch (_) {
      // Ignore speech synthesis errors.
    }
  }
}

function speakFailure() {
  if (
    typeof window === 'undefined' ||
    !('speechSynthesis' in window) ||
    typeof window.SpeechSynthesisUtterance !== 'function'
  ) {
    return;
  }
  try {
    window.speechSynthesis.cancel();
    const utterance = new window.SpeechSynthesisUtterance(FAILURE_MESSAGE);
    utterance.lang = 'en-IN';
    utterance.rate = 1;
    window.speechSynthesis.speak(utterance);
  } catch (_) {
    // Speaking is optional; the visible message still tells the user.
  }
}

/* Trace panel */

function setTraceStep(name, text, status) {
  const item = traceStepEls[name];
  const textEl = traceTextEls[name];
  if (!item || !textEl) return;
  item.dataset.status = status;
  textEl.textContent = text;
}

function setTraceStatus(text) {
  traceStatusEl.textContent = text;
}

function resetTrace() {
  state.rawTrace = [];
  rawTraceList.textContent = '';
  rawTraceDetails.hidden = true;
  for (const name of Object.keys(TRACE_DEFAULTS)) {
    setTraceStep(name, TRACE_DEFAULTS[name], 'pending');
  }
  setTraceStatus('Ready');
}

function appendRawTrace(lines) {
  if (!Array.isArray(lines)) return;
  for (const line of lines) {
    if (typeof line !== 'string' || !line.trim()) continue;
    state.rawTrace.push(line);
    const item = document.createElement('li');
    item.textContent = line;
    rawTraceList.appendChild(item);
  }
  rawTraceDetails.hidden = state.rawTrace.length === 0;
}

function updateTraceAfterInvalidDiagnosis(data) {
  const reasons =
    Array.isArray(data.invalid_reasons) && data.invalid_reasons.length
      ? data.invalid_reasons.join(', ')
      : 'the attempt was too short';
  setTraceStep(
    'observe',
    `Attempt not valid: ${reasons}. Nothing was saved.`,
    'done',
  );
  setTraceStep('diagnose', 'I could not diagnose an invalid attempt.', 'done');
  setTraceStep('recall', 'Not needed for an invalid attempt.', 'done');
  setTraceStep('drill', 'No drill selected.', 'done');
  setTraceStep('verify', 'Waiting for a valid attempt after a drill.', 'pending');
  setTraceStep('learn', 'Nothing saved yet.', 'pending');
  setTraceStatus('Needs a valid attempt');
}

function updateTraceAfterDiagnosis(data, result, memoryUsed) {
  const metrics = data.metrics || {};
  setTraceStep(
    'observe',
    `Recorded ${formatInteger(metrics.word_count)} words in ${formatFixed(
      result.durationSec,
    )} s (${formatFixed(metrics.wpm)} wpm).`,
    'done',
  );

  if (!data.skill) {
    setTraceStep('diagnose', 'All three skills are in the target range.', 'done');
    setTraceStep('recall', 'No recall needed because there was no weak skill.', 'done');
    setTraceStep('drill', 'No drill selected.', 'done');
  } else {
    const skillName = skillLabel(data.skill);
    const clarity = data.clarity || {};
    let diagnoseText = `Weakest skill: ${skillName}.`;
    if (clarity.clarity != null && clarity.structure != null) {
      diagnoseText += ` Clarity ${clarity.clarity}/5, structure ${clarity.structure}/5.`;
    }
    setTraceStep('diagnose', diagnoseText, 'done');

    const lessons = Array.isArray(data.recalled_lessons)
      ? data.recalled_lessons
      : [];
    if (!memoryUsed) {
      setTraceStep('recall', 'Memory is off, so I skipped past lessons.', 'done');
    } else if (lessons.length) {
      const transferred = lessons.filter((lesson) => lesson.transferred).length;
      let recallText = `Recalled ${lessons.length} lesson${
        lessons.length === 1 ? '' : 's'
      } for ${skillName}.`;
      if (transferred) {
        recallText += ` ${transferred} transferred from another task.`;
      }
      setTraceStep('recall', recallText, 'done');
    } else {
      setTraceStep('recall', `No past lessons for ${skillName} yet.`, 'done');
    }

    if (data.drill) {
      let drillText = `Chose “${data.drill.title}” for ${skillName}.`;
      drillText += memoryUsed
        ? ' Best-scoring active drill from memory.'
        : ' Random pick because memory is off.';
      setTraceStep('drill', drillText, 'done');
    } else {
      setTraceStep('drill', 'No drill selected.', 'done');
    }
  }

  setTraceStep('verify', 'Waiting for your attempt after the drill.', 'pending');
  setTraceStep('learn', 'Waiting for verification.', 'pending');
  setTraceStatus(memoryUsed ? 'Diagnosis ready' : 'Memory off');
}

function updateTraceAfterInvalidVerify(data) {
  const reasons =
    Array.isArray(data.invalid_reasons) && data.invalid_reasons.length
      ? data.invalid_reasons.join(', ')
      : 'the attempt was too short';
  setTraceStep(
    'verify',
    `Attempt not valid: ${reasons}. Nothing was saved.`,
    'done',
  );
  setTraceStep(
    'learn',
    'No lesson saved because the attempt was invalid.',
    'pending',
  );
  setTraceStatus('Needs another try');
}

function updateTraceAfterVerify(data) {
  const skill = data.lesson?.skill || (state.drill && state.drill.skill) || '';
  if (data.success) {
    setTraceStep(
      'verify',
      `${skillLabel(skill)} improved enough to count as a success.`,
      'done',
    );
  } else {
    setTraceStep(
      'verify',
      `${skillLabel(skill)} did not improve enough: ${causeText(data.cause)}.`,
      'done',
    );
  }

  const lesson = data.lesson;
  if (!lesson) {
    setTraceStep('learn', 'No lesson saved.', 'done');
  } else {
    let learnText = `Saved lesson v${lesson.version} for ${skillLabel(
      skill,
    )} (wins ${lesson.wins}, losses ${lesson.losses}).`;
    const lines = Array.isArray(data.trace) ? data.trace : [];
    if (
      lines.some(
        (line) => typeof line === 'string' && line.includes('OUTDATED'),
      )
    ) {
      learnText +=
        ' Last 2 results contradicted it, so I rewrote it and archived the old version.';
    }
    setTraceStep('learn', learnText, 'done');
  }
  setTraceStatus('Loop complete');
}

/* Recorder errors and retry */

function retryCurrentRecording() {
  if (state.busy || capture.isRecording()) return;
  if (state.phase === 'after' && state.experienceId && state.drill) {
    startDrillRecording();
  } else {
    startBaselineRecording();
  }
}

/* Diagnosis */

function renderRecalled(data, memoryUsed) {
  recalledList.textContent = '';
  if (!data.skill) {
    const item = document.createElement('li');
    item.textContent = 'No recall needed because no weak skill was found.';
    recalledList.appendChild(item);
    return;
  }
  if (!memoryUsed) {
    const item = document.createElement('li');
    item.textContent = 'Memory is off for this attempt. Past lessons were skipped.';
    recalledList.appendChild(item);
    return;
  }
  const lessons = Array.isArray(data.recalled_lessons)
    ? data.recalled_lessons
    : [];
  if (!lessons.length) {
    const item = document.createElement('li');
    item.textContent = `No past lessons for ${skillLabel(data.skill)} yet.`;
    recalledList.appendChild(item);
    return;
  }

  for (const lesson of lessons) {
    const item = document.createElement('li');
    const text = document.createElement('span');
    text.className = 'recall-lesson';
    text.textContent = lesson.text || 'Saved lesson';

    const meta = document.createElement('span');
    meta.className = 'recall-meta';
    const parts = [
      `${lesson.wins != null ? lesson.wins : 0} wins`,
      `${lesson.losses != null ? lesson.losses : 0} losses`,
    ];
    if (lesson.source_task) {
      parts.push(
        lesson.transferred
          ? `transferred from ${lesson.source_task}`
          : `from ${lesson.source_task}`,
      );
    }
    if (Number.isFinite(Number(lesson.relevance))) {
      parts.push(`relevance ${Number(lesson.relevance).toFixed(2)}`);
    }
    meta.textContent = parts.join(' · ');
    item.append(text, meta);
    recalledList.appendChild(item);
  }
}

function renderDiagnosis(data, memoryUsed) {
  invalidDiagnosis.hidden = true;
  diagnosisContent.hidden = false;
  updateStepper(data.skill ? 'drill' : 'diagnose');

  const metrics = data.metrics || {};
  const skill = data.skill;
  diagnosisSkillBadge.hidden = false;
  diagnosisSkillBadge.className = skill ? 'badge' : 'badge badge-quiet';
  diagnosisSkillBadge.textContent = skill
    ? `Weakest: ${skillLabel(skill)}`
    : 'All in range';

  const clarity = data.clarity || {};
  clarityScoreEl.textContent =
    clarity.clarity != null ? String(clarity.clarity) : '-';
  structureScoreEl.textContent =
    clarity.structure != null ? String(clarity.structure) : '-';
  clarityTipEl.textContent = clarity.tip || data.tip || 'No tip available.';
  claritySourceEl.textContent = sourceNote(clarity.source);

  wordCountEl.textContent = formatInteger(metrics.word_count);
  wpmEl.textContent = formatFixed(metrics.wpm);
  const fillers = metrics.fillers || {};
  fillerTotalEl.textContent = formatInteger(
    fillers.total != null ? fillers.total : 0,
  );
  fillersPerMinEl.textContent = formatFixed(metrics.fillers_per_min);
  pausesPerMinEl.textContent = formatFixed(metrics.long_pauses_per_min);
  weakestSkillEl.textContent = skill ? skillLabel(skill) : 'None';
  renderFillerList(fillers);
  setGauge(getGauge('diagnosis'), metrics.wpm);
  renderRecalled(data, memoryUsed);

  if (data.drill) {
    drillCard.hidden = false;
    drillTitleEl.textContent = data.drill.title || data.drill.id || 'Practice drill';
    drillInstructionEl.textContent = data.drill.instruction || '';
    drillSkillEl.textContent = skillLabel(data.drill.skill || skill);
    noWeakSkill.hidden = true;
  } else {
    drillCard.hidden = true;
    noWeakSkill.hidden = false;
  }

  const lastFailure = loadLastFailure();
  if (
    lastFailure &&
    data.drill &&
    data.drill.title &&
    lastFailure.skill === data.skill
  ) {
    nextSessionNote.textContent = `Last time ${lastFailure.drillTitle} didn't help, so today we try ${data.drill.title}.`;
    nextSessionNote.hidden = false;
    clearLastFailure();
  } else {
    nextSessionNote.hidden = true;
    nextSessionNote.textContent = '';
  }
}

function renderInvalidDiagnosis(data) {
  invalidDiagnosis.hidden = false;
  diagnosisContent.hidden = true;
  nextSessionNote.hidden = true;
  diagnosisSkillBadge.hidden = true;
  const reasons =
    Array.isArray(data.invalid_reasons) && data.invalid_reasons.length
      ? data.invalid_reasons.join(' and ')
      : 'the attempt was too short';
  invalidDiagnosisText.textContent = `That attempt cannot be scored yet: ${reasons}. Please record at least 20 seconds and 30 words.`;
  updateStepper('baseline');
  updateTraceAfterInvalidDiagnosis(data);
  statusEl.textContent = 'Needs another try';
  stopBtn.hidden = true;
  stopBtn.disabled = true;
  recordAgainInvalidBtn.hidden = true;
  setRecordDot(false);
  showPanels({ record: true, diagnosis: true });
}

/* Verdict */

function setComparisonValues(
  beforeEl,
  afterEl,
  deltaEl,
  beforeValue,
  afterValue,
  unit,
) {
  const before = Number(beforeValue);
  const after = Number(afterValue);
  const beforeFinite = Number.isFinite(before);
  const afterFinite = Number.isFinite(after);
  beforeEl.textContent = beforeFinite ? before.toFixed(1) : '-';
  afterEl.textContent = afterFinite ? after.toFixed(1) : '-';
  deltaEl.textContent =
    beforeFinite && afterFinite ? formatDelta(after - before, unit) : '';
}

function renderComparison(before, after, skill) {
  comparisonSkill.textContent = skill ? `Skill checked: ${skillLabel(skill)}` : '';
  setComparisonValues(
    beforeWpmEl,
    afterWpmEl,
    deltaWpmEl,
    before.wpm,
    after.wpm,
    'wpm',
  );
  setComparisonValues(
    beforeFillersEl,
    afterFillersEl,
    deltaFillersEl,
    before.fillers_per_min,
    after.fillers_per_min,
    'per min',
  );
  setComparisonValues(
    beforePausesEl,
    afterPausesEl,
    deltaPausesEl,
    before.long_pauses_per_min,
    after.long_pauses_per_min,
    'per min',
  );
}

function renderVerdict(data) {
  const success = Boolean(data.success);
  verdictInvalid.hidden = true;
  verdictContent.hidden = false;
  verdictBadge.hidden = false;
  verdictBadge.className = success ? 'badge' : 'badge badge-inverted';
  verdictBadge.textContent = success ? 'Worked' : "Didn't help";

  verdictHeadline.textContent = success
    ? 'That drill helped.'
    : 'The drill did not help yet.';
  failureMessage.hidden = success;
  if (!success) {
    failureMessage.textContent = FAILURE_MESSAGE;
  }

  verdictExplanation.textContent =
    data.explanation || 'No explanation was returned.';
  verdictExplanationSource.textContent = sourceNote(data.explanation_source);

  const before = state.beforeMetrics || {};
  const after = data.after_metrics || data.metrics || {};
  const skill = data.lesson?.skill || (state.drill && state.drill.skill) || '';
  renderComparison(before, after, skill);
  setGauge(getGauge('verdict'), after.wpm);

  const lesson = data.lesson;
  if (lesson) {
    lessonCard.hidden = false;
    lessonVersionEl.textContent = `v${lesson.version != null ? lesson.version : 1}`;
    lessonTextEl.textContent = lesson.text || '';
    lessonWinsEl.textContent = String(lesson.wins != null ? lesson.wins : 0);
    lessonLossesEl.textContent = String(
      lesson.losses != null ? lesson.losses : 0,
    );
    lessonCard.classList.remove('slide-in');
    if (!success) {
      // Restart the slide-in animation for every failed drill.
      void lessonCard.offsetWidth;
      lessonCard.classList.add('slide-in');
    }
  } else {
    lessonCard.hidden = true;
    lessonCard.classList.remove('slide-in');
  }

  showPanels({ record: true, verdict: true });
  updateStepper('verdict');

  if (!success) {
    const drillTitle =
      (state.drill && state.drill.title) ||
      (lesson && lesson.drill_id) ||
      'That drill';
    const drillId =
      (state.drill && state.drill.id) ||
      (lesson && lesson.drill_id) ||
      '';
    saveLastFailure(drillTitle, drillId, skill);
    speakFailure();
  }
}

function renderInvalidVerdict(data) {
  verdictInvalid.hidden = false;
  verdictContent.hidden = true;
  verdictBadge.hidden = true;
  const reasons =
    Array.isArray(data.invalid_reasons) && data.invalid_reasons.length
      ? data.invalid_reasons.join(' and ')
      : 'the attempt was too short';
  verdictInvalidText.textContent = `That attempt cannot be verified yet: ${reasons}. Please record at least 20 seconds and 30 words.`;
  updateStepper('rerecord');
  updateTraceAfterInvalidVerify(data);
  statusEl.textContent = 'Needs another try';
  stopBtn.hidden = true;
  stopBtn.disabled = true;
  recordAgainInvalidBtn.hidden = true;
  setRecordDot(false);
  showPanels({ record: true, verdict: true });
}

function showVerifyRetry(message) {
  verdictInvalid.hidden = false;
  verdictContent.hidden = true;
  verdictBadge.hidden = true;
  verdictInvalidText.textContent = message;
  updateStepper('rerecord');
  statusEl.textContent = 'Could not verify';
  stopBtn.hidden = true;
  stopBtn.disabled = true;
  recordAgainInvalidBtn.hidden = true;
  setRecordDot(false);
  showPanels({ record: true, verdict: true });
}

/* Recording actions */

function startBaselineRecording() {
  if (state.busy || capture.isRecording()) return;
  if (!hasConsent()) return;
  cancelSpeech();
  clearError();
  state.phase = 'baseline';
  state.experienceId = null;
  state.beforeMetrics = null;
  state.beforeDurationSec = 0;
  state.drill = null;

  showPanels({ record: true });
  recordPhaseEl.textContent = 'Baseline attempt';
  recordTitleEl.textContent = 'Speak now';
  recordPromptEl.hidden = true;
  recordPromptEl.textContent = '';
  resetRecorderDisplay();
  resetTrace();
  nextSessionNote.hidden = true;
  setTraceStep('observe', 'Listening to your baseline attempt.', 'active');
  setTraceStatus('Recording');
  updateStepper('baseline');

  stopBtn.hidden = false;
  stopBtn.disabled = false;
  recordAgainInvalidBtn.hidden = true;
  statusEl.textContent = 'Starting…';
  capture.start();

  if (!capture.isRecording()) {
    stopBtn.hidden = true;
    stopBtn.disabled = true;
    recordAgainInvalidBtn.textContent = 'Record another baseline';
    recordAgainInvalidBtn.hidden = false;
    return;
  }

  statusEl.textContent = 'Recording';
  setRecordDot(true);
  recordPanel.scrollIntoView({ block: 'nearest' });
  stopBtn.focus({ preventScroll: true });
}

function startDrillRecording() {
  if (state.busy || capture.isRecording()) return;
  if (!state.experienceId || !state.drill) return;
  if (!hasConsent()) return;
  cancelSpeech();
  clearError();
  state.phase = 'after';
  showPanels({ record: true });
  recordPhaseEl.textContent = 'After the drill';
  recordTitleEl.textContent = 'Speak again';
  recordPromptEl.hidden = false;
  recordPromptEl.textContent = `Drill: ${state.drill.title}. ${state.drill.instruction}`;
  resetRecorderDisplay();
  updateStepper('rerecord');
  setTraceStep('verify', 'Listening to your attempt after the drill.', 'active');
  setTraceStatus('Recording after drill');

  stopBtn.hidden = false;
  stopBtn.disabled = false;
  recordAgainInvalidBtn.hidden = true;
  statusEl.textContent = 'Starting…';
  capture.start();

  if (!capture.isRecording()) {
    stopBtn.hidden = true;
    stopBtn.disabled = true;
    showPanels({ record: true, diagnosis: true });
    updateStepper('drill');
    return;
  }

  statusEl.textContent = 'Recording';
  setRecordDot(true);
  recordPanel.scrollIntoView({ block: 'nearest' });
  stopBtn.focus({ preventScroll: true });
}

function startNextRound() {
  if (state.busy || capture.isRecording()) return;
  cancelSpeech();
  clearError();
  state.phase = 'baseline';
  state.experienceId = null;
  state.beforeMetrics = null;
  state.beforeDurationSec = 0;
  state.drill = null;
  resetRecorderDisplay();
  resetTrace();
  nextSessionNote.hidden = true;
  nextSessionNote.textContent = '';
  diagnosisPanel.hidden = true;
  verdictPanel.hidden = true;
  recordPanel.hidden = true;
  setupPanel.hidden = false;
  updateStepper('task');
  setupPanel.scrollIntoView({ block: 'start' });
  startBaselineBtn.focus({ preventScroll: true });
}

/* API calls */

async function submitBaseline(result) {
  if (state.busy) return;
  state.busy = true;
  statusEl.textContent = 'Diagnosing…';
  setRecordDot(false);
  stopBtn.disabled = true;
  stopBtn.hidden = true;
  recordAgainInvalidBtn.hidden = true;

  const memoryUsed = state.memory;
  state.memoryUsed = memoryUsed;

  try {
    const response = await fetch('/api/diagnose', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        user_id: state.userId,
        task_type: state.taskType,
        transcript: result.transcript,
        duration_sec: result.durationSec,
        long_pauses: result.longPauses,
        memory: memoryUsed,
      }),
    });
    if (!response.ok) {
      throw new Error(`Could not diagnose attempt (server returned ${response.status}).`);
    }
    const data = await response.json();
    appendRawTrace(data.trace);

    if (!data.valid) {
      state.experienceId = null;
      state.beforeMetrics = null;
      state.drill = null;
      renderInvalidDiagnosis(data);
      state.busy = false;
      return;
    }

    state.experienceId = data.experience_id;
    state.beforeMetrics = data.metrics;
    state.beforeDurationSec = result.durationSec;
    state.drill = data.drill;

    renderDiagnosis(data, memoryUsed);
    updateTraceAfterDiagnosis(data, result, memoryUsed);
    showPanels({ record: true, diagnosis: true });
    statusEl.textContent = 'Baseline recorded';
    stopBtn.hidden = true;
    stopBtn.disabled = true;
    recordAgainInvalidBtn.hidden = true;
    state.busy = false;
  } catch (error) {
    state.busy = false;
    showError(error instanceof Error ? error.message : 'Could not diagnose attempt.');
    statusEl.textContent = 'Could not diagnose';
    setTraceStatus('Connection issue');
    setTraceStep(
      'observe',
      'I could not reach the agent. Your attempt was not saved.',
      'done',
    );
    updateStepper('baseline');
    recordAgainInvalidBtn.textContent = 'Record another baseline';
    recordAgainInvalidBtn.hidden = false;
  }
}

async function submitVerification(result) {
  if (state.busy) return;
  if (!state.experienceId) return;
  state.busy = true;
  statusEl.textContent = 'Checking…';
  setRecordDot(false);
  stopBtn.disabled = true;
  stopBtn.hidden = true;
  recordAgainInvalidBtn.hidden = true;

  try {
    const response = await fetch('/api/verify', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        experience_id: state.experienceId,
        user_id: state.userId,
        transcript: result.transcript,
        duration_sec: result.durationSec,
        long_pauses: result.longPauses,
      }),
    });
    if (!response.ok) {
      throw new Error(`Could not verify attempt (server returned ${response.status}).`);
    }
    const data = await response.json();
    appendRawTrace(data.trace);

    if (!data.valid) {
      renderInvalidVerdict(data);
      state.busy = false;
      return;
    }

    renderVerdict(data);
    updateTraceAfterVerify(data);
    statusEl.textContent = data.success
      ? 'Verified: improved'
      : 'Verified: not improved';
    state.busy = false;
  } catch (error) {
    state.busy = false;
    const message =
      error instanceof Error ? error.message : 'Could not verify attempt.';
    showError(message);
    showVerifyRetry(message);
    setTraceStatus('Connection issue');
    setTraceStep(
      'verify',
      'I could not reach the agent to verify that attempt.',
      'done',
    );
  }
}

/* Speech capture */

const capture = createSpeechCapture({
  onUpdate(update) {
    renderHighlightedTranscript(update.transcript);
    timerEl.textContent = update.durationSec.toFixed(1);
    longPausesEl.textContent = String(update.longPauses);
    pauseSourceEl.textContent = update.pauseSource;
    if (update.recording) {
      statusEl.textContent = 'Recording';
      setRecordDot(true);
      stopBtn.disabled = false;
    }
  },
  onError(message) {
    showError(message);
    statusEl.textContent = 'Microphone error';
    setRecordDot(false);
  },
  onResult(result) {
    renderHighlightedTranscript(result.transcript);
    timerEl.textContent = result.durationSec.toFixed(1);
    longPausesEl.textContent = String(result.longPauses);
    pauseSourceEl.textContent = result.pauseSource;
    setRecordDot(false);
    if (state.phase === 'after') {
      submitVerification(result);
    } else {
      submitBaseline(result);
    }
  },
});

/* Event wiring */

function stopRecording() {
  if (!capture.isRecording()) return;
  stopBtn.disabled = true;
  statusEl.textContent = state.phase === 'after' ? 'Checking…' : 'Diagnosing…';
  capture.stop();
}

consentCheckbox.addEventListener('change', () => {
  consentAcceptBtn.disabled = !consentCheckbox.checked;
  setConsentError('');
});

consentForm.addEventListener('submit', (event) => {
  event.preventDefault();
  acceptConsent();
});

memoryToggle.addEventListener('change', () => {
  state.memory = memoryToggle.checked;
  storageSet(STORAGE_MEMORY, state.memory ? '1' : '0');
  memoryStateEl.textContent = state.memory ? 'On' : 'Off';
});

deleteDataBtn.addEventListener('click', openDeleteConfirm);
deleteCancelBtn.addEventListener('click', () => {
  closeDeleteConfirm({ restoreFocus: true });
});
deleteConfirmBtn.addEventListener('click', confirmDeleteData);
document.addEventListener('keydown', (event) => {
  if (
    event.key === 'Escape' &&
    deleteConfirm &&
    !deleteConfirm.hidden &&
    !state.deleteBusy
  ) {
    closeDeleteConfirm({ restoreFocus: true });
  }
});

document.querySelectorAll('input[name="task_type"]').forEach((input) => {
  input.addEventListener('change', () => {
    if (input.checked) {
      state.taskType = input.value;
    }
  });
});

startBaselineBtn.addEventListener('click', startBaselineRecording);
stopBtn.addEventListener('click', stopRecording);
recordAgainInvalidBtn.addEventListener('click', retryCurrentRecording);
recordDrillBtn.addEventListener('click', startDrillRecording);
retryBaselineBtn.addEventListener('click', startBaselineRecording);
retryBaselineBtn2.addEventListener('click', startBaselineRecording);
retryVerifyBtn.addEventListener('click', startDrillRecording);
nextRoundBtn.addEventListener('click', startNextRound);

/* Initial UI */

setMemoryUI();
updateStepper('task');
resetTrace();
showPanels({ setup: true });
closeDeleteConfirm();
if (state.consentAccepted) {
  showApp();
} else {
  showConsentScreen();
}
