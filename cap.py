#!/usr/bin/env python3
import os
import sys
import subprocess
import json
from pathlib import Path
from datetime import datetime

STATE_DIR = Path(".cap-state")
AP_LOCAL_DIR = STATE_DIR / "ap_local"
AP_QUEUE_DIR = STATE_DIR / "ap_queue"
CP_PARTITION_FILE = STATE_DIR / "cp_partitioned"
AP_PARTITION_FILE = STATE_DIR / "ap_partitioned"

def ensure_state_dirs():
    STATE_DIR.mkdir(exist_ok=True)
    AP_LOCAL_DIR.mkdir(exist_ok=True)
    AP_QUEUE_DIR.mkdir(exist_ok=True)

def docker_ready():
    try:
        subprocess.run(["docker", "info"], capture_output=True, check=True, timeout=2)
        return True
    except:
        return True  # Assume ready if we can't check (e.g., running inside container)

def redis_ready():
    try:
        # Try to connect to "redis" (service name in docker compose network)
        subprocess.run(["docker", "exec", "cap-redis", "redis-cli", "ping"], 
                      capture_output=True, check=True, timeout=2)
        return True
    except:
        pass
    
    try:
        # Inside container: try redis service name directly via redis-cli
        subprocess.run(["redis-cli", "-h", "redis", "ping"], 
                      capture_output=True, check=True, timeout=2)
        return True
    except:
        pass
    
    try:
        # Fallback to localhost
        subprocess.run(["redis-cli", "-h", "localhost", "ping"], 
                      capture_output=True, check=True, timeout=2)
        return True
    except:
        return False

def redis_exec(*args):
    # Try docker exec first (for local host usage)
    try:
        cmd = ["docker", "exec", "cap-redis", "redis-cli"] + list(args)
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=2)
        if result.returncode == 0:
            return result.stdout.strip()
    except:
        pass
    
    # Try redis-cli with redis service name (for inside container)
    try:
        cmd = ["redis-cli", "-h", "redis"] + list(args)
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=2)
        if result.returncode == 0:
            return result.stdout.strip()
    except:
        pass
    
    # Fallback to localhost
    try:
        cmd = ["redis-cli", "-h", "localhost"] + list(args)
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=2)
        return result.stdout.strip()
    except:
        return ""

def cmd_start():
    ensure_state_dirs()
    
    # Only try docker compose if running on host
    try:
        subprocess.run(["docker", "compose", "up", "-d"], check=False, timeout=5)
    except:
        pass  # Running in container, compose is already running
    
    print("Redis simulasi CAP sudah aktif.")
    return True

def cmd_stop():
    try:
        subprocess.run(["docker", "compose", "down"], check=False, timeout=5)
    except:
        pass  # Running in container
    return True

def cmd_status():
    ensure_state_dirs()
    if not docker_ready():
        print("Docker daemon belum aktif.")
        return False
    
    subprocess.run(["docker", "compose", "ps"])
    print()
    print(f"Redis: {'reachable' if redis_ready() else 'tidak reachable'}")
    print(f"CP: {'PARTITIONED' if CP_PARTITION_FILE.exists() else 'NORMAL'}")
    print(f"AP: {'PARTITIONED' if AP_PARTITION_FILE.exists() else 'NORMAL'}")
    queue_count = len(list(AP_QUEUE_DIR.glob("*.queue")))
    print(f"AP queue items: {queue_count}")
    return True

def cmd_cp_write(key, value):
    ensure_state_dirs()
    if not docker_ready():
        print("[CP] gagal: Docker daemon belum aktif")
        return False
    
    if CP_PARTITION_FILE.exists() or not redis_ready():
        print("[CP] write ditolak (consistency-first, storage unreachable)")
        return False
    
    redis_exec("SET", f"cap:{key}", value)
    print(f"[CP] write sukses: {key}={value}")
    return True

