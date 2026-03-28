/**
 * Meater Local — Custom Lovelace Card
 *
 * A visual cook status card showing:
 *   - Cook state (IDLE / COOKING / RESTING / DONE)
 *   - Current tip temperature (large)
 *   - Target temperature
 *   - Ambient temperature
 *   - Progress bar (tip temp vs target)
 *   - Time cooking / ETA
 *
 * Installation:
 *   1. Save this file to /config/www/meater-card.js
 *   2. Add to configuration.yaml:
 *        lovelace:
 *          resources:
 *            - url: /local/meater-card.js
 *              type: module
 *   3. Reload Looveace (or restart HA)
 *   4. Add card to any dashboard via "Use Card" → "Custom: Meater Card"
 */

class MeaterCard extends HTMLElement {
  constructor() {
    super();
    this._hass = null;
    this._entity = null;
    this._tipEntity = null;
    this._ambientEntity = null;
    this._unsubs = [];
    this._debounceTimer = null;
  }

  static getConfigType() { return "module"; }

  static getStubConfig() {
    return { entity: "sensor.meater_kitchen", type: "custom:meater-card" };
  }

  setConfig(config) {
    if (!config.entity) throw new Error("entity is required");
    this._entityId = config.entity;
    this._tipEntityId = config.tip_sensor || this._deriveTipSensor(config.entity);
    this._ambientEntityId = config.ambient_sensor || this._deriveAmbientSensor(config.entity);
    this._targetTemp = config.target_temp;
  }

  _deriveTipSensor(entityId) {
    // If the entity IS the tip sensor, return it.
    // Otherwise assume entity is the cook sensor and derive tip/ambient from it.
    if (entityId.includes("tip") || entityId.includes("_meater_")) {
      return entityId;
    }
    // sensor.meater_kitchen → sensor.meater_kitchen_tip_temperature
    return entityId.replace("sensor.", "sensor.") + "_tip_temperature";
  }

