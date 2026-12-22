# conditions.sh - what must be known about a machine to compare or repeat a run.
# Used by run_linux.sh and ../orbslam3/run_orbslam3.sh (". conditions.sh"), so that every experiment
# records the same things. Works on the Raspberry Pi 5, the Jetson Nano and any other Linux machine.

_temps()     { cat /sys/class/thermal/thermal_zone*/temp 2>/dev/null | tr '\n' ' '; echo; }
_clocks()    { cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq 2>/dev/null | tr '\n' ' '; echo; }
_throttled() { if command -v vcgencmd >/dev/null 2>&1; then vcgencmd get_throttled   # Raspberry Pi: 0x0 = never
               else echo "no vcgencmd on this machine"; fi; }
_swap()      { cat /proc/swaps; grep -E '^pswp(in|out) ' /proc/vmstat; }              # pages swapped since boot

conditions_before() {
  echo "== date";                 date
  echo "== kernel";               uname -a
  echo "== os";                   cat /etc/os-release 2>/dev/null; cat /etc/nv_tegra_release 2>/dev/null
  echo "== board";                tr -d '\0' < /proc/device-tree/model 2>/dev/null; echo
  echo "== cpu";                  lscpu 2>/dev/null || cat /proc/cpuinfo
  echo "== cores";                nproc
  echo "== memory";               grep -E '^(MemTotal|MemAvailable|SwapTotal)' /proc/meminfo
  echo "== page size (bytes)";    getconf PAGESIZE
  echo "== transparent huge pages"; cat /sys/kernel/mm/transparent_hugepage/enabled 2>/dev/null
  echo "== frequency governor";   cat /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor 2>/dev/null | sort | uniq -c
  echo "== perf_event_paranoid";  cat /proc/sys/kernel/perf_event_paranoid 2>/dev/null
  echo "== address randomisation (2 = on)"; cat /proc/sys/kernel/randomize_va_space 2>/dev/null
  echo "== counter devices";      ls /sys/bus/event_source/devices/ 2>/dev/null
  echo "== compiler";             gcc --version | head -1
  echo "== harness commit";       git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse HEAD 2>/dev/null || echo "not a git clone"
  echo "== clocks before (kHz)";  _clocks
  echo "== temperatures before (milli-degC)"; _temps
  echo "== throttling before";    _throttled
  echo "== swap before";          _swap
}
conditions_after() {
  echo "== clocks after (kHz)";   _clocks
  echo "== temperatures after (milli-degC)"; _temps
  echo "== throttling after";     _throttled
  echo "== swap after (compare pswpin/pswpout with before: equal = nothing was swapped)"; _swap
}
# which code made this result: checksums of the sources, and any change that is not in the commit
keep_code() {
  local here; here=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
  { echo "commit $(git -C "$here" rev-parse HEAD 2>/dev/null || echo unknown)"
    ( cd "$here" && sha256sum pmu_harness/*.c pmu_harness/*.h acceptance/*.py reproducibility/*.sh orbslam3/*.sh orbslam3/*.py )
  } > "$1/code-used.txt" 2>&1
  git -C "$here" diff HEAD -- . > "$1/code-uncommitted.diff" 2>/dev/null
  [ -s "$1/code-uncommitted.diff" ] || rm -f "$1/code-uncommitted.diff"
}
# results are never overwritten: stop if the folder already holds something
refuse_overwrite() {
  if [ -d "$1" ] && [ -n "$(ls -A "$1")" ]; then
    echo "$1 already holds a result: nothing is overwritten."
    echo "Archive the old try first (shams/archived/README.md), or choose another folder with OUT=<folder>."
    exit 1
  fi
}
