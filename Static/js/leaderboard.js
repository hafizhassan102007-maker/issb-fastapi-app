const leaderboardLoading = document.getElementById('leaderboard-loading');
const leaderboardContent = document.getElementById('leaderboard-content');
const leaderboardTable = document.getElementById('leaderboard-table');
const youBanner = document.getElementById('lb-you-banner');
const userRankDisplay = document.getElementById('user-rank-display');
const userNameDisplay = document.getElementById('user-name-display');
const userScoreDisplay = document.getElementById('user-score-display');
const entryCountEl = document.getElementById('entry-count');
const topOverallEl = document.getElementById('top-overall');
const topQuizEl = document.getElementById('top-quiz');
const top3Podium = document.getElementById('top3-podium');
const top3Empty = document.getElementById('lb-top3-empty');

const MEDALS = ['🥇', '🥈', '🥉'];
const PLACES = ['1st place', '2nd place', '3rd place'];
const PODIUM_CLASS = ['lb-podium-card--1', 'lb-podium-card--2', 'lb-podium-card--3'];

function escapeHtml(text) {
  const div = document.createElement('div');
  div.textContent = text ?? '';
  return div.innerHTML;
}

function scoreChips(item) {
  const chips = [
    ['Quiz', item.quiz_score],
    ['Academic', item.academic_score],
    ['Physical', item.physical_score],
    ['Medical', item.medical_score],
  ];
  return chips
    .map(([label, val]) => `<span class="lb-score-chip">${label} ${escapeHtml(String(val))}</span>`)
    .join('');
}

function podiumCard(item, index) {
  const placeClass = PODIUM_CLASS[index] || '';
  return `
    <article class="lb-podium-card ${placeClass}">
      <span class="lb-podium-medal" aria-hidden="true">${MEDALS[index] || '★'}</span>
      <p class="lb-podium-place">${PLACES[index] || `Rank ${item.rank}`}</p>
      <h3 class="lb-podium-name">${escapeHtml(item.firstname)} ${escapeHtml(item.lastname)}</h3>
      <p class="lb-podium-overall">${escapeHtml(String(item.overall_score))}<span>overall score</span></p>
      <div class="lb-score-chips">${scoreChips(item)}</div>
    </article>
  `;
}

function rankBadge(rank) {
  if (rank === 1) return `<span class="lb-rank-badge lb-rank-badge--gold">#1</span>`;
  if (rank === 2) return `<span class="lb-rank-badge lb-rank-badge--silver">#2</span>`;
  if (rank === 3) return `<span class="lb-rank-badge lb-rank-badge--bronze">#3</span>`;
  return `<span class="lb-rank-badge">#${rank}</span>`;
}

function tableRow(item, userEntry) {
  const highlight =
    userEntry && item.user_id === userEntry.user_id
      ? 'leaderboard-row leaderboard-highlight'
      : 'leaderboard-row';

  return `
    <tr class="${highlight}">
      <td>${rankBadge(item.rank)}</td>
      <td class="lb-name-cell">${escapeHtml(item.firstname)} ${escapeHtml(item.lastname)}</td>
      <td class="lb-score-cell">${escapeHtml(String(item.overall_score))}</td>
      <td class="lb-score-cell">${escapeHtml(String(item.quiz_score))}</td>
      <td class="lb-score-cell">${escapeHtml(String(item.academic_score))}</td>
      <td class="lb-score-cell">${escapeHtml(String(item.physical_score))}</td>
      <td class="lb-score-cell">${escapeHtml(String(item.medical_score))}</td>
    </tr>
  `;
}

function updateYouBanner(userEntry, isAuthenticated) {
  if (userEntry) {
    youBanner.classList.remove('hidden');
    userRankDisplay.textContent = `#${userEntry.rank}`;
    userNameDisplay.textContent = `${userEntry.firstname} ${userEntry.lastname}`;
    userScoreDisplay.textContent = String(userEntry.overall_score);
    return;
  }

  youBanner.classList.remove('hidden');
  if (!isAuthenticated) {
    userRankDisplay.textContent = '—';
    userNameDisplay.textContent = 'Log in to see your rank on the board';
    userScoreDisplay.textContent = '—';
    return;
  }

  userRankDisplay.textContent = 'Not ranked yet';
  userNameDisplay.textContent = 'Complete your analyzer and take a quiz to get a score';
  userScoreDisplay.textContent = '—';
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

    entryCountEl.textContent = String(entries.length);
    topOverallEl.textContent = leader ? String(leader.overall_score) : '0';
    topQuizEl.textContent = leader ? String(leader.quiz_score) : '0';

    updateYouBanner(user_entry, is_authenticated);

    if (top3.length === 0) {
      top3Podium.innerHTML = '';
      top3Empty.classList.remove('hidden');
    } else {
      top3Empty.classList.add('hidden');
      top3Podium.innerHTML = top3.map(podiumCard).join('');
    }

    if (entries.length === 0) {
      leaderboardTable.innerHTML = `
        <tr class="lb-table-empty">
          <td colspan="7">
            No students on the board yet. Be the first — complete your profile and take a quiz.
          </td>
        </tr>
      `;
    } else {
      leaderboardTable.innerHTML = entries.map((item) => tableRow(item, user_entry)).join('');
    }

    leaderboardLoading.classList.add('hidden');
    leaderboardContent.classList.remove('hidden');
    leaderboardContent.classList.add('lb-animate-in');
  } catch (error) {
    leaderboardLoading.innerHTML =
      '<p>Could not load rankings. Please refresh the page or try again later.</p>';
    console.error(error);
  }
}

loadLeaderboard();
