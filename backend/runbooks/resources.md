# Memory and restarts

## Process killed for memory
A log line about out of memory together with restarts means the memory limit was reached. If the limit was lowered, restore it. If memory grows until the process dies, look for an unlimited cache and set a maximum number of entries. Restarting alone only delays the next crash.
