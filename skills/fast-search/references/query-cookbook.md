# 📖 Search Query Cookbook

Practical search patterns for everyday and complex developer scenarios.

---

## 🔍 Scenario 1: Locate Files by Exact or Partial Name

```bash
# Find any file containing "config" in its name
fd config

# Find exact file named "docker-compose.yml"
fd -g "docker-compose.yml"

# Find files starting with "test_" and ending with ".py"
fd "^test_.*\.py$"
```

---

## 🔍 Scenario 2: Search Specific File Extensions

```bash
# List all Markdown and YAML files in the workspace
fd -e md -e yaml -e yml

# Find all TypeScript files in src/
fd -e ts . src/

# Find all JSON files modified recently (under 1 day)
fd -e json --changed-within 1d
```

---

## 🔍 Scenario 3: Fast Content Search (Functions, Classes, Strings)

```bash
# Find all occurrences of a function definition across the codebase
rg "def get_user_profile"

# Search for React Hook usage in .tsx files only
rg -g "*.tsx" "useCallback"

# Find variable assignments with literal matching (escapes regex special chars)
rg -F "API_ENDPOINT = 'https://"
```

---

## 🔍 Scenario 4: Complex Hybrid Queries with Python Helper

```bash
# Search for '.py' files containing 'class ' in their content
python scripts/search.py -p . -e py -c "class "

# Search within hidden directories (.github, .gemini) for a specific token
python scripts/search.py -p . -n "config" -H -I

# Query and return formatted JSON output for programmatic ingestion
python scripts/search.py -p . -n "test" -e "py" --json
```

---

## 🔍 Scenario 5: Search Ignored / Hidden / Build Artifacts

```bash
# Search inside .gitignore files (e.g. node_modules, dist, .env)
fd -H -I "build-manifest.json"
rg --hidden --no-ignore "PORT=8080"
```
