# IoT Gateway - Windows Setup Guide

## Quick Start (5 Minutes)

### 1. Install Python Dependencies
```powershell
cd $env:USERPROFILE\Documents\projectIoTMalaysia\gateway
python -m venv .venv
.venv\Scripts\Activate
pip install -r requirements.txt
```

### 2. Configure .env
Edit `.env` and update:
- `WHATSAPP_TARGET`: Your WhatsApp number (e.g., 6283106576510)
- `DEVICE_ID`: Your ESP32 device ID
- `DEVICE_TOKEN`: Security token (must match ESP32)

### 3. Start Gateway
```powershell
.venv\Scripts\Activate
python app_openclaw.py
```

Gateway will start on http://0.0.0.0:8000

### 4. Test Gateway
Open new PowerShell:
```powershell
curl http://localhost:8000/status
```

### 5. Configure ESP32
Update `config.h` with your Windows IP:
```cpp
#define GATEWAY_URL "http://<YOUR_WINDOWS_IP>:8000/ingest"
```

Find your IP:
```powershell
ipconfig | Select-String "IPv4"
```

### 6. Test WhatsApp Commands
From WhatsApp, send:
- `/suhu` - Temperature status
- `/led` - LED status
- `/buzzer` - Buzzer status
- `/devices` - List all devices
- `/menu` - Show all commands

## WhatsApp Commands

| Command | Description |
|---------|-------------|
| `/suhu` | Check temperature |
| `/suhu esp32-01` | Specific device |
| `/suhu@esp32-01` | Alternative syntax |
| `/buzzer` | Buzzer status |
| `/led` | LED status |
| `/buzzer_on` | Turn on buzzer |
| `/buzzer_off` | Turn off buzzer |
| `/restart` | Restart ESP32 |
| `/devices` | List all devices |
| `/menu` | Show help |

## Architecture

```
ESP32 (DHT11 Sensor)
    ↓ HTTP POST every 5 seconds
Python Gateway (Port 8000)
    ↓ Calls OpenClaw CLI
OpenClaw (Port 18789)
    ↓ WhatsApp Web API
Your Phone (WhatsApp)
```

## Troubleshooting

### Gateway won't start
```powershell
.venv\Scripts\Activate
pip install -r requirements.txt
python app_openclaw.py
```

### WhatsApp not sending
```powershell
openclaw channels status
openclaw gateway restart
```

### ESP32 not connecting
- Check Windows firewall
- Verify IP address: `ipconfig`
- Check ESP32 config.h

## Files

- `app_openclaw.py` - Main gateway application
- `.env` - Configuration file
- `requirements.txt` - Python dependencies
- `README.md` - This file
