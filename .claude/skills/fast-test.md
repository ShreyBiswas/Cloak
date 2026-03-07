Run the test suite. By default run only fast tests. If the user says "all tests" or "including slow", add `-m slow` flag.

Fast tests (default):
```bash
cd /home/shrey/ComputingProjects/VarsityHack/Cloak && .venv/bin/pytest tests/ -v
```

All tests including slow:
```bash
cd /home/shrey/ComputingProjects/VarsityHack/Cloak && .venv/bin/pytest tests/ -v -m slow
```

If a `.venv` doesn't exist in Cloak, use the parent venv:
```bash
cd /home/shrey/ComputingProjects/VarsityHack/Cloak && /home/shrey/ComputingProjects/VarsityHack/.venv/bin/pytest tests/ -v
```

Report results clearly. If tests fail, show the failure output and suggest fixes.
