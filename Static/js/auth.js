

function showToast(message, type = 'success') {
    let toast = document.getElementById('toast-message');
    if (!toast) {
        toast = document.createElement('div');
        toast.id = 'toast-message';
        toast.className = 'fixed top-5 left-1/2 -translate-x-1/2 z-50 px-5 py-3 rounded-lg text-sm font-semibold shadow-lg';
        document.body.appendChild(toast);
    }

    toast.textContent = message;

    if (type === 'error') {
        toast.style.backgroundColor = '#ef4444';
        toast.style.color = '#ffffff';
    } else {
        toast.style.backgroundColor = '#22c55e';
        toast.style.color = '#ffffff';
    }

    toast.style.display = 'block';
    clearTimeout(window.__toastTimeout);
    window.__toastTimeout = setTimeout(() => {
        toast.style.display = 'none';
    }, 1500);
}

async function handleLogout() {


    try {
        const response = await fetch('/logout', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            credentials: 'include'
        });

        if (response.ok) {
            showToast('Logout successful!', 'success');
            setTimeout(() => {
                window.location.href = '/';
            }, 1200);
        } else {
            showToast('Logout failed.', 'error');
        }
    } catch (error) {
        showToast('Network error: ' + (error && error.message ? error.message : error), 'error');
    }
}

// Profile dropdown toggle for desktop and mobile profile buttons (keep existing behavior)
document.addEventListener('DOMContentLoaded', function() {
    document.querySelectorAll('[data-profile-toggle]').forEach(button => {
        button.addEventListener('click', function(e) {
            e.stopPropagation();
            const wrapper = this.closest('.profile-wrapper');
            const dropdown = wrapper?.querySelector('.profile-dropdown');
            if (!dropdown) return;
            dropdown.classList.toggle('hidden');
        });
    });

    document.addEventListener('click', function(e) {
        document.querySelectorAll('.profile-dropdown').forEach(dropdown => {
            const wrapper = dropdown.closest('.profile-wrapper');
            const toggle = wrapper?.querySelector('[data-profile-toggle]');
            if (!wrapper || !toggle) return;
            if (!dropdown.classList.contains('hidden') && !dropdown.contains(e.target) && !toggle.contains(e.target)) {
                dropdown.classList.add('hidden');
            }
        });
    });
});

