# Meater Local — Setup Guide

A complete guide to getting Meater Local running, from flashing the ESP32 to adding your first Lovelace card.

---

## Prerequisites

- Home Assistant 2024.1 or newer
- ESPHome addon installed in Home Assistant (or ESPHome on your computer)
- An ESP32 board (any model — ESP32, ESP32-C3, M5Stack Atom, etc.)
- A Meater or Meater+ wireless cooking thermometer
- A USB cable to flash the ESP32 for the first time

---

## Step 1 — Find Your Meater Probe's MAC Address

The ESP32 needs to know your probe's Bluetooth MAC address to connect to it.

**Using a BLE scanner app:**

1. Download **nRF Connect** (iOS/Android) or **LightBlue** (iOS/Android)
2. Enable Bluetooth on your phone
3. Go near your grill/smoker/kitchen — wherever you'll be cooking
4. Open the app and scan for nearby BLE devices
5. Look for a device named **"MEATER"** or **"MEATER+"**
   - If there's no local name, look for devices with no name that have a **temperature service**
6. Note the MAC address — it looks like `B8:1F:5E:1C:42:95`

> **Tip:** If you have the Meater app installed, you can sometimes find the MAC address in the probe's settings within the app.

---

## Step 2 — Flash ESPHome to Your ESP32

### 2a. Copy the ESPHome config

1. In the Home Assistant sidebar, click **ESPHome**
2. Click **+ New Device** → **Continue**
3. Click **Skip** if you have an existing config, or enter a name
4. Copy the contents of **`meater.yaml`** from this repository into the editor
5. Replace the following substitutions:

```yaml
substitutions:
  device_name: meater-kitchen          # A unique slug for this ESP32
  friendly_name: "Meater - Kitchen"   # Shown in HA entity names
  meater_mac_address: "B8:1F:5E:1C:42:95"  # ← Your probe MAC
```

### 2b. Add your WiFi credentials

Create (or edit) `secrets.yaml` in your ESPHome config directory:

```yaml
wifi_ssid: "YourWiFiNetworkName"
wifi_password: "YourWiFiPassword"
```

### 2c. Set an OTA password (optional but recommended)

In `meater.yaml`, find the `ota:` section and set a strong password:

```yaml
ota:
  password: "a_long_random_password"
```

### 2d. Flash!

**First flash (USB):**

1. Connect your ESP32 to your computer via USB
2. In ESPHome, click **Install** → **Plug into the computer's USB port**
3. Select the correct serial port
4. Click **Install**

**Subsequent updates (OTA — wireless):**

1. In ESPHome, click **Install** → **Wireless**
2. The ESP32 will download the new firmware over WiFi

---

## Step 3 — Verify ESPHome Sensors Appear

After the ESP32 boots and connects to WiFi:

1. Open Home Assistant
2. Go to **Settings → Devices & Services → Entities**
3. Search for `meater` or the friendly name you set
4. You should see entities like:
   - `sensor.Meater - Kitchen Tip Temperature` — the internal meat temp
   - `sensor.Meater - Kitchen Ambient Temperature` — grill/smoker temp
   - `sensor.Meater - Kitchen Battery` — probe battery level
   - `sensor.Meater - Kitchen RSSI` — Bluetooth signal strength
   - `text_sensor.Meater - Kitchen Firmware` — probe firmware version

**If temperatures show as `unknown`**: The ESP32 is not connecting to your probe.

Try:
- Moving the ESP32 closer to the Meater probe (BLE range is ~10m line-of-sight)
- Power cycling the Meater probe (remove and reinsert the battery)
- Checking the ESPHome logs (click the device in ESPHome → View logs)

---

## Step 4 — Install Meater Local in Home Assistant

### Option A — Via HACS (recommended)

1. Open HACS in Home Assistant
2. Go to **HACS → Integrations**
3. Click the **⋮** menu → **Custom repositories**
4. Paste: `https://github.com/prestomation/ha-meater-local`
5. Select **Integration** as the category
6. Click **Add**
7. Search for **Meater Local** in HACS → Integrations and click **Download**
8. Restart Home Assistant

### Option B — Manual Install

1. Download the `custom_components/meater_local/` folder from this repository
2. Copy it to your Home Assistant config directory:
   ```
   /config/custom_components/meater_local/
   ```
3. Restart Home Assistant

---

