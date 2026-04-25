Here are practical refactoring notes for extracting the `spring-core` service/module, focusing on the provided files and dependencies.

---

### Refactoring Notes: Extracting `spring-core` Service

**Goal:** To make `spring-core` a standalone, self-contained Gradle module or project, resolving its stated dependency on `security` and handling its specific build configurations.