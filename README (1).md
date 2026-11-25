# Personalized FDA Food-Recall System

EE547 final project by **Chenyueyi Zhang** and **Jessica Li**.

The application lets users add food items by scanning a barcode or entering its digits, retrieve product details from Open Food Facts, and compare saved items with FDA food-recall records. Users can review potential matches and provide additional information, while administrators can review uncertain or disputed results.

## Project status

This README documents the planned code structure and proposed file ownership. A file appearing here does not mean its functionality has been implemented, tested, or deployed. Empty files are scaffolding. Add verified setup instructions and implementation status as development progresses.

## Team responsibilities

- **Jessica Li — food identification and management:** barcode decoding, product lookup, food-item confirmation and editing, and supporting application infrastructure.
- **Chenyueyi Zhang — recall matching and review:** recall ingestion, text-embedding matching, lot-code checks, asynchronous processing, and consumer and administrator review interfaces.
- **Both members:** agree on data and API contracts, integrate the workflows, deploy to AWS, and test the complete application.

The two workflow assignments follow the team's agreed division. Ownership of shared infrastructure below is a **proposed allocation for workload balance**, to be confirmed together. A primary owner coordinates changes; both members may contribute.

## File responsibilities

All paths below are relative to the repository root. These describe the intended locations; existing code should be integrated without overwriting it.

### Frontend

| File | Purpose | Primary owner |
| --- | --- | --- |
| `frontend/index.html` | Barcode entry and photo selection, product confirmation, and food-list management interface. | Jessica |
| `frontend/matches.html` | Consumer interface for reviewing potential recalls, matching evidence, and review actions. | Chenyueyi |
| `frontend/admin.html` | Administrator interface for reviewing uncertain or disputed matches and user feedback. | Chenyueyi |
| `frontend/css/styles.css` | Shared styling for forms, lists, results, and processing states. | Jessica; Chenyueyi contributes review-page styles |
| `frontend/js/api.js` | Shared backend request helpers, authentication handling, and response/error handling. | Jessica; both agree on API contracts |
| `frontend/js/barcode.js` | Decode barcode photos in the browser and allow users to verify the decoded digits. | Jessica |
| `frontend/js/food-items.js` | Connect product lookup, confirmation, saving, editing, and food-list actions to backend endpoints. | Jessica |
| `frontend/js/matches.js` | Load matching jobs and results, display evidence, and submit consumer review decisions. | Chenyueyi |
| `frontend/js/admin.js` | Load administrator review records and submit review decisions. | Chenyueyi |

Authentication UI can initially be incorporated into `index.html` and its supporting JavaScript. If separate login files become necessary, Jessica will coordinate their addition.

### Backend application and shared infrastructure

| File | Purpose | Primary owner |
| --- | --- | --- |
| `backend/app/__init__.py` | Mark the application directory as a Python package; may remain empty. | Jessica |
| `backend/app/main.py` | Create the FastAPI application, register routes, configure middleware, and expose a health endpoint. | Jessica; Chenyueyi provides her routers |
| `backend/app/config.py` | Load environment-based database, AWS, external API, and model settings. | Shared; each member adds settings for her components |
| `backend/app/database.py` | Configure PostgreSQL connections and database-session lifecycle. | Jessica; both agree on access patterns |
| `backend/app/models.py` | Define shared database entities and relationships for users, products, food items, recalls, jobs, matches, and reviews. | Jessica maintains the shared structure; Chenyueyi defines recall, job, match, and review requirements |
| `backend/app/schemas.py` | Define request and response validation models and shared field names. | Shared; each member maintains schemas for her endpoints |
| `backend/app/auth.py` | Authenticate users, identify the current user, and enforce consumer/admin access and record ownership. | Jessica; Chenyueyi applies access checks to her endpoints |
| `backend/app/queue.py` | Provide SQS submission and consumption helpers and agreed message formats. | Chenyueyi; Jessica integrates lookup and food-save triggers |

### Backend API routes

