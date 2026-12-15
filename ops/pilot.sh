#!/usr/bin/env bash
# Run only on an isolated Linux host with local Docker Engine. Never commit keys.
set -euo pipefail
umask 077
repo=$(cd "$(dirname "$0")/.." && pwd)
kit=${PLE_KIT:?Set PLE_KIT to the absolute path of the Google kit checkout}
out=${PLE_REPORT:?Set PLE_REPORT to a new absolute directory outside this repo}
[[ $out == /* && $kit == /* && $out != "$repo"* && $kit != "$repo"* ]] || exit 2
mkdir "$out"
export PATH="$HOME/.local/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
[[ $(git -C "$kit" rev-parse HEAD) == 5cf736f8b6e6f28eea71cae52de0c3bedaa88fa2 ]] || { echo 'Unexpected kit revision'; exit 2; }
[[ -z $(git -C "$repo" status --porcelain) ]] || { echo 'Commit your entry before running.'; exit 2; }
cd "$kit"
uv run python -m kit validate "$repo"
: "${GROQ_API_KEY:?missing Groq key}" "${HF_TOKEN:?missing HF read token}"
docker info --format 'Docker {{.ServerVersion}}: {{.NCPU}} CPUs, {{.MemTotal}} bytes'
docker compose version
harbor --version
# Bind only the default host gateway on the isolated Linux runner, not a public interface.
gateway=$(docker network inspect bridge -f '{{(index .IPAM.Config 0).Gateway}}')
export MODEL_PROXY_URL=http://127.0.0.1:41761
export MODEL_PROXY_KEY=$(openssl rand -hex 32)
if [[ ${GITHUB_ACTIONS:-} == true ]]; then echo "::add-mask::$MODEL_PROXY_KEY"; fi
env -u HF_TOKEN python3 -u "$repo/ops/proxy.py" "$gateway" 41761 > "$out/usage.log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
unset GROQ_API_KEY
python3 - "$gateway" <<'PY'
import socket,sys,time
for i in range(30):
    try:
        with socket.create_connection((sys.argv[1],41761),timeout=1):break
    except OSError:time.sleep(.2)
else:raise SystemExit('Model proxy not reachable on Docker bridge')
PY
git -C "$repo" rev-parse HEAD > "$out/source-sha.txt"
# Only a programmatically checked task; no paid LLM judge is used.
run="$out/trial"
rc=0
uv run python eval/run.py "$repo" --tasks data-center-site-model --trials 1 --attempts 1 --out "$run" || rc=$?
unset HF_TOKEN
if [[ -f "$run/results.json" ]]; then cp "$run/results.json" "$out/results.json"; fi
if [[ -f "$repo/artifacts/manifest.json" ]]; then
    git -C "$repo" add -- artifacts/
    if ! git -C "$repo" diff --cached --quiet; then
        git -C "$repo" -c user.name='PLE local pilot' -c user.email='pilot@localhost' commit -m 'Export one public dev task via PLE eval/run.py' -- artifacts/
    fi
    tar -C "$repo" -czf "$out/artifacts.tar.gz" artifacts
fi
art=0; check=0
uv run python -m kit artifacts "$repo" --json > "$out/review.json" || art=$?
uv run python -m kit check "$repo" --work "$out/check" || check=$?
if [[ -f "$out/check/check.json" ]]; then cp "$out/check/check.json" "$out/check.json"; fi
printf 'evaluation=%s artifact_review=%s kit_check=%s\n' "$rc" "$art" "$check" | tee "$out/status.txt"
[[ $rc == 0 && $art == 0 && $check == 0 && -f "$out/artifacts.tar.gz" ]]
python3 - "$out" <<'PY'
import json,sys,pathlib
p=pathlib.Path(sys.argv[1]);r=json.loads((p/'results.json').read_text());c=json.loads((p/'check.json').read_text());print('One-task dev score:',r['score'],'kit ready:',c['ready']);
if not r['complete'] or not c['ready']:raise SystemExit('Partial run: inspect reports. No competition submission made.')
PY
