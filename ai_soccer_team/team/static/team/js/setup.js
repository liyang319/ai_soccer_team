(function () {
  "use strict";

  function initSetupForm() {
    const form = document.getElementById("setup-form");
    if (!form) {
      return;
    }

    const dataEl = document.getElementById("formations-data");
    const formations = dataEl ? JSON.parse(dataEl.textContent) : {};

    const countSelects = {
      red: document.getElementById("id_red_count"),
      green: document.getElementById("id_green_count"),
    };
    const formationSelects = {
      red: document.getElementById("id_red_formation"),
      green: document.getElementById("id_green_formation"),
    };

    function rebuildFormationOptions(team) {
      const countSelect = countSelects[team];
      const formationSelect = formationSelects[team];
      if (!countSelect || !formationSelect) {
        return;
      }
      const options = formations[String(countSelect.value)] || [];
      if (!options.length) {
        return;
      }
      const previous = formationSelect.value;
      formationSelect.innerHTML = "";
      options.forEach(function (name) {
        const option = document.createElement("option");
        option.value = name;
        option.textContent = name === "free" ? "自由模式" : name;
        formationSelect.appendChild(option);
      });
      formationSelect.value = options.indexOf(previous) !== -1 ? previous : options[0];
    }

    Object.keys(countSelects).forEach(function (team) {
      rebuildFormationOptions(team);
    });

    const checkboxes = Array.from(
      form.querySelectorAll('input[name="participants"]')
    );
    const selectedCountEl = document.getElementById("selected-count");
    const requiredCountEl = document.getElementById("required-count");
    const shortfallEl = document.getElementById("selection-shortfall");

    function updateSelectionSummary() {
      const selected = checkboxes.filter(function (box) {
        return box.checked;
      }).length;
      const redCount = parseInt(countSelects.red ? countSelects.red.value : "0", 10) || 0;
      const greenCount =
        parseInt(countSelects.green ? countSelects.green.value : "0", 10) || 0;
      const required = redCount + greenCount;
      const shortfall = Math.max(required - selected, 0);

      if (selectedCountEl) {
        selectedCountEl.textContent = "已选 " + selected + " 人";
      }
      if (requiredCountEl) {
        requiredCountEl.textContent = String(required);
      }
      if (shortfallEl) {
        shortfallEl.hidden = shortfall === 0;
        shortfallEl.textContent = shortfall
          ? "还差 " + shortfall + " 人才能填满双方首发。可以继续勾选，或把人数调低。"
          : "";
      }
      checkboxes.forEach(function (box) {
        const card = box.closest(".pick-card");
        if (card) {
          card.classList.toggle("is-picked", box.checked);
        }
      });
    }

    Object.keys(countSelects).forEach(function (team) {
      const select = countSelects[team];
      if (!select) {
        return;
      }
      select.addEventListener("change", function () {
        rebuildFormationOptions(team);
        updateSelectionSummary();
      });
    });

    checkboxes.forEach(function (box) {
      box.addEventListener("change", updateSelectionSummary);
    });

    const selectAllBtn = document.getElementById("select-all-players");
    const clearAllBtn = document.getElementById("clear-all-players");
    if (selectAllBtn) {
      selectAllBtn.addEventListener("click", function () {
        checkboxes.forEach(function (box) {
          box.checked = true;
        });
        updateSelectionSummary();
      });
    }
    if (clearAllBtn) {
      clearAllBtn.addEventListener("click", function () {
        checkboxes.forEach(function (box) {
          box.checked = false;
        });
        updateSelectionSummary();
      });
    }

    updateSelectionSummary();

    document.querySelectorAll(".color-swatches").forEach(function (group) {
      const targetId = group.dataset.colorTarget;
      const input = targetId ? document.getElementById(targetId) : null;
      if (!input) {
        return;
      }
      const valueLabel = document.querySelector(
        '[data-color-value-for="' + targetId + '"]'
      );
      const config = group.closest(".team-config");

      function syncColor() {
        const value = (input.value || "").toLowerCase();
        if (!/^#[0-9a-f]{6}$/.test(value)) {
          return;
        }
        if (valueLabel) {
          valueLabel.textContent = value.toUpperCase();
        }
        if (config) {
          config.style.setProperty("--team-preview", value);
        }
        group.querySelectorAll(".swatch").forEach(function (button) {
          button.classList.toggle(
            "is-active",
            (button.dataset.color || "").toLowerCase() === value
          );
        });
      }

      group.addEventListener("click", function (event) {
        const button = event.target.closest(".swatch");
        if (!button) {
          return;
        }
        input.value = button.dataset.color;
        syncColor();
      });
      input.addEventListener("input", syncColor);
      input.addEventListener("change", syncColor);
      syncColor();
    });
  }

  document.addEventListener("DOMContentLoaded", initSetupForm);
})();
