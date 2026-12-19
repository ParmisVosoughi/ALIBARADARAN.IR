from rest_framework.views import exception_handler


def safe_exception_handler(exc, context):
    response = exception_handler(exc, context)
    if response is not None and response.status_code in {403, 404}:
        response.data = {"detail": "Access denied" if response.status_code == 403 else "Not found"}
    return response
