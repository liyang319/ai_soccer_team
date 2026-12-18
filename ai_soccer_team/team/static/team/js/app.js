(function () {
  "use strict";

  function getToastStack() {
    let stack = document.querySelector(".toast-stack");
    if (!stack) {
      stack = document.createElement("div");
      stack.className = "toast-stack";
      stack.setAttribute("aria-live", "polite");
      document.body.appendChild(stack);
    }
    return stack;
  }

  function showToast(message, type) {
    const toast = document.createElement("div");
    toast.className = "toast toast-" + (type || "info");
    toast.textContent = message;
    getToastStack().appendChild(toast);
    window.setTimeout(function () {
      toast.classList.add("is-leaving");
      window.setTimeout(function () {
        toast.remove();
      }, 220);
    }, 3200);
  }

  window.showToast = showToast;

  document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("form[data-confirm]").forEach(function (form) {
      form.addEventListener("submit", function (event) {
        if (!window.confirm(form.dataset.confirm)) {
          event.preventDefault();
        }
      });
    });

    document.querySelectorAll("button[data-confirm]").forEach(function (button) {
      button.addEventListener("click", function (event) {
        if (!window.confirm(button.dataset.confirm)) {
          event.preventDefault();
        }
      });
    });

    document.querySelectorAll(".flash").forEach(function (flash, index) {
      const closeButton = flash.querySelector(".flash-close");
      const dismiss = function () {
        flash.classList.add("is-leaving");
        window.setTimeout(function () {
          flash.remove();
        }, 220);
      };
      if (closeButton) {
        closeButton.addEventListener("click", dismiss);
      }
      window.setTimeout(dismiss, 4800 + index * 500);
    });
  });
})();
