const preparationLoading = document.getElementById('preparation-loading');
const preparationContent = document.getElementById('preparation-content');
const planSummary = document.getElementById('plan-summary');
const focusNotes = document.getElementById('focus-notes');
const planGrid = document.getElementById('plan-grid');
const statPhysical = document.getElementById('stat-physical');
const statQuiz = document.getElementById('stat-quiz');
const statAcademic = document.getElementById('stat-academic');
const statWeakAreas = document.getElementById('stat-weak-areas');

async function loadPreparationPlan() {
  try {
    const response = await fetch('/api/preperation_plan', {
      headers: { 'Accept': 'application/json' }
    });

    if (!response.ok) {
      throw new Error(`Unable to load plan: ${response.status}`);
    }

    const data = await response.json();
    const { stats, plan } = data;

    planSummary.innerHTML = `
      <div class="planner-summary rounded-3xl bg-[#07120f]/90 p-4 border border-[#1f4d28] text-sm text-gray-300 shadow-[inset_0_0_18px_rgba(15,57,25,0.3)] hover:-translate-y-1 hover:shadow-[0_20px_40px_rgba(0,255,160,0.1)]">
        <p class="font-semibold text-[#9effac]">Target pace</p>
        <p class="mt-2 text-3xl font-black text-white">${stats.running_time || 'N/A'} min run</p>
      </div>
      <div class="planner-summary rounded-3xl bg-[#07120f]/90 p-4 border border-[#1f4d28] text-sm text-gray-300 shadow-[inset_0_0_18px_rgba(15,57,25,0.3)] hover:-translate-y-1 hover:shadow-[0_20px_40px_rgba(0,255,160,0.1)]">
        <p class="font-semibold text-[#9effac]">Pushups target</p>
        <p class="mt-2 text-3xl font-black text-white">${stats.pushups || 0}+ reps</p>
      </div>
      <div class="planner-summary rounded-3xl bg-[#07120f]/90 p-4 border border-[#1f4d28] text-sm text-gray-300 shadow-[inset_0_0_18px_rgba(15,57,25,0.3)] hover:-translate-y-1 hover:shadow-[0_20px_40px_rgba(0,255,160,0.1)]">
        <p class="font-semibold text-[#9effac]">Focus</p>
        <p class="mt-2 text-3xl font-black text-white">${stats.weak_areas?.length ? stats.weak_areas.join(', ') : 'Balanced'}</p>
      </div>
    `;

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

    focusNotes.innerHTML = noteItems.map(item => `
      <div class="rounded-3xl border border-[#1f4d28] bg-[#0b2e11]/90 p-4 text-sm text-gray-300 shadow-[inset_0_0_18px_rgba(15,57,25,0.25)]">
        ${item}
      </div>
    `).join('');

    planGrid.innerHTML = plan.map(week => {
      const tasks = Object.entries(week.tasks).map(([section, list]) => `
        <div class="rounded-2xl border border-[#1f4d28] bg-[#07120f]/90 p-4 transition-all duration-300 hover:-translate-y-1 hover:shadow-[0_20px_40px_rgba(0,255,160,0.12)]">
          <p class="text-xs uppercase tracking-[0.35em] text-[#9effac]/80">${section}</p>
          <ul class="mt-3 space-y-2 text-sm text-gray-300">
            ${list.map(item => `<li class="flex gap-3"><span class="mt-1 inline-block h-2 w-2 rounded-full bg-[#9effac]"></span>${item}</li>`).join('')}
          </ul>
        </div>
      `).join('');

      return `
        <div class="planner-card overflow-hidden rounded-[32px] border border-[#1f4d28] bg-[#0b2e11]/95 p-6 shadow-[0_12px_25px_rgba(0,0,0,0.22)] transition-all duration-300 hover:-translate-y-1 hover:shadow-[0_30px_70px_rgba(0,255,160,0.16)]">
          <div class="mb-4 flex items-center justify-between gap-3">
            <span class="text-sm uppercase tracking-[0.35em] text-[#9effac]/80">Week ${week.week}</span>
            <span class="rounded-full bg-[#112d18] px-3 py-1 text-xs uppercase tracking-[0.3em] text-[#9effac]">${week.title}</span>
          </div>
          <p class="mb-5 text-sm leading-7 text-gray-300">${week.description}</p>
          <div class="grid gap-4 sm:grid-cols-3">${tasks}</div>
        </div>
      `;
    }).join('');

    preparationLoading.classList.add('hidden');
    preparationContent.classList.remove('hidden');
    preparationContent.classList.add('animate-fade-up');

    preparationLoading.classList.add('hidden');
    preparationContent.classList.remove('hidden');
  } catch (error) {
    preparationLoading.textContent = 'Unable to load the preparation plan. Please refresh or try again later.';
    console.error(error);
  }
}

loadPreparationPlan();
