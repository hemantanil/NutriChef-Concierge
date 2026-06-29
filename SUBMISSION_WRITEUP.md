# Submission Write-Up: NutriChef Concierge

## Problem Statement
Planning healthy meals that accommodate personal dietary preferences and weight/fitness goals is a chore. Furthermore, checking ingredient availability in a home kitchen (pantry check), compiling a consolidated shopping list, and manually avoiding duplicates is tedious and prone to human error. NutriChef addresses this need by providing an autonomous, multi-agent AI dietary concierge that plans recipes tailored to user ingredients and goals, coordinates with a local pantry inventory, and formats organized grocery shopping lists—while maintaining top-tier security and enabling human feedback before completion.

## Solution Architecture
NutriChef is engineered using a graph-based workflow layout. The execution flows sequentially through security screening, multi-agent delegation, human-in-the-loop review, and list output.

```mermaid
graph TD
    START(START Node) --> SC[security_checkpoint]
    SC -->|safe| ORCH[orchestrator LlmAgent]
    SC -->|unsafe| SH[safety_handler]
    ORCH --> HITL{hitl_node}
    HITL -->|modify| ORCH
    HITL -->|approve| FIN[finalize_meal_plan]

    subgraph Multi-Agent Delegation
        ORCH -->|AgentTool| RP[recipe_planner LlmAgent]
        ORCH -->|AgentTool| GO[grocery_organizer LlmAgent]
    end

    subgraph MCP Server Tools
        RP -->|stdio| MCP1[search_recipes]
        RP -->|stdio| MCP2[get_nutritional_info]
        GO -->|stdio| MCP3[check_pantry]
        GO -->|stdio| MCP4[save_grocery_list]
    end
```

## Concepts Used

1. **ADK Workflow**: Coordinates the end-to-end execution of the agent graph. Defined in [`app/agent.py`](file:///d:/project/AI%20Agent/kaggle/nutrichef-concierge/app/agent.py#L218-L230).
2. **LlmAgent**: Three distinct agents cooperate within the workflow (`orchestrator`, `recipe_planner`, and `grocery_organizer`), defined in [`app/agent.py`](file:///d:/project/AI%20Agent/kaggle/nutrichef-concierge/app/agent.py#L64-L110).
3. **AgentTool**: Handled inside the orchestrator to dynamically delegate specialized queries to sub-agents. Configured in [`app/agent.py`](file:///d:/project/AI%20Agent/kaggle/nutrichef-concierge/app/agent.py#L108).
4. **MCP Server**: Implements a Model Context Protocol (MCP) server over `stdio` transport using `FastMCP`. Defined in [`app/mcp_server.py`](file:///d:/project/AI%20Agent/kaggle/nutrichef-concierge/app/mcp_server.py). Exposed via `McpToolset` in [`app/agent.py`](file:///d:/project/AI%20Agent/kaggle/nutrichef-concierge/app/agent.py#L35-L61).
5. **Security Checkpoint**: Intercepts requests immediately to redact PII, block prompt injections, check compliance constraints, and write structured audit logs. Defined in [`app/agent.py`](file:///d:/project/AI%20Agent/kaggle/nutrichef-concierge/app/agent.py#L117-L174).
6. **Agents CLI**: Project scaffolded, structured, and run using the `agents-cli` toolbelt, with targets configured in [`Makefile`](file:///d:/project/AI%20Agent/kaggle/nutrichef-concierge/Makefile).

## Security Design
* **PII Scrubbing**: Built-in regex filters catch email addresses and phone numbers in incoming user messages and redact them before sending them to LLM endpoints. This protects user privacy.
* **Prompt Injection Detection**: Scans user prompts for malicious patterns and instruction overrides (e.g. "ignore previous instructions"). If found, immediately intercepts and routes to a terminal safety node.
* **Forbidden Content Rules**: Domain-specific check blocking requests containing toxic, illegal, or non-food items (e.g. "bleach", "weed", "cocaine", "bombs"), ensuring the agent operates strictly inside the culinary domain.
* **Structured Audit Logging**: Outputs structured JSON audit logs detailing each transaction's timestamps, PII check results, safety evaluation, status, and severity levels (INFO/WARNING/CRITICAL) for production monitoring.

## MCP Server Design
The local Model Context Protocol server exposes 4 tailored tools over `stdio`:
1. `search_recipes`: Queries a local database for matching recipes. Used by the `recipe_planner` agent.
2. `get_nutritional_info`: Calculates calories and macronutrient profiles. Used by the `recipe_planner` agent.
3. `check_pantry`: Verifies stock levels in the kitchen pantry. Used by the `grocery_organizer` agent.
4. `save_grocery_list`: Automatically exports the consolidated list of missing ingredients to `grocery_list.txt`. Used by the `grocery_organizer` agent.

## HITL (Human-in-the-loop) Flow
To guarantee the proposed recipes and grocery lists match the user's expectations, the workflow pauses at `hitl_node` via `RequestInput` before finalization. The session is suspended, rendering a prompt in the playground UI. If the user approves, the flow proceeds to `finalize_meal_plan`. If the user requests adjustments (e.g. swapping ingredients), the feedback is saved in `ctx.state` and the workflow loops back to the `orchestrator` for an adjusted draft.

## Demo Walkthrough
1. **Initial Request**: The user asks for a high-protein dinner using available chicken. The query passes the `security_checkpoint` and safe status is logged.
2. **Recipe & Grocery Generation**: The `recipe_planner` recommends a chicken salad. The `grocery_organizer` checks the pantry, notices cherry tomatoes are missing, and writes a grocery list containing cherry tomatoes.
3. **HITL Pause**: The UI displays the proposed list and recipe, waiting for user approval.
4. **Approval & Save**: The user types "looks good" in the playground. The workflow resumes, finalizes the plan, and saves the file locally to `grocery_list.txt`.

## Impact / Value Statement
NutriChef simplifies domestic meal preparation and nutritional compliance. By integrating with kitchen inventory databases (MCP) and automating shopping lists, it saves users hours of weekly coordination effort. The secure design keeps private health/personal data safe from unnecessary LLM exposure, and the HITL loop keeps the human user firmly in control of their diet.
