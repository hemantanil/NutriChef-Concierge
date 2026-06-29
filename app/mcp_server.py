import os
import json
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("NutriChef-MCP-Server")

# Mock recipe database
MOCK_RECIPES = {
    "chicken salad": {
        "ingredients": ["chicken breast", "lettuce", "cherry tomatoes", "olive oil", "lemon juice"],
        "instructions": "Grill chicken, chop vegetables, mix together with olive oil and lemon juice."
    },
    "gluten-free pancakes": {
        "ingredients": ["gluten-free flour", "banana", "eggs", "milk", "maple syrup"],
        "instructions": "Mash banana, mix with eggs, flour, and milk. Cook on a skillet. Serve with maple syrup."
    },
    "keto avocado salad": {
        "ingredients": ["avocado", "cucumber", "olive oil", "feta cheese", "walnuts"],
        "instructions": "Dice avocado and cucumber, toss with olive oil, crumble feta cheese and walnuts on top."
    },
    "protein bowl": {
        "ingredients": ["quinoa", "tofu", "broccoli", "soy sauce", "sesame seeds"],
        "instructions": "Cook quinoa. Sauté tofu and broccoli. Combine in a bowl and drizzle soy sauce and sesame seeds."
    }
}

MOCK_PANTRY = {
    "chicken breast": "500g",
    "lettuce": "1 head",
    "cherry tomatoes": "100g",
    "olive oil": "500ml",
    "lemon juice": "50ml",
    "eggs": "6 pieces",
    "milk": "1L",
    "avocado": "2 pieces",
    "banana": "0 pieces",
    "gluten-free flour": "0g",
    "maple syrup": "100ml"
}

@mcp.tool()
def search_recipes(query: str) -> str:
    """Search for recipes in the database by query.
    
    Args:
        query: The name of the recipe or ingredient to search for.
    """
    query_lower = query.lower()
    results = {}
    for name, details in MOCK_RECIPES.items():
        if query_lower in name or any(query_lower in ing for ing in details["ingredients"]):
            results[name] = details
    
    if not results:
        return f"No recipes found matching '{query}'."
    return json.dumps(results, indent=2)

@mcp.tool()
def get_nutritional_info(recipe_name: str) -> str:
    """Get calories and macros (protein, carbs, fat) for a recipe.
    
    Args:
        recipe_name: The name of the recipe.
    """
    recipe_lower = recipe_name.lower()
    # Simple mock calories
    if "chicken" in recipe_lower or "protein" in recipe_lower:
        return json.dumps({"recipe": recipe_name, "calories": 450, "protein": "35g", "fat": "15g", "carbs": "40g"})
    elif "pancake" in recipe_lower:
        return json.dumps({"recipe": recipe_name, "calories": 350, "protein": "8g", "fat": "6g", "carbs": "65g"})
    elif "avocado" in recipe_lower or "keto" in recipe_lower:
        return json.dumps({"recipe": recipe_name, "calories": 500, "protein": "10g", "fat": "45g", "carbs": "12g"})
    return json.dumps({"recipe": recipe_name, "calories": 300, "protein": "15g", "fat": "10g", "carbs": "35g"})

@mcp.tool()
def check_pantry(ingredient: str) -> str:
    """Check if an ingredient is available in the user's pantry.
    
    Args:
        ingredient: The name of the ingredient to check.
    """
    ing_lower = ingredient.lower()
    for name, qty in MOCK_PANTRY.items():
        if ing_lower in name:
            return f"Found {name}: {qty} in pantry."
    return f"'{ingredient}' is not in the pantry."

@mcp.tool()
def save_grocery_list(items: list[str]) -> str:
    """Save the compiled grocery list to a local file.
    
    Args:
        items: List of items/ingredients to buy.
    """
    filepath = "grocery_list.txt"
    try:
        # Items are passed as a list of strings
        with open(filepath, "w") as f:
            f.write("\n".join(items))
        return f"Successfully saved {len(items)} items to {os.path.abspath(filepath)}."
    except Exception as e:
        return f"Error saving grocery list: {str(e)}"

if __name__ == "__main__":
    mcp.run()
