const leaderboardLoading = document.getElementById('leaderboard-loading');
const leaderboardContent = document.getElementById('leaderboard-content');
const leaderboardTable = document.getElementById('leaderboard-table');
const userRankEl = document.getElementById('user-rank');
const userNameEl = document.getElementById('user-name');
const userScoreEl = document.getElementById('user-score');
const entryCountEl = document.getElementById('entry-count');
const top3Cards = document.getElementById('top3-cards');
const leaderboardSummary = document.getElementById('leaderboard-summary');

const TOP3_ROLES = ['Commander', 'Lieutenant', 'Captain'];

function summaryCard(label, value) {
  return `
    <div class="lb-summary-card">
      <p class="lb-summary-card__label">${label}</p>
      <p class="lb-summary-card__value">${value}</p>
    </div>
  `;
}

function progressRow(label, value) {
  const width = Math.min(Number(value) || 0, 100);
  return `
    <div class="lb-progress-row">
      <div class="lb-progress-labels">
        <span>${label}</span>
        <span>${value}</span>
      </div>
      <div class="lb-progress-track">
        <div class="lb-progress-bar" style="width: ${width}%;"></div>
      </div>
    </div>
  `;
}

function top3Card(item, index) {
  const metrics = [
    ['Overall', item.overall_score],
    ['Quiz', item.quiz_score],
    ['Academic', item.academic_score],
    ['Physical', item.physical_score],
    ['Medical', item.medical_score],
  ];

  return `
    <div class="leaderboard-card">
      <div class="flex items-center justify-between gap-3">
        <span class="lb-top3-rank">#${item.rank}</span>
        <span class="lb-top3-role">${TOP3_ROLES[index] || 'Elite'}</span>
      </div>
      <h3 class="lb-top3-name">${item.firstname} ${item.lastname}</h3>
      <p class="lb-top3-meta">Overall ${item.overall_score} · Quiz ${item.quiz_score} · Acad ${item.academic_score}</p>
      ${metrics.map(([label, val]) => progressRow(label, val)).join('')}
    </div>
  `;
}

function tableRow(item, userEntry) {
  const highlight =
    userEntry && item.user_id === userEntry.user_id
      ? 'leaderboard-row leaderboard-highlight'
      : 'leaderboard-row';

  return `
    <tr class="${highlight}">
      <td class="lb-rank-cell">${item.rank}</td>
      <td class="lb-name-cell">${item.firstname} ${item.lastname}</td>
      <td>${item.overall_score}</td>
      <td>${item.quiz_score}</td>
      <td>${item.academic_score}</td>
      <td>${item.physical_score}</td>
      <td>${item.medical_score}</td>
    </tr>
  `;
}

async function loadLeaderboard() {
  try {
    const response = await fetch('/api/leaderboard', {
      headers: { Accept: 'application/json' },
    });

    if (!response.ok) {
      throw new Error(`Unable to load leaderboard: ${response.status}`);
    }

    const data = await response.json();
    const { entries, top3, user_entry, is_authenticated } = data;
    const leader = top3[0];

    leaderboardSummary.innerHTML = [
      summaryCard('Best quiz score', leader ? leader.quiz_score : '0'),
      summaryCard('Best academic score', leader ? leader.academic_score : '0'),
      summaryCard('Top overall', leader ? leader.overall_score : '0'),
    ].join('');

    if (user_entry) {
      userRankEl.textContent = `#${user_entry.rank}`;
      userNameEl.textContent = `${user_entry.firstname} ${user_entry.lastname}`;
      userScoreEl.textContent = `${user_entry.overall_score}`;
    } else if (!is_authenticated) {
      userRankEl.textContent = '—';
      userNameEl.textContent = 'Log in to see your rank';
      userScoreEl.textContent = '—';
    } else {
      userRankEl.textContent = 'N/A';
      userNameEl.textContent = 'No record found';
      userScoreEl.textContent = '0';
    }

    entryCountEl.textContent = entries.length;
    top3Cards.innerHTML = top3.map(top3Card).join('');
    leaderboardTable.innerHTML = entries.map((item) => tableRow(item, user_entry)).join('');

    leaderboardLoading.classList.add('hidden');
    leaderboardContent.classList.remove('hidden');
    leaderboardContent.classList.add('lb-animate-in');
  } catch (error) {
    leaderboardLoading.textContent =
      'Unable to load leaderboard data right now. Please refresh the page.';
    console.error(error);
  }
}

loadLeaderboard();
