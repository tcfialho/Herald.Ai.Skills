# ⚡ CLI Cheatsheet: High-Performance Search Flags

---

## 🗂️ `fd` (File & Directory Finder)

| Flag | Purpose | Example |
| :--- | :--- | :--- |
| `-e <ext>` | Filter by extension | `fd -e py` |
| `-t f` / `-t d` | Filter by file / directory | `fd -t d components` |
| `-H` | Include hidden files/dirs | `fd -H .env` |
| `-I` | Disable `.gitignore` filtering | `fd -I package-lock.json` |
| `-s` / `-i` | Case sensitive / insensitive | `fd -s MyClass` |
| `-g` | Glob mode (instead of regex) | `fd -g "*.spec.ts"` |
| `--max-results <N>` | Limit results | `fd --max-results 20` |

---

## 📝 `rg` (Ripgrep Content Finder)

| Flag | Purpose | Example |
| :--- | :--- | :--- |
| `-F` | Literal fixed string (fastest SIMD match) | `rg -F "Hello World"` |
| `-S` | Smart case (case-insensitive if all lowercase) | `rg -S "config"` |
| `-s` | Strict case sensitive | `rg -s "API_KEY"` |
| `-i` | Strict case insensitive | `rg -i "api_key"` |
| `-g "<glob>"` | Include/exclude files | `rg -g "*.rs" "fn main"` |
| `-n` | Show line numbers | `rg -n "TODO"` |
| `--hidden` | Search in hidden files | `rg --hidden "TOKEN"` |
| `--no-ignore` | Search in gitignored files | `rg --no-ignore "debug"` |
| `-m <N>` | Max matches per file | `rg -m 3 "pattern"` |

---

## 🐍 `search.py` (Unified Cross-Platform Search)

| Flag | Long Flag | Description |
| :--- | :--- | :--- |
| `-p` | `--path` | Base search directory (default `.`) |
| `-n` | `--name` | File/directory name pattern (glob or regex) |
| `-e` | `--ext` | File extension filter (comma-separated, e.g. `py,ts`) |
| `-c` | `--content`| Text content query |
| `-t` | `--type` | `file`, `dir`, or `any` |
| `-s` | `--case-sensitive` | Case sensitive matching |
| `-r` | `--regex` | Parse query as Regular Expression |
| `-H` | `--hidden` | Include hidden files and directories |
| `-I` | `--no-ignore` | Bypass ignore / `.gitignore` rules |
| `-m` | `--max-results` | Max results (default `50`) |
| `--engine` | `--engine` | Force engine (`auto`, `fd`, `ripgrep`, `python`) |
| `--json` | `--json` | Output structured JSON |
| `-q` | `--quiet` | Output raw paths only |
