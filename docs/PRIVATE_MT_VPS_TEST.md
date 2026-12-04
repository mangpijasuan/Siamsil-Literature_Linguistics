# Runbook: private VPS test of the experimental translation model

Status: **runbook, not yet run.** For a private test of a CTranslate2 model on a small Linux server (Hetzner, Contabo or similar). It reuses the code that already exists: `ml_pipeline/scripts/export_mt_serving.py` and the backend's experimental translation endpoint ([EXPERIMENTAL_TRANSLATION.md](EXPERIMENTAL_TRANSLATION.md)). It does **not** put a model into production.

## What this is, and what it is not

| This is | This is not |
|---|---|
| A private test: measure speed, memory and output of a model on a CPU server, reached only through an SSH tunnel | A public service, a website feature, or a release |
| For models that may be uncleared or non-commercial (for example NLLB, CC BY-NC 4.0) | A way to serve a model whose training sources are not cleared to anyone outside the project |

The backend refuses to serve a model unless its `serving.json` says every training source is cleared for training. `SIAMSIL_EXPERIMENTAL_MT_ALLOW_UNCLEARED=true` bypasses that **only when `SIAMSIL_ENVIRONMENT=development`**; settings reject it in staging and production. That is the reason this test runs in development mode and **must stay unreachable from the internet**. Do not weaken the guard, and do not point `siamsil.org`, the website or anyone else's browser at this server.

Going public needs the Phase 2 gate instead ([ROADMAP.md](ROADMAP.md)): cleared training data, a rights-cleared base model, a frozen human evaluation set and the owner's written approval.

## Before you start

- A trained model folder on your computer (for example `models/nllb-zomi-bible-v1`) and its `train_meta.json`.
- A server with about 2 vCPU, 4 GB RAM and 20 GB disk, Ubuntu 24.04, your SSH key added, and **no domain pointing at it**.
- Do not put the corpus, evaluation sets, data bundle, `.env` files or any API key on this server. It needs the model folder and the backend code only.

## 1. Export the model (on your computer)

```bash
python3 ml_pipeline/scripts/export_mt_serving.py \
  --model models/nllb-zomi-bible-v1 --out models/nllb-zomi-bible-v1-serving
cat models/nllb-zomi-bible-v1-serving/serving.json | head -30
```

Check: the folder holds `model.bin`, `tokenizer.json` and `serving.json` (about 630 MB for the 600M model). Read `serving.json`: `cleared_for_serving` and `uncleared_sources` tell you whether this test **needs** the bypass. Write the answer in your test notes.

Record a checksum so you can prove the server has the same file:

```bash
(cd models/nllb-zomi-bible-v1-serving && sha256sum model.bin tokenizer.json serving.json) > serving.sha256
```

## 2. Prepare the server (as root once, then as a normal user)

```bash
ssh root@SERVER-IP
apt update && apt -y upgrade
adduser siamsil && usermod -aG sudo siamsil
ufw default deny incoming && ufw allow OpenSSH && ufw --force enable   # nothing else is opened
apt -y install unattended-upgrades fail2ban python3-venv git rsync
```

Check `ufw status` shows only OpenSSH. Copy your SSH key to `siamsil` and work as that user from here on.

## 3. Install the backend code

```bash
sudo -u siamsil -i
git clone https://github.com/mangpijasuan/siamsil.git app && cd app
python3 -m venv ~/venv && ~/venv/bin/pip install -r backend/requirements.txt uvicorn
~/venv/bin/python -c "import ctranslate2, tokenizers, fastapi; print('ok')"
```

The runtime needs only `ctranslate2` and `tokenizers` (both in `backend/requirements.txt`); no PyTorch or `transformers`. Use the commit you intend to test and note its hash.

## 4. Copy the model and verify it

From your computer:

```bash
rsync -avP models/nllb-zomi-bible-v1-serving/ siamsil@SERVER-IP:/home/siamsil/model/
scp serving.sha256 siamsil@SERVER-IP:/home/siamsil/
```

On the server:

```bash
cd /home/siamsil/model && sha256sum -c ../serving.sha256
```

Every line must say `OK`.

## 5. Configure and run it as a service

`/home/siamsil/app.env` (readable by `siamsil` only: `chmod 600`):

```ini
SIAMSIL_ENVIRONMENT=development
SIAMSIL_EXPERIMENTAL_MT_DIR=/home/siamsil/model
# Only if serving.json says the model is not cleared, and only because this server is private:
SIAMSIL_EXPERIMENTAL_MT_ALLOW_UNCLEARED=true
SIAMSIL_RATE_LIMIT_PER_MINUTE=60
```

Do **not** set any OpenAI or other provider key here.

`/etc/systemd/system/siamsil-mt-test.service`:

```ini
[Unit]
Description=Siamsil private MT test (development mode, not public)
After=network.target

[Service]
User=siamsil
WorkingDirectory=/home/siamsil/app/backend
EnvironmentFile=/home/siamsil/app.env
# one worker: each worker would load its own copy of the model
ExecStart=/home/siamsil/venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000 --workers 1 --no-access-log
Restart=on-failure
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths=/home/siamsil/app/backend

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now siamsil-mt-test
systemctl status siamsil-mt-test    # active (running)
ss -ltnp | grep 8000                # must show 127.0.0.1:8000, never 0.0.0.0
```

`--no-access-log` keeps submitted text out of logs. Bound to `127.0.0.1`, it cannot be reached from outside even before the firewall.

## 6. Reach it only through an SSH tunnel

On your computer:

```bash
ssh -N -L 8000:127.0.0.1:8000 siamsil@SERVER-IP
```

In another terminal:

```bash
curl -s localhost:8000/api/v1/translate/experimental                 # available: true, the model's name
curl -s -X POST localhost:8000/api/v1/translate/experimental \
  -H 'content-type: application/json' \
  -d '{"text":"Where is the nearest clinic?","direction":"en-ctd"}'
```

The text goes in the JSON body, never the URL. The answer is labelled experimental, with the model's name and version, and the input is limited to 500 characters. If `available` is false, its message names the reason (for example a missing `serving.json` or an uncleared source without the bypass).

## 7. What to measure

Use inputs you are authorised to use, **not** the hidden evaluation sets (they stay on your computer and are never sent anywhere).

| Measure | How |
|---|---|
| Latency per sentence | time 50 requests of different lengths; report median and slowest |
| Memory | `systemctl status siamsil-mt-test` and `free -m` before and after the first request |
| Start-up time | `time systemctl restart siamsil-mt-test`, then wait for the first successful status call |
| Output quality | native-speaker review of a sample in both directions; the owner's judgement is final; BLEU/chrF against machine references is not correctness |

Write the numbers in your own notes; no result here is a quality claim about Siamsil.

## 8. Finish the test

```bash
sudo systemctl disable --now siamsil-mt-test
rm -rf /home/siamsil/model /home/siamsil/app.env
```

Delete the server (or at least the model folder) when the test is done. Copies of a non-commercial model should not be left on a machine that may later host something public.

## Checks that must hold throughout

- Nothing listens on a public address (`ss -ltnp`, `ufw status`).
- No DNS record, proxy or website setting points at the server.
- No corpus, evaluation data, secret or provider key is on the server.
- Output is only ever shown as machine-generated and unverified.
- The guard against uncleared models is not changed in code or configuration beyond the one development-only setting above.
