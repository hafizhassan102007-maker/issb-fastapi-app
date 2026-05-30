(function () {
  document.querySelectorAll('.quiz-progress__bar[data-progress]').forEach(function (bar) {
    var pct = Math.min(100, Math.max(0, Number(bar.dataset.progress) || 0));
    bar.style.width = pct + '%';
  });

  const timerEl = document.getElementById('quiz-timer');
  const submitForm = document.getElementById('quiz-submit-form');
  const timeoutInput = document.getElementById('quiz-is-timeout');
  if (!timerEl || !submitForm) return;

  const startedAtMs = Number(timerEl.dataset.startedAtMs || 0);
  const durationSeconds = Number(timerEl.dataset.durationSeconds || 0);
  let submitted = false;

  function pad(n) {
    return String(n).padStart(2, '0');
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
      if (timeoutInput) timeoutInput.value = 'true';
      submitForm.requestSubmit();
    }
  }

  tick();
  setInterval(tick, 1000);
})();
