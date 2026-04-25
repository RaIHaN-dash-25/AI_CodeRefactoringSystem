```markdown
# Refactoring Notes: Extracting `spring-core-test`

**Goal:** Extract the `spring-core-test` module into a new, independent service module. Based on its content (AOT agent, `RuntimeHintsAgent`, `HintType`), a more descriptive name would be `spring-aot-agent`.

## 1. Create New Module