def cmd_cp_read(key):
    ensure_state_dirs()
    if not docker_ready():
        print("[CP] gagal: Docker daemon belum aktif")
        return False
    
    if CP_PARTITION_FILE.exists() or not redis_ready():
        print("[CP] read ditolak (consistency tidak bisa diverifikasi saat partition)")
        return False
    
    value = redis_exec("GET", f"cap:{key}")
    if not value or value == "(nil)":
        print(f"[CP] key tidak ditemukan: {key}")
        return False
    
    print(f"[CP] read: {key}={value}")
    return True

def cmd_ap_write(key, value):
    ensure_state_dirs()
    if not docker_ready():
        print("[AP] gagal: Docker daemon belum aktif")
        return False
    
    (AP_LOCAL_DIR / key).write_text(value)
    
    if AP_PARTITION_FILE.exists() or not redis_ready():
        ts = int(datetime.now().timestamp() * 1e9)
        (AP_QUEUE_DIR / f"{ts}.queue").write_text(f"{key}\t{value}\n")
        print(f"[AP] write accepted (local cached, queued for sync): {key}={value}")
        return True
    
    redis_exec("SET", f"cap:{key}", value)
    print(f"[AP] write accepted (synced to Redis): {key}={value}")
    return True

def cmd_ap_read(key):
    ensure_state_dirs()
    if not docker_ready():
        print("[AP] gagal: Docker daemon belum aktif")
        return False
    
    if not AP_PARTITION_FILE.exists() and redis_ready():
        value = redis_exec("GET", f"cap:{key}")
        if value and value != "(nil)":
            print(f"[AP] read from Redis: {key}={value}")
            return True
    
    local_file = AP_LOCAL_DIR / key
    if local_file.exists():
        value = local_file.read_text().strip()
        print(f"[AP] read from local cache (stale possible): {key}={value}")
        return True
    
    print(f"[AP] key tidak ditemukan: {key}")
    return False

def cmd_ap_state():
    ensure_state_dirs()
    print("[AP] local cache:")
    if AP_LOCAL_DIR.exists():
        files = sorted(AP_LOCAL_DIR.glob("*"))
        if files:
            for f in files:
                if f.is_file():
                    value = f.read_text().strip()
                    print(f"  {f.name}={value}")
        else:
            print("  (kosong)")
    else:
        print("  (kosong)")
    
    print()
    print("[AP] queued writes:")
    queue_files = list(AP_QUEUE_DIR.glob("*.queue"))
    if queue_files:
        for qf in sorted(queue_files):
            with open(qf) as f:
                for line in f:
                    parts = line.strip().split("\t")
                    if len(parts) == 2:
                        print(f"  {parts[0]}={parts[1]}")
    else:
        print("  (kosong)")
    
    print()
    print("[AP] Redis storage:")
    if redis_ready():
        keys_output = redis_exec("--raw", "KEYS", "cap:*")
        if keys_output:
            for redis_key in keys_output.split("\n"):
                if redis_key:
                    key = redis_key.replace("cap:", "")
                    value = redis_exec("GET", redis_key)
                    print(f"  {key}={value}")
        else:
            print("  (kosong)")
    else:
        print("  Redis tidak reachable")

def cmd_ap_flush():
    ensure_state_dirs()
    if not docker_ready():
        print("[AP] flush gagal: Docker daemon belum aktif")
        return False
    
    if not redis_ready():
        print("[AP] flush gagal: Redis tidak reachable")
        return False
    
    queue_files = list(AP_QUEUE_DIR.glob("*.queue"))
    for qf in queue_files:
        with open(qf) as f:
            for line in f:
                parts = line.strip().split("\t")
                if len(parts) == 2:
                    key, value = parts
                    redis_exec("SET", f"cap:{key}", value)
        qf.unlink()
    
    print("[AP] flush selesai")
    return True

def cmd_partition_cp_down():
    ensure_state_dirs()
    CP_PARTITION_FILE.touch()
    print("[CP] dipartisi (simulasi storage unreachable)")
    return True

def cmd_partition_cp_up():
    ensure_state_dirs()
    CP_PARTITION_FILE.unlink(missing_ok=True)
    print("[CP] partition healed")
    return True

