# Simulasi CAP Sederhana (Python + Docker)

Simulasi Teorema CAP (Consistency, Availability, Partition Tolerance) menggunakan Redis + Python, semua berjalan di Docker container.

**Struktur**: docker-compose.yml, Dockerfile, cap.py, README.md. Hanya 4 file.

## Setup dan Jalankan

```bash
# Build image
docker compose build

# Start container (Redis + Python app)
docker compose up -d

# Cek container berjalan
docker compose ps
```

## Menjalankan Simulasi

### Demo lengkap CAP
```bash
docker compose exec cap python3 cap.py demo
```

### Cek status
```bash
docker compose exec cap python3 cap.py status
```

### CP Mode (Consistency-First: menolak write saat partition)
```bash
# Write dan read normal
docker compose exec cap python3 cap.py cp-write k1 v1
docker compose exec cap python3 cap.py cp-read k1

# Simulasi partition
docker compose exec cap python3 cap.py partition-cp-down
docker compose exec cap python3 cap.py cp-write x y       # akan ditolak

# Pulihkan
docker compose exec cap python3 cap.py partition-cp-up
docker compose exec cap python3 cap.py cp-read k1
```

### AP Mode (Availability-First: terima write, eventual consistency)
```bash
# Write dan read normal
docker compose exec cap python3 cap.py ap-write k2 v2
docker compose exec cap python3 cap.py ap-read k2

# Lihat state (local cache + Redis + queue)
docker compose exec cap python3 cap.py ap-state

# Simulasi partition
docker compose exec cap python3 cap.py partition-ap-down
docker compose exec cap python3 cap.py ap-write z w       # diterima + queued
docker compose exec cap python3 cap.py ap-state

# Pulihkan dan sinkronkan
docker compose exec cap python3 cap.py partition-ap-up
docker compose exec cap python3 cap.py ap-flush
docker compose exec cap python3 cap.py ap-state           # data sudah konvergen
```

## Semua Perintah Tersedia

```bash
docker compose exec cap python3 cap.py help
```

## Stop Simulasi

```bash
docker compose down
```

## Penjelasan CAP Behavior

- **CP Mode** (Consistency-first): Prioritas konsistensi. Saat partition (tidak bisa kontak Redis), write ditolak. Kesimpulannya: mengorbankan Availability.
  
- **AP Mode** (Availability-first): Prioritas ketersediaan. Saat partition, write diterima lokal + di-queue. Setelah partition pulih, queue di-flush ke Redis dan data konvergen (Eventual Consistency). Kesimpulannya: mengorbankan Consistency sementara.
