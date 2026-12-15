from mongoengine import connect, disconnect

from focusdive_api.core.settings import settings


def connect_mongo() -> None:
    connect(
        db=settings.mongo_db,
        host=settings.mongo_uri,
        alias="default",
        # PyMongo's recommended encoding; silences mongoengine's deprecation warning.
        # The app stores no UUIDs, so existing documents are unaffected.
        uuidRepresentation="standard",
    )


def disconnect_mongo() -> None:
    disconnect(alias="default")
