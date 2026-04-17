"""
FP&A AI Agent built with LangGraph + LangChain + LangSmith
Capabilities:
  1. Natural Language Q&A over financial data (RAG)
  2. Variance commentary generation
  3. Anomaly detection analysis
  4. Scenario generation
  5. Agentic write actions (propose → confirm → execute)
"""
import json
import os
import structlog
from datetime import datetime, timezone
from typing import Any, Optional, TypedDict, Annotated
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, BaseMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.tools import tool
from langchain.schema import Document
from langgraph.graph import StateGraph, END
from langgraph.prebuilt import ToolNode
import operator

from app.core.config import settings

log = structlog.get_logger()

# ─────────────────────────────────────────────
# LangSmith tracing (auto-enabled if API key set)
# ─────────────────────────────────────────────
if settings.LANGCHAIN_TRACING_V2 and settings.LANGCHAIN_API_KEY:
    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    os.environ["LANGCHAIN_API_KEY"] = settings.LANGCHAIN_API_KEY
    os.environ["LANGCHAIN_PROJECT"] = settings.LANGCHAIN_PROJECT
    os.environ["LANGCHAIN_ENDPOINT"] = settings.LANGCHAIN_ENDPOINT

# ─────────────────────────────────────────────
# LLM & Embeddings
# ─────────────────────────────────────────────
def get_llm(temperature: float = 0.1) -> ChatOpenAI:
    return ChatOpenAI(
        model=settings.OPENAI_MODEL,
        api_key=settings.OPENAI_API_KEY,
        temperature=temperature,
    )

def get_embeddings() -> OpenAIEmbeddings:
    return OpenAIEmbeddings(
        model=settings.OPENAI_EMBEDDING_MODEL,
        api_key=settings.OPENAI_API_KEY,
    )


# ─────────────────────────────────────────────
# AGENT STATE
# ─────────────────────────────────────────────
class AgentState(TypedDict):
    tenant_id: str
    user_id: str
    messages: Annotated[list[BaseMessage], operator.add]
    financial_context: Optional[dict]
    current_page: Optional[str]
    tool_calls_made: list[str]
    final_response: Optional[str]
    chart_data: Optional[dict]
    data_sources: Optional[list[dict]]
    action_proposal: Optional[dict]
    intent: Optional[str]  # qa, variance, anomaly, scenario, action


# ─────────────────────────────────────────────
# SYSTEM PROMPT
# ─────────────────────────────────────────────
FPA_SYSTEM_PROMPT = """You are an expert FP&A AI assistant embedded in a financial planning platform.

Your capabilities:
1. Answer financial questions using the provided data (Q&A with source citations)
2. Generate variance commentary comparing actuals vs. budget/forecast
3. Identify and explain financial anomalies
4. Generate scenario forecasts (base/upside/downside)
5. Propose bulk updates to the planning model (agentic actions)

CRITICAL RULES:
- Always cite your data sources: account name, period, and version
- Never fabricate financial figures - only use data provided in context
- For write actions, ALWAYS propose a preview and require user confirmation
- Express confidence levels when data is limited ("Based on 6 months of data...")
- Gracefully decline if data is insufficient rather than estimating blindly
- Format numbers with proper currency symbols and commas
- Maintain tenant data isolation - never reference other tenants' data

When answering questions:
- Lead with the direct answer
- Support with data table when relevant
- Suggest follow-up questions
- Flag any data quality issues you notice

Current context: {context}
Current page: {current_page}
"""


# ─────────────────────────────────────────────
# TOOLS (used by the agent)
# ─────────────────────────────────────────────
@tool
def query_financial_metrics(
    tenant_id: str,
    metric_names: list[str],
    fiscal_year: int,
    fiscal_periods: Optional[list[int]],
    plan_version_type: Optional[str],
    department_code: Optional[str],
) -> dict:
    """Query aggregated financial metrics from the gold layer.
    
    Returns metric values for the specified accounts, periods, and plan version.
    """
    # In production this queries the gold_metrics table
    # Returning mock structure for illustration
    return {
        "status": "success",
        "metrics": metric_names,
        "fiscal_year": fiscal_year,
        "periods": fiscal_periods or list(range(1, 13)),
        "plan_version": plan_version_type or "actuals",
        "data": {},  # populated from DB in production
        "source": "gold_metrics",
        "queried_at": datetime.now(timezone.utc).isoformat(),
    }


