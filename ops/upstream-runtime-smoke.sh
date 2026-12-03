#!/usr/bin/env bash
set -euo pipefail

paperclip_image=ghcr.io/paperclipai/paperclip@sha256:ab6ee18e02ff5ea985339753dff3c1d5aec0318f1024be8e450d6f5ea71c0c57
openclaw_image=ghcr.io/openclaw/openclaw@sha256:0085050fc72d6c4388e1369d189e849a2bce66390134cdd7ddf5568ddda27541

[[ $paperclip_image =~ ^ghcr\.io/paperclipai/paperclip@sha256:[a-f0-9]{64}$ ]]
[[ $openclaw_image =~ ^ghcr\.io/openclaw/openclaw@sha256:[a-f0-9]{64}$ ]]
if [[ ${1:-} == --check-config ]]; then
  printf 'Pinned upstream images:\n%s\n%s\n' "$paperclip_image" "$openclaw_image"
  exit 0
fi

if [[ ${CODEBUILD_BUILD_ARN:-} != arn:aws:codebuild:ap-southeast-2:*:build/disha82-pr76-upstream-smoke:* ]]; then
  echo 'Run startup checks in the isolated ap-southeast-2 CodeBuild project.' >&2
  exit 1
fi

probe() {
  local name=$1 runtime=$2 endpoint=$3
  docker exec "$name" node -e '
    const [runtime, endpoint] = process.argv.slice(1);
    async function check() {
      const response = await fetch(endpoint, {signal: AbortSignal.timeout(3000), redirect: "error"});
      const body = await response.json();
      if (response.status !== 200 || !body || Array.isArray(body) || typeof body !== "object") {
        throw new Error("Unexpected health response");
      }
      if (runtime === "paperclip") {
        if (body.status !== "ok") throw new Error("Paperclip not healthy");
        console.log("paperclip health: HTTP 200 status=ok");
      } else {
        if (body.ok !== true) throw new Error("OpenClaw not live");
        console.log("openclaw health: HTTP 200 ok=true");
      }
    }
    check().catch(() => process.exit(1));
  ' "$runtime" "$endpoint"
}

await_health() {
  local name=$1 runtime=$2 endpoint=$3 attempt
  for ((attempt=1; attempt<=40; attempt++)); do
    if probe "$name" "$runtime" "$endpoint"; then
      return 0
    fi
    if [[ $(docker inspect -f '{{.State.Running}}' "$name") != true ]]; then
      break
    fi
    sleep 5
  done
  docker inspect -f '{{.Name}}: exit={{.State.ExitCode}} OOM={{.State.OOMKilled}}' "$name" >&2
  docker logs --tail 80 "$name" 2>&1 | sed -E 's#https?://[^[:space:]]+#[url omitted]#g; s/[[:xdigit:]]{32,}/[hex value omitted]/g' >&2 || true
  return 1
}

docker_names=()
cleanup() {
  if ((${#docker_names[@]})); then
    docker rm -fv "${docker_names[@]}" >/dev/null 2>&1 || true
  fi
}
trap cleanup EXIT

limits=(--platform linux/amd64 --network none --security-opt no-new-privileges --cap-drop ALL --memory 3g --cpus 2 --pids-limit 512)

test_openclaw() {
  local name=pr76-openclaw
  docker pull --platform linux/amd64 "$openclaw_image" || return
  docker_names+=("$name")
  OPENCLAW_GATEWAY_TOKEN=$(openssl rand -hex 32) docker run -d --name "$name" "${limits[@]}" \
    -e OPENCLAW_GATEWAY_TOKEN --entrypoint sh "$openclaw_image" -c '\
      mkdir -p "$HOME/.openclaw" && \
      printf "%s\n" "{\"gateway\":{\"mode\":\"local\",\"auth\":{\"mode\":\"token\"}}}" > "$HOME/.openclaw/openclaw.json" && \
      exec node openclaw.mjs gateway --bind loopback --port 18789 --auth token' || return
  await_health "$name" openclaw http://127.0.0.1:18789/healthz
}

test_paperclip() {
  local name=pr76-paperclip image=pr76-paperclip-smoke:aws
  local auth_secret action_secret
  docker pull --platform linux/amd64 "$paperclip_image" || return
  # The vendor entrypoint can run as node directly. Its root-to-node switch
  # fails with all capabilities dropped, so start as node with writable test data.
  printf 'FROM %s\nUSER node\n' "$paperclip_image" | \
    docker build --platform linux/amd64 --network none --pull=false -t "$image" - || return
  docker image inspect "$image" --format 'Paperclip test image ID={{.Id}} user={{.Config.User}}' || return
  auth_secret=$(openssl rand -hex 32) || return
  action_secret=$(openssl rand -hex 32) || return
  docker_names+=("$name")
  BETTER_AUTH_SECRET="$auth_secret" PAPERCLIP_TOOL_ACTION_SIGNING_SECRET="$action_secret" \
    docker run -d --name "$name" "${limits[@]}" \
    --tmpfs /paperclip:rw,nosuid,nodev,mode=0700,uid=1000,gid=1000,size=1g \
    -e BETTER_AUTH_SECRET -e PAPERCLIP_TOOL_ACTION_SIGNING_SECRET \
    -e HOST=127.0.0.1 -e PAPERCLIP_HOME=/paperclip "$image" || return
  await_health "$name" paperclip http://127.0.0.1:3100/api/health
}

result=0
test_openclaw || result=1
if [[ ${docker_names[0]:-} == pr76-openclaw ]]; then
  docker rm -fv pr76-openclaw >/dev/null 2>&1 || true
  docker_names=()
fi
test_paperclip || result=1
exit "$result"
