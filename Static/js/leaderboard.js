const leaderboardLoading = document.getElementById('leaderboard-loading');
const leaderboardContent = document.getElementById('leaderboard-content');
const leaderboardTable = document.getElementById('leaderboard-table');
const userRankEl = document.getElementById('user-rank');
const userNameEl = document.getElementById('user-name');
const userScoreEl = document.getElementById('user-score');
const entryCountEl = document.getElementById('entry-count');
const top3Cards = document.getElementById('top3-cards');
const leaderboardSummary = document.getElementById('leaderboard-summary');

async function loadLeaderboard() {
  try {
    const response = await fetch('/api/leaderboard', {
      headers: { 'Accept': 'application/json' }
    });

    if (!response.ok) {
      throw new Error(`Unable to load leaderboard: ${response.status}`);
    }

    const data = await response.json();
    const { entries, top3, user_entry } = data;

    leaderboardSummary.innerHTML = `
      <div class="rounded-3xl planner-summary bg-[#07120f]/90 p-4 border border-[#1f4d28] text-sm text-gray-300 shadow-[inset_0_0_18px_rgba(15,57,25,0.3)] hover:-translate-y-1 hover:shadow-[0_20px_40px_rgba(0,255,160,0.1)]">
        <p class="font-semibold text-[#9effac]">Best quiz score</p>
        <p class="mt-2 text-3xl font-black text-white">${top3.length ? top3[0].quiz_score : '0'}</p>
      </div>
      <div class="rounded-3xl planner-summary bg-[#07120f]/90 p-4 border border-[#1f4d28] text-sm text-gray-300 shadow-[inset_0_0_18px_rgba(15,57,25,0.3)] hover:-translate-y-1 hover:shadow-[0_20px_40px_rgba(0,255,160,0.1)]">
        <p class="font-semibold text-[#9effac]">Best academic score</p>
        <p class="mt-2 text-3xl font-black text-white">${top3.length ? top3[0].academic_score : '0'}</p>
      </div>
      <div class="rounded-3xl planner-summary bg-[#07120f]/90 p-4 border border-[#1f4d28] text-sm text-gray-300 shadow-[inset_0_0_18px_rgba(15,57,25,0.3)] hover:-translate-y-1 hover:shadow-[0_20px_40px_rgba(0,255,160,0.1)]">
        <p class="font-semibold text-[#9effac]">Top overall</p>
        <p class="mt-2 text-3xl font-black text-white">${top3.length ? top3[0].overall_score : '0'}</p>
      </div>
    `;

    userRankEl.textContent = user_entry ? `#${user_entry.rank}` : '#N/A';
    userNameEl.textContent = user_entry ? `${user_entry.firstname} ${user_entry.lastname}` : 'No record found';
    userScoreEl.textContent = user_entry ? `${user_entry.overall_score}` : '0';
    entryCountEl.textContent = entries.length;

    top3Cards.innerHTML = top3.map((item, index) => {
      return `
        <div class="leaderboard-card rounded-[28px] border border-[#1f4d28] bg-[#0b2e11]/95 p-5 shadow-[0_15px_40px_rgba(0,0,0,0.18)] transition-all duration-300 hover:-translate-y-1 hover:shadow-[0_25px_50px_rgba(0,255,160,0.18)]">
          <div class="mb-4 flex items-center justify-between gap-3">
            <span class="rounded-full bg-[#0b3a18] px-3 py-1 text-xs uppercase tracking-[0.27em] text-[#9effac]/90">#${item.rank}</span>
            <span class="text-xs uppercase tracking-[0.3em] text-gray-400">${['Commander', 'Lieutenant', 'Captain'][index] || 'Elite'}</span>
          </div>
          <h3 class="text-2xl font-black text-white">${item.firstname} ${item.lastname}</h3>
          <p class="mt-2 text-sm text-gray-300">Overall ${item.overall_score} • Quiz ${item.quiz_score} • Acad ${item.academic_score}</p>
          <div class="mt-5 space-y-3">
            ${['Overall', 'Quiz', 'Academic', 'Physical', 'Medical'].map((label) => {
              const key = label.toLowerCase();
              const value = item[`${key}_score`] ?? 0;
              return `
                <div>
                  <div class="mb-1 flex items-center justify-between text-xs uppercase tracking-[0.25em] text-gray-400">
                    <span>${label}</span>
                    <span>${value}</span>
                  </div>
                  <div class="h-2 overflow-hidden rounded-full bg-[#11291a]">
                    <div class="h-full rounded-full bg-gradient-to-r from-[#9effac] to-[#14b72f]" style="width: ${Math.min(value, 100)}%;"></div>
                  </div>
                </div>
              `;
            }).join('')}
          </div>
        </div>
      `;
    }).join('');

    leaderboardTable.innerHTML = entries.map(item => {
      const highlightClass = user_entry && item.user_id === user_entry.user_id ? 'leaderboard-row leaderboard-highlight' : 'leaderboard-row';
      return `
        <tr class="${highlightClass}">
          <td class="px-4 py-4 font-semibold text-[#9effac]">${item.rank}</td>
          <td class="px-4 py-4 text-gray-100">${item.firstname} ${item.lastname}</td>
          <td class="px-4 py-4">${item.overall_score}</td>
          <td class="px-4 py-4">${item.quiz_score}</td>
          <td class="px-4 py-4">${item.academic_score}</td>
          <td class="px-4 py-4">${item.physical_score}</td>
          <td class="px-4 py-4">${item.medical_score}</td>
        </tr>
      `;
    }).join('');

    leaderboardLoading.classList.add('hidden');
    leaderboardContent.classList.remove('hidden');
    leaderboardContent.classList.add('animate-fade-up');
  } catch (error) {
    leaderboardLoading.textContent = 'Unable to load leaderboard data right now. Please refresh the page.';
    console.error(error);
  }
}

loadLeaderboard();
