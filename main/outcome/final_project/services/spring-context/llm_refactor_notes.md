```markdown
## Refactoring Notes: Extracting `spring-context` Service

**Goal:** Extract `spring-context` into a standalone service/module.

### 1. New Module Setup

*   **Module Name:** `spring-context` (or a more specific name if this is a sub-component of a larger context service).
*   **Repository/Location:**
    *   **Option A (Monorepo):** Create a new Gradle subproject `spring-context` within the existing repository structure. This is often the simplest initial step for extraction.
    *   **Option B (Separate Repository):** Create a new Git repository for `spring-context`. This requires more setup for CI/CD, versioning, and dependency management.
*   **Build System:** Continue using Gradle.

### 2. `spring-context.gradle` Refactoring

*   **File Location:** Move `spring-context/spring-context.gradle` to the root of the new `spring-context` module (e.g., `spring-context/build.gradle` if it's a standalone project, or `spring-context/spring-context.gradle` if it's a subproject).
*   **Plugins:**
    *   `id 'org.springframework.build.runtimehints-agent'`: This plugin is specific to Spring Framework's build. It should be moved as-is.
    *   `apply plugin: "kotlin"`: This indicates Kotlin is used. Ensure Kotlin build setup is correctly configured in the new module.
*   **Description:** Update the `description` to reflect its new standalone nature if necessary.
*   **Dependencies:** This is the most critical section.
    *   **Internal Spring Dependencies:**
        *   `api(project(":spring-aop"))`
        *   `api(project(":spring-beans"))`
        *   `api(project(":spring-core"))`
        *   `api(project(":spring-expression"))`
        *   `optional(project(":spring-instrument"))`
        *   **Action:** These `project(...)` dependencies must be converted to external library dependencies. For example, `api(project(":spring-aop"))` will likely become `api("org.springframework:spring-aop:<version>")`. Determine the appropriate versions for these artifacts. This implies `spring-context` will now depend on *published* versions of these Spring modules.
    *   **External Dependencies:**
        *   `api("io.micrometer:micrometer-observation")`
        *   `compileOnly("com.google.code.findbugs:jsr305")`
        *   `optional("io.micrometer:context-propagation")`
        *   `optional("io.projectreactor:reactor-core")`
        *   `optional("jakarta.annotation:jakarta.annotation-api")`
        *   ... (all other `optional` and direct dependencies)
        *   **Action:** These dependencies should be moved as-is to the new `build.gradle` file. Ensure their versions are explicitly defined or managed by a BOM.
    *   **Missing Dependencies (`security`, `settings`):**
        *   The prompt states `spring-context` "Depends on: ['security', 'settings']". However, these are not listed in the provided `spring-context.gradle` file.
        *   **Action:** Investigate how `spring-context` currently uses `security` and `settings`.
            *   If `spring-context` truly *depends on* these, add them as `api` or `implementation` dependencies in the new `build.gradle` file. For example: `api(project(":security"))` and `api(project(":settings"))` if they are internal modules, or `api("com.example:security-service:<version>")` if they are external.
            *   If the dependency is implicit (e.g., through runtime configuration or a higher-level module that uses both), clarify this relationship. If `spring-context` *provides* services that `security` and `settings` consume, then the prompt's statement might be misleading, and no action is needed here. **Assume for now that `spring-context` needs them and add them as dependencies.**
*   **Version Management:** Establish a clear strategy for managing dependency versions (e.g., Gradle Version Catalogs, Spring Boot's dependency management plugin, or explicit versions).

### 3. `AnnotationProcessorBenchmark.java` Refactoring

*   **