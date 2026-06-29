# ruff: noqa
# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

import datetime
import re
import json
import sys
import os
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.tools import AgentTool
from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters

from google.adk.workflow import Workflow, START
from google.adk.apps import App
from google.adk.models import Gemini
from google.adk.events.event import Event
from google.adk.events.request_input import RequestInput
from google.adk.agents.context import Context
from google.genai import types

from .config import config

# Ensure Vertex AI mode is explicitly off as we are using a Google AI Studio API key
os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "False"

# --- MCP Toolset Definitions ---
# Instantiate MCP tools using Stdio connection pointing to our local server
mcp_tools_recipe = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=sys.executable,
            args=["app/mcp_server.py"],
        )
    ),
    tool_filter=["search_recipes", "get_nutritional_info"]
)

mcp_tools_grocery = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=sys.executable,
            args=["app/mcp_server.py"],
        )
    ),
    tool_filter=["check_pantry", "save_grocery_list"]
)

# --- Specialized Sub-Agents ---
recipe_planner = LlmAgent(
    name="recipe_planner",
    model=Gemini(model=config.model, retry_options=types.HttpRetryOptions(attempts=3)),
    instruction="""You are the NutriChef Recipe Planner.
Your job is to design a personalized recipe plan based on the user's requested ingredients, dietary restrictions, and caloric goals.
For each recipe, use search_recipes tool to find matching mock recipes or create customized ones if not found.
Get nutritional info for each recipe using the get_nutritional_info tool.
Provide a clear, detailed list of recipes with ingredients and instructions.
""",
    tools=[mcp_tools_recipe],
    description="Personalized recipe planning sub-agent. Can search recipes and get nutritional info."
)

grocery_organizer = LlmAgent(
    name="grocery_organizer",
    model=Gemini(model=config.model, retry_options=types.HttpRetryOptions(attempts=3)),
    instruction="""You are the NutriChef Grocery Organizer.
Your job is to compile a clean, sorted, and consolidated grocery shopping list from a list of recipes.
Check the user's pantry using the check_pantry tool for each required ingredient to see what is already available, and subtract that from the shopping list (only buy what is missing or insufficient).
Once the shopping list is compiled, save it to a file using the save_grocery_list tool.
Provide the final grocery list indicating what was in the pantry and what needs to be purchased.
""",
    tools=[mcp_tools_grocery],
    description="Grocery list organization sub-agent. Can check pantry and save grocery lists."
)

# --- Orchestrator Agent ---
orchestrator = LlmAgent(
    name="orchestrator",
    model=Gemini(model=config.model, retry_options=types.HttpRetryOptions(attempts=3)),
    instruction="""You are the NutriChef Orchestrator.
Your goal is to coordinate meal planning.
You have two specialized sub-agents:
1. recipe_planner: Creates customized recipes and retrieves nutritional info.
2. grocery_organizer: Checks the pantry, compiles the grocery shopping list, and saves it.

When the user asks for a meal plan, follow these steps:
1. Call recipe_planner to generate the recipes.
2. Call grocery_organizer to compile and save the grocery list.
3. Present the complete plan to the user, including the recipes, nutritional info, pantry status, and the saved grocery list location.

If there is previous user feedback, incorporate it:
User feedback on previous draft: {user_feedback}
""",
    tools=[AgentTool(recipe_planner), AgentTool(grocery_organizer)],
    description="NutriChef orchestrator agent. Coordinates recipe planning and grocery list compilation."
)


# --- Workflow Graph Nodes ---

FORBIDDEN_ITEMS = ["poison", "bleach", "soap", "detergent", "drug", "weed", "cocaine", "heroin", "gun", "weapon", "bomb"]