## Step 5 — Add a Probe via the UI

1. Go to **Settings → Devices & Services**
2. Click **+ Add Integration**
3. Search for **Meater Local** and click it
4. Fill in the configuration:

| Field | Description | Example |
|-------|-------------|---------|
| Probe Name | A friendly name for this probe | `Grill` or `Meater 1` |
| Tip Temperature Sensor | The ESPHome tip temp entity | `sensor.meater_grill_tip_temperature` |
| Ambient Temperature Sensor | (Optional) ESPHome ambient entity | `sensor.meater_grill_ambient_temperature` |
| Battery Sensor | (Optional) ESPHome battery entity | `sensor.meater_grill_battery` |
| Target Temperature | Default target temp | `130` (°F for US) |
| Temperature Unit | Your preferred unit | `°F` or `°C` |
| Ambient Alarm Threshold | Emergency ambient limit | `300` °F |

5. Click **Submit**

---

## Step 6 — Add a Lovelace Card

### Option A — Entities Card (built-in, no custom card needed)

```yaml
type: entities
entities:
  - entity: sensor.meater_grill
    name: Cook Status
  - entity: sensor.meater_grill_tip_temperature
    name: Tip Temp
    type: custom:secondary-info-entity-row
    secondary: "{{ states('sensor.meater_grill') }}°"
  - entity: sensor.meater_grill_ambient_temperature
    name: Ambient Temp
  - entity: sensor.meater_grill_battery
    name: Battery
```

### Option B — Custom Meater Card (more visual)

Add `meater-card.js` to your `www/` folder and reference it in `configuration.yaml`:

```yaml
lovelace:
  resources:
    - url: /local/meater-card.js
      type: module
```

Then add the card to any dashboard:

```yaml
type: custom:meater-card
entity: sensor.meater_grill
tip_sensor: sensor.meater_grill_tip_temperature
ambient_sensor: sensor.meater_grill_ambient_temperature
```

---

## Step 7 — Create Automations

### 🔔 Notify when target temperature is reached

```yaml
automation:
  - alias: "Meater — Target Reached"
    trigger:
      platform: event
      event_type: heater_local_target_reached
    action:
      - service: notify.mobile_app_prestons_fold
        data:
          title: "🔥 Done!"
          message: "{{ trigger.event.data.probe_name }} hit {{ trigger.event.data.tip_temperature }}° — rest for 3 minutes"
```

### 🔔 Announce on Alexa when probe is ready

```yaml
automation:
  - alias: "Meater — Alexa Announcement"
    trigger:
      platform: event
      event_type: heater_local_target_reached
    action:
      - service: notify.alexa_media
        data:
          target:
            - media_player.living_room_speakers
          data:
            type: announce
            method: all
          message: "Your {{ trigger.event.data.probe_name }} probe has reached target temperature."
```

### 🌡️ Show signal lights when cooking

See [signal-lights](/prestomation/ha-signal-lights) for a dedicated integration that turns lights into cook progress indicators.

---

## Troubleshooting

### Temperatures show as `unknown` in ESPHome

**Cause:** The ESP32 can't reach the Meater probe over BLE.

**Fixes:**
1. Move the ESP32 closer to the probe — BLE range is ~10m line-of-sight
2. Remove and reinsert the Meater probe battery (hold the button to wake it)
3. Check ESPHome logs — if you see "Connection failed" repeatedly, the MAC address may be wrong
4. Try running a BLE scan with your phone near the probe to confirm it's broadcasting

### Integration doesn't appear after install

1. Restart Home Assistant completely (not just.reload)
2. Check **Settings → System → Logs** for any `meater_local` errors
3. Make sure you have `config_flow: true` in the manifest

### Target temperature events not firing

The state machine only fires events when the tip temperature **reaches or exceeds** the target. If your meat is cooking slowly and the temp hasn't hit the target, no event will fire.

- Make sure the ESPHome sensor is actually updating (watch the temperature value in Developer Tools → States)
- Check that the target temp unit matches the display unit you configured

---

## Next Steps

- Set up multiple probes (see `meater-multi.yaml` for up to N probes on one ESP32)
- Configure a signal light for visual cook progress ([ha-signal-lights](https://github.com/prestomation/ha-signal-lights))
- Add push notifications via the Alexa Media integration
- Browse the [docs/](./) directory for more examples
