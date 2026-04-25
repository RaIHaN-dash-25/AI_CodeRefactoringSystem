Here are practical refactoring notes for extracting the `integration-tests` service.

---

### Refactoring Notes: Extracting `integration-tests` Service

**Goal:** Extract the `integration-tests` module into a standalone project/repository.

**Current State:**
*   A Gradle module named `integration-tests`.
*   Contains its own `build.gradle` and a single test class.
*   Dependencies on other `project("...")` modules (e.g., `:spring-aop`, `:spring-beans`) and external libraries.

---

#### 1. Relocation

*   **Move Directory:** Move the entire `integration-tests` directory to its new, independent location (e.g., a new Git repository, or a new top-level directory in a monorepo structure).

#### 2. Gradle Build Configuration (`integration-tests/integration-tests.gradle`)

*   **Rename Build File:** If this is the *only* module in the new repository, rename `integration-tests.gradle` to `build.gradle` in the new root directory.
*   **Root `settings.gradle`:** If creating a new repository, create a `settings.gradle` (or `settings.gradle.kts`) file at the root of the new repository.
    *   Example: `rootProject.name = 'spring-integration-tests'`
*   **Dependency Resolution:** This is the most critical change. All `project("...")` dependencies must be converted to external, versioned dependencies.
    *   **Spring Framework Dependencies:**
        *   `testImplementation(project(":spring-aop"))` becomes `testImplementation("org.springframework:spring-aop:<spring-version>")`
        *   Apply this pattern to all `project(":spring-...")` dependencies:
            *   `:spring-aop` -> `org.springframework:spring-aop`
            *   `:spring-beans` -> `org.springframework:spring-beans`
            *   `:spring-context` -> `org.springframework:spring-context`
            *   `:spring-core` -> `org.springframework:spring-core`
            *   `:spring-core-test` -> `org.springframework:spring-core-test`
            *   `:spring-expression` -> `org.springframework:spring-expression`
            *   `:spring-jdbc` -> `org.springframework:spring-jdbc`
            *   `:spring-orm` -> `org.springframework:spring-orm`
            *   `:spring-test` -> `org.springframework:spring-test`
            *   `:spring-tx` -> `org.springframework:spring-tx`
            *   `:spring-web` -> `org.springframework:spring-web`
    *   **Spring Test Fixtures Dependencies:**
        *   `testImplementation(testFixtures(project(":spring-aop")))` becomes `testImplementation("org.springframework:spring-aop-test-fixtures:<spring-version>")`
        *   Apply this pattern to all `testFixtures(project(":spring-..."))` dependencies:
            *   `testFixtures(project(":spring-aop"))` -> `org.springframework:spring-aop-test-fixtures`
            *   `testFixtures(project(":spring-beans"))` -> `org.springframework:spring-beans-test-fixtures`
            *   `testFixtures(project(":spring-core"))` -> `org.springframework:spring-core-test-fixtures`
            *   `testFixtures(project(":spring-tx"))` -> `org.springframework:spring-tx-test-fixtures`
    *   **External Dependencies:**
        *   Existing external dependencies (e.g., `jakarta.inject:jakarta.inject-api`, `org.aspectj:aspectjweaver`, `org.hsqldb:hsqldb`, `org.hibernate.orm:hibernate-core`) are fine, but their versions must be explicitly managed.
*   **Version Management:**
    *   Introduce a consistent way to manage versions for all dependencies.
    *   **Recommendation:** Use a `platform` dependency (BOM) for Spring Framework, e.g., `testImplementation(platform("org.springframework:spring-framework-bom:<spring-version>"))`. This will manage versions for all `org.springframework` artifacts.
    *   Define versions for other external dependencies (