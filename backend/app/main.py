import json
import logging
import os
import hmac
from typing import Literal
from app.knowledge.loader import MAX_KNOWLEDGE_BYTES
from app.knowledge.upload_service import save_uploaded_knowledge_file
from app.security.cors_config import get_cors_origins
from fastapi import FastAPI, File, Header, HTTPException, UploadFile
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from openai import OpenAI
from openai import BadRequestError
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)

from app.knowledge.knowledge_set_service import (
    KnowledgeSetIngestionError,
    stage_knowledge_set,
)
from app.knowledge.vector_store import (
    delete_knowledge_except_set,
    get_vector_store_client,
)
from app.ai.assistant_content_service import generate_assistant_content
from app.ai.rag_service import get_rag_context
from app.applications.configuration_client import (
    DEFAULT_FRONTEND_SETTINGS,
    get_active_application_config,
    get_active_frontend_settings,
)
from app.services.conversation_store import (
    ConversationStore,
    ConversationStoreCapacityError,
)
from app.tools.registry import (
    execute_tool,
    get_available_tools,
)


logger = logging.getLogger(__name__)


# ============================================================
# Environment configuration
# ============================================================

load_dotenv()

groq_api_key = os.getenv("GROQ_API_KEY")
groq_model = os.getenv(
    "GROQ_MODEL",
    "openai/gpt-oss-20b",
)

if not groq_api_key:
    raise RuntimeError("GROQ_API_KEY is not configured")


# ============================================================
# Groq client
# ============================================================

client = OpenAI(
    api_key=groq_api_key,
    base_url="https://api.groq.com/openai/v1",
)


# ============================================================
# FastAPI application
# ============================================================

app = FastAPI(title="Generic AI Chatbot")


# ============================================================
# CORS configuration
#
# The project already has a central CORS configuration through
# get_cors_origins().
#
# Our current frontend runs on:
# http://localhost:5175
#
# We add the current development frontend origins here while
# keeping the existing central CORS configuration.
# ============================================================

cors_origins = list(get_cors_origins())

for development_origin in (
    "http://localhost:5175",
    "http://127.0.0.1:5175",
):
    if development_origin not in cors_origins:
        cors_origins.append(development_origin)


app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


# ============================================================
# Bounded, process-local conversation storage
# ============================================================

conversation_store = ConversationStore(
    max_conversations=250,
    ttl_seconds=1800,
    max_history_messages=40,
    max_history_chars=100_000,
)


# ============================================================
# Request / response models
# ============================================================

class ChatRequest(BaseModel):
    conversation_id: str = Field(
        min_length=1,
        max_length=128,
    )

    message: str = Field(
        min_length=1,
        max_length=8000,
    )

    @field_validator(
        "conversation_id",
        "message",
        mode="before",
    )
    @classmethod
    def strip_and_require_text(cls, value):
        if not isinstance(value, str):
            raise ValueError("must be a string")

        value = value.strip()

        if not value:
            raise ValueError(
                "must not be empty or whitespace only"
            )

        return value


class ChatResponse(BaseModel):
    conversation_id: str
    response: str



class KnowledgeSourcePayload(BaseModel):
    """Validated description of one knowledge source."""

    model_config = ConfigDict(extra="ignore")

    id: str = Field(min_length=1, max_length=200)
    type: Literal["file", "url"]
    location: str = Field(min_length=1, max_length=2048)
    capabilities: list[str] = Field(
        default_factory=list,
        max_length=50,
    )

    @field_validator("id", "location", mode="before")
    @classmethod
    def strip_required_text(cls, value):
        if not isinstance(value, str):
            raise ValueError("must be a string")

        value = value.strip()

        if not value:
            raise ValueError("must not be empty")

        return value


class StageKnowledgeSetRequest(BaseModel):
    """A complete proposed knowledge-source configuration."""

    sources: list[KnowledgeSourcePayload] = Field(
        default_factory=list,
        max_length=100,
    )

