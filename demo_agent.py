# -*- coding: utf-8 -*-
"""
FastMCP + LangGraph Webinar Demo
=================================
HOW TO RUN:
    1. pip install -r requirements.txt
    2. Copy .env.example to .env and fill in your API keys
    3. python demo_agent.py

    No LLM key? Test tools only (no agent):
           python demo_agent.py --tools-only
"""

import os, sys, asyncio, json, traceback
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

SERVER_FILE = str(Path(__file__).parent / "demo_mcp_server.py")


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def text_of(result) -> str:
    """Extract plain text from a tool result (handles list-of-dicts or raw string)."""
    if isinstance(result, list) and result:
        item = result[0]
        return item.get("text", str(item)) if isinstance(item, dict) else str(item)
    return str(result)


def hr(char="─", width=60):
    print(char * width)


# ─────────────────────────────────────────────────────────────────────────────
# Section 1: Tool discovery
# ─────────────────────────────────────────────────────────────────────────────

async def section1_discover_tools(client):
    print("\n" + "=" * 60)
    print("SECTION 1 — Tool Discovery")
    print("=" * 60)
    print("Connecting to WebinarDemoServer via stdio transport ...")

    tools = await client.get_tools()

    print(f"\n✅ {len(tools)} tools discovered:\n")
    for i, tool in enumerate(tools, 1):
        first_line = tool.description.split("\n")[0].strip()
        print(f"   {i}. {tool.name}")
        print(f"      {first_line}\n")

    return tools


# ─────────────────────────────────────────────────────────────────────────────
# Section 2: Interactive tool tester (choose tool + args yourself)
# ─────────────────────────────────────────────────────────────────────────────

async def section2_interactive_tool_test(tools):
    print("\n" + "=" * 60)
    print("SECTION 2 — Interactive Tool Testing")
    print("Pick a tool, supply its arguments, see the raw result.")
    print("Type 'done' at the tool-selection prompt to continue.")
    print("=" * 60)

    tool_map = {t.name: t for t in tools}

    while True:
        print("\nAvailable tools:")
        for i, name in enumerate(tool_map, 1):
            print(f"  {i}. {name}")

        choice = input("\nEnter tool name or number (or 'done'): ").strip()

        if choice.lower() in ("done", "d", ""):
            break

        # Accept number or name
        if choice.isdigit():
            idx = int(choice) - 1
            names = list(tool_map.keys())
            if 0 <= idx < len(names):
                choice = names[idx]
            else:
                print("  ⚠️  Invalid number.")
                continue

        tool = tool_map.get(choice)
        if not tool:
            print(f"  ⚠️  Unknown tool '{choice}'.")
            continue

        print(f"\n  Tool : {tool.name}")
        print(f"  About: {tool.description.split(chr(10))[0].strip()}")

        # Show expected args from the tool's schema
        schema = getattr(tool, "args_schema", None) or getattr(tool, "inputSchema", {}) or {}
        props = {}
        if hasattr(schema, "schema"):
            props = schema.schema().get("properties", {})
        elif isinstance(schema, dict):
            props = schema.get("properties", {})

        if props:
            print(f"  Args : {list(props.keys())}")

        # Collect args interactively
        args = {}
        for arg_name, arg_info in props.items():
            arg_type = arg_info.get("type", "string")
            default  = arg_info.get("default", "")
            prompt   = f"    {arg_name} ({arg_type})"
            if default:
                prompt += f" [default: {default}]"
            prompt += ": "
            val = input(prompt).strip()
            if val == "" and default != "":
                val = str(default)
            if val:
                # Cast integers
                if arg_type == "integer":
                    try:
                        val = int(val)
                    except ValueError:
                        pass
                args[arg_name] = val

        print(f"\n  ⚡ Calling {tool.name}({args}) ...")
        try:
            result = await tool.ainvoke(args)
            output = text_of(result)
            print(f"\n  ✅ Result:\n")
            # Indent each line for readability
            for line in output.splitlines():
                print(f"     {line}")
        except Exception as e:
            print(f"\n  ❌ Error: {e}")
            traceback.print_exc()


# ─────────────────────────────────────────────────────────────────────────────
# Section 3: LangGraph agent with interactive question input
# ─────────────────────────────────────────────────────────────────────────────

def build_agent(tools, api_key):
    from langchain_openai import ChatOpenAI
    from langgraph.prebuilt import create_react_agent

    model_name = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    llm = ChatOpenAI(model=model_name, temperature=0, api_key=api_key)
    system_prompt = (
        "You are a helpful assistant with access to tools. "
        "When using the calculate tool, you MUST first convert any word problem or "
        "natural language description into a valid Python math expression, then pass "
        "only that expression. "
        "Examples: 'area of rectangle width 2 height 4' → '2 * 4', "
        "'area of circle radius 7' → 'pi * 7**2', "
        "'square root of 144' → 'sqrt(144)'."
    )
    agent = create_react_agent(llm, tools, prompt=system_prompt)
    print(f"\n✅ LangGraph ReAct agent ready  (model: {model_name})")
    print(f"   Equipped with {len(tools)} MCP tools: {[t.name for t in tools]}")
    return agent


