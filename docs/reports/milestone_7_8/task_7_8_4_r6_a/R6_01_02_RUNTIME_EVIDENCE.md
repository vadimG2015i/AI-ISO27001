# R6-01 and R6-02 — Focused Runtime Evidence

These are focused Pylance-selected-interpreter code-snippet observations, not
pytest results. `packaging.requirements` was hidden through `sys.modules` during
the fallback checks to exercise the production no-`packaging` branch.

## R6-01 — fallback requirement parsing

After the remediation:

| Input | Fallback result |
|---|---|
| `demo==1..2`, `demo==1+`, `demo>=>1` | `None` (`UNKNOWN`) |
| `demo[a,]`, `demo;`, `demo; arbitrary text` | `None` (`UNKNOWN`) |
| `demo==1.0rc1`, `demo==1.0.post1`, `demo==1.0.dev1` | `demo` |
| `demo==1.0+local.1` | `demo` |
| `demo>1.0+local.1`, `demo~=1.0+local.1` | `None` (`UNKNOWN`) |
| `demo[]`, `demo[http2,socks]` | `demo` |
| `demo==1.*`, `demo!=1.2.*` | `demo` |
| `demo>=1.*` | `None` (`UNKNOWN`) |

Before the fix, the fallback accepted `demo>1.0+local.1`, which the selected
`packaging` parser rejected as an invalid requirement. The fallback now keeps
local version labels only in `==`/`!=` specifiers. Empty extras are accepted
because `packaging.Requirement("demo[]")` accepts them.

## R6-02 — recursive constraint inheritance

Direct calls to `_requirements_declares()` with temporary include files
returned:

| Include scenario | Result |
|---|---|
| Ordinary requirements `-r nested.txt`, package declared in nested file | `True` |
| Ordinary requirements `-c nested.txt`, package only constrained | `False` |
| Constraint `-c constraints.txt` → `-r nested.txt` → package | `False` |
| Constraint including another constraint that contains the package | `False` |
| Multi-level `-c` → `-r` → `-c` → `-r` → package | `False` |
| Cyclic include | `None` (`UNKNOWN`) |
| Missing include | `None` (`UNKNOWN`) |
| Traversal include | `None` (`UNKNOWN`) |

The required chain `requirements.txt -> -c constraints.txt -> -r nested.txt ->
synthetic==1.0` returned `False`, so the constrained package was not treated as
a declared dependency. `_requirements_declares()` required no code change.
