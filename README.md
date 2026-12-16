# Evidence Forge (`forge-four`)

Evidence Forge is an Apache-2.0 competition entry for Physical-Engineering's Last Exam (PLE), declared for `google-cloud/gemini-3.8-flash`.

## Architecture

- **`serve.py` & `taskbridge.py`**: Exposes the PLE evaluator WebSocket protocol via Google's Apache-2.0 `taskbridge.py` and reads `MODEL_*` / `OPENAI_*` configuration from the container environment.
- **`harness.py`**: Orchestrates a bounded 4-phase execution loop (`baseline`, `deepen`, `audit`, `repair`) capped at 31 model calls per task, with read-only independent audit isolation (`audit` phase restricts actions to `READ`, `CALC`, `TOOLS`, `FEM`, `ENERGY`, `LIST`, and `DONE`) and atomic `SHIP` / `TEXT` / `BIM` delivery verification by readback. Short-budget tasks (`<= 900s`) use a single bounded `brief` loop.
- **Typed Fast-Paths & Compilers**:
  - `books.py`, `records.py`, `workshop.py`, `plant.py`, `membrane.py`, `thermal.py`: Multi-document evidence indexing and typed engineering calculators for complex ZIP deliverables (hydraulics, HVAC plant/cooling tower thermal balance, diaphragm membrane finite-element equilibrium, lifecycle economics, formatted DXF/XLSX/PDF/CSV generation).
  - `draw.py`, `vision.py`, `grid.py`, `reconcile.py`, `bake.py`, `emit.py`, `route.py`: Drawing/OCR coordination using `tessdata_fast` 4.1.0 (`eng.traineddata`, pinned by SHA-256 in `install_ocr.py`, Apache-2.0).
  - `router.py`, `design.py`, `frames.py`, `land.py`, `ifc_writer.py`: Typed layout and numerical CSV routing, road-first site massing, and STEP/IFC generation.
  - `tools_ecc.py`, `operators.py`, `solver.py`, `pack.py`, `publish.py`: In-process Python/SciPy/FEM operators and structural delivery checks.

## Verification

From this repository root:

```bash
python3 -m py_compile *.py
python3 -m unittest discover -s ops -p 'test_*.py' -v
```

From a separate PLE kit checkout:

```bash
uv run python -m kit validate /path/to/entry
uv run python -m kit check /path/to/entry --env-file local.env
uv run python eval/run.py /path/to/entry --env-file local.env
```