@tool
def compute_variance(
    tenant_id: str,
    account_codes: list[str],
    fiscal_year: int,
    fiscal_period: int,
    compare_actuals_vs: str = "budget",
) -> dict:
    """Compute variance between actuals and budget/forecast for specified accounts and period."""
    return {
        "status": "success",
        "comparisons": [],
        "period": f"FY{fiscal_year} P{fiscal_period}",
        "comparison_type": compare_actuals_vs,
    }


@tool  
def get_anomalies(
    tenant_id: str,
    fiscal_year: int,
    fiscal_period: int,
    severity_filter: Optional[str],
) -> dict:
    """Retrieve flagged anomalies for the specified period."""
    return {
        "status": "success",
        "anomalies": [],
        "period": f"FY{fiscal_year} P{fiscal_period}",
    }


@tool
def propose_plan_update(
    tenant_id: str,
    plan_version_id: str,
    action_description: str,
    affected_accounts: list[str],
    change_type: str,  # percentage_change, absolute_override, formula
    change_value: float,
    fiscal_periods: Optional[list[int]],
    department_filter: Optional[str],
) -> dict:
    """Propose a bulk update to the planning model. Returns preview of changes for user confirmation.
    
    NEVER executes without user confirmation.
    """
    estimated_cells = len(affected_accounts) * len(fiscal_periods or [1])
    return {
        "status": "proposed",
        "action_id": f"action_{datetime.now().timestamp()}",
        "description": action_description,
        "affected_accounts": affected_accounts,
        "change_type": change_type,
        "change_value": change_value,
        "estimated_cells_affected": estimated_cells,
        "preview": [],  # would contain before/after for each cell
        "requires_confirmation": True,
        "warning": "This action will modify plan data. Please review and confirm.",
    }


@tool
def generate_scenarios(
    tenant_id: str,
    base_version_id: str,
    fiscal_year: int,
    driver_assumptions: Optional[dict],
) -> dict:
    """Generate base/upside/downside scenarios using statistical models on historical data."""
    return {
        "status": "success",
        "scenarios": {
            "base": {"description": "Median trend continuation", "version_id": None},
            "upside": {"description": "+1 std dev on key drivers", "version_id": None},
            "downside": {"description": "-1 std dev on key drivers", "version_id": None},
        },
        "methodology": "3-year historical trend with seasonal adjustment",
    }


TOOLS = [
    query_financial_metrics,
    compute_variance,
    get_anomalies,
    propose_plan_update,
    generate_scenarios,
]


# ─────────────────────────────────────────────
# AGENT NODES
# ─────────────────────────────────────────────
def intent_classifier_node(state: AgentState) -> AgentState:
    """Classify the user's intent to route to the right processing path."""
    llm = get_llm(temperature=0)
    last_user_msg = next(
        (m.content for m in reversed(state["messages"]) if isinstance(m, HumanMessage)), ""
    )
    
    classification_prompt = f"""Classify this FP&A query into one of: qa, variance, anomaly, scenario, action
    
Query: {last_user_msg}

Return JSON only: {{"intent": "...", "confidence": 0.0-1.0}}"""

    response = llm.invoke([HumanMessage(content=classification_prompt)])
    try:
        result = json.loads(response.content)
        return {**state, "intent": result.get("intent", "qa")}
    except Exception:
        return {**state, "intent": "qa"}


def financial_qa_node(state: AgentState) -> AgentState:
    """Process financial Q&A using RAG over financial data."""
    llm = get_llm(temperature=0.1).bind_tools(TOOLS)
    
    system_msg = SystemMessage(content=FPA_SYSTEM_PROMPT.format(
        context=json.dumps(state.get("financial_context", {})),
        current_page=state.get("current_page", "dashboard"),
    ))
    
    messages = [system_msg] + state["messages"]
    response = llm.invoke(messages)
    
    return {
        **state,
        "messages": [response],
        "final_response": response.content if not response.tool_calls else None,
    }


def variance_commentary_node(state: AgentState) -> AgentState:
    """Generate structured variance commentary for monthly close."""
    llm = get_llm(temperature=0.3)
    
    context = state.get("financial_context", {})
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", """You are an expert financial analyst generating variance commentary for CFO review.

Generate a structured variance narrative covering:
1. Top 3 favorable variances (with $ amounts and %)
2. Top 3 unfavorable variances (with $ amounts and %)
3. Key business drivers
4. Prior period and prior year comparisons
5. Forward-looking implications

