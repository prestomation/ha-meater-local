# Meater Local

**Local-first Meater BLE probe integration for Home Assistant — no cloud, no phone nearby required.**

Connect a Meater or Meater+ wireless cooking thermometer directly to Home Assistant via an ESP32 running ESPHome. Get real-time temperature readings, cook session tracking, target alerts, and voice announcements — entirely offline.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│  Meater / Meater+ probe  (BLE, ~10m range)                  │
└──────────────────┬──────────────────────────────────────────┘
                   │ BLE GATT connection
                   ▼
┌─────────────────────────────────────────────────────────────┐
│  ESP32 + meater.yaml (ESPHome)                              │
│  • Active BLE connection to probe MAC address               │
│  • Decodes 6-byte temperature packet (custom float16)       │
│  • Publishes: tip temp, ambient temp, battery, RSSI          │
│  → Auto-discovers in Home Assistant via native API           │
└─────────────────────────────────────────────────────────────┘
                   │ Home Assistant entity states
                   ▼
┌─────────────────────────────────────────────────────────────┐
│  ha-meater-local (custom integration)                       │
│  • Wraps ESPHome sensors into a cook session                │
│  • State machine: IDLE → COOKING → RESTING → DONE           │
│  • Dynamic ETA based on temperature rise rate               │
│  • Fires: meater_local_target_reached, _rest_complete, etc.  │
│  • Services: start_cook, stop_cook, set_target              │
│  • Lovelace card (optional)                                  │
└─────────────────────────────────────────────────────────────┘
```

**No cloud. No Meater app. No phone nearby.** The ESP32 acts as a bridge — it connects to the probe over BLE and sends readings directly to Home Assistant over your WiFi.

---

## Features

- ✅ **Local-only** — No internet, no Meater cloud, no phone needed
- ✅ **Real-time temperature** — Tip (internal meat) and ambient (grill/smoker)
- ✅ **Cook session state machine** — IDLE → COOKING → RESTING → DONE
- ✅ **Dynamic ETA** — Estimated time to target based on temperature rise rate
- ✅ **Target reached events** — Fire automations when your meat is done
- ✅ **Rest timer** — Automatic rest period tracking after reaching target
- ✅ **Ambient alarm** — Alert if grill/smoker temp goes dangerously high
- ✅ **Battery monitoring** — Know when to recharge your probe
- ✅ **Multi-probe** — Support for unlimited probes (one ESP32 or several)
- ✅ **°F or °C** — Automatic based on your HA unit system
- ✅ **HACS install** — One-click install via HACS custom repository

---

## What You Need

| Item | Notes |
|------|-------|
| Meater or Meater+ probe | Original Meater works. Meater+ recommended for longer range |
| ESP32 board | Any model: ESP32, ESP32-C3, M5Stack Atom, etc. |
| ESPHome | Free addon in Home Assistant, or standalone |
| Home Assistant | 2024.1+ |
| WiFi network | ESP32 and HA must be on the same network |

---

## Quick Start

1. **Find your probe's MAC address** — Use nRF Connect or LightBlue while near the probe
2. **Flash `meater.yaml` to your ESP32** — Full instructions in [docs/SETUP.md](docs/SETUP.md)
3. **Verify sensors appear** — `sensor.Meater Tip Temperature`, etc. show in HA
4. **Install ha-meater-local** — Via HACS or manually to `custom_components/`
5. **Add via UI** — Settings → Devices → Add Integration → Meater Local
6. **Done!** Start cooking

Full step-by-step: [docs/SETUP.md](docs/SETUP.md)

---

## Installation

### Via HACS (recommended)

```
Repository: https://github.com/prestomation/ha-meater-local
Category: Integration
```

Search for **Meater Local** in HACS → Integrations after adding the repository.

### Manual

```bash
# Copy to your HA custom_components directory
cp -r custom_components/meater_local /config/custom_components/
# Then restart Home Assistant
```

---

## Events (for Automations)

Once configured, these Home Assistant events fire automatically:

| Event | Fires When |
|-------|-----------|
| `meater_local_target_reached` | Tip temp hits target — time to rest |
| `meater_local_rest_started` | Rest period begins |
| `meater_local_rest_complete` | Rest done — eat! |
| `meater_local_cook_started` | A new cook session begins |
| `meater_local_cook_stopped` | Cook was cancelled |

### Automation Example

```yaml
automation:
  - alias: "Meater — Push notification when done"
    trigger:
      platform: event
      event_type: meater_local_target_reached
    action:
      - service: notify.mobile_app_prestons_fold
        data:
          title: "🔥 Done!"
          message: "Your {{ trigger.event.data.probe_name }} probe hit {{ trigger.event.data.tip_temperature }}°"
```

---

## Services

```yaml
# Start a cooking session
service: meater_local.start_cook
data:
  entity_id: sensor.meater_grill
  target_temperature: 130  # in your display unit

# Stop / cancel a session
service: meater_local.stop_cook
data:
  entity_id: sensor.meater_grill

# Change target mid-cook
service: meater_local.set_target_temperature
data:
  entity_id: sensor.meater_grill
  target_temperature: 145
```

---

## Common Doneness Temperatures (°F)

| Doneness | Beef / Lamb | Pork | Poultry |
|----------|-------------|------|---------|
| Rare | 120–130 | — | — |
| Medium Rare | 130–135 | — | — |
| Medium | 140–145 | — | — |
| Medium Well | 150–155 | — | — |
| Well Done | 160+ | — | — |
| Safe (poultry) | — | — | 165 |

*Source: USDA / FDA food safety guidelines*

---

## Supported Probes

| Probe | Tested | Notes |
|-------|--------|-------|
| Meater original | ✅ | BLE only, shorter range (~10m) |
| Meater+ | ✅ | BLE, longer range, same protocol |
| Meater Block | ❓ | Uses different protocol — may work if same GATT UUIDs |

The GATT protocol was reverse-engineered from the Meater app and community research.

---

## Links

- [GitHub Repository](https://github.com/prestomation/ha-meater-local)
- [Setup Guide](docs/SETUP.md)
- [ESPHome Setup](docs/ESPHOME_SETUP.md)
- [HACS Repository](https://github.com/prestomation/ha-meater-local)
- [Issues / Feedback](https://github.com/prestomation/ha-meater-local/issues)

---

## Related Projects

- [R00S/meater-in-local-haos](https://github.com/R00S/meater-in-local-haos) — AI-assisted cooking panel built on top of this integration
- [ATC_MiThermometer](https://github.com/atc1441/ATC_MiThermometer) — Alternative low-cost BLE thermometer with ESPHome support
- [ha-signal-lights](https://github.com/prestomation/ha-signal-lights) — Turn your smart lights into cook progress indicators

---

## Protocol Notes

The Meater probe uses a custom BLE GATT protocol:

| Item | UUID / Value |
|------|-------------|
| Service UUID | `a75cc7fc-c956-488f-ac2a-2dbc08b63a04` |
| Temperature characteristic | `7edda774-045e-4bbf-909b-45d1991a2876` (6 bytes, notify) |
| Battery characteristic | `2adb4877-68d8-4884-bd3c-d83853bf27b8` |
| Temperature encoding | uint16 × 0.0625°C + 0.5°C offset |

See [docs/PROTOCOL.md](docs/PROTOCOL.md) for the full technical specification.

---

## Contributing

Issues and PRs welcome! For major changes, please open an issue first to discuss what you're planning.