class CleanupKnowledgeSetRequest(BaseModel):
    """Identify the knowledge set that must already be active."""

    model_config = ConfigDict(extra="forbid")

    knowledge_set_id: str = Field(
        min_length=1,
        max_length=128,
    )
# ============================================================
# Health endpoint
# ============================================================

@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/frontend-settings")
def frontend_settings():
    """Return public launcher appearance only, never private application config."""
    try:
        return get_active_frontend_settings()
    except Exception:
        logger.warning("Published frontend settings unavailable; using the default launcher.")
        return dict(DEFAULT_FRONTEND_SETTINGS)

def _authenticate_internal_api_key(provided_key: str) -> None:
    """Authenticate a trusted backend using the shared internal secret."""

    expected_key = os.getenv("ORCHESTRATE_INTERNAL_API_KEY", "")

    if not expected_key:
        raise HTTPException(
            status_code=503,
            detail="Internal API authentication is not configured.",
        )

    if not provided_key or not hmac.compare_digest(
        provided_key,
        expected_key,
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid internal API credentials.",
        )


@app.post("/api/internal/knowledge/stage")
def stage_knowledge_endpoint(
    request: StageKnowledgeSetRequest,
    x_internal_api_key: str = Header(
        default="",
        alias="X-Internal-API-Key",
    ),
):
    """Stage a proposed knowledge set without activating it."""

    _authenticate_internal_api_key(x_internal_api_key)

    knowledge_config = {
        "sources": [
            source.model_dump()
            for source in request.sources
        ]
    }

    try:
        return stage_knowledge_set(knowledge_config)

    except KnowledgeSetIngestionError as exc:
        logger.warning(
            "Knowledge staging failed; cleanup_warning=%s",
            exc.cleanup_warning,
        )

        raise HTTPException(
            status_code=422,
            detail={
                "message": str(exc),
                "sourceFailures": exc.source_failures,
                "cleanupWarning": exc.cleanup_warning,
            },
        ) from None

    except ValueError:
        raise HTTPException(
            status_code=422,
            detail="Invalid knowledge source configuration.",
        ) from None

    except Exception:
        logger.exception("Unexpected knowledge staging error")

        raise HTTPException(
            status_code=500,
            detail="Knowledge-set staging failed.",
        ) from None

@app.post("/api/internal/knowledge/cleanup")
def cleanup_obsolete_knowledge_endpoint(
    request: CleanupKnowledgeSetRequest,
    x_internal_api_key: str = Header(
        default="",
        alias="X-Internal-API-Key",
    ),
):
    """
    Delete obsolete vectors only after verifying that the
    requested knowledge set is the currently published set.
    """

    _authenticate_internal_api_key(x_internal_api_key)

    requested_set_id = request.knowledge_set_id.strip()

    if not requested_set_id:
        raise HTTPException(
            status_code=422,
            detail="Knowledge-set ID must not be empty.",
        )

    # Verify against Orchestrate's current published configuration.
    try:
        active_application = get_active_application_config()
    except RuntimeError:
        raise HTTPException(
            status_code=503,
            detail=(
                "Could not verify the active knowledge set. "
                "No knowledge vectors were deleted."
            ),
        ) from None

    active_set_id = active_application.get("knowledge_set_id")

    if active_set_id != requested_set_id:
        raise HTTPException(
            status_code=409,
            detail=(
                "The requested knowledge set is not active. "
                "No knowledge vectors were deleted."
            ),
        )

    # Delete obsolete vectors only after the active-set check.
    qdrant_client = None

    try:
        qdrant_client = get_vector_store_client()

        delete_knowledge_except_set(
            client=qdrant_client,
            active_knowledge_set_id=requested_set_id,
        )

    except Exception:
        logger.exception(
            "Obsolete knowledge cleanup failed."
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "The new knowledge set is active, but obsolete "
                "knowledge cleanup failed."
            ),
        ) from None

    finally:
        if qdrant_client is not None:
            qdrant_client.close()

    return {
        "status": "cleaned",
        "active_knowledge_set_id": requested_set_id,
    }


