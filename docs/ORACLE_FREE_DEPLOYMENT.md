# BriefReady Oracle Cloud Always Free Deployment Guide (₹0 Stack)

> **Architecture**: Oracle Cloud Always Free Ubuntu ARM64 VM (`Ollama` + `qwen3:8b` + `FastAPI/Uvicorn`) + Vercel Hobby (`Next.js` frontend).  
> **Cost**: **₹0/month** (no paid compute, no GPU instances, no managed database, no paid upgrades).

---

## Required Oracle Cloud Always Free VM Specifications

- **Shape**: `VM.Standard.A1.Flex` (**Always Free Eligible** — do **not** select GPU or paid x86 shapes)
- **OCPUs**: `4` Ampere A1 ARM64 OCPUs (maximum Always Free allocation)
- **Memory**: `24 GB` RAM (maximum Always Free allocation)
- **OS Image**: `Canonical Ubuntu 24.04` (or `22.04`) **aarch64 / ARM64**
- **Boot Volume**: `50 GB`–`100 GB` (Always Free includes up to 200 GB total block/boot storage)

### Qwen3:8B Feasibility & Resource Check
- **Observed model size (`qwen3:8b`)**: `8.2B` parameters, `GGUF` (`Q4_K_M`), **`4.87 GB`** on disk (`40,960` max context).
- **RAM usage**: `4.87 GB` weights + KV cache + Ubuntu + FastAPI = **~7–9 GB RAM**, fitting comfortably inside `24 GB` RAM. (Will **not** fit on Oracle's `1 GB` x86 Micro Always Free VM.)
- **CPU inference performance**: Because Ampere A1 has **no GPU**, Ollama runs CPU-only (`llama.cpp` ARM64 NEON). Expect **~4–8 tokens/sec**, meaning a 3-stage `/api/analyze` request typically takes **30–120+ seconds**. Keep `LLM_THINK=false` and `LLM_TIMEOUT=120` (or `180`).
- **Smaller fallback option (requires approval before changing config)**: `qwen3:4b` (`~2.5 GB` GGUF) runs faster on CPU if lower latency is needed, with reduced extraction/quote accuracy compared to `qwen3:8b`.

---

## 1. Oracle Ubuntu ARM64 VM Setup (OCI Console)
1. Sign in to Oracle Cloud Infrastructure (OCI) -> **Compute > Instances > Create Instance**.
2. Choose **Canonical Ubuntu 24.04 (aarch64)** and **Shape > Ampere > `VM.Standard.A1.Flex`** (`4 OCPUs`, `24 GB` RAM, verify **Always Free-eligible** badge).
3. Download or paste your SSH public key (`.pub`).
4. Ensure **Assign a public IPv4 address** is enabled.
5. **Do not** enable auto-scaling or paid-tier upgrades.

---

## 2. SSH Connection
Replace `<SSH_PRIVATE_KEY_PATH>` and `<VM_PUBLIC_IP>` with your actual key path and VM IP:
```bash
chmod 600 <SSH_PRIVATE_KEY_PATH>
ssh -i <SSH_PRIVATE_KEY_PATH> ubuntu@<VM_PUBLIC_IP>
```

---

## 3. System Dependency Installation
```bash
sudo apt-get update && sudo apt-get upgrade -y
sudo apt-get install -y git curl python3 python3-venv python3-pip ufw
```

---

## 4. Ollama Installation (ARM64)
Ollama natively supports `linux/arm64`:
```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama --version
```
Verify Ollama binds **only** to localhost (`127.0.0.1:11434`) so port `11434` is never exposed publicly:
```bash
sudo systemctl show ollama -p Environment
```
*(Default `ollama.service` binds `127.0.0.1:11434`. Do not set `OLLAMA_HOST=0.0.0.0`.)*

---

## 5. Model Download (`qwen3:8b`)
```bash
ollama pull qwen3:8b
ollama list
```

---

## 6. Backend Setup & Virtual Environment
Replace `<REPO_URL>` with your repository URL:
```bash
sudo mkdir -p /opt/briefready
sudo chown -R ubuntu:ubuntu /opt/briefready
git clone <REPO_URL> /opt/briefready
cd /opt/briefready/backend

python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

---

## 7. Environment Variable Configuration (`backend/.env`)
Create `/opt/briefready/backend/.env` (never commit `.env` to Git):
```env
APP_ENV=production
LLM_PROVIDER=ollama
LLM_BASE_URL=http://127.0.0.1:11434
LLM_MODEL=qwen3:8b
ALLOW_LOCAL_LLM_IN_PRODUCTION=true
LLM_TIMEOUT=180
LLM_TEMPERATURE=0
LLM_THINK=false
LLM_MAX_RETRIES=2
LLM_RETRY_BACKOFF_SECONDS=1.0
QUESTION_LLM_PHRASING_ENABLED=false
MAX_INPUT_CHARS=5000
MAX_CLIENT_ANSWERS=20
MAX_CLIENT_ANSWER_CHARS=2000
MAX_TOTAL_CLIENT_ANSWER_CHARS=10000
ALLOWED_ORIGINS=https://<YOUR_VERCEL_DOMAIN>
```
> Note: `ALLOW_LOCAL_LLM_IN_PRODUCTION=true` is required so `validate_production_config()` permits same-VM `127.0.0.1:11434` while still strictly enforcing `ALLOWED_ORIGINS`.

---

## 8. Systemd Services (Ollama & FastAPI)
Ensure Ollama is enabled:
```bash
sudo systemctl enable --now ollama
```

Create `/etc/systemd/system/briefready-backend.service`:
```ini
[Unit]
Description=BriefReady FastAPI Backend
After=network.target ollama.service
Wants=ollama.service

[Service]
Type=simple
User=ubuntu
Group=ubuntu
WorkingDirectory=/opt/briefready/backend
EnvironmentFile=/opt/briefready/backend/.env
ExecStart=/opt/briefready/backend/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Enable and start the backend:
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now briefready-backend
sudo systemctl status briefready-backend
```

---

## 9. Firewall & Security Configuration (Never Expose Ollama `11434`)
1. **OS Firewall (`ufw`)**:
   ```bash
   sudo ufw default deny incoming
   sudo ufw default allow outgoing
   sudo ufw allow from <YOUR_HOME_PUBLIC_IP>/32 to any port 22 proto tcp
   sudo ufw allow 80/tcp
   sudo ufw allow 443/tcp
   # Only open 8000 if testing directly without a reverse proxy:
   # sudo ufw allow 8000/tcp
   sudo ufw deny 11434/tcp
   sudo ufw enable
   sudo ufw status verbose
   ```
2. **OCI VCN Security List**:
   - Allow **TCP 22** only from `<YOUR_HOME_PUBLIC_IP>/32`.
   - Allow **TCP 80 & 443** (for free Caddy HTTPS reverse proxy to `127.0.0.1:8000` — required so Vercel's `https://` frontend avoids browser Mixed Content blocks!).
   - **Never** add an ingress rule for **TCP `11434`**.

### Free HTTPS Reverse Proxy for Vercel (Caddy, ₹0)
Install Caddy (`sudo apt-get install -y caddy`) and set `/etc/caddy/Caddyfile` using a free domain (e.g., `<SUBDOMAIN>.duckdns.org` or `<VM_IP>.sslip.io`):
```caddyfile
<YOUR_API_DOMAIN> {
    reverse_proxy 127.0.0.1:8000
}
```
```bash
sudo systemctl reload caddy
```

---

## 10. Backend Health Verification
On the VM:
```bash
curl -s http://127.0.0.1:8000/health
# Expected: {"status":"ok"}
```
From outside (HTTPS via Caddy):
```bash
curl -s https://<YOUR_API_DOMAIN>/health
```

---

## 11. Vercel Hobby Frontend Deployment
1. Import `<REPO_URL>` in Vercel (Hobby plan, ₹0).
2. Set **Root Directory** to `frontend`.
3. Keep **Framework Preset**: `Next.js`, **Install Command**: `npm install`, **Build Command**: `npm run build`.
4. Add **Environment Variable** (no LLM secrets!):
   - `NEXT_PUBLIC_API_BASE_URL` = `https://<YOUR_API_DOMAIN>`
5. Deploy and note the assigned `https://<YOUR_VERCEL_DOMAIN>` URL.

---

## 12. CORS Configuration
Update `/opt/briefready/backend/.env` on the Oracle VM so `ALLOWED_ORIGINS` matches your exact Vercel URL (no `*`, no trailing slash):
```env
ALLOWED_ORIGINS=https://<YOUR_VERCEL_DOMAIN>
```
Restart backend:
```bash
sudo systemctl restart briefready-backend
```

---

## 13. End-to-End Verification
1. Test CORS preflight:
   ```bash
   curl -i -X OPTIONS https://<YOUR_API_DOMAIN>/api/analyze \
     -H "Origin: https://<YOUR_VERCEL_DOMAIN>" \
     -H "Access-Control-Request-Method: POST" \
     -H "Access-Control-Request-Headers: Content-Type"
   ```
   Confirm `200 OK` and `access-control-allow-origin: https://<YOUR_VERCEL_DOMAIN>`.
2. Open `https://<YOUR_VERCEL_DOMAIN>/workspace`, enter a website project description, click **Analyze My Project**, review findings, answer a clarification question, click **Submit Answers**, and export the final brief.

---

## Oracle Always Free Limits & Reclamation Risks
- **Always Free Limits**: 4 Ampere A1 OCPUs + 24 GB RAM total across A1 instances, 200 GB block/boot storage, 10 TB/month outbound data transfer.
- **ARM64 Capacity ("Out of capacity" errors)**: Free-tier `VM.Standard.A1.Flex` capacity in popular OCI regions can temporarily be exhausted during creation; creating a smaller A1 shape (or retrying in your home region) may be needed.
- **Idle Instance Reclamation**: Oracle may reclaim Always Free compute instances if CPU/memory/network utilization stays **below 20% over a 7-day window** (at the 95th percentile). Keep backups of `.env` and code in Git so the VM can be recreated cleanly if ever reclaimed.
