#!/usr/bin/env bash
# Read-only production reconciliation; never publishes or restarts services.
set -euo pipefail
umask 077
test "$(aws sts get-caller-identity --query Account --output text)" = "$PROD_AWS_ACCOUNT"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
printf '## AWS production reconciliation\n\nVerification-only run; no application deployment requested.\n\n' >> "$GITHUB_STEP_SUMMARY"
for service in "$PROD_CHECKOUT_SERVICE" "$PROD_AGENTIC_SERVICE" "$PROD_WORKFLOW_SERVICE"; do
  aws ecs describe-services --cluster "$PROD_ECS_CLUSTER" --services "$service" > "$work/service.json"
  jq -e '(.failures|length)==0 and (.services|length)==1 and (.services[0] | .status=="ACTIVE" and .desiredCount>0 and .runningCount==.desiredCount and (.deployments|length)==1 and .deployments[0].rolloutState=="COMPLETED")' "$work/service.json" >/dev/null
  td=$(jq -er '.services[0].taskDefinition' "$work/service.json")
  mapfile -t tasks < <(aws ecs list-tasks --cluster "$PROD_ECS_CLUSTER" --service-name "$service" --desired-status RUNNING --query 'taskArns[]' --output text | tr '\t' '\n')
  (( ${#tasks[@]} > 0 ))
  aws ecs describe-tasks --cluster "$PROD_ECS_CLUSTER" --tasks "${tasks[@]}" > "$work/tasks.json"
  count=$(jq -er '.services[0].desiredCount' "$work/service.json")
  jq -e --arg td "$td" --argjson count "$count" '(.failures|length)==0 and (.tasks|length)==$count and all(.tasks[]; .taskDefinitionArn==$td and .lastStatus=="RUNNING" and (.containers|length)>0 and all(.containers[]; .lastStatus=="RUNNING" and ((.imageDigest // "") | test("^sha256:[a-f0-9]{64}$"))))' "$work/tasks.json" >/dev/null
  printf '### %s\n\n' "$service" >> "$GITHUB_STEP_SUMMARY"
  jq -r '.tasks[].containers[] | "- " + .name + ": " + .imageDigest' "$work/tasks.json" >> "$GITHUB_STEP_SUMMARY"
  while IFS= read -r group; do
    aws elbv2 describe-target-health --target-group-arn "$group" > "$work/health.json"
    jq -e '(.TargetHealthDescriptions|length)>0 and all(.TargetHealthDescriptions[]; .TargetHealth.State=="healthy")' "$work/health.json" >/dev/null
  done < <(jq -r '.services[0].loadBalancers[].targetGroupArn' "$work/service.json")
done
aws s3api head-object --bucket "$PROD_WEBSITE_BUCKET" --key index.html --query '{release:Metadata.release,size:ContentLength}' > "$work/site.json"
jq -e '.size>0' "$work/site.json" >/dev/null
printf '\nWebsite deployed release: %s\n' "$(jq -r '.release // "unrecorded"' "$work/site.json")" >> "$GITHUB_STEP_SUMMARY"
curl -fsS --retry 3 --retry-delay 2 --max-time 20 "$PROD_WEBSITE_URL/" >/dev/null
curl -fsS --retry 3 --retry-delay 2 --max-time 20 "$PROD_AGENTIC_HEALTH_URL" >/dev/null
printf '\nProduction health verified. No changes made. Release identity is observed, not asserted to match this documentation commit.\n' >> "$GITHUB_STEP_SUMMARY"
