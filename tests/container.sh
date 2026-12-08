#!/bin/sh
# Runs against a new disposable workspace. The live workspace is untouched.
set -eu
engine=${CONTAINER_ENGINE:-podman}
image=${LINK_TEST_IMAGE:-localhost/link-research:0.2.1}
port=${LINK_TEST_PORT:-18080}
name="link-check-$$"
state=$(mktemp -d)
cleanup() {
  "$engine" stop "$name" >/dev/null 2>&1 || true
  "$engine" rm "$name" >/dev/null 2>&1 || true
  rm -r -- "$state"
}
trap cleanup EXIT
umask 077
"$engine" run -d --name "$name" --memory=1g --memory-swap=1g --cpus=2 \
  --cap-drop=ALL --security-opt=no-new-privileges -p "127.0.0.1:$port:8080" "$image"
url="http://localhost:$port"
curl --retry 5 --retry-all-errors -fsS "$url/api/health"
"$engine" exec -i "$name" python - < tests/provision.py > "$state/password"
python3 tests/smoke.py create "$state/case.json" --url "$url" --password-file "$state/password"
"$engine" restart "$name"
python3 tests/smoke.py verify "$state/case.json" --url "$url" --password-file "$state/password"
# Use a fresh process window so role tests can assert the configured login ceiling.
"$engine" restart "$name"
curl --retry 5 --retry-all-errors -fsS "$url/api/health"
python3 tests/access.py --url "$url" --password-file "$state/password"
"$engine" run --rm -i --memory=1g --entrypoint python "$image" - < tests/migration.py