| File | Purpose | Primary owner |
| --- | --- | --- |
| `backend/app/api/__init__.py` | Mark the API directory as a Python package; may remain empty. | Jessica |
| `backend/app/api/products.py` | Accept barcode lookup requests and return product details or lookup-job information, depending on the implemented processing mode. | Jessica |
| `backend/app/api/food_items.py` | Create, list, edit, and remove a user's food items; trigger matching after saving or relevant edits. | Jessica; Chenyueyi supplies the matching-job interface |
| `backend/app/api/jobs.py` | Return authorized job status, errors, and completion information for frontend polling. | Chenyueyi; Jessica integrates product-lookup jobs |
| `backend/app/api/recalls.py` | Provide browsing and querying of stored recall records. | Chenyueyi |
| `backend/app/api/matches.py` | Return ranked matches and evidence; accept consumer feedback and administrator review actions. | Chenyueyi |

Recall browsing ownership is proposed as part of Chenyueyi's recall workflow. Authentication routes can initially be registered through `main.py` using helpers in `auth.py`; Jessica can add a dedicated route file if needed.

### Backend services

| File | Purpose | Primary owner |
| --- | --- | --- |
| `backend/app/services/__init__.py` | Mark the services directory as a Python package; may remain empty. | Jessica |
| `backend/app/services/lookup.py` | Query Open Food Facts, standardize product fields, handle lookup failures, and support product caching. | Jessica |
| `backend/app/services/ingestion.py` | Retrieve openFDA records, normalize fields, retain source information, and insert or update recalls without duplicating records. | Chenyueyi |
| `backend/app/services/matching.py` | Generate pretrained text embeddings, rank recall candidates using similarity and structured evidence, and persist results. | Chenyueyi |
| `backend/app/services/lot_checks.py` | Compare user-provided lot codes with recall information and distinguish agreement, conflict, and missing or unresolved information. | Chenyueyi |

Services contain business logic that can be called independently of HTTP routes and SQS workers. Similarity scores rank possible matches; they do not establish whether a particular package is affected. Missing lot information must remain explicit.

### Background workers

| File | Purpose | Primary owner |
| --- | --- | --- |
| `backend/workers/__init__.py` | Mark the workers directory as a Python package; may remain empty. | Chenyueyi |
| `backend/workers/lookup_worker.py` | Consume product-lookup jobs, call the lookup service, and update job status/results when asynchronous lookup is implemented. | Jessica |
| `backend/workers/ingestion_worker.py` | Consume import jobs, call the ingestion service, and schedule comparisons for new or updated recalls. | Chenyueyi |
| `backend/workers/matching_worker.py` | Consume matching jobs, load saved items and recalls, run matching, persist results, and update job status. | Chenyueyi |

Workers handle job lifecycle, acknowledgements, and failures; services handle the underlying work. The lookup worker is a planned asynchronous component. Its presence does not imply that an existing synchronous lookup endpoint already uses SQS.

### Database migrations, tests, and sample data

Individual files in these directories will be added when the corresponding implementation is ready. Names below are suggestions, not claims that tests or migrations already exist.

| Directory or suggested file | Purpose | Primary owner |
| --- | --- | --- |
| `backend/migrations/` | Versioned database schema changes. Coordinate changes affecting shared tables before applying them. | Jessica coordinates; both contribute migrations for their entities |
| `backend/tests/test_lookup.py` | Test product normalization, missing products, incomplete fields, and external service failures. | Jessica |
| `backend/tests/test_products_api.py` | Test product-lookup endpoint validation, responses, and error handling. | Jessica |
| `backend/tests/test_food_items.py` | Test food-item ownership, persistence, updates, and matching-job submission. | Jessica |
| `backend/tests/test_ingestion.py` | Test recall normalization and repeated imports updating rather than duplicating records. | Chenyueyi |
| `backend/tests/test_matching.py` | Test candidate ranking, evidence handling, and result persistence on controlled examples. | Chenyueyi |
| `backend/tests/test_lot_checks.py` | Test lot agreement, conflict, missing values, and unsupported formats. | Chenyueyi |
| `backend/tests/test_matching_worker.py` | Test matching-job processing, status updates, and failure/retry behavior. | Chenyueyi |
| Other files in `backend/tests/` | Add focused tests for authentication, ingestion workers, review APIs, and integration as those features are implemented. | Owner of the corresponding component; integration tests shared |
| `data/samples/` | Small, non-sensitive development fixtures with clearly identified source and purpose. | Jessica: product/food-item samples; Chenyueyi: recall/matching samples |

