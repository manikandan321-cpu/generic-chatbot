# Temporary application registry for learning.
# Later this will be replaced by persistent storage such as a database.

application_registry: dict[str, dict] = {}


def register_application(application: dict):
    """
    Store an application's profile in the registry.
    """
    application_id = application["application_id"]

    application_registry[application_id] = application


def get_application(application_id: str):
    """
    Get an application's profile from the registry.
    """
    return application_registry.get(application_id)