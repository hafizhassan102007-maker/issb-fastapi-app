const preparationLoading = document.getElementById('preparation-loading');
const preparationContent = document.getElementById('preparation-content');
const planSummary = document.getElementById('plan-summary');
const focusNotes = document.getElementById('focus-notes');
const planGrid = document.getElementById('plan-grid');
const statPhysical = document.getElementById('stat-physical');
const statQuiz = document.getElementById('stat-quiz');
const statAcademic = document.getElementById('stat-academic');
const statWeakAreas = document.getElementById('stat-weak-areas');

function summaryMini(label, value) {
  return `
    <div class="app-summary-mini">
      <p class="app-summary-mini__label">${label}</p>
      <p class="app-summary-mini__value">${value}</p>
    </div>
  `;
}

async function loadPreparationPlan() {
  try {
    const response = await fetch('/api/preperation_plan', {
      headers: { Accept: 'application/json' },
    });

    if (!response.ok) {
      throw new Error(`Unable to load plan: ${response.status}`);
    }

    const data = await response.json();
    const { stats, plan } = data;

    planSummary.innerHTML = [
      summaryMini('Target pace', `${stats.running_time || 'N/A'} min run`),
      summaryMini('Push-ups target', `${stats.pushups || 0}+ reps`),
      summaryMini('Focus', stats.weak_areas?.length ? stats.weak_areas.join(', ') : 'Balanced'),
    ].join('');

    statPhysical.textContent = stats.physical_score || 0;
    statQuiz.textContent = `${stats.average_quiz_score || 0}%`;
    statAcademic.textContent = `${stats.matric_percentage || 0}%`;
    statWeakAreas.textContent = stats.weak_areas?.length ? stats.weak_areas.join(', ') : 'None';

    const noteItems = [];
    if (stats.average_quiz_score < 70) {
      noteItems.push('Increase timed quiz practice and review weak question groups.');
    }
    if (stats.bmi_status && stats.bmi_status !== 'Normal') {
      noteItems.push('Manage nutrition and hydration to normalize BMI.');
    }
    if (stats.running_time && stats.running_time > 8.5) {
      noteItems.push('Focus on interval endurance sessions to lower run time.');
    }
    if (!noteItems.length) {
      noteItems.push('Preparation is on track — maintain consistency and review each week.');
    }

    focusNotes.innerHTML = noteItems.map((item) => `<div class="app-note">${item}</div>`).join('');

    planGrid.innerHTML = plan
      .map((week) => {
        const tasks = Object.entries(week.tasks)
          .map(
            ([section, list]) => `
        <div class="app-note">
          <p class="app-block__eyebrow" style="margin-bottom:0.5rem">${section}</p>
          <ul class="mt-2 space-y-1 text-sm" style="color:rgb(var(--color-ink-muted-rgb));list-style:disc;padding-left:1.25rem">
            ${list.map((item) => `<li>${item}</li>`).join('')}
          </ul>
        </div>
      `,
          )
          .join('');

        return `
        <article class="app-week-card">
          <div class="flex flex-wrap items-center justify-between gap-2 mb-3">
            <span class="app-block__eyebrow">Week ${week.week}</span>
            <span class="app-badge">${week.title}</span>
          </div>
          <p class="text-sm" style="color:rgb(var(--color-ink-muted-rgb));line-height:1.6">${week.description}</p>
          <div class="grid gap-3 sm:grid-cols-3 mt-4">${tasks}</div>
        </article>
      `;
      })
      .join('');

    preparationLoading.classList.add('hidden');
    preparationContent.classList.remove('hidden');
    preparationContent.classList.add('app-fade-in');
  } catch (error) {
    preparationLoading.textContent =
      'Unable to load the preparation plan. Please refresh or try again later.';
    console.error(error);
  }
}

loadPreparationPlan();
