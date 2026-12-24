#!/usr/bin/env bash
set -eu
managed=${1:?Provide the original BattleTech_Data/Managed directory}
out=${2:?Provide a new mod directory}
src=$(cd "$(dirname "$0")" && pwd)
case $(sha256sum "$managed/Assembly-CSharp.dll" | cut -d' ' -f1) in
    6daa8365d6729bca4e4a5adc6072ffbdd9f29fa4a5e3a81b0885ecd4df0ecbc8|9eaa1b3a4dfd80ac03abd47097541e9883a4fa4d4021d877b9b8faa2d23c8b2d) ;;
    *) echo 'Use a verified stock Steam build 20387569.' >&2; exit 1 ;;
esac
mkdir "$out"
refs=()
for asm in mscorlib System System.Core UnityEngine UnityEngine.CoreModule UnityEngine.TextRenderingModule UnityEngine.UIModule UnityEngine.UI UnityEngine.VideoModule 0Harmony Assembly-CSharp; do
    refs+=("-r:$managed/$asm.dll")
done
"${MCS:-mcs}" -target:library -noconfig -nostdlib -optimize+ "${refs[@]}" \
    -out:"$out/BattletechUltrawide.dll" "$src/Entry.cs" "$src/Movies.cs" "$src/Menu.cs"
cp "$src/mod.json" "$out/"