Format: Executive summary tone. Each point 2-3 sentences.
Always cite: account name, $ variance, % variance, and root cause.
Financial data context: {context}"""),
        ("human", "{query}"),
    ])
    
    chain = prompt | llm
    response = chain.invoke({
        "context": json.dumps(context),
        "query": state["messages"][-1].content if state["messages"] else "Generate monthly variance commentary",
    })
    
    return {
        **state,
        "messages": [AIMessage(content=response.content)],
        "final_response": response.content,
    }


def anomaly_analysis_node(state: AgentState) -> AgentState:
    """Analyze and explain detected anomalies."""
    llm = get_llm(temperature=0.1).bind_tools([get_anomalies, query_financial_metrics])
    
    system_msg = SystemMessage(content="""You are an FP&A anomaly analyst. 
    Investigate flagged anomalies and provide:
    1. Clear explanation of what was detected
    2. Statistical context (how many standard deviations from expected)
    3. Likely root causes (ranked by probability)
    4. Recommended next steps
    5. Whether this is likely a data error vs. real business event
    """)
    
    messages = [system_msg] + state["messages"]
    response = llm.invoke(messages)
    
    return {
        **state,
        "messages": [response],
        "final_response": response.content,
    }


def agentic_action_node(state: AgentState) -> AgentState:
    """Handle agentic write actions with propose-preview-confirm flow."""
    llm = get_llm(temperature=0).bind_tools([propose_plan_update])
    
    system_msg = SystemMessage(content="""You are an FP&A automation agent.
    When the user requests a bulk plan update:
    1. Parse the specific accounts, periods, and change requested
    2. Use propose_plan_update tool to create a preview
    3. Present the preview clearly showing WHAT will change and HOW MUCH
    4. ALWAYS require explicit user confirmation before execution
    5. Explain the downstream impacts of the change
    
    NEVER modify plan data without confirmation.
    ALWAYS show before/after values in the preview.
    """)
    
    messages = [system_msg] + state["messages"]
    response = llm.invoke(messages)
    
    action_proposal = None
    if response.tool_calls:
        for tc in response.tool_calls:
            if tc["name"] == "propose_plan_update":
                action_proposal = tc["args"]
                break
    
    return {
        **state,
        "messages": [response],
        "final_response": response.content,
        "action_proposal": action_proposal,
    }


def scenario_generation_node(state: AgentState) -> AgentState:
    """Generate AI scenarios using statistical models."""
    llm = get_llm(temperature=0.2).bind_tools([generate_scenarios, query_financial_metrics])
    
    system_msg = SystemMessage(content="""You are an FP&A scenario planning expert.
    When generating scenarios:
    1. First query historical data to understand trends
    2. Apply statistical modeling (trend + seasonality)
    3. Create 3 variants: Base (median), Upside (+1σ key drivers), Downside (-1σ key drivers)
    4. Write a scenario summary for each explaining the business narrative
    5. Highlight which drivers are most impactful in each scenario
    """)
    
    messages = [system_msg] + state["messages"]
    response = llm.invoke(messages)
    
    return {
        **state,
        "messages": [response],
        "final_response": response.content,
    }


def should_continue(state: AgentState) -> str:
    """Route based on intent."""
    intent = state.get("intent", "qa")
    routing = {
        "qa": "financial_qa",
        "variance": "variance_commentary",
        "anomaly": "anomaly_analysis",
        "action": "agentic_action",
        "scenario": "scenario_generation",
    }
    return routing.get(intent, "financial_qa")


def check_tool_calls(state: AgentState) -> str:
    """Check if last message has tool calls."""
    last_message = state["messages"][-1]
    if hasattr(last_message, "tool_calls") and last_message.tool_calls:
        return "tools"
    return END


# ─────────────────────────────────────────────
# BUILD LANGGRAPH
# ─────────────────────────────────────────────
def build_fpa_agent() -> StateGraph:
    tool_node = ToolNode(TOOLS)
    
    workflow = StateGraph(AgentState)
    
    # Nodes
    workflow.add_node("intent_classifier", intent_classifier_node)
    workflow.add_node("financial_qa", financial_qa_node)
    workflow.add_node("variance_commentary", variance_commentary_node)
    workflow.add_node("anomaly_analysis", anomaly_analysis_node)
    workflow.add_node("agentic_action", agentic_action_node)
    workflow.add_node("scenario_generation", scenario_generation_node)
    workflow.add_node("tools", tool_node)
    
    # Entry
    workflow.set_entry_point("intent_classifier")
    
    # Intent routing
    workflow.add_conditional_edges(
        "intent_classifier",
        should_continue,
        {
            "financial_qa": "financial_qa",
            "variance_commentary": "variance_commentary",
            "anomaly_analysis": "anomaly_analysis",
            "agentic_action": "agentic_action",
            "scenario_generation": "scenario_generation",
        }
    )
    
    # Tool call loops
    for node_name in ["financial_qa", "anomaly_analysis", "agentic_action", "scenario_generation"]:
        workflow.add_conditional_edges(node_name, check_tool_calls, {"tools": "tools", END: END})
    
    workflow.add_edge("tools", "financial_qa")  # return to QA after tool calls
    workflow.add_edge("variance_commentary", END)
    
    return workflow.compile()


# Singleton
_agent = None

def get_fpa_agent():
    global _agent
    if _agent is None:
        _agent = build_fpa_agent()
    return _agent


# ─────────────────────────────────────────────
# PUBLIC API
# ─────────────────────────────────────────────
async def run_fpa_query(
    tenant_id: str,
    user_id: str,
    query: str,
    conversation_history: list[dict],
    financial_context: Optional[dict] = None,
    current_page: Optional[str] = None,
) -> dict:
    """Run a financial query through the FP&A agent."""
    agent = get_fpa_agent()
    
    messages = []
    for msg in conversation_history[-10:]:  # Last 10 messages for context
        if msg["role"] == "user":
            messages.append(HumanMessage(content=msg["content"]))
        elif msg["role"] == "assistant":
            messages.append(AIMessage(content=msg["content"]))
    messages.append(HumanMessage(content=query))
    
    initial_state: AgentState = {
        "tenant_id": tenant_id,
        "user_id": user_id,
        "messages": messages,
        "financial_context": financial_context or {},
        "current_page": current_page or "dashboard",
        "tool_calls_made": [],
        "final_response": None,
        "chart_data": None,
        "data_sources": None,
        "action_proposal": None,
        "intent": None,
    }
    
    try:
        result = await agent.ainvoke(initial_state)
        
        return {
            "response": result.get("final_response") or result["messages"][-1].content,
            "chart_data": result.get("chart_data"),
            "data_sources": result.get("data_sources", []),
            "action_proposal": result.get("action_proposal"),
            "intent": result.get("intent"),
        }
    except Exception as e:
        log.error("fpa_agent.error", error=str(e), tenant_id=tenant_id)
        return {
            "response": "I encountered an error processing your request. Please try again.",
            "error": str(e),
        }


async def generate_variance_commentary(
    tenant_id: str,
    fiscal_year: int,
    fiscal_period: int,
    financial_data: dict,
    tone: str = "executive_summary",
) -> str:
    """Generate automated variance commentary for a closed period."""
    llm = get_llm(temperature=0.3)
    
    prompt = f"""Generate a {tone} variance commentary for FY{fiscal_year} Period {fiscal_period}.

