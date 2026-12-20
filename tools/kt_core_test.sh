#!/usr/bin/env bash
# Compile and run android/core JVM tests WITHOUT Gradle (uses the Kotlin compiler bundled in Gradle's lib dir).
# Offline fallback for sandboxes where Gradle cannot download plugins. Usage: tools/kt_core_test.sh [GRADLE_LIB_DIR]
set -euo pipefail
L="${1:-$(dirname "$(readlink -f "$(command -v gradle)")")/../lib}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)/android/core"
OUT="$(mktemp -d)"
KC="$L/kotlin-compiler-embeddable-2.0.21.jar:$L/kotlin-stdlib-2.0.21.jar:$L/kotlin-script-runtime-2.0.21.jar:$L/kotlin-reflect-2.0.21.jar:$L/kotlinx-coroutines-core-jvm-1.6.4.jar:$L/trove4j-1.0.20200330.jar:$L/annotations-24.0.1.jar:$L/kotlin-daemon-embeddable-2.0.21.jar"
STD="$L/kotlin-stdlib-2.0.21.jar"; JU="$L/junit-4.13.2.jar:$L/hamcrest-core-1.3.jar"
kc() { java -cp "$KC" org.jetbrains.kotlin.cli.jvm.K2JVMCompiler -no-stdlib -no-reflect "$@" 2>&1 | grep -v -E "^Picked up|^warning:" || true; }
kc -cp "$STD" -d "$OUT/main" "$ROOT"/src/main/kotlin
kc -cp "$STD:$OUT/main:$JU" -d "$OUT/test" "$ROOT"/src/test/kotlin
CLASSES=$(cd "$OUT/test" && find . -name '*Test.class' | sed 's#^\./##; s#\.class$##; s#/#.#g')
java -cp "$STD:$OUT/main:$OUT/test:$JU" org.junit.runner.JUnitCore $CLASSES 2>&1 | grep -v "^Picked up\|^_JAVA\|^\s*at \(org.junit\|java.base\|jdk\)" | tail -${TAIL:-40}
