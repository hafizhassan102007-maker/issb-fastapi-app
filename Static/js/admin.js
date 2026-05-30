(function () {
  const params = new URLSearchParams(window.location.search);
  const adminKey = params.get("admin_key") || "";

  document.querySelectorAll("[data-admin-filter]").forEach(function (input) {
    const targetId = input.getAttribute("data-admin-filter");
    const tbody = document.getElementById(targetId);
    if (!tbody) return;

    input.addEventListener("input", function () {
      const q = input.value.trim().toLowerCase();
      tbody.querySelectorAll("tr[data-search]").forEach(function (row) {
        const text = (row.getAttribute("data-search") || "").toLowerCase();
        row.hidden = q.length > 0 && !text.includes(q);
      });
    });
  });

  document.querySelectorAll("[data-admin-filter-cards]").forEach(function (input) {
    const container = document.getElementById(input.getAttribute("data-admin-filter-cards"));
    if (!container) return;

    input.addEventListener("input", function () {
      const q = input.value.trim().toLowerCase();
      container.querySelectorAll("[data-search]").forEach(function (card) {
        const text = (card.getAttribute("data-search") || "").toLowerCase();
        card.hidden = q.length > 0 && !text.includes(q);
      });
    });
  });

  document.querySelectorAll(".admin-nav__link").forEach(function (link) {
    link.addEventListener("click", function () {
      document.querySelectorAll(".admin-nav__link").forEach(function (l) {
        l.classList.remove("is-active");
      });
      link.classList.add("is-active");
    });
  });

  if (adminKey) {
    document.querySelectorAll("form[action^='/admin']").forEach(function (form) {
      if (!form.querySelector('input[name="admin_key"]')) {
        const hidden = document.createElement("input");
        hidden.type = "hidden";
        hidden.name = "admin_key";
        hidden.value = adminKey;
        form.appendChild(hidden);
      }
    });
  }
})();
