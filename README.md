# Evidence Forge • WIN-2 operator-integrated pilot

This repository is a fresh candidate, with no exported artifacts. It does not contain the public task-specific case studies. The model can issue PLAN to ask the same model for a typed calculation DAG from evidence, CALC to execute it without another call, FEM for a square-grid Q4 linear membrane model, BIM for schematic IFC, and PACK for validated single-level ZIP packages. All engineering results are preliminary; citations are required strings, not independently authenticated. Domain-specific wind document adapters, design choices and rendering logic are intentionally not part of this entry. Neither the site nor the mechanical research solution is included.

Reproducible offline tests: `uv run --no-project --python 3.12 --with-requirements requirements.txt python -B -m unittest discover -s ops -v`.

This is a private development candidate, not a competition submission. It runs `data-center-site-model` through Google's unmodified kit because it needs two task CPUs, 4 GiB task RAM and no model judge. The serve stack adds overhead. An automated score of zero is possible even if all infrastructure works. A single task does not establish performance on 29 dev tasks or the hidden test set.

## Launch

Do not use the old pilot launcher: its allowlist omits new modules. Use the private workflow below or a local Docker machine. The account needs Actions enabled and allowance for a private Linux runner. The job runs manually, never on pull requests or pushes. Check your GitHub Actions and Groq free quota first and block paid overages. Up to 105 Linux runner minutes per job, plus model quota. No GPU or Vertex account required. Never publish a secret, credential file or raw benchmark files.

Manual alternative: push this folder (including `.github/`) as the **root** of a new private GitHub repository. Set `HF_TOKEN` (read token from an account that accepted the gated dataset terms) and `GROQ_API_KEY` as repository Actions secrets. Actions → PLE one-task pilot → Run workflow on the default branch. No personal keys are committed. The supplied workflow intentionally refuses public repositories and non-default branches. Only let trusted people edit the repo.

## How it works

- `serve.py` and `harness.py` implement bounded project analysis, a draft-first checkpoint, fresh review and conditional repair. File actions execute via Google's `taskbridge.py`, never in the runner host. The pilot exercises this tool loop, not the earlier Qwen letter experiment. The brief-session path requires actual readback of directly written text files.
- `ops/proxy.py` is host-only. It serves the kit's expected `gpt-oss-120b` name using the same model on Groq (`openai/gpt-oss-120b`), without switching models or editing the manifest. It only accepts authenticated non-streaming Chat Completions for this model and paces attempts. Stops accepting requests after 50 attempts or once reported token use reaches 150,000 (the last call can overshoot). Quotas may differ. This is not a dollar limit. The runner binds the proxy to the Docker bridge gateway, not a public interface. Do not use it on a shared host.
- `ops/pilot.sh` runs `kit validate`, `eval/run.py`, commits generated files only in the disposable checkout, runs `kit artifacts` and `kit check`. Nothing is pushed back to GitHub or Kaggle. Kit pinned at `5cf736f8b6e6f28eea71cae52de0c3bedaa88fa2`. Re-check competition rules and kit updates before a real submission. Google's `taskbridge.py`, requirements and modified YAML scaffold are used under the included Apache-2.0 license.

## Inspect the result

Download the private Actions artifact within five days. `results.json`: check `complete`, task status, score and tokens. `check.json`: check `ready` and each stage. `review.json`: inspect artifact acceptance/provenance. `status.txt` records exit codes. `usage.log` contains counts only. `source-sha.txt` pins the code used. A failed early run can lack some or all files. Do not treat an infrastructure failure as a score. The export `artifacts.tar.gz` is for private transfer only; the actual entry needs uncompressed `artifacts/`. Do not edit exported files, merge incompatible versions or change the harness between export and final verification. This pilot does not publish, create an official test score or submit a writeup.

## Local Linux alternative

Use a disposable clone with a clean tree, Docker Engine + Compose, Python 3.12 and uv. Install `uv tool install --python 3.12 harbor==0.20.0 --with websockets`. Clone `https://github.com/google-research/ple` outside this repo and check out the pinned SHA. Set `PLE_KIT` to its absolute path and `PLE_REPORT` to a new, nonexistent absolute path outside both repositories. Supply both keys privately via environment variables. Run `bash ops/pilot.sh`. The script commits only the local artifact export; no remote push. For offline tests: `uv run --no-project --with-requirements requirements.txt python -B ops/test_forge.py`.
