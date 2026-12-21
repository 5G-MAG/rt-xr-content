#!/usr/bin/env bash
# Validate glTF assets with the 5G-MAG glTF-Validator (MPEG extensions support).
#
# Usage:
#   tools/validate-gltf.sh                  # all tracked *.gltf / *.glb files
#   tools/validate-gltf.sh --staged         # staged *.gltf / *.glb files (pre-commit hook)
#   tools/validate-gltf.sh <file|dir>...    # given files, or *.gltf / *.glb under given dirs
#
# Options:
#   -a, --all-messages   print warnings, infos and hints too (default: errors only)
#
# The validator is GLTF_VALIDATOR if set, otherwise `gltf_validator` on the PATH.
# Exit code is 1 if at least one asset has errors, 2 if the validator is missing.
set -u

validator="${GLTF_VALIDATOR:-gltf_validator}"
if ! command -v "$validator" >/dev/null 2>&1; then
  cat >&2 <<EOF
glTF validator not found: '$validator'. Build it (needs Dart 2.19, the fork does not build with Dart 3):
  git clone -b feature/scene-validator https://github.com/5G-MAG/glTF-Validator.git
  cd glTF-Validator && dart pub get && dart compile exe bin/gltf_validator.dart -o gltf_validator
then put it on the PATH or set GLTF_VALIDATOR=/path/to/gltf_validator.
EOF
  exit 2
fi

cd "$(git rev-parse --show-toplevel)" || exit 2

msg_flag="-m"
files=()
args=()
for a in "$@"; do
  case "$a" in
    -a|--all-messages) msg_flag="-a" ;;
    *) args+=("$a") ;;
  esac
done

list() { git ls-files "$@" -- '*.gltf' '*.glb'; }
if [ "${#args[@]}" -eq 0 ]; then
  while IFS= read -r f; do files+=("$f"); done < <(list)
elif [ "${args[0]}" = "--staged" ]; then
  while IFS= read -r f; do files+=("$f"); done \
    < <(git diff --cached --name-only --diff-filter=ACMR -- '*.gltf' '*.glb')
else
  for a in "${args[@]}"; do
    if [ -d "$a" ]; then
      while IFS= read -r f; do files+=("$f"); done < <(find "$a" -type f \( -name '*.gltf' -o -name '*.glb' \) | sort)
    else
      files+=("$a")
    fi
  done
fi

[ "${#files[@]}" -eq 0 ] && { echo "No glTF assets to validate."; exit 0; }

failed=()
for f in "${files[@]}"; do
  # -o: report to stdout (discarded), so no .report.json is written next to the asset
  if ! "$validator" "$msg_flag" -o "$f" >/dev/null; then
    failed+=("$f")
  fi
done

echo
echo "Validated ${#files[@]} asset(s), ${#failed[@]} with errors."
for f in "${failed[@]+"${failed[@]}"}"; do echo "  FAIL $f"; done
[ "${#failed[@]}" -eq 0 ]
