(function () {
  "use strict";

  function initBoard() {
    const dataEl = document.getElementById("board-data");
    const poolZone = document.getElementById("pool-zone");
    const poolList = document.getElementById("pool-list");
    const poolCountEl = document.getElementById("pool-count");
    const pitchSlots = document.getElementById("pitch-slots");
    const saveStatusEl = document.getElementById("save-status");
    const retryBtn = document.getElementById("retry-save");
    const resetBtn = document.getElementById("reset-lineup");
    const csrfHolder = document.getElementById("csrf-holder");

    if (!dataEl || !poolZone || !poolList || !pitchSlots) {
      return;
    }

    const data = JSON.parse(dataEl.textContent);
    const teams = data.teams;
    const players = data.players;
    const allPlayers = Object.keys(players)
      .map(function (key) {
        return players[key];
      })
      .sort(function (a, b) {
        return a.number - b.number || a.id - b.id;
      });

    const csrfInput = csrfHolder
      ? csrfHolder.querySelector('input[name="csrfmiddlewaretoken"]')
      : null;
    const csrfToken = csrfInput ? csrfInput.value : "";

    function emptyLineup() {
      return { red: {}, green: {} };
    }

    function cloneLineup(value) {
      return JSON.parse(JSON.stringify(value));
    }

    function normalizeLineup(raw) {
      const result = emptyLineup();
      const used = new Set();
      ["red", "green"].forEach(function (team) {
        const rawTeam = raw && typeof raw === "object" ? raw[team] : null;
        if (!rawTeam || typeof rawTeam !== "object") {
          return;
        }
        const validSlots = new Set(
          teams[team].slots.map(function (slot) {
            return String(slot.index);
          })
        );
        Object.keys(rawTeam).forEach(function (rawSlot) {
          if (!validSlots.has(String(rawSlot))) {
            return;
          }
          const rawPlayerId = rawTeam[rawSlot];
          if (
            typeof rawPlayerId !== "number" ||
            !Number.isInteger(rawPlayerId) ||
            rawPlayerId <= 0
          ) {
            return;
          }
          if (!players[String(rawPlayerId)] || used.has(rawPlayerId)) {
            return;
          }
          result[team][String(rawSlot)] = rawPlayerId;
          used.add(rawPlayerId);
        });
      });
      return result;
    }

    function lineupKey(value) {
      return JSON.stringify(
        ["red", "green"].map(function (team) {
          const teamData = value[team] || {};
          return Object.keys(teamData)
            .map(function (key) {
              return [String(Number(key)), Number(teamData[key])];
            })
            .sort(function (a, b) {
              return Number(a[0]) - Number(b[0]);
            });
        })
      );
    }

    const formationSelects = {};
    document.querySelectorAll("[data-formation-select]").forEach(function (select) {
      formationSelects[select.dataset.formationSelect] = select;
    });

    let formations = {
      red: teams.red.formation || (teams.red.formations && teams.red.formations[0]),
      green:
        teams.green.formation || (teams.green.formations && teams.green.formations[0]),
    };

    function validFormation(team, name) {
      if (!teams[team] || !name) {
        return false;
      }
      if (teams[team].formationSlots) {
        return Boolean(teams[team].formationSlots[name]);
      }
      return !teams[team].formations || teams[team].formations.indexOf(name) !== -1;
    }

    function slotsForFormation(team, name) {
      const teamInfo = teams[team];
      if (teamInfo.formationSlots && teamInfo.formationSlots[name]) {
        return teamInfo.formationSlots[name];
      }
      return teamInfo.slots;
    }

    function syncFormationState() {
      ["red", "green"].forEach(function (team) {
        if (!validFormation(team, formations[team])) {
          formations[team] =
            teams[team].formation || (teams[team].formations && teams[team].formations[0]);
        }
        teams[team].formation = formations[team];
        teams[team].slots = slotsForFormation(team, formations[team]);
        const select = formationSelects[team];
        if (select && select.value !== formations[team]) {
          select.value = formations[team];
        }
      });
    }

    function makeSnapshot() {
      return {
        lineup: cloneLineup(lineup),
        formations: { red: formations.red, green: formations.green },
      };
    }

    function applySnapshot(snapshot) {
      formations = {
        red: snapshot.formations.red,
        green: snapshot.formations.green,
      };
      syncFormationState();
      lineup = normalizeLineup(snapshot.lineup);
    }

    function snapshotKey(snapshot) {
      return (
        lineupKey(snapshot.lineup) +
        "|" +
        snapshot.formations.red +
        "|" +
        snapshot.formations.green
      );
    }

    syncFormationState();
    let lineup = normalizeLineup(data.initialLineup);
    let lastSaved = makeSnapshot();
    let selected = null;
    let dragState = null;
    let dragOverEl = null;
    let draggedRecently = false;
    let dragClickTimer = null;
    let saveTimer = null;
    let inFlight = false;
    let failedSnapshot = null;

    function getAssignedPlayerIds() {
      const assigned = new Set();
      ["red", "green"].forEach(function (team) {
        Object.keys(lineup[team]).forEach(function (slot) {
          assigned.add(Number(lineup[team][slot]));
        });
      });
      return assigned;
    }

    function isSelectedSlot(team, slot) {
      return (
        selected !== null &&
        selected.type === "slot" &&
        selected.team === team &&
        String(selected.slot) === String(slot)
      );
    }

    function isSelectedPool(playerId) {
      return (
        selected !== null &&
        selected.type === "pool" &&
        Number(selected.playerId) === Number(playerId)
      );
    }

    function buildPitchToken(player, team, slot) {
      const teamInfo = teams[team];
      const button = document.createElement("button");
      button.type = "button";
      button.className = "player-token slot-token";
      button.draggable = true;
      button.dataset.playerId = String(player.id);
      button.dataset.team = team;
      button.dataset.slot = String(slot.index);
      button.style.setProperty("--jersey", teamInfo.color);
      button.style.setProperty("--jersey-text", teamInfo.textColor);
      button.title =
        slot.label +
        " · " +
        player.number +
        "号 " +
        player.name +
        "（点击选择，或拖拽移动）";
      button.setAttribute(
        "aria-label",
        slot.label + " " + player.number + "号 " + player.name
      );
      button.setAttribute("aria-pressed", isSelectedSlot(team, slot.index) ? "true" : "false");
      if (isSelectedSlot(team, slot.index)) {
        button.classList.add("is-selected");
      }

      const disc = document.createElement("span");
      disc.className = "token-disc";
      const number = document.createElement("span");
      number.className = "token-number";
      number.textContent = String(player.number);
      disc.appendChild(number);

      const name = document.createElement("span");
      name.className = "token-name";
      name.textContent = player.name;

      button.appendChild(disc);
      button.appendChild(name);
      return button;
    }

    function buildEmptySlot(slot) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "slot-empty";
      button.draggable = false;
      button.setAttribute(
        "aria-label",
        "空位：" + slot.label + "，点击放置已选球员"
      );
      const ring = document.createElement("span");
      ring.className = "slot-empty-ring";
      ring.textContent = "+";
      const label = document.createElement("span");
      label.className = "slot-empty-label";
      label.textContent = slot.label;
      button.appendChild(ring);
      button.appendChild(label);
      return button;
    }

    function buildBenchToken(player) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "bench-token";
      button.draggable = true;
      button.dataset.playerId = String(player.id);
      button.title = player.number + "号 " + player.name + " · 拖拽到球场，或点击选中";
      button.setAttribute(
        "aria-label",
        "备选球员 " + player.number + "号 " + player.name
      );
      button.setAttribute("aria-pressed", isSelectedPool(player.id) ? "true" : "false");
      if (isSelectedPool(player.id)) {
        button.classList.add("is-selected");
      }

      const number = document.createElement("span");
      number.className = "bench-number";
      number.textContent = String(player.number);
      const name = document.createElement("span");
      name.className = "bench-name";
      name.textContent = player.name;
      button.appendChild(number);
      button.appendChild(name);
      return button;
    }

    function renderPool() {
      const assigned = getAssignedPlayerIds();
      const poolPlayers = allPlayers.filter(function (player) {
        return !assigned.has(player.id);
      });

      poolList.replaceChildren();
      if (!poolPlayers.length) {
        const empty = document.createElement("p");
        empty.className = "pool-empty";
        empty.textContent = "所有参赛球员都已排入阵容。需要调整时，可以把球员拖回或点击移回这里。";
        poolList.appendChild(empty);
      } else {
        poolPlayers.forEach(function (player) {
          poolList.appendChild(buildBenchToken(player));
        });
      }

      if (poolCountEl) {
        poolCountEl.textContent = poolPlayers.length
          ? poolPlayers.length + " 人待排"
          : "全部已排";
      }
    }

    function renderSlots() {
      pitchSlots.replaceChildren();
      ["red", "green"].forEach(function (team) {
        const teamInfo = teams[team];
        teamInfo.slots.forEach(function (slot) {
          const slotEl = document.createElement("div");
          slotEl.className = "slot slot-" + team;
          slotEl.dataset.team = team;
          slotEl.dataset.slot = String(slot.index);
          slotEl.style.left = slot.x + "%";
          slotEl.style.top = slot.y + "%";

          const playerId = lineup[team][String(slot.index)];
          const player = playerId !== undefined ? players[String(playerId)] : null;
          if (player) {
            slotEl.appendChild(buildPitchToken(player, team, slot));
          } else {
            slotEl.appendChild(buildEmptySlot(slot));
          }
          pitchSlots.appendChild(slotEl);
        });
      });
    }

    function updateFilledCounts() {
      let totalFilled = 0;
      ["red", "green"].forEach(function (team) {
        const count = Object.keys(lineup[team]).length;
        totalFilled += count;
        document.querySelectorAll('[data-filled="' + team + '"]').forEach(function (el) {
          el.textContent = String(count);
        });
      });
      if (resetBtn) {
        resetBtn.disabled = totalFilled === 0;
      }
    }

    function render() {
      syncFormationState();
      renderPool();
      renderSlots();
      updateFilledCounts();
    }

    function updateSelectionVisuals() {
      document.querySelectorAll(".bench-token").forEach(function (token) {
        const active = isSelectedPool(token.dataset.playerId);
        token.classList.toggle("is-selected", active);
        token.setAttribute("aria-pressed", active ? "true" : "false");
      });
      document.querySelectorAll(".player-token").forEach(function (token) {
        const active = isSelectedSlot(token.dataset.team, token.dataset.slot);
        token.classList.toggle("is-selected", active);
        token.setAttribute("aria-pressed", active ? "true" : "false");
      });
    }

    function setSelected(nextSelection) {
      selected = nextSelection;
      updateSelectionVisuals();
    }

    function clearDropHighlights() {
      document.querySelectorAll(".is-drag-over").forEach(function (el) {
        el.classList.remove("is-drag-over");
      });
      dragOverEl = null;
    }

    function highlightDropTarget(el) {
      if (dragOverEl === el) {
        return;
      }
      clearDropHighlights();
      dragOverEl = el;
      if (el) {
        el.classList.add("is-drag-over");
      }
    }

    function suppressClickBriefly() {
      draggedRecently = true;
      window.clearTimeout(dragClickTimer);
      dragClickTimer = window.setTimeout(function () {
        draggedRecently = false;
      }, 120);
    }

    // ---------- 自动保存 ----------

    function setSaveStatus(state, message) {
      if (!saveStatusEl) {
        return;
      }
      saveStatusEl.dataset.state = state;
      saveStatusEl.textContent = message;
      saveStatusEl.title = "";
      if (retryBtn) {
        retryBtn.hidden = state !== "error";
      }
    }

    function isDirty() {
      return snapshotKey(makeSnapshot()) !== snapshotKey(lastSaved);
    }

    function queueSave(delay) {
      failedSnapshot = null;
      setSaveStatus("saving", "保存中…");
      if (saveTimer) {
        window.clearTimeout(saveTimer);
      }
      saveTimer = window.setTimeout(runSave, typeof delay === "number" ? delay : 220);
    }

    async function runSave() {
      saveTimer = null;
      if (inFlight) {
        return;
      }
      if (!isDirty()) {
        setSaveStatus("saved", "已保存");
        return;
      }

      inFlight = true;
      const payload = makeSnapshot();

      try {
        const response = await fetch(data.saveUrl, {
          method: "POST",
          credentials: "same-origin",
          headers: {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "X-Requested-With": "XMLHttpRequest",
            "X-CSRFToken": csrfToken,
          },
          body: JSON.stringify(payload),
        });
        let result = null;
        try {
          result = await response.json();
        } catch (error) {
          result = null;
        }
        if (!response.ok || !result || !result.ok) {
          const errors =
            result && Array.isArray(result.errors) && result.errors.length
              ? result.errors.join("；")
              : "服务器暂时无法保存阵容。";
          throw new Error(errors);
        }

        lastSaved = payload;
        inFlight = false;

        if (isDirty()) {
          runSave();
        } else {
          setSaveStatus("saved", "已保存");
        }
      } catch (error) {
        inFlight = false;
        const message = error && error.message ? error.message : "保存失败。";
        failedSnapshot = makeSnapshot();
        applySnapshot(lastSaved);
        selected = null;
        clearDropHighlights();
        render();
        setSaveStatus("error", "保存失败");
        if (saveStatusEl) {
          saveStatusEl.title = message;
        }
        window.showToast(message + " 已恢复到上次保存的阵容与阵型。", "error");
      }
    }

    if (retryBtn) {
      retryBtn.addEventListener("click", function () {
        if (!failedSnapshot) {
          return;
        }
        applySnapshot(failedSnapshot);
        failedSnapshot = null;
        selected = null;
        clearDropHighlights();
        render();
        queueSave(0);
      });
    }

    // ---------- 阵容操作 ----------

    function performDrop(source, target) {
      if (!source || !target) {
        return false;
      }
      let changed = false;

      if (target.type === "slot") {
        if (!teams[target.team]) {
          return false;
        }
        const targetKey = String(target.slot);
        if (!teams[target.team].slots.some(function (slot) {
          return String(slot.index) === targetKey;
        })) {
          return false;
        }

        if (source.type === "pool") {
          const playerId = Number(source.playerId);
          if (!players[String(playerId)]) {
            return false;
          }
          lineup[target.team][targetKey] = playerId;
          changed = true;
        } else if (source.type === "slot") {
          if (
            source.team === target.team &&
            String(source.slot) === targetKey
          ) {
            return false;
          }
          const sourceKey = String(source.slot);
          const movingId = lineup[source.team][sourceKey];
          if (movingId === undefined) {
            return false;
          }
          const displacedId = lineup[target.team][targetKey];
          if (displacedId !== undefined) {
            lineup[source.team][sourceKey] = displacedId;
          } else {
            delete lineup[source.team][sourceKey];
          }
          lineup[target.team][targetKey] = movingId;
          changed = true;
        }
      } else if (target.type === "pool") {
        if (source.type === "slot") {
          const sourceKey = String(source.slot);
          if (lineup[source.team][sourceKey] === undefined) {
            return false;
          }
          delete lineup[source.team][sourceKey];
          changed = true;
        }
      }

      if (changed) {
        selected = null;
        clearDropHighlights();
        render();
        queueSave();
      }
      return changed;
    }

    function handlePoolTokenClick(playerId) {
      playerId = Number(playerId);
      if (!players[String(playerId)]) {
        return;
      }
      if (selected && selected.type === "slot") {
        const source = selected;
        selected = null;
        if (!performDrop(source, { type: "pool" })) {
          updateSelectionVisuals();
        }
        return;
      }
      if (selected && selected.type === "pool" && selected.playerId === playerId) {
        setSelected(null);
        return;
      }
      setSelected({ type: "pool", playerId: playerId });
    }

    function handleSlotClick(team, slotIndex) {
      if (!teams[team]) {
        return;
      }
      if (selected) {
        if (isSelectedSlot(team, slotIndex)) {
          setSelected(null);
          return;
        }
        const source = selected;
        selected = null;
        if (!performDrop(source, { type: "slot", team: team, slot: slotIndex })) {
          updateSelectionVisuals();
        }
        return;
      }
      const playerId = lineup[team][String(slotIndex)];
      if (playerId === undefined) {
        return;
      }
      setSelected({
        type: "slot",
        team: team,
        slot: slotIndex,
        playerId: Number(playerId),
      });
    }

    function handlePoolBlankClick() {
      if (!selected) {
        return;
      }
      if (selected.type === "slot") {
        const source = selected;
        selected = null;
        if (!performDrop(source, { type: "pool" })) {
          updateSelectionVisuals();
        }
      } else {
        setSelected(null);
      }
    }

    // ---------- 点击交互 ----------

    poolZone.addEventListener("click", function (event) {
      if (draggedRecently) {
        return;
      }
      const token = event.target.closest(".bench-token");
      if (token) {
        handlePoolTokenClick(token.dataset.playerId);
        return;
      }
      handlePoolBlankClick();
    });

    pitchSlots.addEventListener("click", function (event) {
      if (draggedRecently) {
        return;
      }
      const slotEl = event.target.closest(".slot");
      if (!slotEl) {
        return;
      }
      handleSlotClick(slotEl.dataset.team, Number(slotEl.dataset.slot));
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && selected) {
        setSelected(null);
      }
    });

    // ---------- 拖拽交互 ----------

    document.addEventListener("dragstart", function (event) {
      const token = event.target.closest(".player-token, .bench-token");
      if (!token) {
        return;
      }
      if (token.classList.contains("slot-token")) {
        dragState = {
          type: "slot",
          team: token.dataset.team,
          slot: Number(token.dataset.slot),
          playerId: Number(token.dataset.playerId),
        };
      } else {
        dragState = {
          type: "pool",
          playerId: Number(token.dataset.playerId),
        };
      }
      selected = null;
      updateSelectionVisuals();
      token.classList.add("is-dragging");
      if (event.dataTransfer) {
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData("text/plain", String(dragState.playerId));
      }
    });

    document.addEventListener("dragend", function (event) {
      const token = event.target.closest
        ? event.target.closest(".player-token, .bench-token")
        : null;
      if (token) {
        token.classList.remove("is-dragging");
      }
      dragState = null;
      clearDropHighlights();
      suppressClickBriefly();
    });

    pitchSlots.addEventListener("dragover", function (event) {
      if (!dragState) {
        return;
      }
      const slotEl = event.target.closest(".slot");
      if (!slotEl) {
        return;
      }
      event.preventDefault();
      if (event.dataTransfer) {
        event.dataTransfer.dropEffect = "move";
      }
      highlightDropTarget(slotEl);
    });

    pitchSlots.addEventListener("dragleave", function (event) {
      const slotEl = event.target.closest(".slot");
      if (!slotEl) {
        return;
      }
      if (!slotEl.contains(event.relatedTarget)) {
        slotEl.classList.remove("is-drag-over");
        if (dragOverEl === slotEl) {
          dragOverEl = null;
        }
      }
    });

    pitchSlots.addEventListener("drop", function (event) {
      if (!dragState) {
        return;
      }
      const slotEl = event.target.closest(".slot");
      if (!slotEl) {
        return;
      }
      event.preventDefault();
      const source = dragState;
      dragState = null;
      suppressClickBriefly();
      clearDropHighlights();
      performDrop(source, {
        type: "slot",
        team: slotEl.dataset.team,
        slot: Number(slotEl.dataset.slot),
      });
    });

    poolZone.addEventListener("dragover", function (event) {
      if (!dragState) {
        return;
      }
      event.preventDefault();
      if (event.dataTransfer) {
        event.dataTransfer.dropEffect = "move";
      }
      highlightDropTarget(poolZone);
    });

    poolZone.addEventListener("dragleave", function (event) {
      if (!poolZone.contains(event.relatedTarget)) {
        poolZone.classList.remove("is-drag-over");
        if (dragOverEl === poolZone) {
          dragOverEl = null;
        }
      }
    });

    poolZone.addEventListener("drop", function (event) {
      if (!dragState) {
        return;
      }
      event.preventDefault();
      const source = dragState;
      dragState = null;
      suppressClickBriefly();
      clearDropHighlights();
      performDrop(source, { type: "pool" });
    });

    // ---------- 阵型切换与复位 ----------

    Object.keys(formationSelects).forEach(function (team) {
      const select = formationSelects[team];
      if (!select) {
        return;
      }
      select.addEventListener("change", function () {
        const nextFormation = select.value;
        if (!validFormation(team, nextFormation)) {
          select.value = formations[team];
          return;
        }
        if (nextFormation === formations[team]) {
          return;
        }
        formations[team] = nextFormation;
        selected = null;
        failedSnapshot = null;
        render();
        queueSave();
        window.showToast(
          (team === "red" ? "红队" : "绿队") +
            "阵型已切换为 " +
            nextFormation +
            "，已排球员已按新阵型站位。",
          "success"
        );
      });
    });

    if (resetBtn) {
      resetBtn.addEventListener("click", function () {
        const filledCount =
          Object.keys(lineup.red).length + Object.keys(lineup.green).length;
        if (filledCount === 0) {
          return;
        }
        const confirmed = window.confirm(
          "确定复位吗？所有已排球员将回到备选区，当前阵型保持不变；此操作会立即保存。"
        );
        if (!confirmed) {
          return;
        }
        lineup = { red: {}, green: {} };
        selected = null;
        dragState = null;
        failedSnapshot = null;
        clearDropHighlights();
        render();
        queueSave(0);
        window.showToast("已清空全部排阵，球员已回到备选区，当前阵型保持不变。", "success");
      });
    }

    window.addEventListener("beforeunload", function (event) {
      if (inFlight || isDirty()) {
        event.preventDefault();
        event.returnValue = "";
      }
    });

    render();
  }

  document.addEventListener("DOMContentLoaded", initBoard);
})();