def _get_application_config() -> dict:
    """Load the active configuration published through Orchestrate."""
    try:
        return get_active_application_config()
    except RuntimeError:
        logger.exception("Could not load the published application configuration")
        raise HTTPException(
            status_code=503,
            detail="Published application configuration is temporarily unavailable.",
        ) from None


def _get_knowledge_sources(application: dict) -> list:
    """Return configured knowledge sources, failing closed on invalid data."""
    knowledge = application.get("knowledge", {})
    if not isinstance(knowledge, dict):
        return []

    sources = knowledge.get("sources", [])
    return sources if isinstance(sources, list) else []


def _get_knowledge_context(
    application: dict,
    query: str,
) -> str:
    """Retrieve knowledge only from the published knowledge set."""

    if application.get("allow_knowledge") is not True:
        return ""

    sources = _get_knowledge_sources(application)

    if not sources:
        return ""

    knowledge_set_id = application.get("knowledge_set_id")

    if (
        not isinstance(knowledge_set_id, str)
        or not knowledge_set_id.strip()
    ):
        return ""

    return get_rag_context(
        query=query,
        knowledge_set_id=knowledge_set_id,
    )


# ============================================================
# Dynamic assistant welcome and guidance content
# ============================================================

@app.get("/assistant-content")
def assistant_content():
    """
    Generate welcome-screen and Get Started content
    for the active host application.
    """

    try:
        application = _get_application_config()

        # Phase 1 does not query Qdrant: the existing retrieval service
        # is not yet scoped to this application's published knowledge version.
        return generate_assistant_content(
            client=client,
            model=groq_model,
            application=application,
            knowledge_context="",
        )

    except Exception:
        logger.exception(
            "Assistant content generation failed"
        )

        raise HTTPException(
            status_code=503,
            detail=(
                "Assistant content is temporarily "
                "unavailable."
            ),
        ) from None


