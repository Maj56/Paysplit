# PaySplit – Technology and Tool Choices

## 1. Programming Language: Python

Python was selected as the primary programming language for PaySplit because of its readability, flexibility, and extensive ecosystem for backend development.

It provides a practical foundation for implementing business logic, handling financial operations, validating data, and integrating with external services.

## 2. Backend Framework: FastAPI

FastAPI was used to build the PaySplit REST API.

It was selected because it:
- Supports efficient API development.
- Provides automatic OpenAPI documentation.
- Integrates with Pydantic for request validation.
- Supports dependency injection for database sessions and authentication.
- Makes it possible to build an independent backend that can serve web and mobile applications.

## 3. Database: PostgreSQL

PostgreSQL was selected as the primary database because PaySplit handles financial records that require reliable data storage and consistency.

It provides relational data modelling, database transactions, foreign-key constraints, unique constraints, and precise numeric data types.

It is used to store users, wallets, beneficiaries, deposits, transactions, split rules, and ledger records.

## 4. Database Management: SQLAlchemy and Alembic

**SQLAlchemy** was used as the Object Relational Mapper (ORM) to interact with PostgreSQL through Python models and database queries.

**Alembic** was used to manage database migrations. It allows database structures to evolve in a controlled and versioned manner as the application develops.

## 5. Data Validation: Pydantic

Pydantic was used to define request and response schemas and validate incoming API data.

It helps ensure that submitted information follows the expected data types and validation rules before application processing.

## 6. Security: PyJWT, Argon2 and Environment Variables

The following tools were used to support application security:

- **PyJWT:** Handles JSON Web Token creation and validation for user authentication.
- **Argon2:** Hashes user passwords securely instead of storing plain-text passwords.
- **FastAPI HTTPBearer:** Handles bearer-token authentication for protected endpoints.
- **python-dotenv:** Loads configuration values from environment variables during local development.

Sensitive configuration values, such as database credentials and API keys, are kept outside the source code.

## 7. External Service Integrations

PaySplit uses external services for financial operations and communication.

- **Flutterwave:** Used for payment processing, dedicated virtual account operations, and transfer integration.
- **Ninja:** Used for bank-related services, including bank information lookup and account verification.
- **Brevo:** Used for transactional email delivery, including email verification and OTP communication.

These integrations allow PaySplit to communicate with external service providers instead of independently implementing those services.

## 8. HTTP Client: HTTPX

HTTPX was used to make HTTP requests to external services. It provides the communication layer needed to interact with third-party APIs and process their responses.

## 9. Development Environment: Visual Studio Code

Visual Studio Code was used as the primary development environment.

It provided source-code editing, project navigation, integrated terminal access, Python development support, debugging, and Git integration.

Development was carried out locally on a Windows environment.

## 10. Version Control: Git and GitHub

Git was used for version control and tracking changes throughout development.

GitHub was used to host the public source-code repository, making the project accessible for review and collaboration.

**Repository:** https://github.com/Maj56/Paysplit

## 11. Deployment Platform: Render

Render was selected to deploy and host the PaySplit backend API.

It supports deployment from a GitHub repository and provides a publicly accessible endpoint for external clients.

The application configuration and database connection are supplied through environment variables.

## 12. API Documentation and Testing: OpenAPI, Swagger UI and Postman

FastAPI automatically generates an OpenAPI specification describing the API endpoints, request structures, response schemas, and authentication requirements.

Swagger UI, available at `/docs`, provides an interactive interface for exploring and testing the API.

Postman was selected as an additional API testing tool. A PaySplit Postman collection was generated from the OpenAPI specification to organize requests into categories such as authentication, KYC, wallets, beneficiaries, and split rules.

These tools make it possible to test the backend independently without requiring a frontend application.

## 13. Development Architecture

PaySplit follows a modular backend architecture that separates:

- **Routers:** Handle incoming HTTP requests and API endpoints.
- **Schemas:** Define and validate request and response data.
- **Models:** Represent database tables and relationships.
- **Services:** Contain business logic and external service integrations.
- **Core:** Contains shared configuration and security functionality.

This separation improves maintainability, readability, and the ability to extend the application.

Financial operations also use database transactions and ledger records to support consistent recording of money movements.

## Conclusion

The technologies used in PaySplit were selected to provide a maintainable foundation for an API-driven financial application.

Python and FastAPI power the backend, PostgreSQL manages persistent data, SQLAlchemy and Alembic handle database operations, and external services support payment, banking, and email functionality.

GitHub and Render support source-code management and deployment, while OpenAPI, Swagger UI, and Postman support API documentation and testing.

Together, these tools provide the foundation for PaySplit's automated income distribution functionality.