  _deriveAmbientSensor(entityId) {
    if (entityId.includes("ambient")) return entityId;
    return entityId.replace("sensor.", "sensor.") + "_ambient_temperature";
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._entity) {
      this._subscribe();
    }
    this._render();
  }

  _getEntity(entityId) {
    if (!entityId || !this._hass) return null;
    return this._hass.states[entityId] || null;
  }

  _subscribe() {
    if (!this._hass) return;
    // Re-render on any state change
    const conn = this._hass.connection;
    if (!conn) return;

    // Subscribe to entity updates
    const sub = conn.subscribeEvents(
      (ev) => {
        if (ev.data?.entity_id === this._entityId ||
            ev.data?.entity_id === this._tipEntityId ||
            ev.data?.entity_id === this._ambientEntityId) {
          this._render();
        }
      },
      "state_changed"
    );
    this._unsubs.push(() => conn.subscribeEvents);
  }

  _getCookState() {
    const s = this._getEntity(this._entityId);
    if (!s) return { state: "unavailable", attrs: {} };
    return { state: s.state, attrs: s.attributes || {} };
  }

  _getTemp(entityId) {
    const s = this._getEntity(entityId);
    if (!s || s.state === "unavailable" || s.state === "unknown") return null;
    const val = parseFloat(s.state);
    return isNaN(val) ? null : val;
  }

  _formatTemp(val, unit) {
    if (val === null || val === undefined) return "—";
    return `${Math.round(val)}°${unit || "F"}`;
  }

  _getUnit(attrs) {
    return attrs.temperature_unit || "°F";
  }

  _getProgress(target, current) {
    if (!target || !current || target === 0) return 0;
    const pct = Math.min(100, Math.max(0, (current / target) * 100));
    return Math.round(pct);
  }

  _formatDuration(seconds) {
    if (!seconds && seconds !== 0) return "—";
    const s = Math.abs(Math.round(seconds));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const sec = s % 60;
    if (h > 0) return `${h}h ${m}m`;
    if (m > 0) return `${m}m ${sec}s`;
    return `${sec}s`;
  }

  _getStateColor(state) {
    switch (state) {
      case "idle":       return "#4A90D9";   // blue
      case "cooking":    return "#F5A623";   // orange
      case "resting":    return "#7ED321";   // green
      case "done":       return "#7ED321";   // green
      default:           return "#9B9B9B";    // grey
    }
  }

  _render() {
    if (!this._hass) return;

    const { state: cookState, attrs } = this._getCookState();
    const tip = this._getTemp(this._tipEntityId);
    const ambient = this._getTemp(this._ambientEntityId);
    const unit = this._getUnit(attrs);
    const target = attrs.target_temperature || this._targetTemp || 0;
    const peak = attrs.peak_temperature;
    const timeCooking = attrs.time_cooking;
    const timeRemaining = attrs.time_remaining;
    const battery = attrs.battery;

    const progress = this._getProgress(target, tip);
    const stateColor = this._getStateColor(cookState);
    const isActive = cookState === "cooking" || cookState === "resting";

    this.innerHTML = `
      <style>
        :host {
          display: block;
          font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
          --mc-blue:   #4A90D9;
          --mc-orange: #F5A623;
          --mc-green:  #7ED321;
          --mc-grey:   #9B9B9B;
        }
        .card {
          background: var(--card-background-color, #fff);
          border-radius: 16px;
          padding: 20px;
          box-shadow: 0 2px 8px rgba(0,0,0,0.12);
          border: 1px solid var(--border-color, #e0e0e0);
        }
        .card-header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          margin-bottom: 16px;
        }
        .probe-name {
          font-size: 14px;
          font-weight: 600;
          color: var(--primary-text-color, #333);
        }
        .cook-state {
          font-size: 12px;
          font-weight: 700;
          text-transform: uppercase;
          letter-spacing: 0.08em;
          padding: 4px 10px;
          border-radius: 20px;
          color: #fff;
          background: ${stateColor};
        }
        .temp-row {
          display: flex;
          align-items: flex-end;
          gap: 24px;
          margin-bottom: 12px;
        }
        .tip-block {
          flex: 1;
        }
        .tip-label {
          font-size: 11px;
          text-transform: uppercase;
          letter-spacing: 0.06em;
          color: var(--secondary-text-color, #888);
          margin-bottom: 2px;
        }
        .tip-temp {
          font-size: 52px;
          font-weight: 300;
          line-height: 1;
          color: var(--primary-text-color, #111);
        }
        .tip-temp .unit {
          font-size: 22px;
          vertical-align: super;
        }
        .side-block {
          text-align: right;
        }
        .side-label {
          font-size: 11px;
          text-transform: uppercase;
          letter-spacing: 0.06em;
          color: var(--secondary-text-color, #888);
          margin-bottom: 2px;
        }
        .side-value {
          font-size: 20px;
          font-weight: 400;
          color: var(--primary-text-color, #333);
          line-height: 1.2;
        }
        .progress-bar-bg {
          height: 8px;
          background: var(--track-color, #e8e8e8);
          border-radius: 4px;
          overflow: hidden;
          margin-bottom: 12px;
        }
        .progress-bar-fill {
          height: 100%;
          background: ${stateColor};
          border-radius: 4px;
          transition: width 0.6s ease;
        }
        .meta-row {
          display: flex;
          gap: 16px;
          flex-wrap: wrap;
        }
        .meta-chip {
          display: flex;
          align-items: center;
          gap: 6px;
          background: var(--chip-background, #f0f4f8);
          padding: 6px 12px;
          border-radius: 20px;
          font-size: 13px;
          color: var(--primary-text-color, #333);
        }
        .meta-chip .icon {
          font-size: 14px;
        }
        .meta-chip .label {
          color: var(--secondary-text-color, #888);
          font-size: 11px;
          text-transform: uppercase;
          letter-spacing: 0.04em;
        }
        .battery-icon {
          font-size: 16px;
        }
      </style>

      <div class="card">
        <div class="card-header">
          <span class="probe-name">${attrs.probe_name || this._entityId}</span>
          <span class="cook-state">${cookState || "unavailable"}</span>
        </div>

        <div class="temp-row">
          <div class="tip-block">
            <div class="tip-label">Tip Temperature</div>
            <div class="tip-temp">
              ${tip !== null ? Math.round(tip) : "—"}<span class="unit">${unit}</span>
            </div>
          </div>
          <div class="side-block">
            <div class="side-label">Target</div>
            <div class="side-value">${target ? Math.round(target) + unit : "—"}</div>
            ${peak ? `<div class="side-label" style="margin-top:6px">Peak</div>
            <div class="side-value">${Math.round(peak)}${unit}</div>` : ""}
          </div>
        </div>

        <div class="progress-bar-bg">
          <div class="progress-bar-fill" style="width: ${progress}%"></div>
        </div>

        <div class="meta-row">
          <div class="meta-chip">
            <span class="icon">🌡️</span>
            <span>
              <span class="label">Ambient</span><br>
              ${this._formatTemp(ambient, unit)}
            </span>
          </div>
          ${isActive ? `
          <div class="meta-chip">
            <span class="icon">⏱️</span>
            <span>
              <span class="label">Elapsed</span><br>
              ${this._formatDuration(timeCooking)}
            </span>
          </div>
          ` : ""}
          ${isActive && timeRemaining !== null ? `
          <div class="meta-chip">
            <span class="icon">⏳</span>
            <span>
              <span class="label">ETA</span><br>
              ${this._formatDuration(timeRemaining)}
            </span>
          </div>
          ` : ""}
          ${battery !== null && battery !== undefined ? `
          <div class="meta-chip">
            <span class="icon battery-icon">${this._getBatteryIcon(battery)}</span>
            <span>
              <span class="label">Battery</span><br>
              ${Math.round(battery)}%
            </span>
          </div>
          ` : ""}
        </div>
      </div>
    `;
  }

  _getBatteryIcon(level) {
    if (level === null || level === undefined) return "🔋";
    if (level >= 75) return "🔋";
    if (level >= 40) return "🪫";
    if (level >= 15) return "🪫";
    return "⚠️";
  }

  disconnectedCallback() {
    this._unsubs.forEach(fn => { try { fn(); } catch(e) {} });
    this._unsubs = [];
  }
}

customElements.define("meater-card", MeaterCard);
