# Benchmark: Wall-clock time with cold caches

Method (Section 10.2): Before each of 15 runs, flush file system buffers and drop the operating system's page cache, then run once. On Linux this is done by writing to the kernel's cache control file as administrator, and on macOS with the `purge` command as administrator. Windows documents no command for it, so on Windows the machine is restarted before each run.

Common rules of Section 10.2: timing benchmarks run on dedicated machines, not on shared CI runners, with frequency scaling and turbo modes disabled, the benchmark process pinned to a reserved core, and no other workload. Each report records the processor model, memory, operating system version, toolchain version, target, profile and the exact command. Results are kept as raw measurements; summaries give the median, the interquartile range, the minimum, the maximum and the number of runs. A change between two commits is reported only when a Mann-Whitney U test over the two sets of runs rejects equality at the 1 percent level.

No results are published here; the harnesses are written in milestone 10.
