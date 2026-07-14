"""
Gateway Smart Temperature AI Agent - Windows Version
Integrated with OpenClaw + Telegram

Run: python app_openclaw.py
"""
import os
import asyncio
import threading
import time
import subprocess
from collections import deque

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Request
from pydantic import BaseModel

load_dotenv()

# ---- Configuration ----
DEVICE_ID = os.getenv("DEVICE_ID", "esp32-01")
DEVICE_TOKEN = os.getenv("DEVICE_TOKEN", "")
SUHU_KUNING = float(os.getenv("SUHU_KUNING", "40.0"))
SUHU_MERAH = float(os.getenv("SUHU_MERAH", "45.0"))
TELEGRAM_TARGET = os.getenv("TELEGRAM_TARGET", "5170950996")

PERINTAH_VALID = {"buzzer_off", "buzzer_on", "restart"}

app = FastAPI(title="IoT Gateway - Windows")

# ---- Multi-device state ----
devices = {}
command_queues = {}
lock = threading.Lock()


def get_device_state(device_id: str) -> dict:
    if device_id not in devices:
        devices[device_id] = {
            "device_id": device_id,
            "suhu_c": None,
            "kelembapan": None,
            "status_buzzer": "off",
            "level": None,
            "last_seen": 0.0,
        }
    return devices[device_id]


def get_command_queue(device_id: str) -> deque:
    if device_id not in command_queues:
        command_queues[device_id] = deque()
    return command_queues[device_id]


class SensorPayload(BaseModel):
    device_id: str
    suhu_c: float
    kelembapan: float | None = None
    status_buzzer: str = "off"
    level: str | None = None


def level_dari_suhu(suhu: float) -> str:
    if suhu >= SUHU_MERAH:
        return "merah"
    if suhu >= SUHU_KUNING:
        return "kuning"
    return "hijau"


@app.post("/ingest")
async def ingest(payload: SensorPayload, x_device_token: str = Header(default="")):
    """Receive data from ESP32."""
    if DEVICE_TOKEN and x_device_token != DEVICE_TOKEN:
        raise HTTPException(status_code=401, detail="device token salah")

    level_baru = payload.level or level_dari_suhu(payload.suhu_c)

    with lock:
        device_state = get_device_state(payload.device_id)
        device_queue = get_command_queue(payload.device_id)
        
        level_lama = device_state["level"]
        device_state.update(
            suhu_c=payload.suhu_c,
            kelembapan=payload.kelembapan,
            status_buzzer=payload.status_buzzer,
            level=level_baru,
            last_seen=time.time(),
        )
        
        signifikan = (level_baru != level_lama)
        perintah = device_queue.popleft() if device_queue else None

    if signifikan:
        level_emoji = {"hijau": "", "kuning": "", "merah": ""}.get(level_baru, "")
        tg_message = (
            f"{level_emoji} [{payload.device_id}] [{level_baru.upper()}]\n"
            f"Suhu: {payload.suhu_c}°C, Kelembapan: {payload.kelembapan}%"
        )
        
        loop = asyncio.get_running_loop()
        try:
            await loop.run_in_executor(None, lambda: subprocess.run([
                r"C:\Users\Victus\AppData\Roaming\npm\openclaw.cmd", "message", "send",
                "--channel", "telegram",
                "--target", TELEGRAM_TARGET,
                "--message", tg_message
            ], check=True, capture_output=True, timeout=10))
            print(f"[TG] ✓ Sent: {tg_message}")
        except Exception as e:
            print(f"[TG] Failed: {e}")

    return {"ok": True, "command": perintah}


@app.get("/status")
@app.get("/status/{device_id}")
async def status(device_id: str = None):
    with lock:
        if device_id:
            return dict(get_device_state(device_id))
        else:
            return {did: dict(dstate) for did, dstate in devices.items()}


