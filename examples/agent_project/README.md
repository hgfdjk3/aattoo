# Atom Agent Example

Run a small provider that exposes a complex `drive` source type, source hierarchy, source content, search, and a `summarize` tool.

```bash
python examples/agent_project/app.py
```

You can also run the exported ASGI app:

```bash
uvicorn examples.agent_project.app:app --reload --port 8000
```