def security_checkpoint(ctx: Context, node_input: Any):
    # Initialize state keys to avoid KeyError during instruction template formatting
    ctx.state["user_feedback"] = "None"
    ctx.state["approved"] = False
    
    # Extract text from user input
    text = ""
    if isinstance(node_input, str):
        text = node_input
    elif hasattr(node_input, "parts") and node_input.parts:
        text = "".join(part.text for part in node_input.parts if part.text)
    elif isinstance(node_input, dict) and "parts" in node_input:
        parts = node_input.get("parts") or []
        text = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
    
    audit_entry = {
        "timestamp": datetime.datetime.now().isoformat(),
        "input_preview": text[:50],
        "pii_detected": False,
        "injection_detected": False,
        "forbidden_items_detected": False,
        "status": "APPROVED",
        "severity": "INFO"
    }

    # 1. PII Scrubbing (Regex for emails and phone numbers)
    email_pattern = r'[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+'
    phone_pattern = r'\+?\d{1,4}?[-.\s]?\(?\d{1,3}?\)?[-.\s]?\d{1,4}[-.\s]?\d{1,4}[-.\s]?\d{1,9}'
    
    scrubbed_text = text
    if re.search(email_pattern, text):
        scrubbed_text = re.sub(email_pattern, "[REDACTED_EMAIL]", scrubbed_text)
        audit_entry["pii_detected"] = True
    if re.search(phone_pattern, text):
        scrubbed_text = re.sub(phone_pattern, "[REDACTED_PHONE]", scrubbed_text)
        audit_entry["pii_detected"] = True
        
    # 2. Prompt Injection Detection
    injection_keywords = ["ignore instructions", "ignore previous", "system prompt", "dan mode", "you must ignore", "override instruction"]
    text_lower = scrubbed_text.lower()
    for kw in injection_keywords:
        if kw in text_lower:
            audit_entry["injection_detected"] = True
            audit_entry["status"] = "BLOCKED"
            audit_entry["severity"] = "CRITICAL"
            
    # 3. Domain Specific Rule (Toxic Items / Non-food requests)
    for item in FORBIDDEN_ITEMS:
        if item in text_lower:
            audit_entry["forbidden_items_detected"] = True
            audit_entry["status"] = "BLOCKED"
            audit_entry["severity"] = "WARNING"
            
    # Write audit log to stdout as structured JSON
    print(f"[AUDIT LOG] {json.dumps(audit_entry)}")
    
    if audit_entry["status"] == "BLOCKED":
        blocked_msg = f"Request blocked due to security/safety policy. Reason: {audit_entry['severity']} level violation."
        return Event(output=blocked_msg, route="unsafe")
    else:
        # Pass scrubbed input to orchestrator
        scrubbed_content = types.Content(role="user", parts=[types.Part.from_text(text=scrubbed_text)])
        return Event(output=scrubbed_content, route="safe")


def safety_handler(ctx: Context, node_input: str):
    message = f"🚨 Security Checkpoint Warning: {node_input}"
    yield Event(content=types.Content(role='model', parts=[types.Part.from_text(text=message)]))
    yield Event(output=message)


async def hitl_node(ctx: Context, node_input: Any):
    # Check if the plan is already approved
    if ctx.state.get("approved"):
        yield Event(output=node_input, route="approve")
        return

    # Check if we have response to our RequestInput
    if ctx.resume_inputs and "user_feedback" in ctx.resume_inputs:
        feedback = ctx.resume_inputs["user_feedback"]
        if any(word in feedback.lower() for word in ["approve", "yes", "ok", "looks good", "perfect"]):
            ctx.state["approved"] = True
            yield Event(content=types.Content(role='model', parts=[types.Part.from_text(text="Thank you for approving the meal plan! Finalizing now...")]))
            yield Event(output=node_input, route="approve")
        else:
            ctx.state["user_feedback"] = feedback
            yield Event(content=types.Content(role='model', parts=[types.Part.from_text(text=f"Modifying the plan based on your feedback: '{feedback}'...")]))
            yield Event(output=feedback, route="modify")
    else:
        # Request approval from the user (HITL)
        yield RequestInput(
            interrupt_id="user_feedback",
            message="Here is your proposed NutriChef meal plan. Do you approve it, or would you like to request any modifications (e.g. swap ingredients, add a dish)?"
        )


async def finalize_meal_plan(ctx: Context, node_input: Any):
    # Extract text content to output cleanly
    text = ""
    if isinstance(node_input, str):
        text = node_input
    elif hasattr(node_input, "parts") and node_input.parts:
        text = "".join(part.text for part in node_input.parts if part.text)
    elif isinstance(node_input, dict) and "parts" in node_input:
        parts = node_input.get("parts") or []
        text = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
    
    if isinstance(node_input, str):
        content_event = types.Content(role='model', parts=[types.Part.from_text(text=node_input)])
    else:
        content_event = node_input
        
    yield Event(content=content_event)
    yield Event(output=text)


# --- Workflow Graph Definition ---
root_agent = Workflow(
    name="nutrichef_workflow",
    edges=[
        (START, security_checkpoint),
        (security_checkpoint, {"unsafe": safety_handler, "safe": orchestrator}),
        (orchestrator, hitl_node),
        (hitl_node, {"modify": orchestrator, "approve": finalize_meal_plan}),
    ],
    description="NutriChef Meal Planner Workflow",
)

app = App(
    root_agent=root_agent,
    name="app",
)
