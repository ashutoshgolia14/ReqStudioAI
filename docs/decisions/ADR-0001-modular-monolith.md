# ADR-0001: Modular monolith for the initial backend

- **Status:** Accepted by technical architecture baseline
- **Context:** ReqStudio requires clear logical boundaries while starting as a locally deployed product.
- **Decision:** Implement the backend as a modular monolith initially. Keep module ownership and interfaces explicit. Infrastructure dependencies may run in separate containers.
- **Consequences:** Lower local operational complexity while preserving future extraction options. Module boundaries must be maintained in code and tests.
- **Source:** ReqStudio Technical Architecture v1.0, Sections 2 and 10.