# FastAPI Calculator - Final Project

## Project Overview

This project is a complete, secure, end-to-end calculator web
application developed incrementally throughout the IS601 course.

The application supports user registration, JWT-based authentication,
calculation management using BREAD operations, and advanced
calculation reporting and analytics.

The selected final project feature is the Report/History Feature,
extended with an analytics dashboard, paginated calculation history,
operation and date-based filtering, and CSV export.

The application integrates FastAPI, PostgreSQL, SQLAlchemy,
Pydantic, HTML, CSS, JavaScript, Playwright, Docker and GitHub Actions.

## Project Links

- GitHub:
  https://github.com/rajaramnpatil/python-calculator-final

- Docker Hub:
  https://hub.docker.com/r/rajaramnpatil/python-calculator-final

- GitHub Actions:
  https://github.com/rajaramnpatil/python-calculator-final/actions

![Final Project CI/CD](https://github.com/rajaramnpatil/python-calculator-final/actions/workflows/test.yml/badge.svg)

## Application Features

### User Registration and Authentication

- User registration with username, email and password.
- Email-based and username-based authentication.
- Secure password hashing using bcrypt.
- JWT access token generation and verification.
- Duplicate username and email validation.
- Client-side and server-side input validation.
- Authenticated user profile retrieval.
- Browser session restoration and sign-out.

### Calculation BREAD Functionality

| Operation | Functionality |
|---|---|
| Browse | Display calculations belonging to the authenticated user |
| Read | Display details of an individual calculation |
| Edit | Update operands and operation and recalculate the result |
| Add | Create and save a new calculation |
| Delete | Remove a calculation after confirmation |

The application supports four arithmetic operations:

- Addition
- Subtraction
- Multiplication
- Division

Negative numbers and decimal values are supported.

The server validates operands, prevents division by zero and
rejects non-finite calculation results.

### Final Project Feature: Advanced Calculation Reporting and Analytics

The reporting feature allows authenticated users to review
statistics and historical details of their saved calculations.

#### Reporting Metrics

- Total number of calculations.
- Average first operand.
- Average second operand.
- Average calculation result.
- Minimum calculation result.
- Maximum calculation result.
- Number of calculations for each operation.
- Percentage distribution of calculation operations.

#### Calculation History

- Detailed historical calculation records.
- Newest-first sorting.
- Calculation ID, operation, operands, result and creation time.
- Server-side pagination.
- Configurable page sizes of 5, 10, 20 and 50 records.
- Previous and next page navigation.
- Automatic recovery when the last page becomes empty.

#### Report Filtering

- Filter by calculation operation.
- Filter by start date.
- Filter by end date.
- Combine operation and date filters.
- Apply and reset filters.
- Validate date ranges.
- Refresh the report using the applied filters.

Date filtering uses UTC. Both the start date and end date
are inclusive.

The same filters are applied to the reporting metrics,
operation distribution, calculation history and CSV export.

#### CSV Export

Authenticated users can download their filtered calculation
history as a CSV file.

The export contains all matching records, not just the
records displayed on the current page.

The following fields are included:

- Calculation ID
- Operation type
- First operand
- Second operand
- Result
- Creation timestamp

Exports are limited to 10,000 matching records.

If the limit is exceeded, users must narrow their filters
before downloading the report.

No passwords, access tokens or other users' records are
included in the export.

### Frontend Features

- Responsive registration and login pages.
- Authenticated calculation dashboard.
- Calculation browse, read, edit, add and delete interfaces.
- Reporting dashboard with statistical summary cards.
- Visual operation distribution chart.
- Paginated calculation history table.
- Report filtering and CSV download controls.
- Client-side input validation.
- Loading, success, empty and error states.
- Retry functionality for report loading failures.
- Responsive mobile layout with scrollable history tables.
- JWT session management and sign-out.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python 3.14 | Application development |
| FastAPI | REST API and web application |
| Pydantic | Request and response validation |
| SQLAlchemy | Object-relational mapping |
| PostgreSQL 17 | Persistent database |
| Jinja2 | HTML templates |
| HTML, CSS and JavaScript | Frontend development |
| bcrypt | Secure password hashing |
| PyJWT | JWT authentication |
| pytest | Unit and integration testing |
| pytest-cov | Python code coverage |
| Playwright | End-to-end browser testing |
| Docker | Application containerization |
| Docker Compose | Multi-container application management |
| GitHub Actions | CI/CD automation |
| Trivy | Container vulnerability scanning |

## Application Architecture

```mermaid
flowchart TD
    A[Web Browser] --> B[Registration and Login]
    A --> C[Calculation Dashboard]
    A --> D[Reporting Dashboard]

    B --> E[Authentication API]
    C --> F[Calculation BREAD API]
    D --> G[Reporting API]

    E --> H[Pydantic Validation]
    F --> I[JWT Authentication and Authorization]
    G --> I

    I --> H
    H --> J[Business Logic and Services]

    J --> K[Calculation Factory]
    J --> L[Reporting and Analytics Service]

    J --> M[SQLAlchemy ORM]
    K --> M
    L --> M

    M --> N[PostgreSQL Database]
```

The frontend communicates with the backend through REST APIs
using JSON requests and responses.

The backend validates requests, authenticates users, enforces
data ownership and performs database operations.

The application separates authentication, models, schemas,
routes, business logic and presentation into individual modules.

### Design Patterns and Implementation

The calculation factory pattern creates the appropriate
calculation object based on the requested operation.

SQLAlchemy single-table inheritance supports polymorphic
calculation models within a common calculations table.

The reporting service uses SQLAlchemy queries and database-level
aggregate functions instead of loading all records into Python.

The same shared report filtering logic is used for summary
statistics, history retrieval and CSV export.

This improves consistency, maintainability and code reuse.

Database pagination limits the number of calculation records
returned in each history request.

Numeric aggregation is used to reduce the risk of overflow
when computing averages from large finite operands.

## Database Design

The application uses two existing database tables:

### Users

- id
- username
- email
- password_hash
- created_at

### Calculations

- id
- user_id
- a
- b
- type
- result
- created_at

```mermaid
erDiagram
    USERS ||--o{ CALCULATIONS : owns

    USERS {
        int id PK
        string username UK
        string email UK
        string password_hash
        datetime created_at
    }

    CALCULATIONS {
        int id PK
        int user_id FK
        float a
        float b
        string type
        float result
        datetime created_at
    }
```

Each calculation belongs to an existing user through a
database foreign key.

Calculation results are stored in PostgreSQL and recalculated
when an existing calculation is edited.

The reporting feature generates statistics dynamically from
existing calculation records.

No additional reporting tables or database schema changes
are required.

Therefore, Alembic migrations were not required for this feature.

## Project Structure

The main application and test files are organized as follows:

```text
python-calculator-final/
├── .github/
│   └── workflows/
│       └── test.yml
├── app/
│   ├── auth/
│   │   ├── dependencies.py
│   │   └── tokens.py
│   ├── factories/
│   │   └── calculation.py
│   ├── models/
│   │   ├── user.py
│   │   └── calculation.py
│   ├── operations/
│   ├── routes/
│   │   ├── users.py
│   │   ├── calculations.py
│   │   ├── reporting.py
│   │   └── pages.py
│   ├── schemas/
│   │   ├── base.py
│   │   ├── user.py
│   │   ├── token.py
│   │   ├── calculation.py
│   │   └── reporting.py
│   ├── services/
│   │   ├── calculation.py
│   │   └── reporting.py
│   ├── static/
│   │   ├── css/
│   │   │   ├── styles.css
│   │   │   ├── dashboard.css
│   │   │   └── reports.css
│   │   └── js/
│   │       ├── auth.js
│   │       ├── register.js
│   │       ├── login.js
│   │       ├── dashboard.js
│   │       └── reports.js
│   ├── templates/
│   │   ├── base.html
│   │   ├── register.html
│   │   ├── login.html
│   │   ├── dashboard.html
│   │   └── reports.html
│   ├── config.py
│   ├── database.py
│   └── database_init.py
├── tests/
│   ├── unit/
│   │   └── test_reporting.py
│   ├── integration/
│   │   ├── test_reporting_api.py
│   │   ├── test_reporting_postgres.py
│   │   └── test_reporting_dashboard.py
│   ├── e2e/
│   │   ├── conftest.py
│   │   ├── test_authentication_e2e.py
│   │   ├── test_calculation_bread_e2e.py
│   │   ├── test_reporting_dashboard_e2e.py
│   │   ├── test_reporting_history_e2e.py
│   │   └── test_reporting_filters_export_e2e.py
│   └── conftest.py
├── .env.sample
├── Dockerfile
├── docker-compose.yml
├── main.py
├── pytest.ini
├── requirements.txt
└── README.md
```

The existing unit and integration tests from previous modules
are retained.

## REST API Endpoints

### User Management

| Method | Endpoint | Description |
|---|---|---|
| POST | /register | Register a new user |
| POST | /login | Authenticate using email and return JWT |
| POST | /users/register | User registration API |
| POST | /users/login | Username-based authentication |
| GET | /users/me | Retrieve authenticated user profile |

### Calculation BREAD API

All calculation endpoints require a valid Bearer token.

| Method | Endpoint | Operation | Success Status |
|---|---|---|---|
| GET | /calculations | Browse | 200 |
| GET | /calculations/{id} | Read | 200 |
| PUT | /calculations/{id} | Edit | 200 |
| POST | /calculations | Add | 201 |
| DELETE | /calculations/{id} | Delete | 204 |

Example calculation request:

```json
{
  "a": 20,
  "b": 5,
  "type": "multiply"
}
```

The server calculates the result as 100 and identifies the
owner using the authenticated user's JWT.

Supported operation values:

- add
- subtract
- multiply
- divide

### Reporting API

All reporting API endpoints require a valid Bearer token.

| Method | Endpoint | Description |
|---|---|---|
| GET | /reports/summary | Retrieve calculation statistics |
| GET | /reports/history | Retrieve paginated calculation history |
| GET | /reports/export | Download filtered history as CSV |

### Report Query Parameters

| Parameter | Description |
|---|---|
| type | Optional calculation operation filter |
| start_date | Optional inclusive UTC start date |
| end_date | Optional inclusive UTC end date |
| limit | History page size, between 1 and 100 |
| offset | History pagination offset |

The limit and offset parameters apply only to the history API.

Example requests:

```text
GET /reports/summary

GET /reports/summary?type=add

GET /reports/history?limit=5&offset=0

GET /reports/history?type=multiply&limit=10&offset=0

GET /reports/export?type=divide

GET /reports/summary?start_date=2026-12-01&end_date=2026-12-31
```

Example summary response:

```json
{
  "total": 4,
  "operation_counts": {
    "add": 1,
    "subtract": 1,
    "multiply": 1,
    "divide": 1
  },
  "average_a": 10.0,
  "average_b": 5.0,
  "average_result": 18.0,
  "minimum_result": 2.0,
  "maximum_result": 50.0
}
```

When no calculations match the report filters, the count is zero
and unavailable numeric statistics are returned as null.

### Error Handling

| HTTP Status | Description |
|---|---|
| 401 | Invalid credentials or missing/invalid access token |
| 404 | Calculation not found or unavailable to the current user |
| 409 | Duplicate username or email |
| 422 | Invalid request, report filter or export limit exceeded |
| 500 | Internal application or database error |
| 503 | Authentication or database service unavailable |

## Security and Data Ownership

Security is implemented across the frontend, backend and database.

### Authentication

- Passwords are securely hashed using bcrypt before storage.
- JWT access tokens are signed and include an expiration time.
- Protected APIs verify the access token.
- Browser tokens are stored in sessionStorage.
- Sign-out removes the stored browser token.

Authenticated requests include the following header:

```text
Authorization: Bearer <access_token>
```

An already-issued JWT remains valid until its expiration.

### Authorization

- Users can only access their own calculation records.
- Calculation ownership is determined from the authenticated user.
- Reporting queries are restricted to the authenticated user.
- Report exports cannot include another user's calculations.
- User identity is not accepted as a client-supplied report filter.

### Input Validation

- Client-side validation provides immediate feedback.
- Pydantic validates API requests and responses.
- Invalid operation types and operands are rejected.
- Division by zero is prevented.
- Invalid date ranges and pagination values are rejected.
- The server remains responsible for enforcing security and
  data integrity.

### Additional Security Measures

- Sensitive information is excluded from user responses.
- Report responses use Cache-Control: no-store.
- CSV exports contain only approved calculation fields.
- Database and JWT secrets are managed through environment variables.
- Docker containers run the application as a non-root user.
- Container vulnerability scanning is integrated into CI/CD.
- Docker Hub credentials are stored using GitHub Actions secrets.

For production use, deploy behind HTTPS, manage secrets securely
and review token storage, rate limiting and session-revocation
requirements.

## Local Installation

### Prerequisites

- Python 3.14
- Git
- Docker
- Docker Compose

### Clone the Repository

```bash
git clone https://github.com/rajaramnpatil/python-calculator-final.git

cd python-calculator-final
```

### Create and Activate a Virtual Environment

```bash
python3.14 -m venv venv

source venv/bin/activate
```

### Install Dependencies

```bash
python -m pip install --upgrade pip setuptools wheel

python -m pip install -r requirements.txt

python -m pip check
```

### Configure Environment Variables

For a new installation, copy the environment template:

```bash
cp .env.sample .env
```

Configure the following values in .env:

```env
APP_NAME="FastAPI Calculator - Final Project"
APP_ENV=development
DEBUG=false
LOG_LEVEL=INFO

DB_HOST=localhost
DB_PORT=5433
DB_NAME=FastAPI_db
DB_USER=postgres
DB_PASSWORD=your_database_password

JWT_SECRET_KEY=your_generated_secret_key
JWT_EXPIRATION_MINUTES=30

WEB_PORT=8006
POSTGRES_HOST_PORT=5433
```

Generate a random JWT signing key:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Add the generated key to the JWT_SECRET_KEY setting in .env.

Replace the database password placeholder with the actual
database password.

Do not commit the .env file, passwords or JWT signing keys.

### Start PostgreSQL

For a fresh Docker environment:

```bash
docker compose up -d db
```

Verify that PostgreSQL is ready:

```bash
docker exec postgres_db pg_isready -U postgres -d FastAPI_db
```

Alternatively, reuse an existing PostgreSQL development
container with matching connection settings.

The PostgreSQL container uses internal port 5432.
The local development configuration maps this to host port 5433.

Do not create a conflicting PostgreSQL container if an existing
database is already using the same container name or port.

### Initialize the Database

```bash
python -c "from app.database_init import initialize_database; initialize_database()"
```

Database initialization creates missing tables without dropping
existing tables.

### Start the Application

```bash
python -m uvicorn main:app --reload --host 127.0.0.1 --port 8006
```

## Access the Application

| Page | URL |
|---|---|
| Registration | http://localhost:8006/register |
| Login | http://localhost:8006/login |
| Calculation Dashboard | http://localhost:8006/dashboard |
| Reporting Dashboard | http://localhost:8006/reports |
| Swagger UI | http://localhost:8006/docs |
| ReDoc | http://localhost:8006/redoc |
| Health Check | http://localhost:8006/health |
| Readiness Check | http://localhost:8006/ready |

Swagger UI provides interactive API documentation for manual
endpoint testing.

## Manual Validation

### User Authentication

1. Register a new user.
2. Verify successful registration.
3. Attempt duplicate registration and verify the error.
4. Sign in with the correct credentials.
5. Verify the authenticated user profile.
6. Attempt login with incorrect credentials.
7. Verify the invalid credentials message.

### Calculation BREAD Validation

1. Sign in and open the calculation dashboard.
2. Add a calculation using 20 and 5 with multiplication.
3. Verify that the result is 100.
4. Browse the calculation history.
5. View the calculation details.
6. Edit the calculation to 40 divided by 2.
7. Verify that the result changes to 20.
8. Refresh the page and confirm the updated values are retained.
9. Attempt division by zero and verify the validation error.
10. Delete the calculation using the confirmation dialog.
11. Verify that the deleted calculation is no longer displayed.

### Reporting Validation

Create a new demonstration account with no existing calculations.

Add the following calculation records:

| First Operand | Operation | Second Operand | Result |
|---:|---|---:|---:|
| 1 | Add | 2 | 3 |
| 2 | Add | 2 | 4 |
| 3 | Add | 2 | 5 |
| 4 | Add | 2 | 6 |
| 5 | Add | 2 | 7 |
| 6 | Add | 2 | 8 |
| 10 | Subtract | 5 | 5 |
| 10 | Multiply | 5 | 50 |
| 10 | Divide | 5 | 2 |

Open the reporting dashboard and verify:

| Metric | Expected Result |
|---|---:|
| Total calculations | 9 |
| Average first operand | Approximately 5.67 |
| Average second operand | 3 |
| Average result | 10 |
| Minimum result | 2 |
| Maximum result | 50 |
| Addition count | 6 |
| Subtraction count | 1 |
| Multiplication count | 1 |
| Division count | 1 |

### Filter, Pagination and Export Validation

1. Select Add as the operation filter.
2. Apply the filter.
3. Verify that six calculations are displayed.
4. Verify that the average result is 5.5.
5. Verify that addition represents 100% of the filtered calculations.
6. Select five records per page.
7. Verify that the first page contains five records.
8. Navigate to the second page and verify one remaining record.
9. Download the CSV report.
10. Verify that all six matching records are exported.
11. Test start and end date filtering.
12. Enter a reversed date range and verify the validation error.
13. Reset the filters and verify that all nine records return.

### Security Validation

1. Open the reporting dashboard without signing in.
2. Confirm that no private reporting data is displayed.
3. Sign in as a different user.
4. Verify that another user's calculations are not displayed.
5. Verify that report statistics and CSV exports are user-specific.
6. Sign out and confirm that protected data is no longer accessible.

### Mobile Layout Validation

1. Open the application in Google Chrome.
2. Open Developer Tools.
3. Enable the device toolbar.
4. Select a mobile device or responsive viewport.
5. Open the calculation reporting dashboard.
6. Verify that summary cards and filters fit the screen.
7. Verify that the history table can be scrolled horizontally.
8. Verify that pagination and CSV download controls remain usable.

## Automated Testing

The project contains comprehensive unit, integration and
end-to-end tests.

### Unit and Integration Tests

Execute the complete backend test suite:

```bash
python -m pytest
```

Run individual test suites:

```bash
python -m pytest tests/unit -v --no-cov

python -m pytest tests/integration -v --no-cov
```

Run PostgreSQL integration tests:

```bash
python -m pytest -m postgres --no-cov
```

Run reporting-specific backend tests:

```bash
python -m pytest \
  tests/unit/test_reporting.py \
  tests/integration/test_reporting_api.py \
  tests/integration/test_reporting_postgres.py \
  tests/integration/test_reporting_dashboard.py \
  -v --no-cov
```

The complete backend test suite enforces 100% Python statement
and branch coverage using pytest-cov.

Coverage reports are generated at:

- htmlcov/index.html
- coverage.xml

The PostgreSQL integration tests use transaction-based isolation
to roll back test records.

Backend database tests should only be executed against
appropriate local development or disposable testing databases,
never production databases.

### Reporting Test Coverage

Reporting backend tests cover:

- Report schema validation.
- Correct aggregate statistics.
- Empty calculation history.
- Operation-based filtering.
- Date-based filtering.
- Invalid date ranges.
- Pagination validation.
- Stable history ordering.
- CSV generation.
- CSV export limits.
- Large numeric values.
- Database error handling.
- Missing and invalid JWT authentication.
- Cross-user data isolation.

### Playwright End-to-End Tests

Install Chromium:

```bash
python -m playwright install chromium
```

On Linux, install browser dependencies if required:

```bash
python -m playwright install --with-deps chromium
```

#### Create a Dedicated E2E PostgreSQL Database

A separate database is used for local browser testing to avoid
modifying the existing development database.

```bash
docker run -d \
  --name postgres_final_e2e \
  -e POSTGRES_USER=postgres \
  -e POSTGRES_PASSWORD=e2e_test_password \
  -e POSTGRES_DB=FastAPI_e2e \
  -p 127.0.0.1:5434:5432 \
  --health-cmd="pg_isready -U postgres -d FastAPI_e2e" \
  --health-interval=5s \
  --health-timeout=5s \
  --health-retries=10 \
  postgres:17-bookworm
```

If the dedicated test container already exists, start it instead:

```bash
docker start postgres_final_e2e
```

Verify database readiness:

```bash
docker exec postgres_final_e2e \
  pg_isready -U postgres -d FastAPI_e2e
```

The local E2E test configuration uses:

| Setting | Value |
|---|---|
| Database host | 127.0.0.1 |
| Database port | 5434 |
| Database name | FastAPI_e2e |
| Database user | postgres |

The database password in the example is for disposable local
testing only.

The E2E database settings can be overridden using
E2E_DB_PORT, E2E_DB_NAME and E2E_DB_PASSWORD.

#### Execute Browser Tests

```bash
python -m pytest tests/e2e -v --no-cov
```

Execute only the reporting browser tests:

```bash
python -m pytest \
  tests/e2e/test_reporting_dashboard_e2e.py \
  tests/e2e/test_reporting_history_e2e.py \
  tests/e2e/test_reporting_filters_export_e2e.py \
  -v --no-cov
```

The pytest fixtures automatically:

- Start a separate FastAPI server.
- Find an available local server port.
- Initialize the E2E database.
- Generate an independent JWT signing key.
- Launch Chromium.
- Create independent browser contexts.
- Generate unique test accounts.
- Close browser sessions and stop the server after testing.

Browser screenshots and server logs are available under:

```text
test-results/e2e/
```

Stop the dedicated test database when testing is complete:

```bash
docker stop postgres_final_e2e
```

### Playwright Test Scenarios

| Test Category | Passing Tests |
|---|---:|
| User registration and authentication | 8 |
| Calculation BREAD operations | 15 |
| Reporting dashboard | 9 |
| Calculation reporting history | 8 |
| Report filtering and CSV export | 13 |
| Total | 53 |

Positive and negative browser tests include:

- Successful registration and login.
- Invalid credentials and registration inputs.
- Complete calculation BREAD lifecycle.
- Calculation ownership validation.
- Correct calculation summary and operation distribution.
- Empty report handling.
- Pagination and page size changes.
- Combined operation and date filtering.
- CSV export of all matching records.
- CSV export failures and retry.
- Unauthorized report access.
- Rejected JWT session handling.
- Cross-user reporting and export isolation.
- Responsive mobile layout.

## Final Test Results

| Metric | Result |
|---|---:|
| Unit and integration tests | 738 passed |
| Playwright end-to-end tests | 53 passed |
| Total passing tests | 791 |
| Covered Python statements | 755 / 755 |
| Covered Python branches | 94 / 94 |
| Backend statement coverage | 100% |
| Backend branch coverage | 100% |

Browser tests run separately from Python coverage measurement
because they interact with the application through a separately
running FastAPI server.

## Docker Deployment

### Build and Run with Docker Compose

For a fresh Docker environment:

```bash
docker compose up -d --build
```

The configured services include:

- FastAPI application.
- PostgreSQL database.
- Persistent PostgreSQL storage.
- Docker bridge network.
- Application and database health checks.

The local application image is:

```text
python-calculator-final:local
```

With WEB_PORT=8006, access the application at:

```text
http://localhost:8006/login
```

Docker Compose uses internal database hostname db and port 5432.

Do not launch a second conflicting PostgreSQL container when
reusing an existing development database.

### Pull the Published Docker Image

```bash
docker pull rajaramnpatil/python-calculator-final:latest
```

### Verify Published Image Architecture

```bash
docker buildx imagetools inspect \
  rajaramnpatil/python-calculator-final:latest
```

The published image supports:

- linux/amd64
- linux/arm64

### Run the Published Application

The following command demonstrates running the published image
using an existing PostgreSQL container connected to the
python-orm_app_network Docker network.

Verify the network and database container before running:

```bash
docker network ls

docker network inspect python-orm_app_network

docker ps
```

Run the published application:

```bash
docker run -d \
  --name fastapi_calculator_final_published \
  --network python-orm_app_network \
  --env-file .env \
  -e APP_NAME="FastAPI Calculator - Final Project" \
  -e DB_HOST=postgres_db \
  -e DB_PORT=5432 \
  -p 127.0.0.1:8007:8000 \
  rajaramnpatil/python-calculator-final:latest
```

The existing PostgreSQL container, Docker network and valid
.env configuration are prerequisites for this command.

For a fresh installation without an existing database network,
use the Docker Compose setup described above.

### Verify the Published Application

```bash
docker ps

docker logs fastapi_calculator_final_published

docker inspect fastapi_calculator_final_published \
  --format '{{.State.Health.Status}}'

curl http://localhost:8007/health

curl http://localhost:8007/ready
```

Verify that reporting APIs require authentication:

```bash
for endpoint in summary history export; do
  curl -s -o /dev/null -w "$endpoint: %{http_code}\n" \
    "http://localhost:8007/reports/$endpoint"
done
```

Expected HTTP status for each unauthenticated report request:

```text
401
```

The published application is accessible at:

| Page | URL |
|---|---|
| Registration | http://localhost:8007/register |
| Login | http://localhost:8007/login |
| Calculation Dashboard | http://localhost:8007/dashboard |
| Reporting Dashboard | http://localhost:8007/reports |
| Swagger UI | http://localhost:8007/docs |

The published Docker image was pulled, started and manually
validated against the existing PostgreSQL database.

## CI/CD Pipeline

The GitHub Actions workflow automates backend testing, browser
testing, Docker image building, security scanning and deployment.

The workflow runs on pushes to main, pull requests targeting
main and manual workflow execution.

```mermaid
flowchart TD
    A[GitHub Push or Pull Request] --> B[Start PostgreSQL]
    B --> C[Install Python Dependencies]
    C --> D[Initialize Database]
    D --> E[Run Unit and Integration Tests]
    E --> F[Enforce 100 Percent Backend Coverage]
    F --> G[Install Playwright Chromium]
    G --> H[Run 53 Playwright Tests]
    H --> I[Upload Test and Coverage Reports]
    I --> J[Build Docker Image]
    J --> K[Trivy Security Scan]
    K --> L{Main Branch}
    L -->|Yes| M[Publish Multi-Architecture Docker Image]
    L -->|No| N[Complete Validation]
```

### Test Job

- Starts a PostgreSQL service container.
- Installs and verifies application dependencies.
- Initializes the database.
- Executes all unit and integration tests.
- Enforces 100% backend coverage.
- Installs Playwright Chromium.
- Executes all browser tests.
- Uploads test results and coverage reports.

### Security Job

- Runs only after the test job succeeds.
- Authenticates with Docker Hub.
- Builds the Docker image.
- Executes Trivy vulnerability scanning.
- Blocks deployment when qualifying HIGH or CRITICAL
  vulnerabilities are detected.

The configured scan ignores vulnerabilities for which a fix
is not yet available.

### Deployment Job

- Runs only after successful testing and security scanning.
- Publishes images only from the main branch.
- Uses GitHub Actions secrets for Docker Hub authentication.
- Builds images for linux/amd64 and linux/arm64.
- Publishes latest and Git commit SHA image tags.
- Uses Docker registry build caching.

### Required GitHub Actions Secrets

- DOCKERHUB_USERNAME
- DOCKERHUB_TOKEN

These credentials must be configured securely in GitHub
and must never be committed to the repository.

### CI/CD Artifacts

The workflow publishes the following artifacts:

- Test execution results.
- JUnit XML reports.
- Playwright screenshots and server logs.
- HTML coverage reports.
- XML coverage reports.

Artifacts are retained for 14 days.

### Verified Pipeline Status

The final feature implementation successfully completed:

- Automated backend testing.
- Automated Playwright browser testing.
- Docker image security scanning.
- Multi-architecture Docker Hub deployment.
- Manual verification of the published application.

## Additional Enhancements

The following features extend the basic reporting requirements:

- Visual operation distribution chart.
- Server-side database aggregation.
- Paginated calculation history.
- Combined operation and date filters.
- Secure CSV export.
- Mobile-responsive reporting dashboard.
- Report loading and export retry functionality.
- Cross-user data isolation.
- Automated recovery from an empty final history page.
- Multi-architecture Docker images.
- 100% backend statement and branch coverage.

## Conclusion

This final project demonstrates the complete development
lifecycle of a Python-based web application.

The application integrates a secure backend, persistent database,
responsive frontend, automated testing, containerization,
security scanning and continuous delivery.

The advanced reporting feature builds on the existing
calculation application and provides meaningful statistics,
historical information and data export capabilities.

All 791 automated tests passed with 100% backend statement
and branch coverage. The Docker image was successfully published
to Docker Hub and manually validated.

## Author

Rajaram Patil

MS in Computer Science  
New Jersey Institute of Technology

IS601 - Python for Web API Development