@app.post("/api/internal/knowledge/upload")
async def upload_knowledge_endpoint(
    file: UploadFile = File(...),
    x_internal_api_key: str = Header(
        default="",
        alias="X-Internal-API-Key",
    ),
):
    """Receive one document from the trusted Admin backend."""

    # Authenticate before processing the uploaded content.
    _authenticate_internal_api_key(x_internal_api_key)

    original_filename = file.filename

    try:
        # Read at most one byte beyond the permitted size.
        content = await file.read(MAX_KNOWLEDGE_BYTES + 1)

    except Exception:
        logger.exception("Could not receive a knowledge upload")
        raise HTTPException(
            status_code=400,
            detail="The uploaded document could not be received.",
        ) from None

    finally:
        await file.close()

    if len(content) > MAX_KNOWLEDGE_BYTES:
        raise HTTPException(
            status_code=413,
            detail="The uploaded document is too large.",
        )

    try:
        return save_uploaded_knowledge_file(
            filename=original_filename,
            content=content,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from None

    except Exception:
        logger.exception("Unexpected knowledge upload error")
        raise HTTPException(
            status_code=500,
            detail="The knowledge upload failed.",
        ) from None


# ============================================================
# Chat processing
# ============================================================


def _process_chat_request(
    request: ChatRequest,
    history: list[dict],
):
    """
    Process one chat request using a locked conversation history.

    Configured API integrations are available only when explicitly
    enabled in the active application configuration.
    Unexpected tool calls are handled safely when tools are disabled.
    """

    application = _get_application_config()

    domains = application.get("domains", [])
    if not isinstance(domains, list):
        domains = []

    capabilities = application.get("capabilities", {})
    if not isinstance(capabilities, dict):
        capabilities = {}

    api_endpoints = application.get("api_endpoints", {})
    if not isinstance(api_endpoints, dict):
        api_endpoints = {}

    allow_read_only_apis = (
        application.get("allow_read_only_apis") is True
    )

    application_context = f"""
Host application name:

{application["application_name"]}

Host application description:

{application["description"]}

Business domains:

{", ".join(str(domain) for domain in domains)}

Available capabilities:

{", ".join(capabilities.keys()) if allow_read_only_apis else "No tools are available for this request."}
"""

    # Add the user's message only after the conversation lock is held.
    history.append({
        "role": "user",
        "content": request.message,
    })

    rag_context = _get_knowledge_context(
        application,
        request.message,
    )

    if rag_context:
        knowledge_context = f"""
Retrieved application knowledge:

{rag_context}
"""
    else:
        knowledge_context = """
Application knowledge:

No application knowledge was retrieved for this request.
Do not invent application-specific facts that are not supported
by the published application profile or system instructions.
"""

    max_iterations = 5

    for _ in range(max_iterations):

        if allow_read_only_apis:
            available_tools = get_available_tools(
                capabilities,
                api_endpoints,
            )
        else:
            available_tools = []

        system_content = (
            application["system_instructions"]
            + "\n\n"
            + application_context
            + "\n\n"
            + knowledge_context
        )

        if available_tools:
            system_content += (
                "\n\nTOOL USE POLICY:\n"
                "When the user requests live, current, or externally "
                "stored information that an available configured tool "
                "can retrieve, call the relevant tool.\n"
                "Choose the tool based on its description and supply "
                "all required arguments using the types in its schema.\n"
                "Do not claim that live information is unavailable "
                "before attempting a relevant available tool.\n"
                "Use only tools provided in this request. Never invent "
                "tool results or perform business-changing operations."
            )


        system_content += (
            "\n\nRESPONSE FORMATTING POLICY:\n"
            "Respond in clear, natural, customer-friendly language.\n"
            "Be concise and avoid repeating the same answer.\n"
            "For simple calculations, show the result and, when useful, "
            "one short plain-text calculation.\n"
            "Do not output raw LaTeX, mathematical markup delimiters, "
            "or escaped formatting such as \\text{} for ordinary arithmetic.\n"
            "Use Markdown formatting only when it improves readability.\n"
            "Prefer a short sentence for a simple question and a table "
            "when comparing multiple items.\n"
            "Use currency symbols and units from the active application "
            "configuration or trusted data source; never assume a currency.\n"
            "Preserve numerical accuracy and never sacrifice factual "
            "accuracy for a more polished response."
        )


        # When no tools are available, explicitly instruct the model
        # not to attempt tool calls or invent live information.
        request_history = history

        if not available_tools:
            system_content += (
                "\n\nIMPORTANT TOOL RESTRICTION: "
                "No tools are available for this request. "
                "Do not call or generate tool/function calls. "
                "If the user requests information requiring live API access, "
                "explain that live API access is disabled. "
                "Do not invent or guess live data."
            )

            # Exclude previous tool interactions from the request sent
            # to the model while integrations are disabled.
            request_history = [
                message
                for message in history
                if (
                    isinstance(message, dict)
                    and message.get("role") != "tool"
                    and not message.get("tool_calls")
                )
            ]

        request_parameters = {
            "model": groq_model,
            "messages": [
                {
                    "role": "system",
                    "content": system_content,
                },
                *request_history,
            ],
        }

        if available_tools:
            request_parameters["tools"] = available_tools
            request_parameters["tool_choice"] = "auto"

        try:
            response = client.chat.completions.create(
                **request_parameters
            )

        except BadRequestError as exc:
            # Some providers may reject a request when the model
            # attempts a tool call even though no tools are available.
            is_tool_error = (
                getattr(exc, "code", None) == "tool_use_failed"
                or "tool_use_failed" in str(exc)
            )

            if not available_tools and is_tool_error:
                logger.warning(
                    "Model attempted a tool call while no tools "
                    "were available."
                )

                safe_message = (
                    "I can't retrieve that live information because "
                    "API integrations are disabled for this application. "
                    "I won't guess the result."
                )

                history.append({
                    "role": "assistant",
                    "content": safe_message,
                })

                return ChatResponse(
                    conversation_id=request.conversation_id,
                    response=safe_message,
                )

            # Do not hide unrelated provider errors.
            raise

        assistant_message = response.choices[0].message

        logger.info(
            "Tool-selection diagnostic: permission=%s, "
            "available_tools=%s, finish_reason=%s, selected_tools=%s",
            allow_read_only_apis,
            [
                tool["function"]["name"]
                for tool in available_tools
            ],
            getattr(response.choices[0], "finish_reason", "unknown"),
            [
                call.function.name
                for call in (assistant_message.tool_calls or [])
            ],
        )
        # Validate every requested tool before executing any of them.
        if assistant_message.tool_calls:
            available_tool_names = {
                tool["function"]["name"]
                for tool in available_tools
            }

            has_unregistered_tool = any(
                call.function.name not in available_tool_names
                for call in assistant_message.tool_calls
            )

            if has_unregistered_tool:
                logger.warning(
                    "Model requested an unregistered tool; "
                    "execution refused."
                )

                safe_message = (
                    "I couldn't safely complete that request because "
                    "the requested capability isn't available "
                    "for this application."
                )

                history.append({
                    "role": "assistant",
                    "content": safe_message,
                })

                return ChatResponse(
                    conversation_id=request.conversation_id,
                    response=safe_message,
                )


        # Reject unexpected tool calls before recording or executing them.
        if assistant_message.tool_calls and not available_tools:
            logger.warning(
                "Model returned a tool call while no tools "
                "were available."
            )

            safe_message = (
                "I can't retrieve that live information because "
                "API integrations are disabled for this application. "
                "I won't guess the result."
            )

            history.append({
                "role": "assistant",
                "content": safe_message,
            })

            return ChatResponse(
                conversation_id=request.conversation_id,
                response=safe_message,
            )

        history.append(
            assistant_message.model_dump(
                exclude_none=True
            )
        )

        if not assistant_message.tool_calls:
            final_message = assistant_message.content or ""

            return ChatResponse(
                conversation_id=request.conversation_id,
                response=final_message,
            )

        available_tool_names = {
            tool["function"]["name"]
            for tool in available_tools
        }

        for tool_call in assistant_message.tool_calls:
            tool_name = tool_call.function.name

            if tool_name not in available_tool_names:
                raise ValueError(
                    f"Tool '{tool_name}' is not available "
                    "for this application."
                )

            arguments = json.loads(
                tool_call.function.arguments
            )

            # Log only the registered tool name.
            # Never log arguments or tool results.
            logger.info(
                "Executing configured tool: %s",
                tool_name,
            )

            # Independently enforce the application's permission
            # inside the tool execution function as well.
            tool_result = execute_tool(
                tool_name,
                arguments,
                capabilities,
                api_endpoints,
                allow_read_only_apis=allow_read_only_apis,
            )

            history.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": json.dumps(tool_result),
            })

    raise ValueError(
        "Maximum tool-calling iterations reached."
    )



# ============================================================
# Chat endpoint
# ============================================================

@app.post(
    "/chat",
    response_model=ChatResponse,
)
def chat(request: ChatRequest):

    try:

        # The store serializes requests for the same
        # conversation, caps retained history, and
        # rolls back partial changes on failure.
        with conversation_store.session(
            request.conversation_id
        ) as history:

            return _process_chat_request(
                request,
                history,
            )

    except ConversationStoreCapacityError:

        logger.warning(
            "Conversation store capacity reached"
        )

        raise HTTPException(
            status_code=503,
            detail=(
                "Conversation capacity is temporarily "
                "full. Please try again shortly."
            ),
            headers={
                "Retry-After": "5"
            },
        ) from None

    except HTTPException:
        raise

    except Exception:

        logger.exception(
            "Chat request failed"
        )

        raise HTTPException(
            status_code=500,
            detail=(
                "The assistant could not complete "
                "the request."
            ),
        ) from None