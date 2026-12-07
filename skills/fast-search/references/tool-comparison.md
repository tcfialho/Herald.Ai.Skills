# 📊 Search Engines: Performance Architecture & Comparison

Understanding why `fd` and `ripgrep` (`rg`) are the fastest file and content search engines on modern hardware.

---

## 🏎️ Comparative Overview

| Feature / Metric | `fd` / `rg` (Rust) | Native `find` / `grep` | PowerShell `Get-ChildItem` | Python `os.walk` |
| :--- | :--- | :--- | :--- | :--- |
| **Language & Runtime** | Rust (Native Compiled) | C / Shell scripts | .NET CLR & PowerShell AST | CPython runtime |
| **Directory Traversal** | Parallel Multi-threaded (`ignore` crate) | Single-threaded serial | Single-threaded pipeline | Single-threaded |
| **CPU SIMD Acceleration**| AVX2, SSE2, NEON vectorization | Basic libc routines | None | None |
| **Memory Mapping** | `mmap` with fallback buffering | Buffered read streams | Object allocations per file | Object allocations per entry |
| **Regex Engine** | Rust `regex` (DFA + PikeVM) + PCRE2 JIT | GNU regex / BSD regex | .NET Regex engine | Python `re` engine |
| **Gitignore Respect** | Instant parallel skip | Manual `-prune` expressions | Manual regex exclusions | Manual parsing required |
| **Token Efficiency** | Integrates natively with `rtk` | Verbose output | Very verbose objects | Custom formatting |

---

## 🔬 Deep-Dive: File Name Search (`fd`)

1. **Parallel Directory Walking**: Uses a work-stealing thread pool to traverse filesystem directories across all available CPU cores simultaneously.
2. **Regex Compilation Strategy**: Compiles patterns once ahead-of-time and evaluates paths in memory buffers.
3. **Smart Case**: Queries with only lowercase letters perform case-insensitive matching; uppercase letters trigger case-sensitive matching automatically.
4. **Color & TTY Detection**: Bypasses ANSI styling overhead automatically in scripted / piped environments.

---

## 🔬 Deep-Dive: Content Search (`ripgrep`)

1. **SIMD Vectorization**: Scans byte streams for literal substrings using AVX2/SSE2 instructions (checking 32 or 16 bytes per single CPU clock cycle).
2. **Multi-Threading by Default**: Divides file lists across parallel threads, keeping IO queues saturated.
3. **Line Boundary Detection**: Uses vector optimizations to locate newline characters `\n` without iterating byte-by-byte.
4. **Memory-Mapped Files**: Automatically maps files into virtual memory when advantageous, avoiding user/kernel context switches.

---

## 🛡️ Fallback Engine (Multi-threaded Python `scandir`)

When compiled native tools (`fd`, `rg`) are absent, the skill automatically switches to:
- `os.scandir()`: Obtains `stat` information directly during directory iteration without extra system calls.
- `concurrent.futures.ThreadPoolExecutor`: Multi-threaded parallel file content scanning.
- Memory protection: Skips binary and oversized files (>10MB) to prevent RAM exhaustion.