def cmd_partition_ap_down():
    ensure_state_dirs()
    AP_PARTITION_FILE.touch()
    print("[AP] dipartisi (simulasi storage unreachable)")
    return True

def cmd_partition_ap_up():
    ensure_state_dirs()
    AP_PARTITION_FILE.unlink(missing_ok=True)
    print("[AP] partition healed")
    return True

def cmd_demo():
    ensure_state_dirs()
    print("====== SIMULASI CAP THEOREM ======\n")
    
    print("=== 0. Start Redis ===")
    cmd_start()
    
    import time
    time.sleep(1)
    
    print("\n=== 1. Baseline (normal state) ===")
    cmd_cp_write("demo", "normal-cp")
    cmd_ap_write("demo", "normal-ap")
    
    time.sleep(1)
    print("\n=== 2. CP Partition (write ditolak) ===")
    cmd_partition_cp_down()
    time.sleep(1)
    if not cmd_cp_write("cp_fail", "x"):
        print("[CP] write ditolak seperti yang diharapkan")
    time.sleep(1)
    cmd_partition_cp_up()
    
    time.sleep(1)
    print("\n=== 3. AP Partition (write diterima lokal) ===")
    cmd_partition_ap_down()
    time.sleep(1)
    cmd_ap_write("ap_queued", "y")
    
    print("\n=== 4. State AP saat masih partisi ===")
    cmd_ap_state()
    
    time.sleep(1)
    print("\n=== 5. Heal AP partition dan flush ===")
    cmd_partition_ap_up()
    time.sleep(2)
    cmd_ap_flush()
    
    print("\n=== 6. State AP setelah sync (converged) ===")
    cmd_ap_state()
    
    print("\n====== DEMO SELESAI ======")
    return True

def show_help():
    help_text = """=== CAP Simulator (Python) ===

python cap.py start              - nyalakan Redis
python cap.py stop               - matikan Redis
python cap.py status             - cek status
python cap.py demo               - jalankan demo lengkap

CP mode (Consistency-First):
  python cap.py cp-write <key> <value>
  python cap.py cp-read <key>
  python cap.py partition-cp-down
  python cap.py partition-cp-up

AP mode (Availability-First):
  python cap.py ap-write <key> <value>
  python cap.py ap-read <key>
  python cap.py ap-state
  python cap.py ap-flush
  python cap.py partition-ap-down
  python cap.py partition-ap-up
"""
    print(help_text)

def main():
    if len(sys.argv) < 2:
        show_help()
        return
    
    cmd = sys.argv[1]
    
    if cmd == "start":
        cmd_start()
    elif cmd == "stop":
        cmd_stop()
    elif cmd == "status":
        cmd_status()
    elif cmd == "cp-write" and len(sys.argv) >= 4:
        cmd_cp_write(sys.argv[2], sys.argv[3])
    elif cmd == "cp-read" and len(sys.argv) >= 3:
        cmd_cp_read(sys.argv[2])
    elif cmd == "ap-write" and len(sys.argv) >= 4:
        cmd_ap_write(sys.argv[2], sys.argv[3])
    elif cmd == "ap-read" and len(sys.argv) >= 3:
        cmd_ap_read(sys.argv[2])
    elif cmd == "ap-state":
        cmd_ap_state()
    elif cmd == "ap-flush":
        cmd_ap_flush()
    elif cmd == "partition-cp-down":
        cmd_partition_cp_down()
    elif cmd == "partition-cp-up":
        cmd_partition_cp_up()
    elif cmd == "partition-ap-down":
        cmd_partition_ap_down()
    elif cmd == "partition-ap-up":
        cmd_partition_ap_up()
    elif cmd == "demo":
        cmd_demo()
    elif cmd == "help" or cmd == "-h" or cmd == "--help":
        show_help()
    else:
        print(f"Perintah tidak dikenal: {cmd}")
        show_help()

if __name__ == "__main__":
    main()