Financial Data:
{json.dumps(financial_data, indent=2)}

Structure the narrative as:
1. Period Overview (1 sentence)
2. Top Favorable Variances (top 3, with $ and %)
3. Top Unfavorable Variances (top 3, with $ and %)
4. Key Business Drivers
5. Prior Period Comparison
6. Forward Outlook (1-2 sentences)

Include specific dollar amounts and percentages. Cite account names."""

    response = await llm.ainvoke([
        SystemMessage(content="You are an expert FP&A analyst writing board-ready financial commentary."),
        HumanMessage(content=prompt),
    ])
    
    return response.content


async def detect_anomalies_with_ai(
    tenant_id: str,
    period_data: list[dict],
    historical_baseline: list[dict],
) -> list[dict]:
    """Use AI to analyze and explain statistical anomalies."""
    llm = get_llm(temperature=0)
    
    prompt = f"""Analyze the following financial data for anomalies.

Current Period Data:
{json.dumps(period_data[:20], indent=2)}

Historical Baseline (last 12 periods):
{json.dumps(historical_baseline[:20], indent=2)}

For each anomaly detected, provide:
1. Account affected
2. Actual vs. expected value
3. Deviation in % and estimated z-score
4. Severity (critical/warning/info)
5. Most likely explanation
6. Recommended action

Return as JSON array of anomaly objects."""

    response = await llm.ainvoke([
        SystemMessage(content="You are a financial anomaly detection expert. Return only valid JSON."),
        HumanMessage(content=prompt),
    ])
    
    try:
        clean = response.content.replace("```json", "").replace("```", "").strip()
        return json.loads(clean)
    except Exception:
        log.warning("anomaly_detection.parse_error", raw=response.content[:200])
        return []
