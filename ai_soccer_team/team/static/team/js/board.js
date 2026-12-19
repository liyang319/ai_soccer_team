(function () {
  "use strict";

  function initBoard() {
    const dataEl = document.getElementById("board-data");
    const poolZone = document.getElementById("pool-zone");
    const poolList = document.getElementById("pool-list");
    const poolCountEl = document.getElementById("pool-count");
    const pitchEl = document.getElementById("pitch");
    const pitchSlots = document.getElementById("pitch-slots");
    const saveStatusEl = document.getElementById("save-status");
    const retryBtn = document.getElementById("retry-save");
    const resetBtn = document.getElementById("reset-lineup");
    const aiBtn = document.getElementById("ai-predict-btn");
    const boardShotBtn = document.getElementById("board-screenshot-btn");
    const boardTimeHourSelect = document.getElementById("board-time-hour");
    const boardTimeMinuteSelect = document.getElementById("board-time-minute");
    const pitchTimeTag = document.getElementById("pitch-time-tag");
    const pitchTimeSuffix = document.getElementById("pitch-time-suffix");
    const pitchDateValue = document.getElementById("pitch-date-value");
    const aiModal = document.getElementById("ai-modal");
    const aiModalBody = document.getElementById("ai-modal-body");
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

    const FREE_FORMATION = data.freeFormation || "free";
    const freeZoneEls = {};
    ["red", "green"].forEach(function (team) {
      const zone = document.querySelector('.free-zone[data-free-team="' + team + '"]');
      if (zone) {
        freeZoneEls[team] = zone;
      }
    });

    function formationLabel(name) {
      return name === FREE_FORMATION ? "自由模式" : name;
    }

    function emptyLineup() {
      return { red: {}, green: {} };
    }

    function emptyPositions() {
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
        const validSlots = new Set();
        for (let index = 0; index < teams[team].count; index += 1) {
          validSlots.add(String(index));
        }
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

    function freeBounds(team) {
      return (
        teams[team].freeBounds ||
        (team === "red"
          ? { x_min: 4, x_max: 46, y_min: 10, y_max: 90 }
          : { x_min: 54, x_max: 96, y_min: 10, y_max: 90 })
      );
    }

    function clampFreeCoord(team, x, y) {
      const bounds = freeBounds(team);
      const rawX = Number(x);
      const rawY = Number(y);
      const boundedX = Math.min(
        Math.max(Number.isFinite(rawX) ? rawX : 0, bounds.x_min),
        bounds.x_max
      );
      const boundedY = Math.min(
        Math.max(Number.isFinite(rawY) ? rawY : 0, bounds.y_min),
        bounds.y_max
      );
      return {
        x: Math.round(boundedX * 100) / 100,
        y: Math.round(boundedY * 100) / 100,
      };
    }

    function defaultFreeCoord(team, slotKey) {
      const defaults = teams[team].freeDefaults || {};
      const key = String(Number(slotKey));
      if (defaults[key]) {
        return clampFreeCoord(team, defaults[key].x, defaults[key].y);
      }
      const bounds = freeBounds(team);
      const index = Math.max(0, Number(slotKey) || 0);
      const column = index % 4;
      const row = Math.floor(index / 4);
      return clampFreeCoord(
        team,
        bounds.x_min + ((bounds.x_max - bounds.x_min) * (column + 1)) / 5,
        bounds.y_min + ((bounds.y_max - bounds.y_min) * (row + 1)) / 5
      );
    }

    function isFreeMode(team) {
      return formations[team] === FREE_FORMATION;
    }

    function normalizeFreePositions(raw, normalizedLineup) {
      const result = emptyPositions();
      const rawObj = raw && typeof raw === "object" ? raw : {};
      ["red", "green"].forEach(function (team) {
        if (formations[team] !== FREE_FORMATION) {
          return;
        }
        const teamRaw =
          rawObj[team] && typeof rawObj[team] === "object" ? rawObj[team] : {};
        Object.keys((normalizedLineup && normalizedLineup[team]) || {}).forEach(
          function (slotKey) {
            const value = teamRaw[slotKey];
            if (value && typeof value === "object") {
              const x = Number(value.x);
              const y = Number(value.y);
              if (Number.isFinite(x) && Number.isFinite(y)) {
                result[team][slotKey] = clampFreeCoord(team, x, y);
                return;
              }
            }
            result[team][slotKey] = defaultFreeCoord(team, slotKey);
          }
        );
      });
      return result;
    }

    function freePositionsKey(value) {
      return JSON.stringify(
        ["red", "green"].map(function (team) {
          const teamData = value && value[team] ? value[team] : {};
          return Object.keys(teamData)
            .sort(function (a, b) {
              return Number(a) - Number(b);
            })
            .map(function (slot) {
              return [
                String(Number(slot)),
                Number(teamData[slot].x),
                Number(teamData[slot].y),
              ];
            });
        })
      );
    }

    let formations = {
      red: teams.red.formation || (teams.red.formations && teams.red.formations[0]),
      green:
        teams.green.formation || (teams.green.formations && teams.green.formations[0]),
    };

    function validFormation(team, name) {
      if (!teams[team] || !name) {
        return false;
      }
      if (name === FREE_FORMATION) {
        return (
          !teams[team].formations ||
          teams[team].formations.indexOf(FREE_FORMATION) !== -1
        );
      }
      if (teams[team].formationSlots) {
        return Boolean(teams[team].formationSlots[name]);
      }
      return !teams[team].formations || teams[team].formations.indexOf(name) !== -1;
    }

    function slotsForFormation(team, name) {
      if (name === FREE_FORMATION) {
        return [];
      }
      const teamInfo = teams[team];
      if (teamInfo.formationSlots && teamInfo.formationSlots[name]) {
        return teamInfo.formationSlots[name];
      }
      return teamInfo.slots || [];
    }

    function updateFreeZones() {
      ["red", "green"].forEach(function (team) {
        const zone = freeZoneEls[team];
        if (!zone) {
          return;
        }
        const active = isFreeMode(team);
        zone.classList.toggle("is-active", active);
        if (!active) {
          zone.classList.remove("is-drag-over");
        }
      });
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
      updateFreeZones();
    }

    function makeSnapshot() {
      return {
        lineup: cloneLineup(lineup),
        formations: { red: formations.red, green: formations.green },
        freePositions: cloneLineup(freePositions),
        matchTime: matchTime,
      };
    }

    function applySnapshot(snapshot) {
      formations = {
        red: snapshot.formations.red,
        green: snapshot.formations.green,
      };
      syncFormationState();
      lineup = normalizeLineup(snapshot.lineup);
      freePositions = normalizeFreePositions(snapshot.freePositions || {}, lineup);
      matchTime = typeof snapshot.matchTime === "string" ? snapshot.matchTime : "";
    }

    function snapshotKey(snapshot) {
      return (
        lineupKey(snapshot.lineup) +
        "|" +
        snapshot.formations.red +
        "|" +
        snapshot.formations.green +
        "|" +
        freePositionsKey(snapshot.freePositions) +
        "|time:" +
        (snapshot.matchTime || "")
      );
    }

    function fillTimeOptions(select, maximum) {
      if (!select) {
        return;
      }
      for (let value = 0; value < maximum; value += 1) {
        const text = String(value).padStart(2, "0");
        const option = document.createElement("option");
        option.value = text;
        option.textContent = text;
        select.appendChild(option);
      }
    }

    function syncMatchTimeUi() {
      let hour = "";
      let minute = "";
      if (/^\d{2}:\d{2}$/.test(matchTime || "")) {
        hour = matchTime.slice(0, 2);
        minute = matchTime.slice(3, 5);
      }
      if (boardTimeHourSelect && boardTimeHourSelect.value !== hour) {
        boardTimeHourSelect.value = hour;
      }
      if (boardTimeMinuteSelect && boardTimeMinuteSelect.value !== minute) {
        boardTimeMinuteSelect.value = minute;
      }
      if (pitchDateValue) {
        pitchDateValue.textContent = data.matchDate || "";
      }
      if (pitchTimeSuffix) {
        pitchTimeSuffix.textContent = matchTime ? " " + matchTime : "";
      }
      if (pitchTimeTag) {
        pitchTimeTag.setAttribute(
          "aria-label",
          "比赛日期 " +
            (data.matchDate || "") +
            (matchTime ? " 比赛时间 " + matchTime : "")
        );
      }
    }

    fillTimeOptions(boardTimeHourSelect, 24);
    fillTimeOptions(boardTimeMinuteSelect, 60);
    syncFormationState();
    let lineup = normalizeLineup(data.initialLineup);
    let freePositions = normalizeFreePositions(data.initialFreePositions, lineup);
    let matchTime = typeof data.matchTime === "string" ? data.matchTime : "";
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

    function buildSlotElement(team, slot, player, extraClass) {
      const slotEl = document.createElement("div");
      slotEl.className = "slot slot-" + team + (extraClass ? " " + extraClass : "");
      slotEl.dataset.team = team;
      slotEl.dataset.slot = String(slot.index);
      slotEl.style.left = slot.x + "%";
      slotEl.style.top = slot.y + "%";
      if (player) {
        slotEl.appendChild(buildPitchToken(player, team, slot));
      } else {
        slotEl.appendChild(buildEmptySlot(slot));
      }
      return slotEl;
    }

    function renderSlots() {
      pitchSlots.replaceChildren();
      ["red", "green"].forEach(function (team) {
        if (isFreeMode(team)) {
          Object.keys(lineup[team]).forEach(function (slotKey) {
            const player = players[String(lineup[team][slotKey])];
            if (!player) {
              return;
            }
            let coords = freePositions[team][slotKey];
            if (!coords) {
              coords = defaultFreeCoord(team, slotKey);
              freePositions[team][slotKey] = coords;
            }
            const slot = {
              index: Number(slotKey),
              x: coords.x,
              y: coords.y,
              label: "自由站位",
            };
            pitchSlots.appendChild(buildSlotElement(team, slot, player, "slot-free"));
          });
          return;
        }
        teams[team].slots.forEach(function (slot) {
          const playerId = lineup[team][String(slot.index)];
          const player = playerId !== undefined ? players[String(playerId)] : null;
          pitchSlots.appendChild(buildSlotElement(team, slot, player, ""));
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
      syncMatchTimeUi();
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
        return false;
      }
      if (!isDirty()) {
        setSaveStatus("saved", "已保存");
        return true;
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
          return await runSave();
        }
        setSaveStatus("saved", "已保存");
        return true;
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
        return false;
      }
    }

    async function flushSave() {
      if (saveTimer) {
        window.clearTimeout(saveTimer);
        saveTimer = null;
      }
      let attempts = 0;
      while (inFlight || isDirty()) {
        if (inFlight) {
          await new Promise(function (resolve) {
            window.setTimeout(resolve, 40);
          });
        } else {
          const saved = await runSave();
          if (!saved) {
            throw new Error("当前阵容保存失败，请先重试保存，再使用 AI 预测。");
          }
        }
        attempts += 1;
        if (attempts > 60) {
          throw new Error("保存超时，请稍后重试。");
        }
      }
      if (saveStatusEl && saveStatusEl.dataset.state === "error") {
        throw new Error("当前阵容保存失败，请先重试保存，再使用 AI 预测。");
      }
      return true;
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

    function teamFull(team) {
      return Object.keys(lineup[team]).length >= teams[team].count;
    }

    function nextFreeSlotKey(team) {
      for (let index = 0; index < teams[team].count; index += 1) {
        const key = String(index);
        if (!Object.prototype.hasOwnProperty.call(lineup[team], key)) {
          return key;
        }
      }
      return null;
    }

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
        const targetIsFree = isFreeMode(target.team);
        const targetValid = targetIsFree
          ? Object.prototype.hasOwnProperty.call(lineup[target.team], targetKey)
          : teams[target.team].slots.some(function (slot) {
              return String(slot.index) === targetKey;
            });
        if (!targetValid) {
          return false;
        }

        if (source.type === "pool") {
          const playerId = Number(source.playerId);
          if (!players[String(playerId)]) {
            return false;
          }
          lineup[target.team][targetKey] = playerId;
          if (targetIsFree && !freePositions[target.team][targetKey]) {
            freePositions[target.team][targetKey] = defaultFreeCoord(
              target.team,
              targetKey
            );
          }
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
            delete freePositions[source.team][sourceKey];
          }
          lineup[target.team][targetKey] = movingId;
          if (targetIsFree && !freePositions[target.team][targetKey]) {
            freePositions[target.team][targetKey] = defaultFreeCoord(
              target.team,
              targetKey
            );
          }
          changed = true;
        }
      } else if (target.type === "pool") {
        if (source.type === "slot") {
          const sourceKey = String(source.slot);
          if (lineup[source.team][sourceKey] === undefined) {
            return false;
          }
          delete lineup[source.team][sourceKey];
          delete freePositions[source.team][sourceKey];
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

    function teamDisplayName(team) {
      return team === "red" ? "红队" : "绿队";
    }

    function performFreeDrop(source, targetTeam, x, y) {
      if (!source || !isFreeMode(targetTeam)) {
        return false;
      }
      const clamped = clampFreeCoord(targetTeam, x, y);
      let changed = false;
      let message = "";

      if (source.type === "pool") {
        const playerId = Number(source.playerId);
        if (!players[String(playerId)]) {
          return false;
        }
        if (teamFull(targetTeam)) {
          message = teamDisplayName(targetTeam) + "已经排满，不能再放入球员。";
        } else {
          const slotKey = nextFreeSlotKey(targetTeam);
          if (!slotKey) {
            return false;
          }
          lineup[targetTeam][slotKey] = playerId;
          freePositions[targetTeam][slotKey] = clamped;
          changed = true;
        }
      } else if (source.type === "slot") {
        const sourceKey = String(source.slot);
        if (source.team === targetTeam) {
          if (lineup[targetTeam][sourceKey] === undefined) {
            return false;
          }
          freePositions[targetTeam][sourceKey] = clamped;
          changed = true;
        } else {
          const movingId = lineup[source.team][sourceKey];
          if (movingId === undefined) {
            return false;
          }
          if (teamFull(targetTeam)) {
            message = teamDisplayName(targetTeam) + "已经排满，不能再放入球员。";
          } else {
            const slotKey = nextFreeSlotKey(targetTeam);
            if (!slotKey) {
              return false;
            }
            delete lineup[source.team][sourceKey];
            delete freePositions[source.team][sourceKey];
            lineup[targetTeam][slotKey] = movingId;
            freePositions[targetTeam][slotKey] = clamped;
            changed = true;
          }
        }
      }

      if (message) {
        window.showToast(message, "error");
      }
      if (changed) {
        selected = null;
        clearDropHighlights();
        render();
        queueSave();
      }
      return changed;
    }

    function handleFreeZoneClick(team, x, y) {
      if (!isFreeMode(team) || !selected) {
        return;
      }
      const source = selected;
      selected = null;
      if (!performFreeDrop(source, team, x, y)) {
        updateSelectionVisuals();
      }
    }

    function coordinatesFromPointer(event, team) {
      const rect = pitchEl.getBoundingClientRect();
      const x = ((event.clientX - rect.left) / rect.width) * 100;
      const y = ((event.clientY - rect.top) / rect.height) * 100;
      return clampFreeCoord(team, x, y);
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
      if (aiModal && !aiModal.hidden) {
        if (event.key === "Escape") {
          event.preventDefault();
          closeAiModal();
          return;
        }
        if (event.key === "Tab") {
          const focusable = getFocusableElements(aiModal);
          if (!focusable.length) {
            event.preventDefault();
            return;
          }
          const first = focusable[0];
          const last = focusable[focusable.length - 1];
          if (!aiModal.contains(document.activeElement)) {
            event.preventDefault();
            first.focus();
            return;
          }
          if (event.shiftKey && document.activeElement === first) {
            event.preventDefault();
            last.focus();
            return;
          }
          if (!event.shiftKey && document.activeElement === last) {
            event.preventDefault();
            first.focus();
          }
          return;
        }
      }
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

    // ---------- 自由模式拖放 ----------

    ["red", "green"].forEach(function (team) {
      const zone = freeZoneEls[team];
      if (!zone) {
        return;
      }
      zone.addEventListener("click", function (event) {
        if (draggedRecently || !isFreeMode(team)) {
          return;
        }
        const coords = coordinatesFromPointer(event, team);
        handleFreeZoneClick(team, coords.x, coords.y);
      });

      zone.addEventListener("dragover", function (event) {
        if (!dragState || !isFreeMode(team)) {
          return;
        }
        event.preventDefault();
        if (event.dataTransfer) {
          event.dataTransfer.dropEffect = "move";
        }
        highlightDropTarget(zone);
      });

      zone.addEventListener("dragleave", function (event) {
        if (!zone.contains(event.relatedTarget)) {
          zone.classList.remove("is-drag-over");
          if (dragOverEl === zone) {
            dragOverEl = null;
          }
        }
      });

      zone.addEventListener("drop", function (event) {
        if (!dragState || !isFreeMode(team)) {
          return;
        }
        event.preventDefault();
        const source = dragState;
        dragState = null;
        suppressClickBriefly();
        clearDropHighlights();
        const coords = coordinatesFromPointer(event, team);
        performFreeDrop(source, team, coords.x, coords.y);
      });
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
        const previousFormation = formations[team];
        if (nextFormation === FREE_FORMATION) {
          const coordsByIndex = {};
          teams[team].slots.forEach(function (slot) {
            coordsByIndex[String(slot.index)] = { x: slot.x, y: slot.y };
          });
          const positions = {};
          Object.keys(lineup[team]).forEach(function (slotKey) {
            const current =
              coordsByIndex[String(Number(slotKey))] || defaultFreeCoord(team, slotKey);
            positions[slotKey] = clampFreeCoord(team, current.x, current.y);
          });
          freePositions[team] = positions;
        } else {
          freePositions[team] = {};
        }
        formations[team] = nextFormation;
        selected = null;
        failedSnapshot = null;
        render();
        queueSave();
        const teamName = team === "red" ? "红队" : "绿队";
        if (nextFormation === FREE_FORMATION) {
          window.showToast(
            teamName + "已进入自由模式，可在本方半场任意拖动球员位置。",
            "success"
          );
        } else if (previousFormation === FREE_FORMATION) {
          window.showToast(
            teamName +
              "阵型已切换为 " +
              formationLabel(nextFormation) +
              "，已排球员已按槽位重新站位。",
            "success"
          );
        } else {
          window.showToast(
            teamName +
              "阵型已切换为 " +
              formationLabel(nextFormation) +
              "，已排球员已按新阵型站位。",
            "success"
          );
        }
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
        lineup = emptyLineup();
        freePositions = emptyPositions();
        selected = null;
        dragState = null;
        failedSnapshot = null;
        clearDropHighlights();
        render();
        queueSave(0);
        window.showToast("已清空全部排阵，球员已回到备选区，当前阵型保持不变。", "success");
      });
    }

    // ---------- AI 预测 ----------

    let aiRequestInFlight = false;
    let aiLastFocused = null;
    let lastPrediction = null;
    let aiScreenshotBusy = false;
    let boardScreenshotBusy = false;

    function makeEl(tag, className, text) {
      const node = document.createElement(tag);
      if (className) {
        node.className = className;
      }
      if (text !== undefined && text !== null) {
        node.textContent = String(text);
      }
      return node;
    }

    function getFocusableElements(container) {
      return Array.from(
        container.querySelectorAll(
          'button:not([disabled]), a[href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
        )
      ).filter(function (element) {
        return element.getClientRects().length > 0;
      });
    }

    function openAiModal() {
      if (!aiModal) {
        return;
      }
      if (aiModal.hidden) {
        aiLastFocused =
          document.activeElement && document.activeElement !== document.body
            ? document.activeElement
            : aiBtn;
        aiModal.hidden = false;
        document.body.classList.add("ai-modal-open");
      }
      window.requestAnimationFrame(function () {
        const closeButton = aiModal.querySelector(".ai-modal-close");
        if (closeButton) {
          closeButton.focus();
        }
      });
    }

    function closeAiModal() {
      if (!aiModal || aiModal.hidden) {
        return;
      }
      aiModal.hidden = true;
      document.body.classList.remove("ai-modal-open");
      if (aiLastFocused && typeof aiLastFocused.focus === "function") {
        aiLastFocused.focus();
      }
      aiLastFocused = null;
    }

    function buildAiTeam(team, name, right) {
      const wrap = makeEl("div", "ai-team" + (right ? " ai-team-right" : ""));
      const dot = makeEl("span", "ai-team-dot");
      dot.style.background = teams[team].color;
      const info = makeEl("div");
      info.appendChild(makeEl("span", "ai-team-name", name));
      info.appendChild(
        makeEl(
          "span",
          "ai-team-sub",
          formationLabel(teams[team].formation) + " · " + teams[team].count + " 人制"
        )
      );
      wrap.appendChild(dot);
      wrap.appendChild(info);
      return wrap;
    }

    function buildAiBlock(titleText, contentNode) {
      const block = makeEl("div", "ai-block");
      block.appendChild(makeEl("h3", "ai-section-title", titleText));
      block.appendChild(contentNode);
      return block;
    }

    function buildAiListCard(titleText, items, accentColor) {
      const card = makeEl("div", "ai-list-card");
      if (accentColor) {
        card.style.setProperty("--card-accent", accentColor);
      }
      if (titleText) {
        card.appendChild(makeEl("h3", "", titleText));
      }
      const safeItems = Array.isArray(items) ? items : [];
      if (!safeItems.length) {
        card.appendChild(makeEl("p", "ai-muted", "暂无"));
        return card;
      }
      const list = makeEl("ul", "ai-list");
      safeItems.forEach(function (item) {
        list.appendChild(makeEl("li", "", item));
      });
      card.appendChild(list);
      return card;
    }

    function buildAiProbabilityBlock(probabilities, names) {
      const wrap = makeEl("div", "ai-probabilities");
      wrap.appendChild(makeEl("h3", "ai-section-title", "胜平负概率"));
      const rows = [
        [names.red + "胜", probabilities.red_win, teams.red.color],
        ["平局", probabilities.draw, "#94a3b8"],
        [names.green + "胜", probabilities.green_win, teams.green.color],
      ];
      rows.forEach(function (row) {
        const item = makeEl("div", "ai-prob-row");
        item.appendChild(makeEl("span", "ai-prob-label", row[0]));
        const track = makeEl("div", "ai-prob-track");
        const fill = makeEl("span", "ai-prob-fill");
        const value = Math.max(0, Math.min(100, Number(row[1]) || 0));
        fill.style.width = value + "%";
        fill.style.background = row[2];
        track.appendChild(fill);
        item.appendChild(track);
        item.appendChild(makeEl("span", "ai-prob-value", value + "%"));
        wrap.appendChild(item);
      });
      return wrap;
    }

    function buildAiFooter(disclaimer) {
      const footer = makeEl("div", "ai-footer");
      footer.appendChild(makeEl("p", "ai-disclaimer", disclaimer));
      const actions = makeEl("div", "ai-footer-actions");
      const retry = makeEl("button", "btn btn-ghost btn-sm", "重新预测");
      retry.type = "button";
      retry.dataset.aiRetry = "1";
      const close = makeEl("button", "btn btn-ghost btn-sm", "关闭");
      close.type = "button";
      close.dataset.aiClose = "1";
      const screenshot = makeEl("button", "btn btn-primary btn-sm", "截图");
      screenshot.type = "button";
      screenshot.dataset.aiScreenshot = "1";
      screenshot.title = "把预测结果生成一张图片并下载";
      actions.appendChild(retry);
      actions.appendChild(close);
      actions.appendChild(screenshot);
      footer.appendChild(actions);
      return footer;
    }

    function buildAiActions(options) {
      const actions = makeEl("div", "ai-modal-actions");
      if (options.settingsUrl) {
        const link = makeEl("a", "btn btn-primary btn-sm", "前往设置");
        link.href = options.settingsUrl;
        actions.appendChild(link);
      }
      if (options.retry) {
        const retry = makeEl("button", "btn btn-ghost btn-sm", "重新预测");
        retry.type = "button";
        retry.dataset.aiRetry = "1";
        actions.appendChild(retry);
      }
      const close = makeEl("button", "btn btn-ghost btn-sm", "关闭");
      close.type = "button";
      close.dataset.aiClose = "1";
      actions.appendChild(close);
      return actions;
    }

    function renderAiLoading() {
      if (!aiModalBody) {
        return;
      }
      lastPrediction = null;
      aiModalBody.replaceChildren();
      const loading = makeEl("div", "ai-loading");
      loading.appendChild(makeEl("span", "ai-spinner"));
      const copy = makeEl("div");
      copy.appendChild(makeEl("strong", "", "DeepSeek 正在分析双方阵容…"));
      copy.appendChild(
        makeEl(
          "p",
          "",
          "正在结合双方阵型与球员赛季数据生成预测，通常需要数秒到二十秒。"
        )
      );
      loading.appendChild(copy);
      aiModalBody.appendChild(loading);
    }

    function renderAiError(message, options) {
      if (!aiModalBody) {
        return;
      }
      lastPrediction = null;
      const settings = options || {};
      aiModalBody.replaceChildren();
      const box = makeEl("div", "ai-error");
      box.appendChild(makeEl("span", "ai-error-icon", "!"));
      const copy = makeEl("div", "ai-error-content");
      copy.appendChild(makeEl("strong", "", "预测失败"));
      copy.appendChild(
        makeEl("p", "", message || "AI 预测暂时不可用，请稍后重试。")
      );
      box.appendChild(copy);
      aiModalBody.appendChild(box);
      aiModalBody.appendChild(
        buildAiActions({
          retry: !settings.hideRetry,
          settingsUrl: settings.settingsUrl || null,
        })
      );
    }

    function renderAiPrediction(prediction) {
      if (!aiModalBody) {
        return;
      }
      lastPrediction = prediction || null;
      aiModalBody.replaceChildren();

      if (!prediction || prediction.structured === false) {
        const rawText =
          prediction && prediction.raw_text
            ? prediction.raw_text
            : "DeepSeek 未返回可展示的预测内容。";
        aiModalBody.appendChild(makeEl("div", "ai-raw", rawText));
        aiModalBody.appendChild(
          buildAiFooter("DeepSeek 返回了非结构化内容，已按原文展示。")
        );
        return;
      }

      const names = {
        red: teams.red.name || "红队",
        green: teams.green.name || "绿队",
      };
      const result = makeEl("div", "ai-result");
      const winnerLabels = {
        red: names.red + "胜",
        green: names.green + "胜",
        draw: "平局",
      };
      const winnerText =
        prediction.winner && winnerLabels[prediction.winner]
          ? winnerLabels[prediction.winner]
          : "";

      if (prediction.handicap || prediction.winner) {
        const hero = makeEl("div", "ai-handicap-board");
        hero.appendChild(buildAiTeam("red", names.red, false));

        const center = makeEl("div", "ai-handicap-center");
        if (prediction.handicap) {
          center.appendChild(makeEl("span", "ai-handicap-kicker", "预测受让球"));
          center.appendChild(
            makeEl(
              "strong",
              "ai-handicap-headline",
              prediction.handicap.headline || "—"
            )
          );
          if (prediction.handicap.description) {
            center.appendChild(
              makeEl("span", "ai-handicap-desc", prediction.handicap.description)
            );
          }
          const lines = makeEl("div", "ai-handicap-lines");
          const redLineValue = Number(prediction.handicap.red_handicap) || 0;
          const greenLineValue = Number(prediction.handicap.green_handicap) || 0;
          lines.appendChild(
            makeEl(
              "span",
              "ai-handicap-line",
              names.red + " " + (redLineValue > 0 ? "+" : "") + redLineValue
            )
          );
          lines.appendChild(
            makeEl(
              "span",
              "ai-handicap-line",
              names.green + " " + (greenLineValue > 0 ? "+" : "") + greenLineValue
            )
          );
          center.appendChild(lines);
        } else {
          center.appendChild(makeEl("span", "ai-handicap-kicker", "AI 预测"));
          center.appendChild(
            makeEl("strong", "ai-handicap-headline", winnerText || "预测完成")
          );
        }

        if (winnerText) {
          let badgeText = winnerText;
          if (prediction.confidence) {
            badgeText += " · 置信度 " + prediction.confidence;
          }
          center.appendChild(makeEl("span", "ai-winner", badgeText));
        } else if (prediction.confidence) {
          center.appendChild(
            makeEl("span", "ai-winner", "置信度 " + prediction.confidence)
          );
        }

        hero.appendChild(center);
        hero.appendChild(buildAiTeam("green", names.green, true));
        result.appendChild(hero);
      }

      if (prediction.probabilities) {
        result.appendChild(
          buildAiProbabilityBlock(prediction.probabilities, names)
        );
      }

      if (prediction.summary) {
        result.appendChild(
          buildAiBlock("总体判断", makeEl("p", "ai-summary", prediction.summary))
        );
      }

      const redAdvantages = Array.isArray(prediction.red_advantages)
        ? prediction.red_advantages
        : [];
      const greenAdvantages = Array.isArray(prediction.green_advantages)
        ? prediction.green_advantages
        : [];
      if (redAdvantages.length || greenAdvantages.length) {
        const columns = makeEl("div", "ai-columns");
        columns.appendChild(
          buildAiListCard(names.red + "优势", redAdvantages, teams.red.color)
        );
        columns.appendChild(
          buildAiListCard(
            names.green + "优势",
            greenAdvantages,
            teams.green.color
          )
        );
        result.appendChild(buildAiBlock("双方优势", columns));
      }

      const keyPlayers = Array.isArray(prediction.key_players)
        ? prediction.key_players
        : [];
      if (keyPlayers.length) {
        result.appendChild(
          buildAiBlock(
            "关键球员",
            buildAiListCard(null, keyPlayers, "#6d3fd1")
          )
        );
      }

      const tacticalNotes = Array.isArray(prediction.tactical_notes)
        ? prediction.tactical_notes
        : [];
      if (tacticalNotes.length) {
        result.appendChild(
          buildAiBlock(
            "战术提示",
            buildAiListCard(null, tacticalNotes, "#0f766e")
          )
        );
      }

      result.appendChild(
        buildAiFooter(
          prediction.disclaimer ||
            "预测由 AI 根据双方赛季数据生成，仅供娱乐参考。"
        )
      );
      aiModalBody.appendChild(result);
    }

    function canvasFont(weight, size) {
      return (
        weight +
        " " +
        size +
        'px "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif'
      );
    }

    function safeCanvasColor(value, fallback) {
      return /^#[0-9a-fA-F]{6}$/.test(String(value || "")) ? value : fallback;
    }

    function hexToRgba(hex, alpha) {
      const color = safeCanvasColor(hex, "#0f5c3f");
      const r = parseInt(color.slice(1, 3), 16);
      const g = parseInt(color.slice(3, 5), 16);
      const b = parseInt(color.slice(5, 7), 16);
      return "rgba(" + r + ", " + g + ", " + b + ", " + alpha + ")";
    }

    function roundRectPath(ctx, x, y, width, height, radius) {
      const r = Math.min(radius, width / 2, height / 2);
      ctx.beginPath();
      ctx.moveTo(x + r, y);
      ctx.lineTo(x + width - r, y);
      ctx.quadraticCurveTo(x + width, y, x + width, y + r);
      ctx.lineTo(x + width, y + height - r);
      ctx.quadraticCurveTo(x + width, y + height, x + width - r, y + height);
      ctx.lineTo(x + r, y + height);
      ctx.quadraticCurveTo(x, y + height, x, y + height - r);
      ctx.lineTo(x, y + r);
      ctx.quadraticCurveTo(x, y, x + r, y);
      ctx.closePath();
    }

    function fillRoundRect(ctx, x, y, width, height, radius, fill, stroke, lineWidth) {
      roundRectPath(ctx, x, y, width, height, radius);
      if (fill) {
        ctx.fillStyle = fill;
        ctx.fill();
      }
      if (stroke) {
        ctx.strokeStyle = stroke;
        ctx.lineWidth = lineWidth || 1;
        ctx.stroke();
      }
    }

    function wrapCanvasLines(ctx, text, maxWidth) {
      const paragraphs = String(text === undefined || text === null ? "" : text).split(
        /\r?\n/
      );
      const lines = [];
      paragraphs.forEach(function (paragraph) {
        if (!paragraph) {
          lines.push("");
          return;
        }
        let current = "";
        const noLineStart = "，。、；：！？）》】」』,.!?;:%)";
        Array.from(paragraph).forEach(function (character) {
          const candidate = current + character;
          if (current && ctx.measureText(candidate).width > maxWidth) {
            if (noLineStart.indexOf(character) !== -1) {
              current = candidate;
              return;
            }
            lines.push(current);
            current = character;
          } else {
            current = candidate;
          }
        });
        if (current) {
          lines.push(current);
        }
      });
      return lines.length ? lines : [""];
    }

    function fitCanvasText(ctx, text, maxWidth) {
      const value = String(text || "");
      if (ctx.measureText(value).width <= maxWidth) {
        return value;
      }
      let result = value;
      while (result.length && ctx.measureText(result + "…").width > maxWidth) {
        result = result.slice(0, -1);
      }
      return result + "…";
    }

    function formatHandicapNumber(value) {
      const number = Number(value) || 0;
      return number > 0 ? "+" + number : String(number);
    }

    function buildAiPredictionCanvas(prediction) {
      const WIDTH = 900;
      const PAD = 44;
      const CONTENT_W = WIDTH - PAD * 2;
      const MAX_HEIGHT = 2600;
      const SCALE = 2;
      const tall = document.createElement("canvas");
      tall.width = WIDTH * SCALE;
      tall.height = MAX_HEIGHT * SCALE;
      const ctx = tall.getContext("2d");
      if (!ctx) {
        throw new Error("无法创建画布");
      }
      ctx.scale(SCALE, SCALE);
      ctx.textBaseline = "alphabetic";
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, WIDTH, MAX_HEIGHT);

      const names = {
        red: teams.red.name || "红队",
        green: teams.green.name || "绿队",
      };
      const redColor = safeCanvasColor(teams.red.color, "#e53935");
      const greenColor = safeCanvasColor(teams.green.color, "#2e7d32");
      const matchTitleEl = document.querySelector(".board-heading h1");
      const matchTitle =
        (matchTitleEl ? matchTitleEl.textContent : "").trim() || "AI 比赛预测";

      const headerH = 112;
      const grad = ctx.createLinearGradient(0, 0, WIDTH, headerH);
      grad.addColorStop(0, "#0b3d2a");
      grad.addColorStop(1, "#14694a");
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, WIDTH, headerH);
      ctx.fillStyle = "#bff3d7";
      ctx.font = canvasFont(700, 14);
      ctx.fillText("DEEPSEEK · AI 受让球预测", PAD, 40);
      ctx.fillStyle = "#ffffff";
      ctx.font = canvasFont(800, 30);
      ctx.fillText(fitCanvasText(ctx, matchTitle, CONTENT_W - 220), PAD, 82);
      const now = new Date();
      const pad2 = function (number) {
        return String(number).padStart(2, "0");
      };
      const generatedText =
        "生成时间 " +
        now.getFullYear() +
        "-" +
        pad2(now.getMonth() + 1) +
        "-" +
        pad2(now.getDate()) +
        " " +
        pad2(now.getHours()) +
        ":" +
        pad2(now.getMinutes());
      ctx.fillStyle = "rgba(255,255,255,0.78)";
      ctx.font = canvasFont(500, 13);
      ctx.textAlign = "right";
      ctx.fillText(generatedText, WIDTH - PAD, 40);
      ctx.textAlign = "left";
      let y = headerH + 28;

      if (!prediction || prediction.structured === false) {
        const rawText =
          prediction && prediction.raw_text
            ? String(prediction.raw_text).slice(0, 4000)
            : "DeepSeek 未返回可展示的预测内容。";
        ctx.font = canvasFont(500, 15);
        const lines = wrapCanvasLines(ctx, rawText, CONTENT_W - 36);
        const lineH = 27;
        const cardH = Math.max(90, 32 + lines.length * lineH);
        fillRoundRect(ctx, PAD, y, CONTENT_W, cardH, 16, "#f7faf8", "#dbe5dd", 1);
        ctx.fillStyle = "#14231b";
        ctx.font = canvasFont(500, 15);
        lines.forEach(function (line, index) {
          ctx.fillText(line, PAD + 18, y + 34 + index * lineH);
        });
        y += cardH + 24;
      } else {
        const redAdvantages = Array.isArray(prediction.red_advantages)
          ? prediction.red_advantages
          : [];
        const greenAdvantages = Array.isArray(prediction.green_advantages)
          ? prediction.green_advantages
          : [];
        const keyPlayers = Array.isArray(prediction.key_players)
          ? prediction.key_players
          : [];
        const tacticalNotes = Array.isArray(prediction.tactical_notes)
          ? prediction.tactical_notes
          : [];
        const winnerLabels = {
          red: names.red + "胜",
          green: names.green + "胜",
          draw: "平局",
        };
        const winnerText =
          prediction.winner && winnerLabels[prediction.winner]
            ? winnerLabels[prediction.winner]
            : "";

        if (prediction.handicap || prediction.winner) {
          const heroH = prediction.handicap ? 208 : 132;
          fillRoundRect(ctx, PAD, y, CONTENT_W, heroH, 20, "#f4f8f5", "#dbe5dd", 1);

          const drawSideTeam = function (team, name, color, isRight) {
            const dotR = 9;
            ctx.font = canvasFont(800, 20);
            const nameW = ctx.measureText(name).width;
            const totalW = dotR * 2 + 10 + nameW;
            const startX = isRight
              ? WIDTH - PAD - 24 - totalW
              : PAD + 24;
            ctx.beginPath();
            ctx.arc(startX + dotR, y + 44, dotR, 0, Math.PI * 2);
            ctx.fillStyle = color;
            ctx.fill();
            ctx.fillStyle = "#14231b";
            ctx.font = canvasFont(800, 20);
            ctx.textAlign = "left";
            ctx.fillText(name, startX + dotR * 2 + 10, y + 51);
            ctx.font = canvasFont(500, 13);
            ctx.fillStyle = "#7b8b81";
            ctx.fillText(
              formationLabel(teams[team].formation) +
                " · " +
                teams[team].count +
                " 人制",
              startX,
              y + 78
            );
          };
          drawSideTeam("red", names.red, redColor, false);
          drawSideTeam("green", names.green, greenColor, true);

          const centerX = WIDTH / 2;
          ctx.textAlign = "center";
          if (prediction.handicap) {
            ctx.font = canvasFont(700, 13);
            ctx.fillStyle = "#0f5c3f";
            ctx.fillText("预测受让球", centerX, y + 38);
            ctx.font = canvasFont(800, 32);
            ctx.fillStyle = "#14231b";
            ctx.fillText(
              fitCanvasText(ctx, prediction.handicap.headline || "—", CONTENT_W - 280),
              centerX,
              y + 84
            );
            if (prediction.handicap.description) {
              ctx.font = canvasFont(500, 13);
              ctx.fillStyle = "#55665c";
              ctx.fillText(
                fitCanvasText(
                  ctx,
                  prediction.handicap.description,
                  CONTENT_W - 240
                ),
                centerX,
                y + 110
              );
            }
            ctx.font = canvasFont(800, 14);
            ctx.fillStyle = "#14231b";
            ctx.fillText(
              names.red +
                " " +
                formatHandicapNumber(prediction.handicap.red_handicap) +
                "   ·   " +
                names.green +
                " " +
                formatHandicapNumber(prediction.handicap.green_handicap),
              centerX,
              y + 138
            );
          } else {
            ctx.font = canvasFont(700, 13);
            ctx.fillStyle = "#0f5c3f";
            ctx.fillText("AI 预测", centerX, y + 38);
            ctx.font = canvasFont(800, 28);
            ctx.fillStyle = "#14231b";
            ctx.fillText(
              fitCanvasText(ctx, winnerText || "预测完成", CONTENT_W - 280),
              centerX,
              y + 82
            );
          }

          let badgeText = winnerText;
          if (prediction.confidence) {
            badgeText +=
              (badgeText ? " · 置信度 " : "置信度 ") + prediction.confidence;
          }
          if (badgeText) {
            ctx.font = canvasFont(700, 13);
            const badgeW = Math.min(
              CONTENT_W - 280,
              ctx.measureText(badgeText).width + 34
            );
            const badgeH = 30;
            const badgeY = y + heroH - 52;
            fillRoundRect(
              ctx,
              centerX - badgeW / 2,
              badgeY,
              badgeW,
              badgeH,
              15,
              "#ffffff",
              "#dbe5dd",
              1
            );
            ctx.fillStyle = "#55665c";
            ctx.font = canvasFont(700, 13);
            ctx.fillText(fitCanvasText(ctx, badgeText, badgeW - 20), centerX, badgeY + 20);
          }
          ctx.textAlign = "left";
          y += heroH + 26;
        }

        if (prediction.probabilities) {
          const p = prediction.probabilities;
          ctx.font = canvasFont(800, 17);
          ctx.fillStyle = "#14231b";
          ctx.fillText("胜平负概率", PAD, y + 17);
          y += 28;
          const rows = [
            [names.red + "胜", Number(p.red_win) || 0, redColor],
            ["平局", Number(p.draw) || 0, "#94a3b8"],
            [names.green + "胜", Number(p.green_win) || 0, greenColor],
          ];
          rows.forEach(function (row) {
            const rowTop = y;
            ctx.font = canvasFont(700, 14);
            ctx.fillStyle = "#55665c";
            ctx.textAlign = "left";
            ctx.fillText(row[0], PAD, rowTop + 19);
            const barX = PAD + 110;
            const barW = CONTENT_W - 110 - 58;
            fillRoundRect(ctx, barX, rowTop + 8, barW, 12, 6, "#edf2ee", null, 0);
            const value = Math.max(0, Math.min(100, row[1]));
            if (value > 0) {
              fillRoundRect(
                ctx,
                barX,
                rowTop + 8,
                Math.max(6, (barW * value) / 100),
                12,
                6,
                row[2],
                null,
                0
              );
            }
            ctx.font = canvasFont(800, 14);
            ctx.fillStyle = "#14231b";
            ctx.textAlign = "right";
            ctx.fillText(Math.round(value) + "%", WIDTH - PAD, rowTop + 19);
            ctx.textAlign = "left";
            y += 34;
          });
          y += 8;
        }

        if (prediction.summary) {
          ctx.font = canvasFont(800, 17);
          ctx.fillStyle = "#14231b";
          ctx.fillText("总体判断", PAD, y + 17);
          y += 28;
          ctx.font = canvasFont(500, 15);
          const lines = wrapCanvasLines(ctx, prediction.summary, CONTENT_W - 36);
          const lineH = 26;
          const cardH = 28 + lines.length * lineH;
          fillRoundRect(ctx, PAD, y, CONTENT_W, cardH, 16, "#f7faf8", "#dbe5dd", 1);
          ctx.font = canvasFont(500, 15);
          ctx.fillStyle = "#14231b";
          lines.forEach(function (line, index) {
            ctx.fillText(line, PAD + 18, y + 32 + index * lineH);
          });
          y += cardH + 24;
        }

        if (redAdvantages.length || greenAdvantages.length) {
          ctx.font = canvasFont(800, 17);
          ctx.fillStyle = "#14231b";
          ctx.fillText("双方优势", PAD, y + 17);
          y += 28;
          const gap = 16;
          const colW = (CONTENT_W - gap) / 2;
          const columns = [
            {
              title: names.red + "优势",
              items: redAdvantages,
              color: redColor,
              x: PAD,
            },
            {
              title: names.green + "优势",
              items: greenAdvantages,
              color: greenColor,
              x: PAD + colW + gap,
            },
          ];
          const prepared = columns.map(function (col) {
            ctx.font = canvasFont(500, 14);
            const items = (col.items.length ? col.items : ["暂无"]).map(
              function (item) {
                return wrapCanvasLines(ctx, item, colW - 52);
              }
            );
            let contentH = 0;
            items.forEach(function (lines) {
              contentH += Math.max(24, lines.length * 23 + 5);
            });
            return { col: col, items: items, height: 48 + contentH };
          });
          const cardH = Math.max(prepared[0].height, prepared[1].height);
          prepared.forEach(function (entry) {
            const col = entry.col;
            fillRoundRect(ctx, col.x, y, colW, cardH, 16, "#ffffff", "#dbe5dd", 1);
            ctx.save();
            roundRectPath(ctx, col.x, y, colW, 8, 4);
            ctx.fillStyle = col.color;
            ctx.fill();
            ctx.restore();
            ctx.fillStyle = "#14231b";
            ctx.font = canvasFont(800, 15);
            ctx.fillText(col.title, col.x + 16, y + 34);
            let itemY = y + 52;
            entry.items.forEach(function (lines) {
              ctx.fillStyle = col.color;
              ctx.beginPath();
              ctx.arc(col.x + 20, itemY - 5, 3, 0, Math.PI * 2);
              ctx.fill();
              ctx.font = canvasFont(500, 14);
              ctx.fillStyle = "#55665c";
              lines.forEach(function (line, lineIndex) {
                ctx.fillText(line, col.x + 32, itemY + lineIndex * 23);
              });
              itemY += Math.max(24, lines.length * 23 + 5);
            });
          });
          y += cardH + 24;
        }

        const drawListSection = function (title, items, accentColor) {
          ctx.font = canvasFont(800, 17);
          ctx.fillStyle = "#14231b";
          ctx.fillText(title, PAD, y + 17);
          y += 28;
          ctx.font = canvasFont(500, 14);
          const preparedItems = items.map(function (item) {
            return wrapCanvasLines(ctx, item, CONTENT_W - 56);
          });
          let contentH = 0;
          preparedItems.forEach(function (lines) {
            contentH += Math.max(24, lines.length * 23 + 5);
          });
          const cardH = 36 + contentH;
          fillRoundRect(ctx, PAD, y, CONTENT_W, cardH, 16, "#ffffff", "#dbe5dd", 1);
          ctx.save();
          roundRectPath(ctx, PAD, y, CONTENT_W, 8, 4);
          ctx.fillStyle = accentColor;
          ctx.fill();
          ctx.restore();
          let itemY = y + 38;
          preparedItems.forEach(function (lines) {
            ctx.fillStyle = accentColor;
            ctx.beginPath();
            ctx.arc(PAD + 20, itemY - 5, 3, 0, Math.PI * 2);
            ctx.fill();
            ctx.font = canvasFont(500, 14);
            ctx.fillStyle = "#55665c";
            lines.forEach(function (line, lineIndex) {
              ctx.fillText(line, PAD + 32, itemY + lineIndex * 23);
            });
            itemY += Math.max(24, lines.length * 23 + 5);
          });
          y += cardH + 24;
        };
        if (keyPlayers.length) {
          drawListSection("关键球员", keyPlayers, "#6d3fd1");
        }
        if (tacticalNotes.length) {
          drawListSection("战术提示", tacticalNotes, "#0f766e");
        }
      }

      const disclaimer =
        prediction && prediction.disclaimer
          ? prediction.disclaimer
          : "预测由 AI 根据双方赛季数据生成，仅供娱乐参考。";
      ctx.fillStyle = "#dbe5dd";
      ctx.fillRect(PAD, y, CONTENT_W, 1);
      y += 16;
      ctx.font = canvasFont(500, 12);
      ctx.fillStyle = "#7b8b81";
      const footerLines = wrapCanvasLines(ctx, disclaimer, CONTENT_W);
      footerLines.forEach(function (line, index) {
        ctx.fillText(line, PAD, y + 12 + index * 19);
      });
      y += footerLines.length * 19 + 12;
      ctx.fillStyle = "#9aa9a0";
      ctx.font = canvasFont(500, 11);
      ctx.textAlign = "right";
      ctx.fillText("由 DeepSeek 生成 · 柏林FC足球俱乐部——战术板", WIDTH - PAD, y + 12);
      ctx.textAlign = "left";
      y += 28;

      const finalHeight = Math.max(320, Math.min(MAX_HEIGHT, Math.ceil(y)));
      const finalCanvas = document.createElement("canvas");
      finalCanvas.width = WIDTH * SCALE;
      finalCanvas.height = finalHeight * SCALE;
      const finalCtx = finalCanvas.getContext("2d");
      finalCtx.drawImage(
        tall,
        0,
        0,
        WIDTH * SCALE,
        finalHeight * SCALE,
        0,
        0,
        WIDTH * SCALE,
        finalHeight * SCALE
      );
      return finalCanvas;
    }

    async function handleAiScreenshot() {
      if (!lastPrediction || aiScreenshotBusy) {
        return;
      }
      aiScreenshotBusy = true;
      try {
        const canvas = buildAiPredictionCanvas(lastPrediction);
        const blob = await new Promise(function (resolve) {
          canvas.toBlob(resolve, "image/png");
        });
        if (!blob) {
          throw new Error("无法生成图片");
        }
        const matchTitleEl = document.querySelector(".board-heading h1");
        const safeTitle =
          ((matchTitleEl ? matchTitleEl.textContent : "") || "AI预测")
            .trim()
            .replace(/[\\/:*?"<>|]/g, "_")
            .slice(0, 40) || "AI预测";
        const now = new Date();
        const pad2 = function (number) {
          return String(number).padStart(2, "0");
        };
        const stamp =
          now.getFullYear() +
          pad2(now.getMonth() + 1) +
          pad2(now.getDate()) +
          "_" +
          pad2(now.getHours()) +
          pad2(now.getMinutes()) +
          pad2(now.getSeconds());
        const filename = "AI预测_" + safeTitle + "_" + stamp + ".png";
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = filename;
        link.style.display = "none";
        document.body.appendChild(link);
        link.click();
        link.remove();
        window.setTimeout(function () {
          URL.revokeObjectURL(url);
        }, 2000);
        window.showToast("预测结果图片已生成并开始下载。", "success");
      } catch (error) {
        window.showToast("生成预测图片失败，请重试。", "error");
      } finally {
        aiScreenshotBusy = false;
      }
    }

    function buildFormationCanvas() {
      const WIDTH = 1320;
      const PAD = 44;
      const CONTENT_W = WIDTH - PAD * 2;
      const PITCH_H = 720;
      const SCALE = 2;
      const names = {
        red: teams.red.name || "红队",
        green: teams.green.name || "绿队",
      };
      const redColor = safeCanvasColor(teams.red.color, "#e53935");
      const greenColor = safeCanvasColor(teams.green.color, "#2e7d32");
      const redText = safeCanvasColor(teams.red.textColor, "#ffffff");
      const greenText = safeCanvasColor(teams.green.textColor, "#ffffff");
      const matchTitleEl = document.querySelector(".board-heading h1");
      const matchTitle =
        (matchTitleEl ? matchTitleEl.textContent : "").trim() || "比赛阵型";
      const now = new Date();
      const pad2 = function (number) {
        return String(number).padStart(2, "0");
      };
      const generatedText =
        "生成时间 " +
        now.getFullYear() +
        "-" +
        pad2(now.getMonth() + 1) +
        "-" +
        pad2(now.getDate()) +
        " " +
        pad2(now.getHours()) +
        ":" +
        pad2(now.getMinutes());

      const measureCanvas = document.createElement("canvas");
      const measureCtx = measureCanvas.getContext("2d");
      if (!measureCtx) {
        throw new Error("无法创建画布");
      }
      const assigned = getAssignedPlayerIds();
      const benchPlayers = allPlayers.filter(function (player) {
        return !assigned.has(player.id);
      });
      let benchText = "备选区：无（全部参赛球员已排入阵容）";
      if (benchPlayers.length) {
        benchText =
          "备选区（" +
          benchPlayers.length +
          " 人）：" +
          benchPlayers
            .map(function (player) {
              return player.number + "号 " + player.name;
            })
            .join("、");
      }
      measureCtx.font = canvasFont(500, 13);
      const benchLines = wrapCanvasLines(measureCtx, benchText, CONTENT_W);
      const benchLineHeight = 21;
      const headerH = 108;
      const teamRowY = headerH + 22;
      const teamRowH = 64;
      const pitchY = teamRowY + teamRowH + 14;
      const benchY = pitchY + PITCH_H + 16;
      const footerY = benchY + benchLines.length * benchLineHeight + 18;
      const totalHeight = Math.ceil(footerY + 42);

      const canvas = document.createElement("canvas");
      canvas.width = WIDTH * SCALE;
      canvas.height = totalHeight * SCALE;
      const ctx = canvas.getContext("2d");
      if (!ctx) {
        throw new Error("无法创建画布");
      }
      ctx.scale(SCALE, SCALE);
      ctx.textBaseline = "alphabetic";
      ctx.textAlign = "left";
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, WIDTH, totalHeight);

      const headerGradient = ctx.createLinearGradient(0, 0, WIDTH, headerH);
      headerGradient.addColorStop(0, "#0b3d2a");
      headerGradient.addColorStop(1, "#14694a");
      ctx.fillStyle = headerGradient;
      ctx.fillRect(0, 0, WIDTH, headerH);
      let brandX = PAD;
      ctx.fillStyle = "#ffffff";
      ctx.font = canvasFont(800, 14);
      ctx.fillText("柏林FC足球俱乐部", brandX, 37);
      brandX += ctx.measureText("柏林FC足球俱乐部").width + 10;
      const dividerWidth = 30;
      const dividerCenterX = brandX + dividerWidth / 2;
      const dividerMidY = 32.5;
      const dividerGradient = ctx.createLinearGradient(
        brandX,
        0,
        brandX + dividerWidth,
        0
      );
      dividerGradient.addColorStop(0, "rgba(255,209,102,0.06)");
      dividerGradient.addColorStop(0.5, "#ffe6a3");
      dividerGradient.addColorStop(1, "rgba(255,209,102,0.06)");
      ctx.fillStyle = dividerGradient;
      ctx.fillRect(brandX, dividerMidY - 1, dividerWidth, 2);
      ctx.save();
      ctx.translate(dividerCenterX, dividerMidY);
      ctx.rotate(Math.PI / 4);
      ctx.fillStyle = "#ffd166";
      ctx.fillRect(-2.6, -2.6, 5.2, 5.2);
      ctx.restore();
      brandX += dividerWidth + 10;
      ctx.fillStyle = "#ffd166";
      ctx.font =
        '800 13px "Songti SC", "STSong", "SimSun", "Noto Serif SC", serif';
      ctx.fillText("战术板", brandX, 37);
      ctx.fillStyle = "#ffffff";
      ctx.font = canvasFont(800, 30);
      ctx.fillText(fitCanvasText(ctx, matchTitle, CONTENT_W - 230), PAD, 79);
      ctx.fillStyle = "rgba(255,255,255,0.78)";
      ctx.font = canvasFont(500, 13);
      ctx.textAlign = "right";
      ctx.fillText(generatedText, WIDTH - PAD, 37);
      ctx.textAlign = "left";

      ctx.beginPath();
      ctx.arc(PAD + 10, teamRowY + 22, 9, 0, Math.PI * 2);
      ctx.fillStyle = redColor;
      ctx.fill();
      ctx.fillStyle = "#14231b";
      ctx.font = canvasFont(800, 20);
      ctx.fillText(names.red, PAD + 28, teamRowY + 29);
      ctx.font = canvasFont(500, 13);
      ctx.fillStyle = "#7b8b81";
      ctx.fillText(
        formationLabel(teams.red.formation) +
          " · " +
          teams.red.count +
          " 人制 · 已排 " +
          Object.keys(lineup.red).length +
          "/" +
          teams.red.count,
        PAD,
        teamRowY + 53
      );

      ctx.textAlign = "right";
      ctx.fillStyle = "#14231b";
      ctx.font = canvasFont(800, 20);
      ctx.fillText(names.green, WIDTH - PAD - 28, teamRowY + 29);
      ctx.beginPath();
      ctx.arc(WIDTH - PAD - 10, teamRowY + 22, 9, 0, Math.PI * 2);
      ctx.fillStyle = greenColor;
      ctx.fill();
      ctx.font = canvasFont(500, 13);
      ctx.fillStyle = "#7b8b81";
      ctx.fillText(
        formationLabel(teams.green.formation) +
          " · " +
          teams.green.count +
          " 人制 · 已排 " +
          Object.keys(lineup.green).length +
          "/" +
          teams.green.count,
        WIDTH - PAD,
        teamRowY + 53
      );
      ctx.textAlign = "center";
      ctx.fillStyle = "#0f5c3f";
      ctx.font = canvasFont(700, 13);
      ctx.fillText("阵型图", WIDTH / 2, teamRowY + 36);
      ctx.textAlign = "left";

      const pitchX = PAD;
      const pitchW = CONTENT_W;
      const pitchTop = pitchY;
      const centerX = pitchX + pitchW / 2;
      const centerY = pitchTop + PITCH_H / 2;

      ctx.save();
      roundRectPath(ctx, pitchX, pitchTop, pitchW, PITCH_H, 20);
      ctx.clip();
      ctx.fillStyle = "#6cc096";
      ctx.fillRect(pitchX, pitchTop, pitchW, PITCH_H);
      const stripes = 12;
      const stripeW = pitchW / stripes;
      for (let index = 0; index < stripes; index += 2) {
        ctx.fillStyle = "#63b78e";
        ctx.fillRect(pitchX + index * stripeW, pitchTop, stripeW, PITCH_H);
      }
      const leftWash = ctx.createLinearGradient(
        pitchX,
        0,
        pitchX + pitchW / 2,
        0
      );
      leftWash.addColorStop(0, hexToRgba(redColor, 0.24));
      leftWash.addColorStop(1, hexToRgba(redColor, 0));
      ctx.fillStyle = leftWash;
      ctx.fillRect(pitchX, pitchTop, pitchW / 2, PITCH_H);
      const rightWash = ctx.createLinearGradient(
        pitchX + pitchW,
        0,
        pitchX + pitchW / 2,
        0
      );
      rightWash.addColorStop(0, hexToRgba(greenColor, 0.24));
      rightWash.addColorStop(1, hexToRgba(greenColor, 0));
      ctx.fillStyle = rightWash;
      ctx.fillRect(pitchX + pitchW / 2, pitchTop, pitchW / 2, PITCH_H);

      ctx.strokeStyle = "rgba(255,255,255,0.78)";
      ctx.lineWidth = 2.5;
      ctx.fillStyle = "rgba(255,255,255,0.82)";
      ctx.beginPath();
      ctx.moveTo(centerX, pitchTop);
      ctx.lineTo(centerX, pitchTop + PITCH_H);
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(centerX, centerY, PITCH_H * 0.132, 0, Math.PI * 2);
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(centerX, centerY, 3, 0, Math.PI * 2);
      ctx.fill();

      const boxW = pitchW * 0.155;
      const boxH = PITCH_H * 0.594;
      const boxY = pitchTop + PITCH_H * 0.203;
      const sixW = pitchW * 0.052;
      const sixH = PITCH_H * 0.27;
      const sixY = pitchTop + PITCH_H * 0.365;
      ctx.strokeRect(pitchX, boxY, boxW, boxH);
      ctx.strokeRect(pitchX + pitchW - boxW, boxY, boxW, boxH);
      ctx.strokeRect(pitchX, sixY, sixW, sixH);
      ctx.strokeRect(pitchX + pitchW - sixW, sixY, sixW, sixH);
      ctx.strokeStyle = "rgba(255,255,255,0.78)";
      const spotOffset = pitchW * 0.1;
      const arcR = PITCH_H * 0.132;
      ctx.beginPath();
      ctx.arc(pitchX + spotOffset, centerY, arcR, -0.9, 0.9);
      ctx.stroke();
      ctx.beginPath();
      ctx.arc(pitchX + pitchW - spotOffset, centerY, arcR, Math.PI - 0.9, Math.PI + 0.9);
      ctx.stroke();

      const drawTag = function (text, color, textColor, isRight) {
        ctx.font = canvasFont(800, 15);
        const w = ctx.measureText(text).width + 34;
        const h = 34;
        const x = isRight ? pitchX + pitchW - 14 - w : pitchX + 14;
        const tagY = pitchTop + 12;
        fillRoundRect(ctx, x, tagY, w, h, 17, color, "rgba(255,255,255,0.4)", 1.5);
        ctx.fillStyle = textColor;
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(text, x + w / 2, tagY + h / 2 + 0.5);
        ctx.textBaseline = "alphabetic";
        ctx.textAlign = "left";
      };
      drawTag(names.red, redColor, redText, false);
      drawTag(names.green, greenColor, greenText, true);
      {
        const timeText =
          "比赛日期 " + (data.matchDate || "") + (matchTime ? " " + matchTime : "");
        ctx.font = canvasFont(800, 13);
        const timeW = ctx.measureText(timeText).width + 28;
        const timeH = 28;
        const timeX = centerX - timeW / 2;
        const timeY = pitchTop + 12;
        fillRoundRect(
          ctx,
          timeX,
          timeY,
          timeW,
          timeH,
          14,
          "rgba(7,32,22,0.74)",
          "rgba(255,255,255,0.3)",
          1
        );
        ctx.fillStyle = "#ffffff";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(timeText, centerX, timeY + timeH / 2 + 0.5);
        ctx.textBaseline = "alphabetic";
        ctx.textAlign = "left";
      }
      ctx.restore();

      const drawCanvasGoal = function (isRight) {
        const goalW = 26;
        const goalH = PITCH_H * 0.19;
        const gx = isRight ? pitchX + pitchW - goalW : pitchX;
        const gy = centerY - goalH / 2;
        ctx.save();
        ctx.shadowColor = "rgba(0,0,0,0.35)";
        ctx.shadowBlur = 10;
        ctx.shadowOffsetY = 4;
        ctx.fillStyle = "rgba(18,66,44,0.62)";
        ctx.fillRect(gx, gy, goalW, goalH);
        ctx.restore();
        ctx.save();
        ctx.beginPath();
        ctx.rect(gx, gy, goalW, goalH);
        ctx.clip();
        ctx.strokeStyle = "rgba(255,255,255,0.55)";
        ctx.lineWidth = 1;
        for (let lx = gx + 6; lx < gx + goalW; lx += 6) {
          ctx.beginPath();
          ctx.moveTo(lx, gy);
          ctx.lineTo(lx, gy + goalH);
          ctx.stroke();
        }
        for (let ly = gy + 7; ly < gy + goalH; ly += 7) {
          ctx.beginPath();
          ctx.moveTo(gx, ly);
          ctx.lineTo(gx + goalW, ly);
          ctx.stroke();
        }
        ctx.restore();
        ctx.strokeStyle = "rgba(255,255,255,0.95)";
        ctx.lineWidth = 3;
        ctx.strokeRect(gx + 1.5, gy + 1.5, goalW - 3, goalH - 3);
        ctx.lineWidth = 4;
        ctx.beginPath();
        if (isRight) {
          ctx.moveTo(gx + 1.5, gy + 1.5);
          ctx.lineTo(gx + 1.5, gy + goalH - 1.5);
        } else {
          ctx.moveTo(gx + goalW - 1.5, gy + 1.5);
          ctx.lineTo(gx + goalW - 1.5, gy + goalH - 1.5);
        }
        ctx.stroke();
      };
      drawCanvasGoal(false);
      drawCanvasGoal(true);

      const drawPitchToken = function (team, cx, cy, player) {
        const color = team === "red" ? redColor : greenColor;
        const textColor = team === "red" ? redText : greenText;
        const discY = cy - 11;

        ctx.save();
        ctx.shadowColor = "rgba(0,0,0,0.38)";
        ctx.shadowBlur = 8;
        ctx.shadowOffsetY = 4;
        ctx.beginPath();
        ctx.arc(cx, discY, 20, 0, Math.PI * 2);
        ctx.fillStyle = color;
        ctx.fill();
        ctx.restore();

        ctx.beginPath();
        ctx.arc(cx, discY, 20, 0, Math.PI * 2);
        ctx.strokeStyle = "rgba(255,255,255,0.95)";
        ctx.lineWidth = 2.5;
        ctx.stroke();

        ctx.fillStyle = textColor;
        ctx.font = canvasFont(800, 15);
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(String(player.number), cx, discY + 1);
        ctx.textBaseline = "alphabetic";

        ctx.font = canvasFont(700, 11);
        const nameText = fitCanvasText(ctx, player.name, 84);
        const nameW = Math.min(92, ctx.measureText(nameText).width + 14);
        const pillY = cy + 11;
        ctx.save();
        ctx.shadowColor = "rgba(0,0,0,0.35)";
        ctx.shadowBlur = 4;
        ctx.shadowOffsetY = 2;
        fillRoundRect(
          ctx,
          cx - nameW / 2,
          pillY,
          nameW,
          18,
          9,
          "rgba(7,32,22,0.82)",
          null,
          0
        );
        ctx.restore();
        ctx.fillStyle = "#ffffff";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(nameText, cx, pillY + 9.5);
        ctx.textBaseline = "alphabetic";
        ctx.textAlign = "left";
      };

      const drawEmptySlot = function (cx, cy, label) {
        const discY = cy - 10;
        ctx.save();
        ctx.setLineDash([4, 4]);
        ctx.beginPath();
        ctx.arc(cx, discY, 18, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(5,35,22,0.25)";
        ctx.fill();
        ctx.strokeStyle = "rgba(255,255,255,0.65)";
        ctx.lineWidth = 2;
        ctx.stroke();
        ctx.restore();
        ctx.fillStyle = "rgba(255,255,255,0.9)";
        ctx.font = canvasFont(500, 16);
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText("+", cx, discY + 1);
        ctx.textBaseline = "alphabetic";
        ctx.font = canvasFont(600, 10.5);
        const text = fitCanvasText(ctx, label, 80);
        const w = ctx.measureText(text).width + 12;
        fillRoundRect(
          ctx,
          cx - w / 2,
          cy + 11,
          w,
          16,
          8,
          "rgba(7,32,22,0.5)",
          null,
          0
        );
        ctx.fillStyle = "rgba(255,255,255,0.9)";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(text, cx, cy + 19.5);
        ctx.textBaseline = "alphabetic";
        ctx.textAlign = "left";
      };

      ["red", "green"].forEach(function (team) {
        if (isFreeMode(team)) {
          Object.keys(lineup[team]).forEach(function (slotKey) {
            const player = players[String(lineup[team][slotKey])];
            if (!player) {
              return;
            }
            const coords =
              freePositions[team][slotKey] || defaultFreeCoord(team, slotKey);
            const cx = pitchX + (coords.x / 100) * pitchW;
            const cy = pitchTop + (coords.y / 100) * PITCH_H;
            drawPitchToken(team, cx, cy, player);
          });
          return;
        }
        teams[team].slots.forEach(function (slot) {
          const cx = pitchX + (slot.x / 100) * pitchW;
          const cy = pitchTop + (slot.y / 100) * PITCH_H;
          const playerId = lineup[team][String(slot.index)];
          const player =
            playerId !== undefined ? players[String(playerId)] : null;
          if (player) {
            drawPitchToken(team, cx, cy, player);
          } else {
            drawEmptySlot(cx, cy, slot.label);
          }
        });
      });

      ctx.font = canvasFont(500, 13);
      ctx.fillStyle = "#55665c";
      ctx.textAlign = "left";
      benchLines.forEach(function (line, index) {
        ctx.fillText(line, PAD, benchY + 14 + index * benchLineHeight);
      });

      ctx.fillStyle = "#dbe5dd";
      ctx.fillRect(PAD, footerY, CONTENT_W, 1);
      ctx.font = canvasFont(600, 12);
      ctx.fillStyle = "#7b8b81";
      ctx.textAlign = "left";
      ctx.fillText("柏林FC足球俱乐部——战术板 · 阵型图", PAD, footerY + 24);
      ctx.font = canvasFont(500, 12);
      ctx.textAlign = "right";
      ctx.fillText(generatedText, WIDTH - PAD, footerY + 24);
      ctx.textAlign = "left";

      return canvas;
    }

    async function handleBoardScreenshot() {
      if (boardScreenshotBusy) {
        return;
      }
      boardScreenshotBusy = true;
      if (boardShotBtn) {
        boardShotBtn.disabled = true;
      }
      try {
        const canvas = buildFormationCanvas();
        const blob = await new Promise(function (resolve) {
          canvas.toBlob(resolve, "image/png");
        });
        if (!blob) {
          throw new Error("无法生成图片");
        }
        const matchTitleEl = document.querySelector(".board-heading h1");
        const safeTitle =
          ((matchTitleEl ? matchTitleEl.textContent : "") || "阵型图")
            .trim()
            .replace(/[\\/:*?"<>|]/g, "_")
            .slice(0, 40) || "阵型图";
        const now = new Date();
        const pad2 = function (number) {
          return String(number).padStart(2, "0");
        };
        const stamp =
          now.getFullYear() +
          pad2(now.getMonth() + 1) +
          pad2(now.getDate()) +
          "_" +
          pad2(now.getHours()) +
          pad2(now.getMinutes()) +
          pad2(now.getSeconds());
        const filename = "阵型图_" + safeTitle + "_" + stamp + ".png";
        const url = URL.createObjectURL(blob);
        const link = document.createElement("a");
        link.href = url;
        link.download = filename;
        link.style.display = "none";
        document.body.appendChild(link);
        link.click();
        link.remove();
        window.setTimeout(function () {
          URL.revokeObjectURL(url);
        }, 2000);
        window.showToast("阵型图片已生成并开始下载。", "success");
      } catch (error) {
        window.showToast("生成阵型图片失败，请重试。", "error");
      } finally {
        boardScreenshotBusy = false;
        if (boardShotBtn) {
          boardShotBtn.disabled = false;
        }
      }
    }

    async function handleAiPredict() {
      if (!aiBtn || !aiModal || !aiModalBody || aiRequestInFlight) {
        return;
      }
      aiRequestInFlight = true;
      aiBtn.disabled = true;
      aiBtn.classList.add("is-loading");

      try {
        const redFilled = Object.keys(lineup.red).length;
        const greenFilled = Object.keys(lineup.green).length;
        const redMissing = Math.max(teams.red.count - redFilled, 0);
        const greenMissing = Math.max(teams.green.count - greenFilled, 0);

        if (redMissing > 0 || greenMissing > 0) {
          const parts = [];
          if (redMissing > 0) {
            parts.push("红队还差 " + redMissing + " 人");
          }
          if (greenMissing > 0) {
            parts.push("绿队还差 " + greenMissing + " 人");
          }
          openAiModal();
          renderAiError(
            "双方阵容必须全部排满才能预测：" +
              parts.join("、") +
              "。请先将球员拖入空位，再点击 AI 预测。",
            { hideRetry: true }
          );
          return;
        }

        openAiModal();
        renderAiLoading();
        await flushSave();

        const response = await fetch(data.predictUrl, {
          method: "POST",
          credentials: "same-origin",
          headers: {
            "Accept": "application/json",
            "X-Requested-With": "XMLHttpRequest",
            "X-CSRFToken": csrfToken,
          },
        });
        let result = null;
        try {
          result = await response.json();
        } catch (error) {
          result = null;
        }
        if (!response.ok || !result || !result.ok) {
          const message =
            result && result.error
              ? result.error
              : "AI 预测暂时不可用（HTTP " +
                response.status +
                "），请稍后重试。";
          renderAiError(message, {
            settingsUrl:
              result && result.settings_url ? result.settings_url : null,
          });
          return;
        }
        renderAiPrediction(result.prediction);
      } catch (error) {
        renderAiError(
          error && error.message ? error.message : "AI 预测失败，请稍后重试。",
          {}
        );
      } finally {
        aiRequestInFlight = false;
        aiBtn.disabled = false;
        aiBtn.classList.remove("is-loading");
      }
    }

    function applyBoardTimeSelection(source) {
      let hour = boardTimeHourSelect ? boardTimeHourSelect.value : "";
      let minute = boardTimeMinuteSelect ? boardTimeMinuteSelect.value : "";
      let nextTime = "";
      if (source === "hour") {
        if (!hour) {
          minute = "";
          nextTime = "";
        } else {
          if (!minute) {
            minute = "00";
          }
          nextTime = hour + ":" + minute;
        }
      } else if (!minute) {
        hour = "";
        nextTime = "";
      } else if (!hour) {
        hour = "00";
        nextTime = "00:" + minute;
      } else {
        nextTime = hour + ":" + minute;
      }
      if (nextTime === matchTime) {
        syncMatchTimeUi();
        return;
      }
      matchTime = nextTime;
      failedSnapshot = null;
      render();
      queueSave();
      window.showToast(
        matchTime
          ? "比赛时间已设置为 " + matchTime + "，球场中场上方已更新。"
          : "已清除比赛时间。",
        "success"
      );
    }
    if (boardTimeHourSelect) {
      boardTimeHourSelect.addEventListener("change", function () {
        applyBoardTimeSelection("hour");
      });
    }
    if (boardTimeMinuteSelect) {
      boardTimeMinuteSelect.addEventListener("change", function () {
        applyBoardTimeSelection("minute");
      });
    }
    if (boardShotBtn) {
      boardShotBtn.addEventListener("click", handleBoardScreenshot);
    }
    if (aiBtn) {
      aiBtn.addEventListener("click", handleAiPredict);
    }
    if (aiModal) {
      aiModal.addEventListener("click", function (event) {
        if (event.target.closest("[data-ai-close]")) {
          closeAiModal();
          return;
        }
        if (event.target.closest("[data-ai-screenshot]")) {
          handleAiScreenshot();
          return;
        }
        if (event.target.closest("[data-ai-retry]")) {
          handleAiPredict();
        }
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
