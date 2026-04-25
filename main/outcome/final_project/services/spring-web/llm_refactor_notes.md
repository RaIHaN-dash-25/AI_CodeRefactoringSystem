```markdown
## Refactoring Notes: Extracting `spring-web` Service

**Goal:** Extract `spring-web` into a standalone Gradle module.

**Current State Analysis:**
*   `spring-web` is defined by `spring-web/spring-web.gradle` and contains benchmark code in `spring-web/src/jmh/java`.
*   It has