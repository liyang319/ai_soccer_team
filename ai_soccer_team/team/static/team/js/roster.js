(function () {
  "use strict";

  function updateStepperButtons(stepper, value) {
    const minus = stepper.querySelector(".step-minus");
    const plus = stepper.querySelector(".step-plus");
    if (minus) {
      minus.disabled = value <= 0;
    }
    if (plus) {
      plus.disabled = false;
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("form[data-stat-form]").forEach(function (form) {
      form.addEventListener("submit", async function (event) {
        event.preventDefault();
        const button = form.querySelector("button");
        const stepper = form.closest(".stat-stepper");
        if (!button || button.disabled || !stepper) {
          return;
        }

        const valueEl = stepper.querySelector("[data-stat-value]");
        const previousValue = parseInt(valueEl.textContent, 10) || 0;
        const playerName = stepper.dataset.playerName || "该球员";
        const fieldName = form.dataset.field || "";
        const fieldLabels = { goals: "进球", assists: "助攻", appearances: "出场" };
        const fieldLabel = fieldLabels[fieldName] || "数据";

        stepper.querySelectorAll("button").forEach(function (btn) {
          btn.disabled = true;
        });

        try {
          const response = await fetch(form.action, {
            method: "POST",
            body: new FormData(form),
            headers: { "X-Requested-With": "XMLHttpRequest" },
            credentials: "same-origin",
          });
          let payload = null;
          try {
            payload = await response.json();
          } catch (error) {
            payload = null;
          }
          if (!response.ok || !payload || !payload.ok) {
            throw new Error((payload && payload.error) || "更新失败，请稍后重试。");
          }

          valueEl.textContent = payload.value;
          valueEl.classList.remove("is-bumped");
          void valueEl.offsetWidth;
          valueEl.classList.add("is-bumped");

          const diff = payload.value - previousValue;
          if (diff !== 0) {
            const summaryEl = document.querySelector(
              '[data-summary-value="' + fieldName + '"]'
            );
            if (summaryEl) {
              const currentTotal = parseInt(summaryEl.textContent, 10) || 0;
              summaryEl.textContent = String(Math.max(currentTotal + diff, 0));
            }
          }

          updateStepperButtons(stepper, payload.value);
          window.showToast(playerName + " 的" + fieldLabel + "已更新为 " + payload.value, "success");
        } catch (error) {
          updateStepperButtons(stepper, parseInt(valueEl.textContent, 10) || 0);
          window.showToast(error.message || "更新失败，请稍后重试。", "error");
        }
      });
    });
  });
})();