@app.post("/webhook/query")
async def webhook_query(request: Request):
    try:
        body = await request.json()
        message = body.get("message", "").strip()
        
        device_id = DEVICE_ID
        query = message.lstrip("/")
        
        if "@" in query:
            parts = query.split("@", 1)
            query = parts[0].strip()
            device_id = parts[1].strip()
        elif " " in query:
            parts = query.split(None, 1)
            query = parts[0].strip()
            device_id = parts[1].strip()
        
        query = query.lower()
        
        with lock:
            s = dict(get_device_state(device_id))
            device_queue = get_command_queue(device_id)
        
        query = query.replace("-", "_")

        if query in ("buzzer_off", "buzzer off", "mute"):
            with lock:
                device_queue.append("buzzer_off")
            return {"response": f"✅ Perintah matikan buzzer dikirim ke ESP32 [{device_id}]."}
        elif query in ("buzzer_on", "buzzer on", "unmute"):
            with lock:
                device_queue.append("buzzer_on")
            return {"response": f"✅ Perintah nyalakan buzzer dikirim ke ESP32 [{device_id}]."}
        elif query in ("restart", "reboot"):
            with lock:
                device_queue.append("restart")
            return {"response": f"✅ Perintah restart dikirim ke ESP32 [{device_id}]."}
        
        if s["suhu_c"] is None:
            return {"response": f"Belum ada data dari ESP32 [{device_id}]."}
        
        level_emoji = {"hijau": "", "kuning": "", "merah": "🔴"}.get(s["level"], "")
        
        if query in ("suhu", "temperature", "temp"):
            return {
                "response": (
                    f"{level_emoji} *Status Suhu [{device_id}]*\n\n"
                    f"️ Suhu: {s['suhu_c']}°C\n"
                    f"💧 Kelembapan: {s['kelembapan']}%\n"
                    f"📊 Level: {s['level'].upper()}\n"
                    f"🔔 Buzzer: {s['status_buzzer']}"
                )
            }
        elif query in ("buzzer", "buzzer_status"):
            return {"response": f"🔔 Status buzzer [{device_id}]: *{s['status_buzzer'].upper()}*"}
        elif query in ("led", "lampu"):
            return {"response": f"{level_emoji} Status LED [{device_id}]: *{s['level'].upper()}*"}
        elif query in ("devices", "list", "all"):
            with lock:
                device_list = []
                for did, dstate in devices.items():
                    if dstate["suhu_c"] is not None:
                        emoji = {"hijau": "", "kuning": "🟡", "merah": "🔴"}.get(dstate["level"], "⚪")
                        device_list.append(f"{emoji} {did}: {dstate['suhu_c']}°C, {dstate['level'].upper()}")
                
                if device_list:
                    return {"response": "📱 *Connected Devices*\n\n" + "\n".join(device_list)}
                else:
                    return {"response": "Belum ada device yang terhubung."}
        elif query in ("status", "info", "help", "menu"):
            return {
                "response": (
                    f"🏠 *IoT Smart Temperature [{device_id}]*\n\n"
                    f"{level_emoji} Level: {s['level'].upper()}\n"
                    f"🌡️ Suhu: {s['suhu_c']}°C\n"
                    f"💧 Kelembapan: {s['kelembapan']}%\n"
                    f"🔔 Buzzer: {s['status_buzzer']}\n\n"
                    f"_Commands: /suhu, /buzzer, /led, /buzzer_off, /buzzer_on, /restart_\n"
                    f"_Multi-device: /suhu <device_id> or /suhu@<device_id>_\n"
                    f"_List devices: /devices_"
                )
            }
        else:
            return {
                "response": (
                    f"🏠 *IoT Status [{device_id}]*\n"
                    f"{level_emoji} {s['level'].upper()} | {s['suhu_c']}°C | Buzzer: {s['status_buzzer']}\n\n"
                    f"_Ketik /menu untuk lihat commands_"
                )
            }
    except Exception as e:
        return {"response": f"Error: {str(e)}"}


if __name__ == "__main__":
    import uvicorn
    
    print("""
╔═══════════════════════════════════════════════════════════════╗
║   Smart Temperature AI Agent - Windows                        ║
╠═══════════════════════════════════════════════════════════════
║   Telegram:  enabled                                          ║
║   Target:    {target}
║   Device:    {device}
╚═══════════════════════════════════════════════════════════════╝
    """.format(target=TELEGRAM_TARGET, device=DEVICE_ID))
    
    uvicorn.run(app, host=os.getenv("HOST", "0.0.0.0"), port=int(os.getenv("PORT", "8000")))
