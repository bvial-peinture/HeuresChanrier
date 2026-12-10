document.addEventListener("DOMContentLoaded", () => {
  const loginForm = document.getElementById("login-form");
  if (loginForm) {
    const emailInput = document.getElementById("email");
    const saved = localStorage.getItem("pt_email");
    if (saved) emailInput.value = saved;
    loginForm.addEventListener("submit", () => {
      if (emailInput.value) localStorage.setItem("pt_email", emailInput.value);
    });
  }

  const entryForm = document.getElementById("entry-form");
  if (entryForm) {
    const status = document.getElementById("entry-status");
    const chantierSelect = document.getElementById("chantier");
    const geoBtn = document.getElementById("geo-btn");
    const geoStatus = document.getElementById("geo-status");

    geoBtn.addEventListener("click", () => {
      if (!navigator.geolocation) {
        geoStatus.textContent = "Géolocalisation non disponible sur ce navigateur.";
        return;
      }
      geoStatus.textContent = "Localisation en cours…";
      navigator.geolocation.getCurrentPosition(async (pos) => {
        const { latitude, longitude } = pos.coords;
        try {
          const res = await fetch(`/api/nearest?lat=${latitude}&lon=${longitude}`);
          const data = await res.json();
          if (data.chantier) {
            chantierSelect.value = data.chantier.id;
            geoStatus.textContent =
              `Chantier proposé : ${data.chantier.code} (${data.distance_km} km). Modifiable ci-dessous.`;
          } else {
            geoStatus.textContent = "Aucun chantier géolocalisé — choisissez dans la liste.";
          }
        } catch (e) {
          geoStatus.textContent = "Impossible de déterminer le chantier proche.";
        }
      }, () => {
        geoStatus.textContent = "Accès à la position refusé — choisissez le chantier manuellement.";
      });
    });

    entryForm.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      status.textContent = "";
      const payload = {
        chantier_id: chantierSelect.value,
        date: document.getElementById("date").value,
        start: document.getElementById("start").value,
        end: document.getElementById("end").value,
        note: document.getElementById("note").value,
      };
      const res = await fetch("/api/entries", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (res.ok) {
        status.textContent = `✔ ${data.hours} h enregistrées.`;
        entryForm.reset();
        document.getElementById("date").value = payload.date;
      } else {
        status.textContent = "✘ " + (data.error || "Erreur");
      }
    });
  }

  const monthForm = document.getElementById("month-form");
  if (monthForm) {
    const tbody = document.querySelector("#hours-table tbody");
    const totalEl = document.getElementById("total");
    async function load() {
      const month = document.getElementById("month").value;
      const res = await fetch(`/api/my-entries?month=${month}`);
      const data = await res.json();
      tbody.innerHTML = "";
      for (const e of data.entries) {
        const tr = document.createElement("tr");
        tr.innerHTML =
          `<td>${e.date}</td><td>${e.chantier_code}</td><td>${e.start}</td>` +
          `<td>${e.end}</td><td>${e.hours}</td><td>${e.note || ""}</td>`;
        tbody.appendChild(tr);
      }
      totalEl.textContent = data.total;
    }
    monthForm.addEventListener("submit", (ev) => { ev.preventDefault(); load(); });
    load();
  }
});
