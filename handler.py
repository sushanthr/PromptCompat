import runpod
import subprocess
import os
import asyncio
import json
import threading
import uuid
import atexit

import websockets

BROWSER_SHELL = os.path.join(os.path.dirname(os.path.abspath(__file__)), "browser_shell.htm")

# browser_launch_command = [
#     "/Applications/Google Chrome Canary.app/Contents/MacOS/Google Chrome Canary",
#     "--headless=new",
#     "--user-data-dir=\"~/headless_chrome_data\"",
#     "--remote-debugging-port=9222",
#     BROWSER_SHELL,
# ]

browser_launch_command = [
    "google-chrome-unstable",
    "--no-sandbox",
    "--headless=new",
    "--use-angle=vulkan",
    "--disable-vulkan-surface",
    "--enable-unsafe-webgpu",
    "--remote-debugging-port=9222",
    "--user-data-dir=/workspace/chrome-profile",
    "--enable-features=OptimizationGuideOnDeviceModel:on_device_model_free_space_mb_required_to_install/1024,Vulkan,OnDeviceModelAllowGpuForTesting",
    BROWSER_SHELL,
]

_ws_client = None
_model_ready = threading.Event()
_pending_jobs: dict = {}
_ws_loop: asyncio.AbstractEventLoop | None = None


async def _ws_handler(websocket):
    global _ws_client
    _ws_client = websocket
    print("[browser] connected")
    try:
        async for raw in websocket:
            msg = json.loads(raw)
            t = msg.get("type")
            if t == "model_status":
                status = msg.get("status", "")
                progress = msg.get("progress")
                prog_str = f" {progress}%" if progress is not None else ""
                print(f"[model] {status}{prog_str}")
            elif t == "model_ready":
                print("[model] ready")
                _model_ready.set()
            elif t == "job_result":
                jid = msg["id"]
                if jid in _pending_jobs:
                    ev, holder = _pending_jobs.pop(jid)
                    holder[0] = msg.get("response")
                    holder[1] = msg.get("error")
                    ev.set()
    except Exception as e:
        print(f"[browser] error: {e}")
    finally:
        _ws_client = None
        print("[browser] disconnected")


async def _start_server():
    async with websockets.serve(_ws_handler, "localhost", 8765):
        await asyncio.Future()


def _run_ws_loop():
    global _ws_loop
    _ws_loop = asyncio.new_event_loop()
    asyncio.set_event_loop(_ws_loop)
    _ws_loop.run_until_complete(_start_server())


def handler(event):
    if _ws_client is None:
        raise RuntimeError("Browser not connected")

    input_data = event['input']
    job_id = str(uuid.uuid4())
    ev = threading.Event()
    holder = [None, None]  # [response, error]
    _pending_jobs[job_id] = (ev, holder)

    payload = json.dumps({
        "type": "job",
        "id": job_id,
        "system_prompt": input_data.get("system_prompt", ""),
        "turns": input_data.get("turns", []),
    })

    asyncio.run_coroutine_threadsafe(_ws_client.send(payload), _ws_loop)
    timed_out = not ev.wait(timeout=120)

    if timed_out:
        _pending_jobs.pop(job_id, None)
        raise RuntimeError("Job timed out after 120s")
    if holder[1]:
        raise RuntimeError(f"Browser error: {holder[1]}")
    return holder[0]


if __name__ == '__main__':
    ws_thread = threading.Thread(target=_run_ws_loop, daemon=True)
    ws_thread.start()

    browser = subprocess.Popen(browser_launch_command)
    atexit.register(browser.terminate)
    print("Waiting for browser model to be ready...")
    _model_ready.wait()
    print("Model ready — starting serverless worker")

    runpod.serverless.start({'handler': handler})
