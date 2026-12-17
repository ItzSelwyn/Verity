# Deploying Verity on Oracle Cloud Free Tier (ARM64) + Docker + Cloudflare Pages

This guide walks step-by-step through deploying **Verity** in production at **zero hosting cost**:

- **Frontend (React + Vite)** -> **Cloudflare Pages** (e.g., `https://verity.yourdomain.com`)
- **Backend (FastAPI + ChromaDB + SQLite + SentenceTransformers)** -> **Docker** on an **Oracle Cloud Always Free ARM64 VM (`VM.Standard.A1.Flex`, up to 4 OCPUs / 24 GB RAM)**
- **HTTPS & Reverse Proxy** -> **Cloudflare Tunnel (`cloudflared`)** (e.g., `https://verity-api.yourdomain.com`), requiring **zero open inbound HTTP/HTTPS firewall ports** on your VM.

---

## Architecture Overview

```text
User Browser
  │
  ├──► https://verity.yourdomain.com       (Cloudflare Pages - React SPA)
  │         │
  │         │ API calls via VITE_API_BASE_URL
  │         ▼
  └──► https://verity-api.yourdomain.com   (Cloudflare Edge HTTPS)
            │
            │ Encrypted outbound tunnel (no public ports opened on VM)
            ▼
       [Oracle Cloud ARM64 VM]
         ├── cloudflared container (verity-cloudflared)
         │       │ http://verity-backend:8000 (Docker bridge: verity_net)
         │       ▼
         └── verity-backend container (FastAPI + Uvicorn + PyTorch CPU + ChromaDB)
                 │
                 └── Docker volume: verity_data (/app/persist)
                       ├── /app/persist/db/verity.db
                       └── /app/persist/vector_db/
```

---

## Files Prepared in This Repository

- `backend/Dockerfile` — Multi-arch (`arm64` / `amd64`) Python 3.11 image with CPU-only PyTorch and pre-cached `sentence-transformers/all-MiniLM-L6-v2` weights.
- `backend/docker-entrypoint.sh` — Ensures `/app/persist/db` and `/app/persist/vector_db` exist, populates ChromaDB automatically on first boot when empty (`AUTO_INGEST_KB=true`), and launches Uvicorn.
- `backend/.dockerignore` — Excludes local virtual environments, caches, and dev `.db` files from Docker builds.
- `docker-compose.yml` — Runs `verity-backend` and `cloudflared` together with the persistent `verity_data` volume.
- `.env.deploy.example` — Production environment template (copy to `.env` on the server).
- `backend/app/core/config.py`, `backend/app/main.py`, `backend/app/core/database.py` — Adds `CORS_ORIGINS` env configuration and automatic SQLite directory creation.
- **Cloudflare Pages Native SPA Routing** — Because `frontend/dist` has no `404.html`, Cloudflare Pages automatically serves `index.html` for client routes (`/batch`, `/history`, `/dashboard`) without needing a `_redirects` file.

---

## Step 1: Push Your Changes to GitHub

Commit and push the deployment files from your local machine so both Oracle Cloud and Cloudflare Pages can pull them:

```bash
git status
git add .
git commit -m "Prepare Verity for Oracle Cloud Docker + Cloudflare deployment"
git push origin main
```

---

## Step 2: Provision the Oracle Cloud Free Tier ARM64 VM

