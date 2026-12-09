# AppliancePartMatch AI — Final Project Report

**Author:** Charles Butler  
**Course:** CS 452 — Database Modeling Concepts  
**Repository:** [Part-Replacement-Project](https://github.com/charliethebrown12/Part-Replacement-Project)  
**Demo:** [https://youtu.be/FUsUq-Q0glg](https://youtu.be/FUsUq-Q0glg)

## Project summary

AppliancePartMatch is a PostgreSQL-backed application for finding aftermarket replacement parts that fit specific appliance models. It connects appliance models, OEM part numbers (including superseded numbers and aliases), aftermarket SKUs, and fitment evidence so the app can show a match with a clear verification status instead of guessing.

## Why this project interests me

I make CNC-machined metal replacements for appliance parts that are commonly made of plastic and can crack. The first product is a stainless-steel replacement knob. The part itself is only useful if customers can tell whether it fits their appliance, so I wanted to build a system that makes that fitment information easier to collect, review, and explain.

## System diagrams

### Core relational model

```mermaid
erDiagram
    APPLIANCES ||--o{ PART_COMPATIBILITY : has
    OEM_PARTS ||--o{ PART_COMPATIBILITY : identifies
    AFTERMARKET_PARTS ||--o{ PART_COMPATIBILITY : matches
    OEM_PARTS o|--o{ OEM_PARTS : superseded_by
    OEM_PARTS ||--o{ PART_DIMENSIONS : measured_as
    AFTERMARKET_PARTS ||--o{ PART_DIMENSIONS : measured_as
    OEM_PARTS ||--o{ PART_DRAWINGS : has
    AFTERMARKET_PARTS ||--o{ PART_DRAWINGS : has
```

`part_compatibility` is the enriched many-to-many junction table. It stores confidence, verification status, source type, and an evidence excerpt for each appliance/OEM/aftermarket-part relationship. The self-reference in `oem_parts` records a supersession chain; `oem_canonical` uses a recursive query to resolve an old number to its current number.

`orders` records Stripe sessions and an SKU as text; it is not modeled as a foreign-key relationship to `aftermarket_parts` in the current schema.

### Data and request flow

```mermaid
flowchart LR
    SRC["Forum or manual text"] --> LLM["LLM structured extraction"]
    LLM --> CHECK["Grounding and range checks"]
    CHECK -->|"accepted as AI_EXTRACTED"| DB[("PostgreSQL")]
    DB --> REVIEW["Staff review queue"]
    REVIEW -->|"verify or reject"| DB
    CUSTOMER["Customer search"] --> UI["Streamlit app"]
    UI --> CORE["core.py queries"]
    CORE --> DB
```

## Database and application design

The schema separates appliances, OEM parts, and our aftermarket parts. A compatibility row references one record from each, avoiding duplicated appliance and product details while preserving provenance for each claimed fit. Unique constraints prevent duplicate model, OEM part, SKU, or compatibility combinations. Foreign keys protect references, and checks constrain confidence, statuses, quantities, and dimensions.

The recursive `oem_canonical` view follows multi-step supersession chains, with a depth limit to prevent runaway recursion if data is malformed. Search accepts either an appliance model or an OEM part number and normalizes case, whitespace, and `/AA` suffixes. It excludes rejected rows and ranks human-verified rows ahead of AI-extracted rows.

The Streamlit app has customer pages for shopping and fit lookup, plus staff pages for reviewing fitment rows, recording dimensions and drawings, and viewing pilot metrics. Staff actions require login. Per-reviewer passwords can be stored as PBKDF2-SHA256 hashes in Streamlit secrets; the app also supports a shared admin password for a small prototype. Database credentials are read from environment variables or Streamlit secrets, not source code.

## AI integration

The ingestion script can use either Anthropic or OpenAI to extract structured fitment candidates from text. The model is asked for a fixed set of fields, including the model number, OEM part number, confidence, and an exact evidence quote. Before insertion, code checks that the model number, part number, and quote occur in the source text and that confidence is between zero and one. Accepted rows are always inserted as `AI_EXTRACTED`; the AI cannot mark a row `HUMAN_VERIFIED`. A human reviewer must verify or reject it.

This design reduces the chance that a plausible but unsupported model response becomes a customer-facing fitment claim. It does not prove that a quoted source is authoritative or that the part physically fits. The current seed records are explicitly sample/research data and must not be described as physically verified.

## How I used AI to build the project

I used AI assistants to help explore the schema, draft and revise SQL and application code, reason through the recursive part-number lookup, and review how to keep extracted data from being treated as verified. I inspected the generated code and kept database constraints, evidence checks, and a human review step in the design. AI helped with implementation, but it is not the source of truth for whether a part fits.

## What I learned

1. **A junction table can carry meaningful data.** Fitment is not just a link between two entities: confidence, review state, evidence source, and excerpt belong to the compatibility claim itself.
2. **Part-number history needs explicit modeling.** A self-referencing foreign key and recursive view can resolve old numbers, while constraints and a recursion limit help keep the behavior bounded.
3. **AI output needs provenance and review.** Structured output is useful, but checking the quote against source text and keeping AI rows separate from human verification makes the workflow safer.
4. **Measurements need context.** A dimension needs a unit, measurement type, basis (physical or CAD), date, person, and optionally a drawing; a bare number is not enough to judge fit.

## Failover, scaling, performance, authentication, and concurrency

- **Failover:** The application uses PostgreSQL through `psycopg2`, but this code does not implement a database failover policy, automatic retry loop, or multi-region recovery. The deployment notes use a managed Neon database; availability, backups, and recovery depend on that provider's configured service and should be confirmed before production use.
- **Scaling:** PostgreSQL holds shared application data, while Streamlit keeps some page and reviewer state in the user's session. Multiple app processes could share the database, but a larger deployment would need deliberate session handling and connection pooling. The current code opens connections per operation and has not been load-tested.
- **Performance:** Indexes cover model/part/SKU uniqueness, compatibility foreign keys and confidence ordering, supersession links, dimensions/drawings, orders, and search time. The repository includes example lookup queries, but no measured benchmark results, so I do not claim a particular throughput or latency.
- **Authentication:** Customer lookup and shopping pages are public. Staff tools are behind a reviewer login. Reviewer hashes and database/API secrets belong in Streamlit secrets or environment variables. A production version should use individually managed identities and role-based access rather than relying on a shared admin password.
- **Concurrency:** PostgreSQL transactions protect database writes. The order table makes Stripe session IDs unique, and order recording decrements stock only when a new session row is inserted, which makes repeat processing of the same session idempotent. Stock is clamped at zero. The project does not yet provide a complete inventory reservation or contention strategy for simultaneous checkouts.

## Demo

**Demo video/GIF:** [https://youtu.be/FUsUq-Q0glg](https://youtu.be/FUsUq-Q0glg).

A local copy is also kept as `demo_recording.mp4` (gitignored because of size).

## Class-channel post

**Post URL:** [Class channel post (Teams)](https://teams.cloud.microsoft/l/message/19:b7a9fa30a7b445a086318d36000bc4af@thread.tacv2/1796784969172?tenantId=c6fc6e9b-51fb-48a8-b779-9ee564b40413&groupId=a934451f-d246-405c-b387-774fdd5b47c2&parentMessageId=1796784969172&teamName=CS%20452%20(Fall%202026)%20001&channelName=Report%20-%20Final%20Project&createdTime=1796784969172).

Suggested post (ready to paste after you add the demo URL):

> I built AppliancePartMatch, a PostgreSQL-backed fitment tool for aftermarket appliance parts. It links appliance models, OEM part numbers (including aliases/supersessions), our replacement SKUs, and fitment evidence in Postgres, with a Streamlit UI for customer search and a staff review queue. I’m building this because I CNC-machine metal replacements for plastic parts that crack, and customers need a clear way to check fit before buying. AI can propose fitment rows from source text, but every row stays AI_EXTRACTED until a person verifies it. Repo: https://github.com/charliethebrown12/Part-Replacement-Project. Live app: https://part-replacement-project-2yxl8whkfukvxrvxattuxu.streamlit.app/. Demo: [PASTE DEMO URL HERE].

## Permission to share

**yes, share** - the instructor may link to this repository as an example for future students.