async def run_agent(agent, question: str, verbose: bool = True):
    from langchain_core.messages import HumanMessage

    print(f"\n{'─' * 60}")
    print(f"USER: {question}")
    print("─" * 60)

    response = await agent.ainvoke({"messages": [HumanMessage(content=question)]})
    messages = response["messages"]

    if verbose:
        for msg in messages[1:]:
            kind = type(msg).__name__
            if kind == "AIMessage":
                if msg.content:
                    print(f"\n🤖 AI: {msg.content}")
                if getattr(msg, "tool_calls", None):
                    for tc in msg.tool_calls:
                        print(f"\n⚡ TOOL CALL → {tc['name']}")
                        print(f"   Args: {json.dumps(tc['args'], indent=6)}")
            elif kind == "ToolMessage":
                preview = str(msg.content)[:300]
                ellipsis = "..." if len(str(msg.content)) > 300 else ""
                print(f"   ↳ RESULT: {preview}{ellipsis}")

    final = messages[-1].content
    print(f"\n{'─' * 60}")
    print(f"FINAL ANSWER:\n{final}")
    print("─" * 60)
    return final


# Preset demo questions for Section 3
DEMO_PRESETS = [
    ("Single tool — calculator",
     "What is sqrt(625) + pi rounded to 4 decimal places?"),
    ("Multi-tool — search then save",
     "Search for information about FastMCP and LangGraph, then save a "
     "concise summary to a file called 'summary.txt'."),
    ("Full workflow — search, fetch, calculate, save",
     "Search for what MCP agents are, fetch https://example.com for more context, "
     "calculate the area of a circle with radius 7, and save all three results "
     "to 'research.txt'."),
    ("Read back a saved file",
     "Read the file 'summary.txt' and tell me what it says."),
    ("Custom question",
     None),  # Sentinel — ask user to type their own
]


async def section3_agent_demos(agent):
    print("\n" + "=" * 60)
    print("SECTION 3 — LangGraph Agent Demo")
    print("Choose a preset question or type your own.")
    print("Type 'done' to finish this section.")
    print("=" * 60)

    verbose = True

    while True:
        print("\nPreset questions:")
        for i, (label, _) in enumerate(DEMO_PRESETS, 1):
            print(f"  {i}. {label}")

        print("\nOptions: enter a number, type your own question, 'quiet' to toggle trace, or 'done'")
        choice = input("\n> ").strip()

        if choice.lower() in ("done", "d", ""):
            break

        if choice.lower() == "quiet":
            verbose = not verbose
            print(f"   Verbose trace: {'ON' if verbose else 'OFF'}")
            continue

        question = None

        if choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(DEMO_PRESETS):
                label, question = DEMO_PRESETS[idx]
                if question is None:
                    # "Custom question" preset
                    question = input("   Type your question: ").strip()
                    if not question:
                        continue
                else:
                    print(f"\n   Using preset: {label}")
            else:
                print("  ⚠️  Invalid number.")
                continue
        else:
            # They typed a free-form question directly
            question = choice

        if question:
            try:
                await run_agent(agent, question, verbose=verbose)
            except Exception as e:
                print(f"\n❌ Agent error: {e}")
                traceback.print_exc()


# ─────────────────────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────────────────────

async def main():
    tools_only = "--tools-only" in sys.argv

    print("=" * 60)
    print("FastMCP + LangGraph — Webinar Demo")
    print("=" * 60)

    # ── Package check ─────────────────────────────────────────────────────────
    try:
        from langchain_mcp_adapters.client import MultiServerMCPClient
        from langchain_openai import ChatOpenAI
        from langgraph.prebuilt import create_react_agent
        print("✅ All packages imported successfully")
    except ImportError as e:
        print(f"❌ Missing package: {e}")
        print("\nInstall with:")
        print("  pip install -r requirements.txt")
        return

    # ── Config check ──────────────────────────────────────────────────────────
    api_key = os.getenv("OPENAI_API_KEY")

    if not tools_only and not api_key:
        print("\n⚠️  OPENAI_API_KEY not set in .env — running tools-only mode")
        tools_only = True
    elif api_key:
        masked = api_key[:8] + "..." + api_key[-4:]
        print(f"   OpenAI Key : ✅ Present ({masked})")
        print(f"   Model      : {os.getenv('OPENAI_MODEL', 'gpt-4o-mini')}")

    tavily_key = os.getenv("TAVILY_API_KEY")
    if tavily_key:
        print(f"   Tavily Key : ✅ Present (web_search enabled)")
    else:
        print(f"   Tavily Key : ⚠️  Not set — web_search will return an error (other tools still work)")

    if not Path(SERVER_FILE).exists():
        print(f"\n❌ Server file not found: {SERVER_FILE}")
        print("   Make sure demo_mcp_server.py is in the same folder as demo_agent.py")
        return
    print(f"   Server     : {SERVER_FILE}")

    # ── Connect ───────────────────────────────────────────────────────────────
    from langchain_mcp_adapters.client import MultiServerMCPClient

    client = MultiServerMCPClient({
        "demo": {
            "transport": "stdio",
            "command": sys.executable,
            "args": [SERVER_FILE],
        }
    })

    # ── Run ───────────────────────────────────────────────────────────────────
    try:
        tools = await section1_discover_tools(client)
        await section2_interactive_tool_test(tools)

        if tools_only:
            print("\n✅ Tools-only demo complete. Add OPENAI_API_KEY to .env to run the agent sections.")
            return

        agent = build_agent(tools, api_key)
        await section3_agent_demos(agent)

    except Exception as e:
        print(f"\n❌ Fatal error: {e}")
        traceback.print_exc()

    print("\n" + "=" * 60)
    print("Demo complete")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())