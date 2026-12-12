# SmartFit AI

**SmartFit AI** is a full-stack computer-vision application that estimates body measurements from front- and side-view images, recommends apparel sizes, and generates a lightweight virtual try-on preview.

The project combines a React and TypeScript frontend with a Python FastAPI backend. It includes image capture and quality checks, size prediction, brand-aware size mapping, product recommendations, profile history, and an offline data-science workflow for fit-feedback analysis.

## Project Links

- **Live application:** https://smart-fit-ai-two.vercel.app
- **Backend API:** https://smart-fit-ai.onrender.com
- **Interactive API documentation:** https://smart-fit-ai.onrender.com/docs
- **Repository:** https://github.com/Pranav5738/Smart-Fit-AI

> **Important:** SmartFit provides estimated measurements and sizing guidance. Results depend on image quality, pose, camera perspective, height input, and the available size charts. The confidence and return-risk values are application scores, not independently validated accuracy or actual return-probability measurements.

## Table of Contents

- [Features](#features)
- [How It Works](#how-it-works)
- [System Architecture](#system-architecture)
- [Technology Stack](#technology-stack)
- [Repository Structure](#repository-structure)
- [Getting Started](#getting-started)
- [Environment Variables](#environment-variables)
- [Image Capture Guidelines](#image-capture-guidelines)
- [API Reference](#api-reference)
- [Size Prediction and Data Science](#size-prediction-and-data-science)
- [Testing](#testing)
- [Deployment](#deployment)
- [Implementation Notes and Limitations](#implementation-notes-and-limitations)
- [Author](#author)

## Features

### Computer Vision and Measurement Estimation

- Accepts separate front-view and side-view body images.
- Uses MediaPipe Pose landmarks and OpenCV image processing.
- Estimates shoulder, chest, and waist measurements from image-space landmarks.
- Uses the supplied height, or an age-group default, to scale pixel measurements.
- Supports additional front and side frames for measurement aggregation.
- Evaluates pose, framing, lighting, and image sharpness before analysis.

### Personalized Size Recommendations

- Predicts a base clothing size from the estimated measurements.
- Supports adult, teen, and child size profiles.
- Supports male, female, and unisex body profiles.
- Supports Slim, Regular, and Relaxed fit preferences.
- Returns a confidence score, confidence level, and sizing guidance.
- Converts measurement output between centimetres and inches.

### Brand Mapping and Product Recommendations

- Applies brand- and category-aware size adjustments.
- Provides dedicated top and bottom size suggestions for supported brands.
- Filters catalog recommendations by category, occasion, weather, and colour.
- Returns product name, SKU, recommended size, and catalog image.

The current backend has explicit brand-mapping rules for **Nike** and **Zara**. The catalog source contains additional sample brand rows, but the catalog service currently filters its API results to those two brands.

### Virtual Try-On Preview

- Creates a garment overlay aligned to detected shoulder and hip landmarks.
- Returns an original-versus-overlay comparison.
- Supports single-image, side-by-side, and before/after slider views in the frontend.
- Uses a supplied garment PNG template when one is available; otherwise, it draws a procedural garment overlay.

This is a lightweight image-overlay preview, not a photorealistic generative try-on or a 3D cloth simulation.

### Profiles, History, and Privacy Controls

- User registration and sign-in.
- Access-token and refresh-token sessions.
- Profile creation, renaming, and deletion.
- Saved scan history and measurement trends.
- Profile data export and deletion endpoints.
- Shareable fit-card image generation.
- Uploaded image bytes are processed in memory by the analysis pipeline; scan results and profile records can be stored in PostgreSQL.

### Frontend Experience

- Responsive React dashboard.
- Front- and side-image upload.
- Front-image webcam capture with an optional capture timer.
- Browser-side image compression before upload.
- Capture feedback and pose guidance.
- Theme, language, unit, and high-contrast preferences.
- Loading states, page transitions, and toast notifications.
- Protected dashboard routes and public showcase/sign-in/register pages.

## How It Works

1. **Capture or upload images**  
   The user supplies a front-view image and a side-view image. The frontend can capture the front view using the webcam.

2. **Prepare and evaluate images**  
   The frontend compresses large images for upload and evaluates capture quality. The backend also exposes a quality-check endpoint that scores pose, lighting, framing, and sharpness.

3. **Extract body landmarks**  
   MediaPipe Pose detects body landmarks. OpenCV is used to decode images, calculate pixel distances, and prepare image overlays.

4. **Estimate measurements**  
   Front- and side-view pixel measurements are scaled using the user's height. When no height is supplied, the backend uses configurable age-group defaults. Chest and waist estimates use an ellipse-circumference approximation based on front and side dimensions.

5. **Predict a size**  
   The backend attempts to load the model at `Backend/models/size_model.pkl`. When a usable model is unavailable, it falls back to profile-based measurement bands. The selected fit preference can shift the resulting size.

6. **Map brands and find products**  
   The predicted size is mapped using the available brand rules. Catalog recommendations are ranked and filtered using the selected preferences.

7. **Build the result**  
   The API returns measurements, predicted size, confidence details, capture quality, brand mapping, explanations, a heuristic return-risk score, product recommendations, and try-on image data.

8. **Save and review**  
   When a profile ID is supplied, the analysis result can be saved to that profile's history for later review and trend comparison.

## System Architecture

```mermaid
flowchart TD
    A[React + TypeScript Frontend] --> B[Image Upload / Webcam Capture]
    B --> C[Browser Compression and Capture Feedback]
    C --> D[FastAPI Backend]
    D --> E[MediaPipe Pose + OpenCV]
    E --> F[Front / Side Landmark Measurements]
    F --> G[Measurement Conversion]
    G --> H[Size Predictor]
    H --> I[Fit Preference Adjustment]
    I --> J[Brand Mapping and Catalog Recommendations]
    I --> K[Confidence and Return-Risk Scoring]
    J --> L[Explainability and Response]
    K --> L
    E --> M[Virtual Try-On Overlay]
    M --> L
    L --> N[Frontend Results Dashboard]
    N --> O[(PostgreSQL Profiles and Scan History)]
```

## Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React 18, TypeScript, Vite |
| Styling and interaction | Tailwind CSS, Framer Motion |
| Routing and API calls | React Router, Axios |
| Backend | Python, FastAPI, Uvicorn, Gunicorn |
| Computer vision | MediaPipe Pose, OpenCV, NumPy |
| Machine learning | scikit-learn, joblib; XGBoost is used in the offline experiment workflow |
| Data processing | Pandas, NumPy |
| Database | PostgreSQL, psycopg |
| Frontend testing | Vitest, React Testing Library, jsdom |
| Backend testing | Pytest, HTTPX |
| Deployment configuration | Vercel, Render |

## Repository Structure

```text
Smart-Fit-AI/
├── Backend/
│   ├── main.py
│   ├── routes/
│   │   ├── analyze.py
│   │   ├── auth.py
│   │   ├── catalog.py
│   │   ├── performance.py
│   │   ├── privacy.py
│   │   ├── profiles.py
│   │   └── quality.py
│   ├── services/
│   │   ├── image_processing.py
│   │   ├── measurement_conversion.py
│   │   ├── size_predictor.py
│   │   ├── pipeline.py
│   │   ├── brand_mapping.py
│   │   ├── recommendation.py
│   │   ├── quality_checker.py
│   │   ├── explainability.py
│   │   ├── risk_scoring.py
│   │   ├── virtual_tryon.py
│   │   ├── auth_store.py
│   │   └── profile_store.py
│   ├── models/
│   │   ├── auth_schemas.py
│   │   ├── schemas.py
│   │   └── size_model.pkl
│   ├── static/
│   │   ├── catalog/products.csv
│   │   └── clothing/
│   ├── training/
│   │   ├── fit_feedback_workflow.py
│   │   ├── fit_feedback_analysis.ipynb
│   │   ├── train_size_model.py
│   │   └── tests/
│   ├── tests/
│   ├── utils/
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   └── .env.example
├── Frontend/
│   ├── src/
│   │   ├── components/
│   │   ├── contexts/
│   │   ├── data/
│   │   ├── pages/
│   │   ├── services/
│   │   ├── types/
│   │   └── utils/
│   ├── public/
│   ├── package.json
│   ├── package-lock.json
│   ├── vite.config.ts
│   ├── vitest.config.ts
│   ├── vercel.json
│   └── .env.example
├── render.yaml
└── README.md
```

### Important Directories

- `Backend/routes/`: FastAPI endpoint definitions.
- `Backend/services/`: image processing, measurement conversion, prediction, mapping, recommendations, persistence, and try-on logic.
- `Backend/models/`: request/response schemas and the runtime model artifact.
- `Backend/static/catalog/`: CSV-based sample product catalog.
- `Backend/static/clothing/`: catalog artwork and optional garment templates.
- `Backend/training/`: model-training utility and separate fit-feedback analysis workflow.
- `Backend/tests/`: backend API tests.
- `Frontend/src/pages/`: showcase, sign-in, registration, and dashboard pages.
- `Frontend/src/services/api.ts`: frontend-to-backend API client.
- `Frontend/src/contexts/`: authentication, profiles, theme, preferences, and notifications.

## Getting Started

### Prerequisites

Install the following before running the project:

- Python version compatible with MediaPipe 0.10.14 (Python 3.10 or 3.11 is a suitable starting point).
- Node.js 18 or newer and npm.
- PostgreSQL.
- Git.

### 1. Clone the Repository

```bash
git clone https://github.com/Pranav5738/Smart-Fit-AI.git
cd Smart-Fit-AI
```

### 2. Configure and Run the Backend

Open a terminal in the backend directory:

```bash
cd Backend
python -m venv .venv
```

Activate the virtual environment.

**Windows PowerShell:**

```powershell
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**

```bash
source .venv/bin/activate
```

Install the backend dependencies:

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Create a local environment file by copying the example:

**Windows PowerShell:**

```powershell
Copy-Item .env.example .env
```

**macOS / Linux:**

```bash
cp .env.example .env
```

Create a PostgreSQL database, for example:

```sql
CREATE DATABASE smartfit_ai;
```

Update the required values in `Backend/.env`:

```env
APP_NAME=SmartFit AI Backend
APP_VERSION=1.0.0
DEBUG=true
ALLOWED_ORIGINS=["http://localhost:3000"]
AUTH_TOKEN_SECRET=replace_with_a_random_secret_of_at_least_32_characters
DATABASE_URL=postgresql://postgres:YOUR_PASSWORD@localhost:5432/smartfit_ai
```

Use your own PostgreSQL username and password. `AUTH_TOKEN_SECRET` must contain at least 32 characters. Do not commit your real `.env` file or production secrets.

Start the backend from the `Backend` directory:

```bash
python -m uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

The backend will be available at:

- API root: http://localhost:8000/
- Health check: http://localhost:8000/health
- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

The authentication and profile services create their PostgreSQL tables when initialized. The PostgreSQL database itself must already exist.

### 3. Configure and Run the Frontend

Open a second terminal:

```bash
cd Frontend
npm ci
```

Create the frontend environment file.

**Windows PowerShell:**

```powershell
Copy-Item .env.example .env
```

**macOS / Linux:**

```bash
cp .env.example .env
```

Set the backend URL in `Frontend/.env`:

```env
VITE_API_BASE_URL=http://localhost:8000
```

Start the Vite development server:

```bash
npm run dev
```

Open the frontend at **http://localhost:3000**. The port is configured in `Frontend/vite.config.ts`.

### 4. Build the Frontend

```bash
npm run build
```

The production build is generated in `Frontend/dist/`.

## Environment Variables

### Backend

| Variable | Purpose |
|---|---|
| `APP_NAME` | API service name |
| `APP_VERSION` | API version string |
| `DEBUG` | Enables development/debug behaviour |
| `DATABASE_URL` | PostgreSQL connection URL; required |
| `AUTH_TOKEN_SECRET` | Secret used for access-token signing; minimum 32 characters |
| `AUTH_ACCESS_TOKEN_MINUTES` | Access-token lifetime |
| `AUTH_REFRESH_TOKEN_DAYS` | Refresh-token lifetime |
| `AUTH_MAX_FAILED_ATTEMPTS` | Failed sign-in attempts before lockout |
| `AUTH_LOCKOUT_MINUTES` | Account lockout duration |
| `AUTH_ATTEMPT_WINDOW_MINUTES` | Failed-login tracking window |
| `ALLOWED_ORIGINS` | Trusted frontend origins (JSON array or comma-separated values) |
| `CORS_ALLOW_ORIGIN_REGEX` | Optional CORS origin pattern |
| `DEFAULT_USER_HEIGHT_CM` | Default adult height used when height is not supplied |
| `MEASUREMENT_ROUND_DIGITS` | Decimal precision for measurement output |
| `CONSENT_VERSION` | Consent-policy version included in responses |
| `AUTO_DELETE_UPLOADED_IMAGES` | Privacy configuration reported by the API |
| `MODEL_PATH` | Path to the serialized size model |
| `TRYON_ASSETS_DIR` | Directory containing optional try-on garment PNG templates |
| `CATALOG_PATH` | Path to the product catalog CSV |

The full list and defaults are maintained in [Backend/.env.example](Backend/.env.example).

### Frontend

| Variable | Purpose |
|---|---|
| `VITE_API_BASE_URL` | Base URL used by the Axios API client |

The frontend defaults to `http://localhost:8000` on localhost and to the deployed Render API for non-local hosts when this variable is not set.

## Image Capture Guidelines

For more consistent landmark detection and measurement estimates:

- Provide **both** a front-view and a side-view image.
- Keep the full body visible from head to ankles.
- Stand upright and face the camera for the front image.
- Keep arms slightly away from the torso.
- Use bright, even lighting and avoid strong backlighting.
- Keep the body centred and avoid motion blur.
- Position the camera vertically around chest height, approximately 2–3 metres away.
- Enter an accurate height when available; height is used to scale image-space measurements.

The backend rejects unsupported image types, empty uploads, images that are too small for its processing requirements, and images where required pose landmarks cannot be detected reliably.

## API Reference

The backend is a FastAPI application. Full request schemas and interactive examples are available at `/docs`.

### Health

| Method | Endpoint | Description |
|---|---|---|
| GET | `/` | Service information and documentation links |
| GET | `/health` | Health-check response |

### Authentication

| Method | Endpoint | Description |
|---|---|---|
| POST | `/auth/register` | Register an account and create a session |
| POST | `/auth/signin` | Authenticate and create a session |
| POST | `/auth/refresh` | Rotate the refresh token and issue a new session |
| POST | `/auth/signout` | Revoke a refresh-token session |
| GET | `/auth/me` | Return the user associated with a bearer access token |

Passwords are stored as PBKDF2-SHA256 hashes. The authentication service also implements refresh-token rotation and failed-login lockout.

### Image Analysis and Quality

| Method | Endpoint | Description |
|---|---|---|
| POST | `/quality-check` | Score image pose, lighting, framing, and sharpness |
| POST | `/optimize-image` | Resize and compress an image for upload |
| POST | `/analyze-image` | Run the end-to-end measurement and size recommendation pipeline |

The `POST /analyze-image` endpoint accepts multipart form data.

| Field | Required | Description |
|---|---|---|
| `front_image` | Yes | Front-view image |
| `side_image` | Yes | Side-view image |
| `consent_accepted` | Yes | Must be `true` for the analysis request |
| `user_height_cm` | No | User height in centimetres |
| `fit_preference` | No | `slim`, `regular`, or `relaxed` |
| `age_group` | No | `child`, `teen`, or `adult` |
| `gender` | No | `male`, `female`, or `unisex` |
| `unit_system` | No | `cm` or `in` |
| `language` | No | `en` or `es` for capture hints |
| `extra_front_images` | No | Additional front-view frames |
| `extra_side_images` | No | Additional side-view frames |
| `product_categories` | No | Comma-separated category filters |
| `preferred_brands` | No | Comma-separated brand preferences |
| `occasions` | No | Comma-separated occasion filters |
| `weather` | No | Comma-separated weather filters |
| `color_preferences` | No | Comma-separated colour filters |
| `profile_id` | No | Profile to associate with the scan |
| `save_to_history` | No | Whether to persist the scan when a profile ID is supplied |
| `include_tryon_comparison` | No | Whether to return comparison images |

Example request:

```bash
curl -X POST "http://localhost:8000/analyze-image" \
  -F "front_image=@./front.jpg" \
  -F "side_image=@./side.jpg" \
  -F "user_height_cm=172" \
  -F "age_group=adult" \
  -F "gender=unisex" \
  -F "fit_preference=regular" \
  -F "unit_system=cm" \
  -F "preferred_brands=Nike,Zara" \
  -F "consent_accepted=true"
```

The analysis response can include:

- Estimated chest, waist, and shoulder measurements.
- Predicted size, confidence, confidence components, and prediction advice.
- Brand mappings and optional Nike/Zara top-bottom suggestions.
- Product recommendations from the local catalog.
- Capture-quality report and explanation panel.
- Heuristic return-risk score with fit alternatives.
- Virtual try-on image and optional comparison images.
- Privacy summary and optional profile/scan identifiers.

### Catalog

| Method | Endpoint | Description |
|---|---|---|
| GET | `/catalog/products` | List catalog products; supports category, occasion, weather, colour, and limit filters |
| GET | `/catalog/brands` | List brands present in the active catalog |

### Profiles and Scan History

| Method | Endpoint | Description |
|---|---|---|
| POST | `/profiles/` | Create a profile |
| GET | `/profiles/` | List profiles |
| GET | `/profiles/{profile_id}` | Get a profile |
| PUT | `/profiles/{profile_id}` | Rename a profile |
| GET | `/profiles/{profile_id}/history` | List saved scans |
| GET | `/profiles/{profile_id}/trends` | Get measurement trend points and deltas |
| GET | `/profiles/{profile_id}/export` | Export profile, history, and trends |
| DELETE | `/profiles/{profile_id}` | Delete a profile and its scans |
| DELETE | `/profiles/{profile_id}/history/{scan_id}` | Delete one saved scan |
| GET | `/profiles/{profile_id}/history/{scan_id}/fit-card` | Generate a shareable fit-card image |

### Privacy

| Method | Endpoint | Description |
|---|---|---|
| GET | `/privacy/policy` | Return the current image-processing policy and data controls |
| GET | `/privacy/download-my-data/{profile_id}` | Export profile data |
| DELETE | `/privacy/delete-my-data/{profile_id}` | Delete profile data |

## Size Prediction and Data Science

There are two distinct workflows in the repository. They should not be interpreted as the same model or as interchangeable validation.

### Runtime Size Prediction

The API runtime uses `Backend/services/size_predictor.py`:

- It attempts to load `Backend/models/size_model.pkl` through joblib.
- It uses chest, waist, and shoulder measurements for model inference.
- When the artifact is missing, invalid, or cannot make a prediction, the service falls back to profile-based size bands.
- The selected fit preference adjusts the base size: Slim shifts down one size, Regular leaves it unchanged, and Relaxed shifts up one size.
- Confidence is combined with pose and capture-quality information by the analysis pipeline.

The repository also contains `Backend/training/train_size_model.py`, which builds a Random Forest pipeline using three numeric measurements **and** categorical age-group, gender, and fit-preference inputs. The current runtime inference call supplies only the three numeric measurements. Align the training and inference feature schemas before using a newly trained output to replace the runtime model artifact.

### Offline Fit-Feedback Analysis

The separate `Backend/training/fit_feedback_workflow.py` workflow uses the Rent the Runway portion of the public [Clothing Fit Dataset for Size Recommendation](https://www.kaggle.com/datasets/rmisra/clothing-fit-dataset-for-size-recommendation).

It investigates shopper feedback labels:

- `small`
- `fit`
- `large`

It includes exploratory analysis, statistical comparisons, grouped cross-validation, Logistic Regression, Random Forest, XGBoost experiments, model evaluation, calibration analysis, error review, and SHAP explainability.

**This is a fit-feedback classification experiment. It is not a ground-truth body-measurement-to-size model and it does not validate the production API's size recommendations.** The source dataset does not contain a brand field, so it cannot establish brand-specific sizing differences.

Dataset attribution, license information, download instructions, and detailed reproduction steps are documented in [Backend/training/README.md](Backend/training/README.md). Review the original dataset terms before downloading or redistributing the data.

To run the offline workflow from the `Backend` directory:

```bash
pip install -r requirements-dev.txt
python -m kaggle auth login
python -m kaggle datasets download \
  -d rmisra/clothing-fit-dataset-for-size-recommendation \
  -f renttherunway_final_data.json \
  -p training/data --unzip

python training/fit_feedback_workflow.py \
  --data training/data/renttherunway_final_data.json \
  --output-dir training/results
```

Raw data and generated experiment results are intended to remain local and are excluded by the backend gitignore.

The figures below are **synthetic smoke-test previews**, not analysis results from the Rent the Runway dataset:

**EDA preview**

![Synthetic EDA workflow preview](Backend/training/screenshots/eda-preview.png)

**Statistical analysis preview**

![Synthetic statistical-analysis workflow preview](Backend/training/screenshots/statistics-preview.png)

**Model evaluation preview**

![Synthetic model-evaluation workflow preview](Backend/training/screenshots/evaluation-preview.png)

**SHAP explainability preview**

![Synthetic SHAP workflow preview](Backend/training/screenshots/shap-preview.png)

## Testing

### Backend

Install development dependencies from the `Backend` directory:

```bash
pip install -r requirements-dev.txt
```

The backend API tests use a PostgreSQL database configured through `TEST_DATABASE_URL`. Use a **separate disposable test database**: the test fixture truncates the authentication, profile, and scan tables before running API tests.

**PowerShell:**

```powershell
$env:TEST_DATABASE_URL = "postgresql://postgres:YOUR_PASSWORD@localhost:5432/smartfit_test"
pytest -q tests training/tests
```

**macOS / Linux:**

```bash
export TEST_DATABASE_URL="postgresql://postgres:YOUR_PASSWORD@localhost:5432/smartfit_test"
pytest -q tests training/tests
```

If `TEST_DATABASE_URL` is missing or unreachable, the database-backed API tests are skipped by the test fixture.

### Frontend

Run from the `Frontend` directory:

```bash
npm test
npm run build
```

## Deployment

### Backend — Render

The repository includes a [Render Blueprint](render.yaml) that defines:

- A Python web service using `Backend` as its root directory.
- A managed PostgreSQL database.
- A generated `AUTH_TOKEN_SECRET`.
- The Gunicorn/Uvicorn worker start command.
- `/health` as the health-check path.

The configured start command is:

```bash
gunicorn main:app --worker-class uvicorn.workers.UvicornWorker --bind 0.0.0.0:$PORT
```

Ensure the deployed service has the required environment variables and correct frontend CORS origins.

### Frontend — Vercel

Deploy the `Frontend` directory as the Vercel project root. The repository includes `Frontend/vercel.json` to rewrite application routes to `index.html`, which supports client-side routing on refresh.

Set the following Vercel environment variable:

```env
VITE_API_BASE_URL=https://smart-fit-ai.onrender.com
```

## Implementation Notes and Limitations

- **Measurement estimates:** The application derives measurements from 2D images and scaling assumptions. It is sensitive to pose, framing, lighting, camera angle, clothing, and height input. It is not a substitute for professional body measurement.
- **Prediction confidence:** A confidence score is not the same as independently measured model accuracy. The return-risk score is a heuristic derived from confidence, image quality, fit preference, and brand-size variation; it is not a measured probability of a customer returning an item.
- **Virtual try-on:** The current implementation aligns a 2D garment overlay to detected torso landmarks. It does not simulate fabric, body depth, or realistic garment deformation. The repository's product SVGs are catalog artwork, not the PNG garment templates used by the overlay service.
- **Catalog scope:** The catalog loader currently allows Nike and Zara only, even though the CSV includes sample rows for other brands. Brand-specific adjustment rules are also currently defined for Nike and Zara.
- **Consent handling:** The backend requires `consent_accepted=true` for analysis. The current frontend API client supplies this value by default; implement a clear user-facing consent step before collecting images from real users.
- **Authorization and profile ownership:** Authentication endpoints exist, but the current profile and privacy route handlers do not enforce bearer-token authentication or verify that a profile belongs to the signed-in user. Add server-side authorization and ownership checks before exposing personal profile or scan data in a multi-user production deployment.
- **Model training compatibility:** The current size-model training utility uses a different feature schema from the runtime prediction call. Reconcile those schemas before retraining or replacing `size_model.pkl`.
- **License:** A root-level `LICENSE` file is not currently present. Add an appropriate license before presenting the repository as MIT-licensed or authorizing reuse.

## Author

**Pranav Shah**

- GitHub: https://github.com/Pranav5738
- Portfolio: https://pranavshah.tech

---

If you find the project useful, consider giving the repository a star.
