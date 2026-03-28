# ESPHome Setup — Flash meater.yaml to Your ESP32

This guide covers flashing the Meater BLE ESPHome configuration to your ESP32 board.

---

## What You Need

| Item | Notes |
|------|-------|
| ESP32 board | Any model works (ESP32, ESP32-C3, ESP32-S3, M5Stack Atom) |
| USB cable | To flash the first time |
| ESPHome | The free Home Assistant addon, or standalone ESPHome |
| WiFi network | 2.4 GHz (ESP32 doesn't support 5 GHz) |

---

## Quick Flash (via Home Assistant ESPHome Addon)

### 1. Open ESPHome in Home Assistant

In your HA sidebar, click **ESPHome**. If you don't have it installed:

1. **Settings → Add-ons → Add-on Store**
2. Search for **ESPHome**
3. Click **Install**

### 2. Add a New Device

1. Click **+ New Device**
2. Enter a name (e.g. `meater-probe`) and click **Next**
3. Select your board type:
   - **ESP32** → Choose "ESP32" as the board
   - **M5Stack Atom** → Choose "M5Stack-ATOM"
   - **ESP32-C3** → Choose "ESP32-C3 DevKitM-1"
4. Click **Next** → **Skip** on the WiFi screen (we'll paste our full config)

### 3. Paste the Configuration

1. Click **Edit** on your new device
2. Delete everything in the editor
3. Paste the entire contents of **`meater.yaml`** from this repository
4. Click **Save**

### 4. Configure Your Specifics

Find and edit the `substitutions:` section at the top:

```yaml
substitutions:
  device_name: meater-kitchen        # A unique slug — no spaces
  friendly_name: "Meater - Kitchen"  # Shown in entity names in HA
  meater_mac_address: "B8:1F:5E:1C:42:95"  # YOUR PROBE'S MAC ADDRESS
```

**Finding your MAC address:**
- See [SETUP.md](../SETUP.md#step-1--find-your-meater-probes-mac-address) for full instructions

### 5. Add WiFi Credentials

Create a file called `secrets.yaml` in the ESPHome config directory (or edit it if it exists):

```yaml
wifi_ssid: "YourNetworkName"
wifi_password: "YourWiFiPassword"
```

### 6. Flash (First Time — USB)

1. Connect your ESP32 to your computer via USB
2. Click **Install** → **Plug into the computer's USB port**
3. Select your ESP32's serial port (it will look like `/dev/ttyUSB0` on Linux, `COM3` on Windows)
4. Click **Install**
5. Wait for the flash to complete (~2 minutes)

### 7. Flash (Updates — OTA Wireless)

After the first flash, you can update wirelessly:

1. Click **Install** → **Wireless**
2. The ESP32 will download and install the new firmware over WiFi
3. No USB cable needed

---

## Standalone ESPHome (No HA Addon)

If you run ESPHome on your computer instead of the Home Assistant addon:

### 1. Install ESPHome

```bash
pip install esphome
```

### 2. Create the Config Directory

```bash
mkdir ~/esphome && cd ~/esphome
cp /path/to/meater.yaml .
cp /path/to/secrets.yaml .
```

### 3. Edit meater.yaml

Set your substitutions (MAC address, device name) as described above.

### 4. Flash

```bash
cd ~/esphome
esphome run meater.yaml
```

ESPHome will prompt you to choose USB or wireless on first flash.

---

## Verify It's Working

After flashing and booting (give it ~30 seconds):

1. Open **Home Assistant**
2. Go to **Settings → Devices & Services → Entities**
3. Search for `meater` or the `friendly_name` you set
4. You should see 4–5 entities:
   - **Tip Temperature** — the meat/internal temp (°C from ESPHome)
   - **Ambient Temperature** — the outside/grill temp (°C)
   - **Battery** — probe battery percentage
   - **RSSI** — Bluetooth signal strength (dBm, more negative = weaker)
   - **Firmware** — text sensor with firmware version

If temperatures show `unknown`:
- → See [SETUP.md](../SETUP.md#troubleshooting)

---

## OTA (Over-The-Air) Update

After the first USB flash, all future updates are wireless:

1. Open ESPHome
2. Click **Install** → **Wireless**
3. ESPHome finds your ESP32 on the network
4. Click **Install** next to the found device

---

## Multi-Probe Setup

For two or more Meater probes, use **`meater-multi.yaml`** instead:

1. Edit the `probe_N_mac` substitutions for each probe's MAC address
2. Flash once with USB
3. All probes' sensors appear in Home Assistant

---

## Board Placement Tips

The ESP32's BLE range is approximately **10 meters line-of-sight**. Keep these in mind:

- Place the ESP32 **in the kitchen or near the cooking area**
- For outdoor smokers/grills, consider a weatherproof ESP32 enclosure or an ESP32 with an external antenna
- The Meater probe needs to be within range of the ESP32, not your phone
- Metal enclosures block BLE — use a plastic or wood enclosure outdoors

### External Antenna ESP32 Boards

If you need more range, use an ESP32 board with an IPEX antenna connector:

| Board | Range |
|-------|-------|
| ESP32-WROOM-UE (U.FL antenna) | ~30m line-of-sight |
| ESP32-C3 with external antenna | ~30m |
| Stock ESP32dev | ~10m |

---

## Customising meater.yaml

### Change the OTA Password

```yaml
ota:
  password: "your_secure_password_here"
```

### Add an API Encryption Key

```yaml
api:
  encryption:
    enabled: true
    key: !secret api_encryption_key
```

Then add to `secrets.yaml`:
```yaml
api_encryption_key: "your_32_byte_encryption_key"
```

### Add a Display (M5Stack, OLED, etc.)

Uncomment the display and font sections at the bottom of `meater.yaml`. The display will show tip and ambient temperatures live.

---

## Troubleshooting

### ESP32 won't connect to WiFi

- Make sure you're using a **2.4 GHz** WiFi network (not 5 GHz)
- Double-check `wifi_ssid` and `wifi_password` in `secrets.yaml`
- Check the ESPHome logs for authentication errors

### ESP32 can't find the Meater probe

- Confirm the MAC address is correct (colons vs colons in the correct case: `AA:BB:CC:DD:EE:FF`)
- Move the ESP32 closer to the probe — BLE range is ~10m
- Remove and reinsert the Meater probe battery
- Run the Meater app briefly to wake the probe before ESPHome tries to connect

### "Connection failed" in ESPHome logs

- The ESP32 is trying to connect but the probe isn't responding
- Try moving the ESP32 closer
- Check the probe battery
- Use a BLE scanner app to confirm the probe is still advertising

### Sensor values are stuck at `unknown`

- This means the BLE connection is established but no data is flowing
- Check the ESPHome log for `BLE Client` — it should say "Connected" after connecting
- If it connects and immediately disconnects, the probe may be going back to sleep
- Try waking the probe (press the button on the Meater probe) right before ESPHome boots
