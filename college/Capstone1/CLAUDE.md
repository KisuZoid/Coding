# CLAUDE.md — AutoInspect-X

Operating manual for Claude Code in this repository. `init.md` is the session
start protocol; this file is the reference for tooling, MCP servers, and
engineering rules.

**Precedence:** user instruction → `CLAUDE.md` / `AGENTS.md` → skill suggestions
→ default model behaviour.

---

## 1. Project summary

AutoInspect-X is a photo-first vehicle damage inspection: it turns one
photograph into a pixel-level damage mask and an honest, conversational
explanation. Repair cost and repair action prediction are out of scope
(ADR 0011).

```
Photo (attached in the chat composer)
      ↓
Capture-quality gate (blur / dark / glare / framing / visibility)
      ↓  on rejection → 200 QUALITY_FAILED + assistant retake guidance
Damage segmentation (selected catalogue model; `final60_hybrid_seed42` by default) — 7-channel argmax
      ↓
Evidence payload (classes, image-denominator area ratios, confidence,
      low-confidence flag, quality, model metadata) + predicted-mask overlay
      ↓
Assistant chat (LangChain ChatGroq when a key is set; offline stub otherwise)
      ↓  optional consent
Follow-up questions
```

Hidden-damage risk prediction is **optional**, and only in scope if real
ground-truth labels become available.

---

## 2. Machine environment (verified 2026-09-07)

| Tool | Status |
|---|---|
| Node.js | v22.22.2 (via nvm) |
| npm | present |
| Python (default shell) | 3.13.12 (miniconda3) |
| uv | 0.11.11 — preferred Python dependency manager |
| Docker | present |
| Vercel CLI | **not installed** (`npm i -g vercel` if deployment work starts) |
| n8n CLI | **not installed** |

### AI workstation environment (use this for ML work)

The **`ai`** conda environment is the ML workstation and the only environment with a
CUDA-enabled PyTorch. Use it for anything that needs `torch`, model training, or
GPU inference. Do **not** install CUDA/torch runtimes into the base environment.

```bash
source ~/miniconda3/etc/profile.d/conda.sh && conda activate ai
```

Verified in `ai` (2026-09-07):

| Package | Version |
|---|---|
| Python | 3.12.13 |
| torch | 2.5.1+cu121 |
| torchvision | 0.20.1+cu121 |
| transformers | 5.9.0 |
| opencv-python / opencv-contrib-python | 4.13.0.92 |
| numpy | 2.4.3 |
| scikit-learn | 1.8.0 |
| pandas | 2.3.3 |
| matplotlib | 3.10.9 |
| mlflow | 3.11.1 |

Hardware: **NVIDIA GeForce RTX 3050 Laptop GPU, ~4 GB VRAM, CUDA 13.0 driver**.
Treat this as constrained GPU hardware (brief §29): lazy loading, small batches,
mixed precision, gradient accumulation.

**Not present in `ai`:** `ultralytics`, `pycocotools`, `albumentations`. Add
`pycocotools` (needed to read COCO segmentation) as a dev/research dependency when
the dataset-audit work begins; justify any other add.

---

## 3. MCP servers

| Server | Status | Use for |
|---|---|---|
| `claude_ai_Supabase` | Connected | Database inspection and migrations — **see the warning below** |
| `playwright` | Configured | Browser verification once a UI exists |
| Vercel plugin server | Configured | Deployment work only, and only when deployment is actually relevant |
| `github` | **Failing to connect** — "Incompatible auth server: does not support dynamic client registration" | GitHub issues/PRs. Report the failure to the user rather than assuming no access exists. |
| n8n | **Not configured** | See `init.md` §4 for how to check and where automation would live |

### Supabase warning

The connected account has exactly one project, **Physios Plus CRM V3**
(`nykalxhmbupsarhicrtd`), which belongs to a **different** product.
AutoInspect-X currently has **no** Supabase project.

- Never run `execute_sql`, `apply_migration`, or any write tool against
  `nykalxhmbupsarhicrtd` from this repository.
- Resolve the correct project from `.env` (`SUPABASE_URL` subdomain), never from
  memory or from the project list ordering.
- Do not create a Supabase project without explicit user approval — it costs money.

---

## 4. Skills and plugins — routing rules

Use the smallest relevant tool set. Do not invoke overlapping skills for the
same task.

| Task | Skill / tool |
|---|---|
| Frontend visual work | `ui-ux-pro-max` |
| Browser verification of a running UI | Playwright MCP |
| GitHub issues / PRs | GitHub MCP (currently unavailable) |
| Current library or API documentation | Context7 |
| Deployment / Vercel | Vercel skills and MCP — only when deploying |
| Engineering workflow, TDD, debugging | `superpowers` |
| Generic reusable skill | `everything-claude-code`, only when clearly relevant |

Rules:

- Verify any ambiguous package name against its exact repository before installing.
- Do not install additional MCP servers without a concrete need.
- `AGENTS.md` and this file take precedence over generic skill suggestions.

---

## 5. Repository layout

Present today:

```
AutoInspect-X/
├── docs/
│   ├── architecture/    # Current system architecture and model boundary
│   ├── research/        # Literature review and implementation reconciliation
│   ├── ml/              # ML engineering guidelines
│   └── decisions/       # ADRs 0001–0015
├── ml/
│   ├── datasets/        # CarDD audit and typed data adapter
│   ├── models/          # ResNet34UNet, HybridSegmentation, legacy Cardd models
│   ├── training/        # Research-only training pipeline
│   ├── evaluation/      # Full-split metrics and qualitative evaluation
│   ├── inference/       # Architecture-aware production engine
│   └── experiments/     # Tracked run records/registry; checkpoints ignored
├── apps/
│   ├── api/              # FastAPI routes, model catalogue, container, state
│   └── web/              # Next.js photo-first demo
├── public/               # Cinematic frame sequences
├── tests/                # API, engine, catalogue, and integration tests
├── init.md               # Session bootstrap protocol
├── CLAUDE.md             # This file
├── AGENTS.md             # Agent rules
├── MEMORY.md             # Compact current state
├── TASKS.md              # Current task tracker
├── LOGIC.md              # Workflow and automation logic
├── RUNBOOK.md            # Local operating instructions
├── README.md
├── pyproject.toml        # Python tooling configuration
├── .env.example
└── .gitignore
```

Dataset roots (`datasets/`) are git-ignored; commit `ml/datasets/reports/`
documentation instead. Key ADRs: 0003 (training/inference separation), 0004 (ground-truth labelling
policy), 0005 (CarDD has no part masks → only image-denominator area ratio is
derivable), 0006 (segmentation framework), 0010 (CarddHybrid and arch-tagged
checkpoints), 0011 (photo-first scope; cost/repair/questionnaire removed), 0012
(five-model runtime catalogue and partial final-100 record), and 0013 (current
Dice + Focal training objective).

`apps/web/`, `apps/api/`, and `ml/inference/` exist today (photo-first demo,
ADR 0011). Still planned, deliberately **not** created yet — create each only
when a task justifies it:

```
packages/shared/
scripts/       automation/n8n/
```

### Dependency direction

```
web       → api contracts
api       → domain → application → infrastructure
ml        → datasets / models / evaluation
web      ↛ ml internals
api      ↛ training internals
training ↛ frontend
```

No direct cross-boundary imports.

---

## 6. Backend rules

- Python, FastAPI, Pydantic, pytest, Ruff, mypy, uv.
- Layering: router → application service → domain → infrastructure.
- Business logic never lives in route handlers.
- Do not create ORM models, repositories, services, or endpoints before their
  responsibilities are known.
- Future logical modules: inspections, damages, reports, models. No
  repair/cost module will be added — those are out of scope (ADR 0011).

## 7. Frontend rules

- React with TypeScript, strict typing, accessible components, responsive layouts.
- Every view handles loading, error, and empty states explicitly.
- Consistent typography, spacing, and a restrained professional visual system.
- Avoid: random gradients, heavy glassmorphism, decorative cards with no semantic
  purpose, emoji as interface decoration, mixed icon libraries, over-animation,
  generic template-dashboard aesthetics.
- The interface must clearly separate the model's **predicted mask** (a MODEL
  PREDICTION, preliminary when `low_confidence`) from verified damage extent.
  Repair cost, repair action, and workshop quotes never appear in the UI.
- Planned screens: the photo-first chat demo plus Inspection Upload, Inspection
  Result, Damage Visualization, Inspection History, Report, Settings.

## 8. ML rules

- Training and inference stay separate. Training code never lives in the API app.
- Never hard-code dataset paths, secrets, or experiment parameters. The
  explicit model catalogue is the only committed model-ID/path allowlist;
  legacy custom paths come from configuration.
- Detail lives in `docs/ml/ml-engineering-guidelines.md`.

---

## 9. Quality gates

Backend commands use the `ai` conda environment:

```bash
ruff check apps/ ml/ tests/ conftest.py
ruff format --check apps/ ml/ tests/ conftest.py
python -m mypy apps/ ml/ tests/
python -m pytest tests/
```

Frontend commands run in `apps/web`:

```bash
npm run lint -- --max-warnings=0
npm run typecheck
npm run build
npx playwright test
```

- GPU training never runs in CI.
- ML evaluation belongs to explicit experiment runs, not the normal test suite.
- Browser tests use Playwright, once a UI exists.

## 10. Secrets and data

- Real secrets never enter the repository. Update `.env.example` instead.
- Never commit datasets, trained checkpoints, API keys, tokens, passwords,
  certificates, or cloud credentials.

## 11. AI coding discipline

1. **Inspect before coding.** Search for existing files, helpers, hooks,
   services, components, models, schemas, and utilities before adding new ones.
2. **Minimal change.** Smallest coherent change; no unrelated refactors.
3. **No speculative abstraction.** No interfaces, factories, generic wrappers, or
   registries for hypothetical requirements.
4. **No dead code.** Remove unused imports, variables, functions, components,
   commented-out production code, unreachable logic, and obsolete configuration
   before finishing.
5. **No fake production logic.** No `TODO`/`pass`/mock output/hard-coded
   prediction/fake database response presented as real behaviour, unless the task
   explicitly asks for scaffolding and it is clearly marked as such.
6. **Dependency discipline.** Before adding a dependency, check existing
   dependencies and the standard library, decide whether it is a runtime,
   development, or research dependency, and document why it was added.

## 12. Session bookkeeping

At the end of every working session, update:

- `TASKS.md` — current phase, completed work, active work, and next task.
- `MEMORY.md` — what changed, and the reasoning behind it.
- `LOGIC.md` — only when workflow or automation logic changed.
