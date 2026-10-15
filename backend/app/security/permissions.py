# Operations that the AI is allowed to execute.
#
# This is controlled by our generic chatbot system.
# A host application cannot override this rule.

AI_ALLOWED_OPERATIONS = {
    "read",
}


def is_operation_allowed(operation: str) -> bool:
    """
    Check whether an operation is allowed
    for the AI.
    """

    return operation.lower() in AI_ALLOWED_OPERATIONS