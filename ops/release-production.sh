#!/usr/bin/env bash
# Run only from the protected production job, using artifacts from the same CI run.
set -Eeuo pipefail
umask 077
: "${GITHUB_SHA:?}" "${PROD_AWS_ACCOUNT:?}" "${PROD_ECS_CLUSTER:?}" "${PROD_WEBSITE_BUCKET:?}" "${PROD_WEBSITE_DISTRIBUTION:?}"
[[ "$GITHUB_SHA" =~ ^[a-f0-9]{40}$ ]]
[[ "$(aws sts get-caller-identity --query Account --output text)" == "$PROD_AWS_ACCOUNT" ]]
# An unset variable preserves the deployed allowlist; never allow wildcards.
if [[ -n "${PROD_CALLBACK_ALLOWED_URLS:-}" ]]; then
  python3 - <<'PY'
import os
from urllib.parse import urlsplit
for value in os.environ["PROD_CALLBACK_ALLOWED_URLS"].split(","):
    value = value.strip()
    try:
        url = urlsplit(value)
        valid = (url.scheme == "https" and bool(url.hostname) and
                 url.username is None and url.password is None and
                 url.port in (None, 443) and not url.fragment and
                 not any(ord(c) <= 32 or ord(c) >= 127 for c in value) and
                 "*" not in value and chr(92) not in value)
    except ValueError:
        valid = False
    if not valid:
        raise SystemExit("Invalid production callback destination")
