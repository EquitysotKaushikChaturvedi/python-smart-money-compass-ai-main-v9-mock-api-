import subprocess
import time
import sys
import os
import signal
import platform

# Global process list for cleanup
processes = []

def signal_handler(sig, frame):
    print("\n[MANAGER] Shutting down all services...")
    for p in processes:
        try:
            if platform.system() == "Windows":
                p.terminate()
            else:
                os.killpg(os.getpgid(p.pid), signal.SIGTERM)
        except:
            pass
    sys.exit(0)

# Register shutdown handler
signal.signal(signal.SIGINT, signal_handler)

def start_service(command, name, cwd=None, is_python=False):
    print(f"[MANAGER] Starting {name}...")
    
    # Adjust for OS (Windows vs Linux)
    if is_python:
        # Use the current python interpreter to avoid venv issues
        cmd_list = [sys.executable] + command.split()
    else:
        cmd_list = command.split()

    try:
        if platform.system() == "Windows":
             p = subprocess.Popen(cmd_list, cwd=cwd, shell=False)
        else:
             # Unix: use process groups for cleaner kill
             p = subprocess.Popen(cmd_list, cwd=cwd, preexec_fn=os.setsid)
             
        processes.append(p)
        print(f"   -> {name} started (PID: {p.pid})")
        return p
    except Exception as e:
        print(f"   -> FAILED to start {name}: {e}")
        return None

def main():
    print("===================================================")
    print("   SMART MONEY COMPASS - PRODUCTION LAUNCHER       ")
    print("===================================================")
    """
File: start_production.py
Purpose: The "Launchpad" (One-Click Start)

What this file does:
1. It is the ONLY file you need to run.
2. It starts the Database (Redis).
3. It starts the Brain (API Server).
4. It starts the Eyes (Live Data Feed).
5. It handles "Ctrl+C" to stop everything cleanly.

Why it exists:
- To replace the old mess of multiple .bat files and manual commands.
- To make running the system easy: "Just run this."
"""
    # 1. Start REDIS
    # On many production systems, Redis runs as a service. 
    # We attempt to start it, but don't fail if it's already running.
    if platform.system() == "Windows":
        # Windows doesn't strictly have redis-server in path usually, assuming user has it or wsl
        # For this specific user request, we try to run the command.
        start_service("redis-server", "Redis Database")
    else:
        # Linux/EC2
        start_service("redis-server", "Redis Database")

    time.sleep(2) # Wait for Redis to warm up

    # 2. Start API SERVER (Uvicorn)
    # Equivalent to: uvicorn app.main:app --host 0.0.0.0 --port 8000
    # We run it as a module to ensure it uses the same python env
    start_service("-m uvicorn app.main:app --host 0.0.0.0 --port 8000", "API Server (Brain)", is_python=True)

    time.sleep(5) # Wait for API to come online

    # 3. Start LIVE DATA SCRIPT
    # Equivalent to: python scripts/binance_ws_test.py
    start_service("scripts/binance_ws_test.py", "Binance Live Data (Eyes)", is_python=True)

    print("\n[MANAGER] All services running. Press Ctrl+C to stop.")
    
    # Monitoring loop
    try:
        while True:
            time.sleep(1)
            # Optional: Check if processes are still alive and restart if needed
            for p in processes:
                if p.poll() is not None:
                     # One of the core services died
                     # checking which one could be complex, for now just log it
                     pass
    except KeyboardInterrupt:
        signal_handler(None, None)

if __name__ == "__main__":
    main()
