(function () {
  document.querySelectorAll('.quiz-progress__bar[data-progress]').forEach(function (bar) {
    var pct = Math.min(100, Math.max(0, Number(bar.dataset.progress) || 0));
    bar.style.width = pct + '%';
  });

  const timerEl = document.getElementById('quiz-timer');
  const submitForm = document.getElementById('quiz-submit-form');
  const submitOptionKeyInput = document.getElementById('submit-option-key');
  const timeoutInput = document.getElementById('quiz-is-timeout');
  if (!timerEl || !submitForm) return;

  const startedAtMs = Number(timerEl.dataset.startedAtMs || 0);
  const durationSeconds = Number(timerEl.dataset.durationSeconds || 0);
  let submitted = false;

  function pad(n) {
    return String(n).padStart(2, '0');
  }

  function captureCurrentAnswer() {
    const answerForm = document.getElementById('quiz-answer-form');
    if (!answerForm) return;
    const selectedRadio = answerForm.querySelector('input[name="option_key"]:checked');
    if (selectedRadio && submitOptionKeyInput) {
      submitOptionKeyInput.value = selectedRadio.value;
    }
  }

  function tick() {
    const elapsed =
      durationSeconds > 0 && startedAtMs > 0
        ? Math.floor((Date.now() - startedAtMs) / 1000)
        : 0;
    const remaining = Math.max(0, durationSeconds - elapsed);
    timerEl.textContent = pad(Math.floor(remaining / 60)) + ':' + pad(remaining % 60);

    if (remaining <= 0 && !submitted) {
      submitted = true;
      captureCurrentAnswer();
      if (timeoutInput) timeoutInput.value = 'true';
      submitForm.requestSubmit();
    }
  }

  // Capture answer before manual submit
  if (submitForm) {
    submitForm.addEventListener('submit', function (e) {
      captureCurrentAnswer();
    });
  }

  tick();
  setInterval(tick, 1000);
})();