### Scripts and deployment

| File | Purpose | Primary owner |
| --- | --- | --- |
| `scripts/import_recalls.py` | Run a limited recall import manually for development and initial database loading, reusing the ingestion service. | Chenyueyi |
| `scripts/submit_matching_job.py` | Submit a matching job for an existing food item to exercise the background workflow. | Chenyueyi |
| `deploy/provision.sh` | Document or automate required AWS resource provisioning and configuration. | Shared; each member configures resources for her components |
| `deploy/configure_schedule.sh` | Configure EventBridge Scheduler to submit recall-ingestion jobs to the agreed SQS queue. | Chenyueyi; both confirm AWS configuration |
| `backend/requirements.txt` | List Python application and worker dependencies. | Jessica coordinates; both add dependencies for their components |
| `backend/Dockerfile` | Define the backend container environment and runtime requirements. | Jessica; Chenyueyi supplies worker/model requirements |
| `docker-compose.yml` | Define API, worker, and development database services, commands, networking, and environment configuration. | Chenyueyi; Jessica confirms API and lookup configuration |

Container and AWS details must be verified during implementation. Do not mark a service as deployed based only on the presence of deployment files.

### Repository-level files and placeholders

| File | Purpose | Primary owner |
| --- | --- | --- |
| `.env.example` | Document configuration variable names and safe example values, without real credentials. | Shared; each member adds her required settings |
| `.gitignore` | Exclude credentials, local environments, caches, and generated artifacts from Git. | Jessica; both propose required exclusions |
| `README.md` | Explain scope, file responsibilities, setup, verified run commands, and integration contracts. | Shared; each member documents her components |
| `.gitkeep` in otherwise empty directories | Keep planned empty directories in Git; remove when no longer needed. | Owner of the containing directory; no application logic required |

## Integration contracts to agree before connecting components

### Food-item fields

The proposed shared food-item payload is:

```json
{
  "barcode": "012345678905",
  "product_name": "Example cereal",
  "brand": "Example brand",
  "package_size": "300 g",
  "lot_code": null,
  "best_by_date": null
}
```

- Keep barcodes as strings to preserve leading zeros.
- Product lookup supplies descriptive product information. Lot codes and best-by dates are package-specific user inputs.
- The database assigns the food-item ID and associates the item with its authenticated owner.
- Both members must agree on validation, optional fields, date format, and how missing values are represented.

### Matching trigger and job status

1. Jessica's food-item endpoint saves a new item or a relevant edit.
2. It creates a job and submits an agreed message containing at least `job_id` and `food_item_id`.
3. Chenyueyi's matching worker loads the saved data, computes candidates, and stores results.
4. The frontend polls the job endpoint and requests results when processing finishes.

Suggested states are `queued`, `running`, `completed`, and `failed`. Both members must agree on retries, failure details, and how edits prevent outdated results from replacing newer ones. Queue names and final message schemas are not fixed by this README.

### Results and review

Agree on a response containing the food-item identifier, recall identifier, ranking score, supporting/conflicting evidence, missing details, and review state. Keep automated matching evidence separate from consumer and administrator decisions. Restrict users to their own items and results; restrict administrator actions by role.

## Development sequence

1. Confirm shared food-item fields, database entities, and API/job formats.
2. Develop the workflows independently using small fixtures: Jessica builds food lookup and saving; Chenyueyi builds recall import and matching.
3. Connect food saves to matching jobs and connect results to the review interfaces.
4. Verify persistence, access control, failures, and retries.
5. Deploy the integrated services to AWS and test the complete user workflow.

## Setup and execution

Setup and execution instructions are pending implementation. Empty scaffolding files are not runnable. Replace this section with verified dependency installation, environment configuration, database migration, local startup, testing, and AWS deployment commands once available.