1. Sign in to the **Oracle Cloud Console** ([cloud.oracle.com](https://cloud.oracle.com)).
2. Open the navigation menu -> **Compute** -> **Instances** -> **Create instance**.
3. Configure the instance:
   - **Name**: `verity-server`
   - **Placement**: Keep default availability domain (try switching AD if you hit capacity errors).
   - **Image and shape**:
     - Click **Change image** -> select **Canonical Ubuntu** -> **Ubuntu 24.04 Minimal aarch64** (or **Ubuntu 22.04 Minimal aarch64**). Ensure **aarch64** is selected.
     - Click **Change shape** -> **Ampere** -> **`VM.Standard.A1.Flex`**.
     - Slide to **4 OCPUs** and **24 GB RAM** (or **2 OCPUs / 12 GB RAM** if keeping quota free for a second VM; Verity comfortably runs on 2–4 OCPUs and 12–24 GB RAM, while PyTorch + MiniLM needs ~1.5–2.5 GB RAM).
   - **Networking**: Keep default VCN and public subnet, with **Assign a public IPv4 address** enabled (only needed for SSH + outbound internet).
   - **Add SSH keys**: Choose **Generate a key pair for me** and download both the **Private Key (`.key`)** and **Public Key** to a safe folder (e.g., `C:\Users\<you>\.ssh\oracle-verity.key`).
   - **Boot volume**: **100 GB** (Always Free includes up to 200 GB total block/boot storage).
4. Click **Create** and wait ~1–2 minutes until status changes to **Running**. Copy the **Public IP address**.

> [!TIP]
> **If Oracle shows "Out of host capacity" for `VM.Standard.A1.Flex`**:
> 1. Try selecting a different Availability Domain (AD-1, AD-2, AD-3).
> 2. If capacity stays full in your home region, upgrading your account to **Pay-As-You-Go (PAYG)** unlocks priority allocation while **remaining \$0/month** as long as you stay strictly within Always Free limits (`VM.Standard.A1.Flex` <= 4 OCPUs, <= 24 GB RAM, <= 200 GB boot volume total). Set a \$1 budget alert for peace of mind.

---

## Step 3: SSH Into the VM and Install Docker

From PowerShell or Windows Terminal on your PC:

```powershell
# Restrict key permissions on Windows if SSH complains, or connect directly:
ssh -i "$env:USERPROFILE\.ssh\oracle-verity.key" ubuntu@<YOUR_ORACLE_PUBLIC_IP>
```

Once logged into the Ubuntu VM, run:

```bash
# 1. Update packages and install Docker Engine + Docker Compose plugin
sudo apt-get update && sudo apt-get upgrade -y
curl -fsSL https://get.docker.com | sudo sh

# 2. Allow the ubuntu user to run docker without sudo
sudo usermod -aG docker ubuntu

# 3. Enable Docker on boot
sudo systemctl enable docker
```

Log out (`exit`) and SSH back in so the `docker` group takes effect, then verify:

```bash
docker --version
docker compose version
uname -m   # Should print: aarch64
```

> [!NOTE]
> **Firewall note**: You do **NOT** need to open ports `80`, `443`, or `8000` in Oracle Cloud Security Lists or Ubuntu `iptables`/`ufw`. Cloudflare Tunnel connects outbound over HTTPS (`443`) from inside Docker.

---

## Step 4: Create the Cloudflare Tunnel

1. Log in to [Cloudflare Zero Trust](https://one.dash.cloudflare.com/) (free plan works).
2. In the left sidebar, go to **Networks** -> **Tunnels** -> **Create a tunnel**.
3. Select **Cloudflared** -> **Next**.
4. Name the tunnel `verity-backend` -> **Save tunnel**.
5. Under **Install and run a connector**, find the command containing `--token eyJh...` and copy **only the token value** (`eyJh...`) — save this safely for Step 5.
6. Click **Next** to configure **Public Hostname**:
   - **Subdomain**: `verity-api`
   - **Domain**: `<yourdomain.com>` (select your domain managed on Cloudflare)
   - **Path**: *(leave empty)*
   - **Service Type**: `HTTP`
   - **URL**: `verity-backend:8000`
     *(Important: use `verity-backend:8000` — the Docker Compose service name, NOT `localhost:8000`, because `cloudflared` runs inside its own container on `verity_net`.)*
7. Click **Save tunnel**.

---

## Step 5: Configure Environment & Start Verity on the VM

Back in your SSH session on the Oracle Cloud VM:

```bash
# 1. Clone your Verity repository
git clone https://github.com/ItzSelwyn/Verity.git
cd Verity

# 2. Create the production .env file from the template
cp .env.deploy.example .env
nano .env
```

Update `.env` with your real values:

```ini
# Paste the Cloudflare Tunnel token from Step 4
CLOUDFLARE_TUNNEL_TOKEN=eyJhIjoiYOUR_ACTUAL_TUNNEL_TOKEN

# Exact frontend URLs (comma-separated, NO trailing slash)
CORS_ORIGINS=https://verity.yourdomain.com,https://verity-frontend.pages.dev

# Initial Knowledge Base auto-ingestion when ChromaDB volume is empty
AUTO_INGEST_KB=true
AUTO_INGEST_DATASET=all
AUTO_INGEST_LIMIT=300

# Optional: Leave keys blank to use Verity's built-in deterministic evaluators
LLM_PROVIDER=auto
OPENAI_API_KEY=
OPENAI_API_BASE=https://api.openai.com/v1
OPENAI_MODEL=gpt-4o-mini
GEMINI_API_KEY=
GEMINI_MODEL=gemini-1.5-flash
```

Save and exit `nano` (`Ctrl+O`, `Enter`, `Ctrl+X`).

Now build and launch the stack:

```bash
docker compose up -d --build
```

> [!NOTE]
> The first build downloads `python:3.11-slim`, PyTorch, ChromaDB, SentenceTransformers, and caches `all-MiniLM-L6-v2` inside the Docker image (~4–8 minutes on the first run; subsequent rebuilds take ~15 seconds thanks to layer caching). On first startup, `docker-entrypoint.sh` also populates ChromaDB with 300 benchmark chunks per dataset (~20–40 seconds).

Watch the startup progress:

```bash
docker compose logs -f verity-backend
```

Wait until you see:
- `[Verity] Knowledge Base Ingestion Finished!` (or `Vector store already initialized`)
- `Uvicorn running on http://0.0.0.0:8000`

Press `Ctrl+C` to stop tailing logs.

---

## Step 6: Verify Backend & Tunnel Connectivity

1. Check container status (both should be `Up`, `verity-backend` should show `(healthy)`):
   ```bash
   docker compose ps
   ```
2. Check local container health on the VM:
   ```bash
   curl -s http://localhost:8000/health
   # Expected: {"status":"healthy","service":"Verity API"}
   ```
3. Check public HTTPS health through Cloudflare Tunnel (from your PC or VM):
   ```bash
   curl -s https://verity-api.yourdomain.com/health
   # Expected: {"status":"healthy","service":"Verity API"}

   curl -s https://verity-api.yourdomain.com/api/v1/retrieval/status
   # Expected JSON showing total indexed ChromaDB chunks (> 0)
   ```
4. In Cloudflare Zero Trust -> **Networks** -> **Tunnels**, verify your `verity-backend` tunnel status shows **HEALTHY**.

---

## Step 7: Deploy the Frontend to Cloudflare Pages

1. Open the [Cloudflare Dashboard](https://dash.cloudflare.com/) -> **Workers & Pages** -> **Create** -> **Pages** -> **Connect to Git**.
2. Select your `Verity` GitHub repository and click **Begin setup**.
3. Configure **Build settings**:
   - **Project name**: `verity-frontend` (or `verity`)
   - **Production branch**: `main`
   - **Framework preset**: `Vite` (or `None`)
   - **Build command**: `npm run build`
   - **Build output directory**: `dist`
   - **Root directory**: `frontend`
4. Expand **Environment variables** and add:
   - **Variable name**: `VITE_API_BASE_URL`
   - **Value**: `https://verity-api.yourdomain.com` *(no trailing slash!)*
   - *(Optional: add the same variable for **Preview** environment too so PR previews connect to your API.)*
5. Click **Save and Deploy**. Wait ~1 minute for Vite to build and deploy `dist/` globally.
6. Attach your custom domain:
   - Open your new Pages project -> **Custom domains** -> **Set up a custom domain**.
   - Enter `verity.yourdomain.com` -> **Continue** -> **Activate domain**.
   - Because your domain is already on Cloudflare, DNS (`CNAME` -> `verity-frontend.pages.dev`) and SSL certificate provisioning complete automatically within a few minutes.
7. Make sure `CORS_ORIGINS` in your VM's `.env` includes **both** `https://verity.yourdomain.com` and `https://verity-frontend.pages.dev` (if you modified `.env`, run `docker compose up -d` on the VM to apply it).

---

## Step 8: End-to-End Production Smoke Test

Visit `https://verity.yourdomain.com` in your browser and verify:

1. **New Evaluation**: Submit `"Who won the Nobel Prize in Literature in 1924?"` with an answer -> verify all 4 agent scores, RAG evidence chunks, and the Verdict appear without CORS errors (open Browser DevTools `F12` -> Network/Console to confirm clean `200 OK` responses).
2. **Batch Evaluation**: Upload a sample CSV (e.g., `test_batch_evaluation.csv` from repo root) -> verify batch rows process and appear cleanly.
   > [!IMPORTANT]
   > Cloudflare enforces a **100-second HTTP request timeout** on proxied connections. Single evaluations and typical CSV batches (e.g., 5–30 rows in deterministic mode) finish well within a few seconds. If using external LLMs (`openai` / `gemini`) for large CSV batches (> 25 rows), split them into smaller CSVs so the `/api/v1/batch/evaluate` HTTP request completes before 100s.
3. **Evaluation History**: Refresh directly on `/history` or `/dashboard` to confirm Cloudflare Pages' native SPA fallback serves `index.html` without `404` errors, expand batch groups, and test deleting a test submission.
4. **Scoring Dashboard & PDF Export**: Confirm charts load from backend telemetry and click **Export PDF Report** to verify ReportLab PDF generation downloads properly.

---

## Step 9: Ongoing Maintenance, Updates & Backups

### Updating Verity After Pushing New Code

SSH into your Oracle VM:

```bash
cd ~/Verity
git pull origin main
docker compose up -d --build
```

Your SQLite database and ChromaDB embeddings stay untouched inside the `verity_data` Docker volume.

### Indexing More Knowledge Base Records Later

To index the full TruthfulQA + SQuAD splits (instead of the initial 300-record limit per dataset):

```bash
docker exec -it verity-backend python -m scripts.ingest_knowledge_base --dataset all
```

### Backing Up SQLite + ChromaDB (`verity_data` Volume)

```bash
# Create a timestamped backup archive on the VM host
mkdir -p ~/verity-backups
docker run --rm \
  -v verity_verity_data:/data:ro \
  -v ~/verity-backups:/backup \
  alpine tar czf "/backup/verity-data-$(date +%F-%H%M).tar.gz" -C /data .
```

*(Note: verify your exact volume name via `docker volume ls` — Docker Compose prefixes volumes with the folder name, e.g., `verity_verity_data`.)*

### Viewing Logs or Restarting Services

```bash
cd ~/Verity
docker compose logs -f --tail=100 verity-backend
docker compose logs -f --tail=50 cloudflared
docker compose restart verity-backend
```