PY
fi
registry="$PROD_AWS_ACCOUNT.dkr.ecr.$AWS_REGION.amazonaws.com"
work=$(mktemp -d)
components=(agentic checkout workflow)
declare -A service repo local_image container previous revision digest
service[checkout]=$PROD_CHECKOUT_SERVICE
service[agentic]=$PROD_AGENTIC_SERVICE
service[workflow]=$PROD_WORKFLOW_SERVICE
repo[checkout]=$PROD_CHECKOUT_ECR
repo[agentic]=$PROD_AGENTIC_ECR
repo[workflow]=$PROD_WORKFLOW_ECR
local_image[checkout]=checkout-compat:test
local_image[agentic]=agentic-pay:ci
local_image[workflow]=agentic-n8n:ci
container[checkout]=checkout
container[agentic]=agentic
container[workflow]=workflow
keys=(index.html about/index.html how-it-works/index.html payment-safety/index.html compare-and-save/index.html contact/index.html privacy/index.html terms/index.html cookie-preferences/index.html checkout/index.html agenticcheckouttest/index.html public-landing/index.html react-ui/index.html)
changed=()
published=()
refresh_website() {
  local invalidation
  invalidation=$(aws cloudfront create-invalidation --distribution-id "$PROD_WEBSITE_DISTRIBUTION" --paths '/*' --query Invalidation.Id --output text)
  aws cloudfront wait invalidation-completed --distribution-id "$PROD_WEBSITE_DISTRIBUTION" --id "$invalidation"
}
cleanup() {
  local rc=$?
  trap - EXIT INT TERM
  if (( rc != 0 )); then
    set +e
    echo "::error::Release failed with exit code $rc at line ${BASH_LINENO[0]:-unknown}. Command: ${BASH_COMMAND:-unknown}"
    for k in "${components[@]}"; do
      echo "::group::ECS events for ${service[$k]}"
      aws ecs describe-services --cluster "$PROD_ECS_CLUSTER" --services "${service[$k]}" --query 'services[0].events[:6]' --output json || true
      echo "::endgroup::"
      stopped=$(aws ecs list-tasks --cluster "$PROD_ECS_CLUSTER" --service-name "${service[$k]}" --desired-status STOPPED --query 'taskArns[:2]' --output text || true)
      if [[ -n "$stopped" && "$stopped" != "None" ]]; then
        echo "::group::Stopped tasks for ${service[$k]}"
        aws ecs describe-tasks --cluster "$PROD_ECS_CLUSTER" --tasks $stopped --query 'tasks[].{task:taskArn,reason:stoppedReason,stopCode:stopCode,containers:containers[].{name:name,exitCode:exitCode,reason:reason}}' --output json || true
        echo "::endgroup::"
      fi
    done
    echo "::error::Restoring prior ECS revisions and website index objects."
    for k in "${changed[@]}"; do
      aws ecs update-service --cluster "$PROD_ECS_CLUSTER" --service "${service[$k]}" --task-definition "${previous[$k]}" >/dev/null || echo "::error::ECS rollback update failed for $k"
    done
    for k in "${changed[@]}"; do
      aws ecs wait services-stable --cluster "$PROD_ECS_CLUSTER" --services "${service[$k]}" || echo "::error::ECS rollback stability check failed for $k"
    done
    for i in "${published[@]}"; do
      key="${keys[$i]}"
      if [[ -f "$work/site-$i.absent" ]]; then
        aws s3api delete-object --bucket "$PROD_WEBSITE_BUCKET" --key "$key" >/dev/null || echo "::error::Website rollback delete failed for $key"
        continue
      fi
      # Restore the backed-up object and its original HTTP metadata.
      jq --arg bucket "$PROD_WEBSITE_BUCKET" --arg key "$key" \
        '{Bucket:$bucket,Key:$key,ContentType,CacheControl,ContentEncoding,ContentDisposition,ContentLanguage,Metadata,Expires} | with_entries(select(.value != null))' \
        "$work/site-$i.json" > "$work/site-$i.restore.json"
      aws s3api put-object --cli-input-json "file://$work/site-$i.restore.json" --body "$work/site-$i.body" >/dev/null || echo "::error::Website rollback failed for $key"
    done
    if (( ${#published[@]} > 0 )); then
      refresh_website || echo "::error::Website rollback cache invalidation failed"
    fi
  fi
  rm -rf "$work"
  exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# A duplicate request for a fully verified, still-live release is read-only.
# Do not replace an immutable tag with a fresh, non-reproducible image build.
# Incomplete releases still require the original tested artifacts.
release_tag="prod-$GITHUB_SHA"
if gh release view "$release_tag" --repo "$GITHUB_REPOSITORY" --json body --jq .body > "$work/prior-release.md" 2>/dev/null; then
  [[ "$(gh api "repos/$GITHUB_REPOSITORY/git/ref/tags/$release_tag" --jq '.object.sha')" == "$GITHUB_SHA" ]]
  grep -Fx "Commit: \`$GITHUB_SHA\`" "$work/prior-release.md" >/dev/null
  for k in "${components[@]}"; do
    aws ecs describe-services --cluster "$PROD_ECS_CLUSTER" --services "${service[$k]}" > "$work/$k.duplicate.json"
    jq -e '(.failures|length)==0 and (.services|length)==1 and (.services[0] | .desiredCount>0 and .runningCount==.desiredCount and .pendingCount==0 and (.deployments|length)==1 and .deployments[0].rolloutState=="COMPLETED")' "$work/$k.duplicate.json" >/dev/null
    td=$(jq -er '.services[0].taskDefinition' "$work/$k.duplicate.json")
    live_digest=$(aws ecr describe-images --repository-name "${repo[$k]}" --image-ids "imageTag=$GITHUB_SHA" --query 'imageDetails[0].imageDigest' --output text)
    [[ "$live_digest" =~ ^sha256:[a-f0-9]{64}$ ]]
    grep -Fx "| $k | ${td##*:} | \`$live_digest\` |" "$work/prior-release.md" >/dev/null
    aws ecs describe-task-definition --task-definition "$td" > "$work/$k.duplicate-task.json"
    jq -e --arg name "${container[$k]}" --arg image "$registry/${repo[$k]}@$live_digest" '([.taskDefinition.containerDefinitions[] | select(.name==$name and .image==$image)]|length)==1' "$work/$k.duplicate-task.json" >/dev/null
    aws ecs list-tasks --cluster "$PROD_ECS_CLUSTER" --service-name "${service[$k]}" --desired-status RUNNING --query taskArns --output json > "$work/$k.duplicate-arns.json"
    mapfile -t duplicate_tasks < <(jq -r '.[]' "$work/$k.duplicate-arns.json")
    (( ${#duplicate_tasks[@]} > 0 ))
    aws ecs describe-tasks --cluster "$PROD_ECS_CLUSTER" --tasks "${duplicate_tasks[@]}" > "$work/$k.duplicate-running.json"
    desired=$(jq -er '.services[0].desiredCount' "$work/$k.duplicate.json")
    jq -e --arg td "$td" --arg name "${container[$k]}" --arg digest "$live_digest" --argjson desired "$desired" '(.failures|length)==0 and (.tasks|length)==$desired and all(.tasks[]; .taskDefinitionArn==$td and .lastStatus=="RUNNING" and .healthStatus!="UNHEALTHY" and any(.containers[]; .name==$name and .imageDigest==$digest and .lastStatus=="RUNNING"))' "$work/$k.duplicate-running.json" >/dev/null
  done
  for key in "${keys[@]}"; do
    [[ "$(aws s3api head-object --bucket "$PROD_WEBSITE_BUCKET" --key "$key" --query Metadata.release --output text)" == "$GITHUB_SHA" ]]
  done
  bash ops/verify-production.sh
  [[ "$(gh api "repos/$GITHUB_REPOSITORY/git/ref/heads/main" --jq '.object.sha')" == "$GITHUB_SHA" ]]
  cp "$work/prior-release.md" "$RUNNER_TEMP/production-release.md"
  printf '\nAlready verified release %s is live; no deployment or image replacement performed.\n' "$GITHUB_SHA" >> "$GITHUB_STEP_SUMMARY"
  exit 0
fi

test -s release-artifacts/website/index.html
test -d release-artifacts/website/assets
test -s release-artifacts/react-app/index.html
test -d release-artifacts/react-app/assets
for k in "${components[@]}"; do
  artifact="release-artifacts/release-$k/release-$k.tar.gz"
  test -s "$artifact"
  gzip -dc "$artifact" | docker load >/dev/null
  docker image inspect "${local_image[$k]}" >/dev/null
  aws ecs describe-services --cluster "$PROD_ECS_CLUSTER" --services "${service[$k]}" > "$work/$k.service.json"
  jq -e '(.failures|length)==0 and (.services|length)==1 and (.services[0] | .desiredCount > 0 and .runningCount == .desiredCount and (.deployments|length)==1 and .deployments[0].rolloutState=="COMPLETED")' "$work/$k.service.json" >/dev/null
  previous[$k]=$(jq -er '.services[0].taskDefinition' "$work/$k.service.json")
  aws ecs describe-task-definition --task-definition "${previous[$k]}" --include TAGS > "$work/$k.original.json"
  jq -e --arg name "${container[$k]}" '[.taskDefinition.containerDefinitions[] | select(.name==$name)] | length==1' "$work/$k.original.json" >/dev/null
done
# Reuse only the existing workflow secret binding; no secret value is read.
workflow_token_ref=$(jq -er '[.taskDefinition.containerDefinitions[] | select(.name=="workflow") | .secrets[] | select(.name=="AGENTIC_N8N_TOKEN") | .valueFrom] | if length==1 then .[0] else error("Missing unique workflow token binding") end' "$work/workflow.original.json")
[[ "$workflow_token_ref" == "arn:aws:secretsmanager:$AWS_REGION:$PROD_AWS_ACCOUNT:secret:/disha8-2/production/runtime/workflow-token-"* ]]
workflow_webhook="http://workflow.production.disha.internal:5678/webhook/agentic-pay-dispatch"
daace_role="arn:aws:iam::$PROD_AWS_ACCOUNT:role/DISHA8-2-Production-DAACE-Signing"
daace_key="arn:aws:kms:$AWS_REGION:$PROD_AWS_ACCOUNT:key/36bda3d0-67ef-4707-bfe1-47b209eed92d"
mailbox_client="${PROD_MERCHANT_GOOGLE_CLIENT_ID:-}"
mailbox_secret="${PROD_MERCHANT_GOOGLE_SECRET_ARN:-}"
mailbox_senders="${PROD_MERCHANT_GOOGLE_BANK_SENDERS:-}"
observer_gmail_secret="${PROD_EMAIL_OBSERVER_GMAIL_SECRET_ARN:-}"
if [[ -n "$observer_gmail_secret" && "$observer_gmail_secret" != "arn:aws:secretsmanager:$AWS_REGION:$PROD_AWS_ACCOUNT:secret:/disha8-2/production/runtime/email-observer-gmail-oauth-"* ]]; then
  echo "::error::The Gmail observer requires its scoped production runtime secret ARN"
  exit 1
fi
if [[ -n "$mailbox_client$mailbox_secret$mailbox_senders" ]]; then
  [[ -n "$mailbox_client" && -n "$mailbox_senders" && "$mailbox_secret" == "arn:aws:secretsmanager:$AWS_REGION:$PROD_AWS_ACCOUNT:secret:/disha8-2/production/runtime/merchant-google-oauth-"* ]] || {
    echo "::error::Merchant OAuth requires a client ID, approved senders and the scoped runtime secret ARN"
    exit 1
  }
fi
# Back up index objects before changing any AWS runtime. Existing hashed assets
# are retained. Missing SPA index objects can be restored by deleting new ones.
for i in "${!keys[@]}"; do
  if aws s3api get-object --bucket "$PROD_WEBSITE_BUCKET" --key "${keys[$i]}" "$work/site-$i.body" > "$work/site-$i.json" 2>"$work/site-$i.err"; then
    :
  elif grep -qE 'NoSuchKey|Not Found|\(404\)' "$work/site-$i.err"; then
    touch "$work/site-$i.absent"
  else
    echo "::error::Unable to back up website object ${keys[$i]}; release blocked"
    cat "$work/site-$i.err" >&2
    exit 1
  fi
done
aws ecr get-login-password --region "$AWS_REGION" | docker login --username AWS --password-stdin "$registry" >/dev/null
for k in "${components[@]}"; do
  image="$registry/${repo[$k]}:$GITHUB_SHA"
  local_id=$(docker image inspect --format '{{.Id}}' "${local_image[$k]}")
  # Existing immutable tag is reusable only if its image config matches the
  # exact tested Docker image. Never delete or overwrite release tags.
  aws ecr batch-get-image --repository-name "${repo[$k]}" --image-ids "imageTag=$GITHUB_SHA" > "$work/$k.existing.json"
  if jq -e '(.images|length)==1' "$work/$k.existing.json" >/dev/null; then
    existing_id=$(jq -er '.images[0].imageManifest | fromjson | .config.digest' "$work/$k.existing.json")
    if [[ "$existing_id" != "$local_id" ]]; then
      echo "::error::Immutable image already exists for this commit but differs from this build. If the release is incomplete, retry failed jobs in the original CI run to reuse its tested artifacts; do not overwrite the image."
      exit 1
    fi
  else
    jq -e '(.failures|length)==1 and .failures[0].failureCode=="ImageNotFound"' "$work/$k.existing.json" >/dev/null
    docker tag "${local_image[$k]}" "$image"
    docker push "$image"
  fi
  digest[$k]=$(aws ecr describe-images --repository-name "${repo[$k]}" --image-ids "imageTag=$GITHUB_SHA" --query 'imageDetails[0].imageDigest' --output text)
  [[ "${digest[$k]}" =~ ^sha256:[a-f0-9]{64}$ ]]
  aws ecr batch-get-image --repository-name "${repo[$k]}" --image-ids "imageDigest=${digest[$k]}" > "$work/$k.published.json"
  [[ "$(jq -er '.images[0].imageManifest | fromjson | .config.digest' "$work/$k.published.json")" == "$local_id" ]]
  pin="$registry/${repo[$k]}@${digest[$k]}"
  jq --arg name "${container[$k]}" --arg image "$pin" --arg callbacks "${PROD_CALLBACK_ALLOWED_URLS:-}" --arg first_party "https://checkout.disha8-2.thenitishkr.in/api/callbacks/credit" --arg workflow_webhook "$workflow_webhook" --arg workflow_token_ref "$workflow_token_ref" --arg daace_role "$daace_role" --arg daace_key "$daace_key" --arg region "$AWS_REGION" --arg monitoring_role "${PROD_MONITORING_ROLE_ARN:-}" --arg mailbox_client "$mailbox_client" --arg mailbox_secret "$mailbox_secret" --arg mailbox_senders "$mailbox_senders" '
    . as $original | .taskDefinition |
    (if $name=="agentic" then .taskRoleArn=$daace_role else . end) |
    .containerDefinitions |= map(if .name==$name then .image=$image | (if $name=="agentic" then .entryPoint=["python","-m","checkout.production_entrypoint"] | .command=[] | .environment = ((.environment // [] | map(select(.name!="AGENTIC_N8N_WEBHOOK" and .name!="AGENTIC_N8N_TOKEN"))) + [{name:"AGENTIC_N8N_WEBHOOK",value:$workflow_webhook}]) | .secrets = ((.secrets // [] | map(select(.name!="AGENTIC_N8N_TOKEN" and .name!="AGENTIC_N8N_WEBHOOK"))) + [{name:"AGENTIC_N8N_TOKEN",valueFrom:$workflow_token_ref}]) | (.environment // []) as $old | (if $callbacks != "" then $callbacks else ([$old[] | select(.name=="AGENTIC_CALLBACK_ALLOWED_URLS") | .value][0] // "") end) as $approved | .environment = (($old | map(select(.name!="AGENTIC_CALLBACK_ALLOWED_URLS" and .name!="AGENTIC_TEST_CALLBACK_URL"))) + [{name:"AGENTIC_TEST_CALLBACK_URL",value:$first_party},{name:"AGENTIC_CALLBACK_ALLOWED_URLS",value:([$first_party] + ($approved | split(",") | map(select(length>0))) | unique | join(","))}]) else . end) else . end) |
    (if $name=="agentic" then .containerDefinitions |= map(if .name=="agentic" then .environment=((.environment // [] | map(select(.name!="AGENTIC_KMS_KEY_ID" and .name!="AGENTIC_DAACE_CERTIFICATION_REQUIRED" and .name!="AWS_REGION"))) + [{name:"AGENTIC_KMS_KEY_ID",value:$daace_key},{name:"AGENTIC_DAACE_CERTIFICATION_REQUIRED",value:"1"},{name:"AWS_REGION",value:$region}]) else . end) else . end) |
    (if $name=="agentic" and $monitoring_role!="" then
      .containerDefinitions |= map(if .name=="agentic" then
        .environment = ((.environment // [] | map(select(.name!="DISHA_AWS_MONITORING_ROLE_ARN"))) +
          [{name:"DISHA_AWS_MONITORING_ROLE_ARN",value:$monitoring_role}])
      else . end)
    else . end) |
    (if $name=="agentic" and $ENV.PROD_EMAIL_OBSERVER_GMAIL_SECRET_ARN != null and $ENV.PROD_EMAIL_OBSERVER_GMAIL_SECRET_ARN != "" then
      .containerDefinitions |= map(if .name=="agentic" then
        .environment = ((.environment // [] | map(select(.name!="EMAIL_OBSERVER_GMAIL_SECRET_ARN"))) +
          [{name:"EMAIL_OBSERVER_GMAIL_SECRET_ARN",value:$ENV.PROD_EMAIL_OBSERVER_GMAIL_SECRET_ARN}])
      else . end)
    else . end) |
    (if $name=="agentic" and $mailbox_secret!="" then
      .containerDefinitions |= map(if .name=="agentic" then
        .environment = ((.environment // [] | map(select(.name!="MERCHANT_GOOGLE_OAUTH_CLIENT_ID" and .name!="MERCHANT_GOOGLE_BANK_SENDERS"))) +
          [{name:"MERCHANT_GOOGLE_OAUTH_CLIENT_ID",value:$mailbox_client},{name:"MERCHANT_GOOGLE_BANK_SENDERS",value:$mailbox_senders}]) |
        .secrets = ((.secrets // [] | map(select(.name!="MERCHANT_GOOGLE_OAUTH_CLIENT_SECRET"))) +
          [{name:"MERCHANT_GOOGLE_OAUTH_CLIENT_SECRET",valueFrom:$mailbox_secret}])
      else . end)
    else . end) |
    del(.taskDefinitionArn,.revision,.status,.requiresAttributes,.compatibilities,.registeredAt,.registeredBy,.deregisteredAt) |
    if ($original.tags // [] | length)>0 then .tags=$original.tags else . end
  ' "$work/$k.original.json" > "$work/$k.register.json"
done
for k in "${components[@]}"; do
  revision[$k]=$(aws ecs register-task-definition --cli-input-json "file://$work/$k.register.json" --query 'taskDefinition.taskDefinitionArn' --output text)
  [[ "${revision[$k]}" == arn:aws:ecs:*:task-definition/* ]]
done
# Make sure main has not changed while waiting for production approval/builds.
[[ "$(gh api "repos/$GITHUB_REPOSITORY/git/ref/heads/main" --jq '.object.sha')" == "$GITHUB_SHA" ]]
for k in "${components[@]}"; do
  current=$(aws ecs describe-services --cluster "$PROD_ECS_CLUSTER" --services "${service[$k]}" --query 'services[0].taskDefinition' --output text)
  [[ "$current" == "${previous[$k]}" ]]
  changed+=("$k")
  echo "::notice::Updating service $k (${service[$k]}) to task definition ${revision[$k]}..."
  aws ecs update-service --cluster "$PROD_ECS_CLUSTER" --service "${service[$k]}" --task-definition "${revision[$k]}" >/dev/null
  echo "::notice::Waiting for service $k to run the expected revision and image digest..."
  stable=false
  for ((attempt=1; attempt<=60; attempt++)); do
    aws ecs describe-services --cluster "$PROD_ECS_CLUSTER" --services "${service[$k]}" > "$work/$k.after.json"
    if jq -e --arg td "${revision[$k]}" '
      any(.services[].deployments[]; .taskDefinition==$td and .rolloutState=="FAILED")
    ' "$work/$k.after.json" >/dev/null; then
      echo "::error::ECS marked the deployment for $k as failed."
      exit 1
    fi
    if jq -e --arg td "${revision[$k]}" '
      (.failures|length)==0 and (.services|length)==1 and
      (.services[0] | .taskDefinition!=$td and (.deployments|length)==1 and .deployments[0].rolloutState=="COMPLETED")
    ' "$work/$k.after.json" >/dev/null; then
      echo "::error::ECS rolled back $k before the expected revision became stable."
      exit 1
    fi
    if jq -e --arg td "${revision[$k]}" '
      (.failures|length)==0 and (.services|length)==1 and
      (.services[0] | .taskDefinition==$td and .desiredCount>0 and
       .runningCount==.desiredCount and .pendingCount==0 and
       (.deployments|length)==1 and
       any(.deployments[]; .status=="PRIMARY" and .taskDefinition==$td and .rolloutState=="COMPLETED"))
    ' "$work/$k.after.json" >/dev/null; then
      desired=$(jq -er '.services[0].desiredCount' "$work/$k.after.json")
      aws ecs list-tasks --cluster "$PROD_ECS_CLUSTER" --service-name "${service[$k]}" \
        --desired-status RUNNING --query 'taskArns' --output json > "$work/$k.task-arns.json"
      mapfile -t tasks < <(jq -r '.[]' "$work/$k.task-arns.json")
      if (( ${#tasks[@]} == desired )); then
        aws ecs describe-tasks --cluster "$PROD_ECS_CLUSTER" --tasks "${tasks[@]}" > "$work/$k.tasks.json"
        if jq -e --arg td "${revision[$k]}" --arg name "${container[$k]}" --arg digest "${digest[$k]}" --argjson desired "$desired" '
          (.failures|length)==0 and (.tasks|length)==$desired and
          all(.tasks[]; .taskDefinitionArn==$td and .lastStatus=="RUNNING" and
              .healthStatus!="UNHEALTHY" and
              any(.containers[]; .name==$name and .imageDigest==$digest and .lastStatus=="RUNNING"))
        ' "$work/$k.tasks.json" >/dev/null; then
          stable=true
          break
        fi
      fi
    fi
    if (( attempt < 60 )); then sleep 10; fi
  done
  if [[ "$stable" != true ]]; then
    echo "::error::Service $k did not reach the expected revision, task count and image digest."
    exit 1
  fi
  printf '%s: %s\n' "$k" "${digest[$k]}" >> "$GITHUB_STEP_SUMMARY"
done
# Validate the load balancer's actual target groups; both backends must be healthy.
for k in checkout agentic; do
  target_group=$(jq -er '.services[0].loadBalancers | if length == 1 then .[0].targetGroupArn else error("expected one production target group") end' "$work/$k.service.json")
  aws elbv2 describe-target-health --target-group-arn "$target_group" > "$work/target-health.json"
  jq -e '(.TargetHealthDescriptions|length)>0 and all(.TargetHealthDescriptions[]; .TargetHealth.State=="healthy")' "$work/target-health.json" >/dev/null
done
[[ "$PROD_AGENTIC_HEALTH_URL" == https://* ]]
curl -fsS --retry 5 --retry-delay 2 --retry-all-errors --max-time 20 "$PROD_AGENTIC_HEALTH_URL" | jq -e '.ok == true and .daace_kms_ready == true' >/dev/null
aws s3 cp release-artifacts/website/assets/ "s3://$PROD_WEBSITE_BUCKET/assets/" --recursive --cache-control 'public,max-age=31536000,immutable' --only-show-errors
aws s3 cp release-artifacts/react-app/assets/ "s3://$PROD_WEBSITE_BUCKET/assets/" --recursive --cache-control 'public,max-age=31536000,immutable' --only-show-errors
aws s3 cp release-artifacts/react-app/assets/ "s3://$PROD_WEBSITE_BUCKET/react-ui/assets/" --recursive --cache-control 'public,max-age=31536000,immutable' --only-show-errors
for i in "${!keys[@]}"; do
  published+=("$i")
  source=release-artifacts/website/index.html
  case "${keys[$i]}" in
    react-ui/index.html|checkout/index.html|agenticcheckouttest/index.html) source=release-artifacts/react-app/index.html ;;
  esac
  aws s3 cp "$source" "s3://$PROD_WEBSITE_BUCKET/${keys[$i]}" --content-type 'text/html; charset=utf-8' --cache-control 'no-cache,max-age=0' --metadata "release=$GITHUB_SHA" --only-show-errors
done
refresh_website
curl -fsS --retry 3 --max-time 30 "$PROD_WEBSITE_URL/" -o "$work/live-index.html"
cmp release-artifacts/website/index.html "$work/live-index.html"
for path in /merchant-login /superadmin-login /owner-dashboard /merchant-portal /agent-portal /checkout /agenticcheckouttest; do
  curl -fsS --retry 3 --max-time 30 "$PROD_WEBSITE_URL$path" -o "$work/live-route.html"
  if ! cmp release-artifacts/react-app/index.html "$work/live-route.html"; then
    echo "::error::Full React application mismatch at $path"
    exit 1
  fi
done
for build in website react-app; do
  while IFS= read -r -d '' file; do
    asset="${file#release-artifacts/$build/assets/}"
    curl -fsS --retry 3 --max-time 30 "$PROD_WEBSITE_URL/assets/$asset" -o "$work/live-asset"
    cmp "$file" "$work/live-asset"
  done < <(find "release-artifacts/$build/assets" -type f -print0)
done
printf 'Verified ECS digests and website assets for %s\n' "$GITHUB_SHA" >> "$GITHUB_STEP_SUMMARY"

# A public release record contains only release identity, component revisions,
# immutable image digests and completed verification. No credentials or account IDs.
{
  printf '# AWS production release\n\n'
  printf 'Commit: `%s`\n\n' "$GITHUB_SHA"
  printf 'CI and deployment: https://github.com/%s/actions/runs/%s\n\n' "$GITHUB_REPOSITORY" "$GITHUB_RUN_ID"
  printf 'AWS region: `%s`\n\n' "$AWS_REGION"
  printf '| Component | ECS task revision | Image digest |\n|---|---:|---|\n'
  for k in "${components[@]}"; do
    printf '| %s | %s | `%s` |\n' "$k" "${revision[$k]##*:}" "${digest[$k]}"
  done
  printf '\nWebsite: S3/CloudFront published and served assets verified.\n'
  printf '\nAndroid: candidate APK and contract checks only; no live Android OS or eSIM deployment attested.\n'
  printf '\nFinancial acceptance: no real-payment validation implied by this infrastructure release.\n'
} > "$RUNNER_TEMP/production-release.md"

